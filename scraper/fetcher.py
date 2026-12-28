"""Polite Scrapling fetcher wrapper with .gov.in SSL quirks handling and guardrails.

Built on the official `scrapling-official` framework (referenced via
awesome-web-scraping-skills). Uses Scrapling's FetcherSession with realistic
browser headers for static/semi-static portals, and optional DynamicFetcher
for JS-rendered portals. Never attempts to solve or bypass CAPTCHAs.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from scrapling.fetchers import FetcherSession

logger = logging.getLogger(__name__)

# Signatures indicating an interactive bot check / CAPTCHA gate (we stop & skip cleanly)
_CAPTCHA_MARKERS = (
    "cf-turnstile",
    "g-recaptcha",
    "hcaptcha",
    "verify you are human",
    "attention required! | cloudflare",
    "captcha_image",
    "enter captcha",
)


@dataclass
class FetchOutcome:
    url: str
    final_url: str
    status: int | None
    ok: bool
    page: Any = None
    ssl_insecure_fallback: bool = False
    skipped_reason: str = ""
    error: str = ""


class PoliteScraplingFetcher:
    """Rate-limited Scrapling HTTP client tailored for Indian & Bihar .gov.in portals."""

    def __init__(
        self,
        *,
        timeout: int = 25,
        delay_seconds: float = 1.0,
        max_retries: int = 2,
        respect_robots: bool = True,
        allow_insecure_ssl_fallback: bool = True,
        user_agent: str = "Mozilla/5.0 (compatible; BiharGovArchiveBot/1.0; +https://github.com/darelphilipo/bihar-gov-scraper)",
    ) -> None:
        self.timeout = timeout
        self.delay_seconds = delay_seconds
        self.max_retries = max_retries
        self.respect_robots = respect_robots
        self.allow_insecure_ssl_fallback = allow_insecure_ssl_fallback
        self.user_agent = user_agent
        self._last_request_by_host: dict[str, float] = {}
        self._robots_cache: dict[str, RobotFileParser | None] = {}
        self._insecure_hosts: set[str] = set()

    def _polite_wait(self, url: str) -> None:
        host = urlsplit(url).netloc.lower()
        last = self._last_request_by_host.get(host)
        if last is not None:
            elapsed = time.monotonic() - last
            wait_for = self.delay_seconds - elapsed
            if wait_for > 0:
                time.sleep(wait_for)
        self._last_request_by_host[host] = time.monotonic()

    def _is_allowed_by_robots(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                with FetcherSession(impersonate="chrome", timeout=8) as session:
                    resp = session.get(robots_url, verify=True, follow_redirects=True)
                if resp.status == 200 and resp.body:
                    text = resp.body.decode("utf-8", errors="ignore")
                    rp.parse(text.splitlines())
                    self._robots_cache[origin] = rp
                else:
                    self._robots_cache[origin] = None
            except Exception:
                self._robots_cache[origin] = None
        rp = self._robots_cache.get(origin)
        if rp is None:
            return True
        try:
            return rp.can_fetch("*", url)
        except Exception:
            return True

    @staticmethod
    def _looks_like_captcha(page: Any) -> bool:
        try:
            body_bytes = page.body or b""
            snippet = body_bytes[:20000].decode("utf-8", errors="ignore").lower()
            # Avoid false positives on ordinary government login forms that mention captcha text
            strong_markers = (
                "cf-turnstile",
                "attention required! | cloudflare",
                "verify you are human",
                "g-recaptcha",
                "hcaptcha",
            )
            if any(m in snippet for m in strong_markers):
                return True
            if "captcha" in snippet and ("<form" in snippet and len(snippet) < 4000):
                return True
        except Exception:
            return False
        return False

    def fetch(self, url: str, *, verify_ssl: bool = True, params: dict[str, Any] | None = None) -> FetchOutcome:
        if not self._is_allowed_by_robots(url):
            logger.info("Skipping %s (disallowed by robots.txt)", url)
            return FetchOutcome(
                url=url,
                final_url=url,
                status=None,
                ok=False,
                skipped_reason="robots_txt_disallow",
            )

        host = urlsplit(url).netloc.lower()
        last_err = ""
        last_status: int | None = None
        tried_insecure = host in self._insecure_hosts
        use_verify = False if tried_insecure else verify_ssl

        for attempt in range(1, self.max_retries + 2):
            self._polite_wait(url)
            try:
                with FetcherSession(impersonate="chrome", timeout=self.timeout) as session:
                    resp = session.get(
                        url,
                        verify=use_verify,
                        stealthy_headers=True,
                        follow_redirects=True,
                        params=params,
                    )
                status = getattr(resp, "status", None)
                last_status = status
                final_url = str(getattr(resp, "url", url) or url)

                if status in (403, 429) and self._looks_like_captcha(resp):
                    return FetchOutcome(
                        url=url,
                        final_url=final_url,
                        status=status,
                        ok=False,
                        skipped_reason="captcha_or_anti_bot_gate",
                    )

                if status is not None and 200 <= status < 400:
                    if self._looks_like_captcha(resp):
                        return FetchOutcome(
                            url=url,
                            final_url=final_url,
                            status=status,
                            ok=False,
                            skipped_reason="captcha_or_anti_bot_gate",
                        )
                    return FetchOutcome(
                        url=url,
                        final_url=final_url,
                        status=status,
                        ok=True,
                        page=resp,
                        ssl_insecure_fallback=tried_insecure,
                    )

                last_err = f"HTTP {status}"
                # Do not retry hard 404/403 client errors repeatedly
                if status in (401, 403, 404, 410):
                    break

            except Exception as exc:
                err_str = str(exc)
                last_err = err_str
                is_ssl_err = any(
                    tok in err_str.lower()
                    for tok in ("ssl", "certificate", "cert", "tls", "verify failed")
                )
                if is_ssl_err and use_verify and self.allow_insecure_ssl_fallback:
                    logger.warning("SSL verification failed for %s; retrying without cert verify (.gov.in chain quirk)", url)
                    use_verify = False
                    tried_insecure = True
                    self._insecure_hosts.add(host)
                    continue

            if attempt <= self.max_retries:
                backoff = min(2 ** (attempt - 1), 6)
                time.sleep(backoff)

        return FetchOutcome(
            url=url,
            final_url=url,
            status=last_status,
            ok=False,
            ssl_insecure_fallback=tried_insecure,
            error=last_err[:300],
        )
