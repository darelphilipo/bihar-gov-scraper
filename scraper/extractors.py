"""Scrapling-based extractors for Bihar & Indian central government portals.

Supports:
- `bihar_cms`: Mainet CMS portals on `state.bihar.gov.in/*` (including CSRF POST
  resolution of `downloadFile(...)` PDFs into direct `/cache/.../*.pdf` URLs).
- `s3waas_table`: NIC S3WaaS WordPress portals (Governor Lok Bhavan + all 38 Bihar districts).
- `cm_press_release`: Chief Minister Secretariat ASPX press release table.
- `bpsc_notices`: BPSC homepage PDF notices + document metadata.
- `pib_index`: Press Information Bureau central press release index (strictly Bihar-filtered).
- `rss_feed`: Standard RSS/Atom feeds (e.g., RBI press releases & notifications).
- `generic_pdf_links`: Adaptive fallback extractor for PDF/DOC links on static gov pages.
"""

from __future__ import annotations

import html
import logging
import re
from datetime import datetime
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

import feedparser
from scrapling.fetchers import FetcherSession

from .models import DocumentRecord
from .pdf_handler import DOCUMENT_EXTENSIONS, infer_file_ext

logger = logging.getLogger(__name__)

_DATE_PATTERNS = (
    # 25/12/2026 or 25-12-2026 or 25.12.2026 (also works before underscores like 13.05.2026_ENT)
    (re.compile(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?!\d)"), ("%d-%m-%Y",)),
    # 28-Dec-2026 or 28 Dec 2026 or 28-Dec-26
    (re.compile(r"(?<!\d)(\d{1,2})[\s\-/]([A-Za-z]{3,9})[\s\-/](\d{2,4})(?![A-Za-z0-9])"), ("%d-%b-%Y", "%d-%B-%Y", "%d-%b-%y")),
    # 2026-12-28
    (re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)"), ("%Y-%m-%d",)),
)

_SKIP_LINK_TEXT = frozenset(
    {
        "view",
        "download",
        "accessible version",
        "click here",
        "more",
        "read more",
        "pdf",
        "link",
    }
)


def parse_date_iso(raw: str) -> str:
    """Best-effort normalization of Indian government date strings to YYYY-MM-DD."""
    text = (raw or "").strip()
    if not text:
        return ""
    for pat, fmts in _DATE_PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        candidate = "-".join(m.groups())
        for fmt in fmts:
            try:
                dt = datetime.strptime(candidate, fmt)
                if 1990 <= dt.year <= 2035:
                    return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue
    return ""


def _clean_text(raw: str) -> str:
    return re.sub(r"\s+", " ", (raw or "")).strip()


def _safe_url_join(base_url: str, href: str) -> str:
    joined = urljoin(base_url, href.strip())
    # Encode raw spaces common in Bihar CMS PDF filenames
    if " " in joined:
        parts = urlsplit(joined)
        quoted_path = quote(parts.path, safe="/:%()[]+,@!$&'*;=~-._")
        joined = parts._replace(path=quoted_path).geturl()
    return joined


def _is_document_url(url: str) -> bool:
    clean = url.split("?", 1)[0].split("#", 1)[0].lower()
    return any(clean.endswith(ext) for ext in DOCUMENT_EXTENSIONS)


def _make_record(source: dict[str, Any], **kwargs: Any) -> DocumentRecord:
    return DocumentRecord.build(
        source_id=source["id"],
        source_name=source["name"],
        source_group=source["group"],
        department=source.get("department", source["name"]),
        district=source.get("district", ""),
        doc_type=kwargs.pop("doc_type", source.get("doc_type", "notice")),
        **kwargs,
    )


def _extract_bihar_cms(
    page: Any,
    source: dict[str, Any],
    *,
    max_items: int,
    max_resolves: int = 10,
) -> list[DocumentRecord]:
    """Extract direct PDFs AND CSRF-gated `downloadFile(...)` notices on state.bihar.gov.in."""
    base_url = str(getattr(page, "url", source["url"]) or source["url"])
    records: list[DocumentRecord] = []
    seen_keys: set[str] = set()

    # 1. Direct PDF links on page
    for a in page.css("a[href]"):
        href = a.attrib.get("href", "").strip()
        if not href or href.startswith(("#", "javascript:")):
            continue
        full_url = _safe_url_join(base_url, href)
        if not _is_document_url(full_url):
            continue
        title = _clean_text(a.get_all_text(strip=True))
        if len(title) < 5 or title.lower() in _SKIP_LINK_TEXT:
            continue
        if full_url in seen_keys:
            continue
        seen_keys.add(full_url)
        records.append(
            _make_record(
                source,
                title=title,
                url=full_url,
                page_url=base_url,
                published_date=parse_date_iso(title) or parse_date_iso(full_url),
                file_ext=infer_file_ext(full_url),
            )
        )
        if len(records) >= max_items:
            return records

    # 2. Mainet CMS `onclick="downloadFile('filePath','CitizenHome.html?Download')"` entries
    csrf_token = page.css("meta[name=_csrf]::attr(content)").get("")
    cms_items: list[tuple[str, str, str, str]] = []  # (title, file_path, action, date_iso)
    for a in page.css("a[onclick*='downloadFile']"):
        onclick = a.attrib.get("onclick", "")
        m = re.search(r"downloadFile\(\s*'([^']+)'\s*,\s*'([^']+)'\s*\)", onclick)
        if not m:
            continue
        file_path, action = m.group(1).strip(), m.group(2).strip()
        if file_path in seen_keys:
            continue
        title = _clean_text(a.get_all_text(strip=True))
        if len(title) < 5:
            continue
        seen_keys.add(file_path)
        date_iso = parse_date_iso(file_path) or parse_date_iso(title)
        cms_items.append((title, file_path, action, date_iso))

    # Resolve top N `downloadFile(...)` links to permanent `/cache/.../*.pdf` URLs via CSRF POST
    resolved_count = 0
    if cms_items and csrf_token and max_resolves > 0:
        try:
            with FetcherSession(impersonate="chrome", timeout=20) as session:
                # Prime session cookies on this exact department URL
                fresh = session.get(base_url, verify=False, follow_redirects=True)
                fresh_csrf = fresh.css("meta[name=_csrf]::attr(content)").get("") or csrf_token
                fresh_url = str(getattr(fresh, "url", base_url) or base_url)
                for title, file_path, action, date_iso in cms_items:
                    if len(records) >= max_items:
                        break
                    resolved_url = ""
                    if resolved_count < max_resolves:
                        try:
                            post_url = urljoin(fresh_url, action)
                            pr = session.post(
                                post_url,
                                data={"downloadLink": file_path, "_csrf": fresh_csrf},
                                headers={"Referer": fresh_url},
                                verify=False,
                                follow_redirects=True,
                            )
                            body = (pr.body or b"").decode("utf-8", errors="ignore")
                            wm = re.search(r"window\.open\(\s*'([^']+)'", body)
                            if wm:
                                resolved_url = _safe_url_join(fresh_url, wm.group(1))
                                resolved_count += 1
                        except Exception as exc:
                            logger.debug("CMS resolve failed for %s: %s", file_path, exc)
                    final_url = resolved_url or _safe_url_join(
                        base_url, f"cache/{file_path.lstrip('/')}"
                    )
                    ext = infer_file_ext(final_url) or infer_file_ext(file_path)
                    records.append(
                        _make_record(
                            source,
                            title=title,
                            url=final_url,
                            page_url=base_url,
                            published_date=date_iso,
                            doc_type=_guess_doc_type(title, source.get("doc_type", "notification")),
                            file_ext=ext,
                            summary=f"Bihar CMS file ref: {file_path}" if not resolved_url else "",
                        )
                    )
        except Exception as exc:
            logger.warning("Bihar CMS session resolve failed for %s: %s", source["id"], exc)
            for title, file_path, _action, date_iso in cms_items:
                if len(records) >= max_items:
                    break
                fallback_url = _safe_url_join(base_url, f"cache/{file_path.lstrip('/')}")
                records.append(
                    _make_record(
                        source,
                        title=title,
                        url=fallback_url,
                        page_url=base_url,
                        published_date=date_iso,
                        doc_type=_guess_doc_type(title, source.get("doc_type", "notification")),
                        file_ext=infer_file_ext(file_path),
                        summary=f"Bihar CMS file ref: {file_path}",
                    )
                )
    else:
        for title, file_path, _action, date_iso in cms_items[: max(0, max_items - len(records))]:
            fallback_url = _safe_url_join(base_url, f"cache/{file_path.lstrip('/')}")
            records.append(
                _make_record(
                    source,
                    title=title,
                    url=fallback_url,
                    page_url=base_url,
                    published_date=date_iso,
                    doc_type=_guess_doc_type(title, source.get("doc_type", "notification")),
                    file_ext=infer_file_ext(file_path),
                    summary=f"Bihar CMS file ref: {file_path}",
                )
            )

    return records


def _extract_s3waas_table(page: Any, source: dict[str, Any], *, max_items: int) -> list[DocumentRecord]:
    """Extract structured notice/document rows from NIC S3WaaS portals."""
    base_url = str(getattr(page, "url", source["url"]) or source["url"])
    records: list[DocumentRecord] = []
    seen_urls: set[str] = set()

    for row in page.css("table tbody tr"):
        cells = row.css("td")
        if len(cells) < 2:
            continue
        cell_texts = [_clean_text(c.get_all_text(strip=True)) for c in cells]
        title = cell_texts[0]
        if not title or len(title) < 4:
            continue

        # Prefer direct document links (PDF/DOC), otherwise first non-trivial row link
        row_links = row.css("a[href]")
        doc_links: list[str] = []
        other_links: list[str] = []
        for a in row_links:
            href = a.attrib.get("href", "").strip()
            if not href or href.startswith(("#", "javascript:")):
                continue
            full = _safe_url_join(base_url, href)
            if _is_document_url(full):
                doc_links.append(full)
            else:
                other_links.append(full)

        target_url = doc_links[0] if doc_links else (other_links[0] if other_links else "")
        if not target_url or target_url in seen_urls:
            continue
        seen_urls.add(target_url)

        date_iso = ""
        for ct in cell_texts:
            date_iso = parse_date_iso(ct)
            if date_iso:
                break

        summary_parts = [ct for ct in cell_texts[1:] if ct and ct.lower() not in _SKIP_LINK_TEXT and len(ct) > 3]
        summary = " | ".join(summary_parts)[:400]

        records.append(
            _make_record(
                source,
                title=title,
                url=target_url,
                page_url=base_url,
                published_date=date_iso,
                summary=summary,
                doc_type=_guess_doc_type(f"{title} {base_url}", source.get("doc_type", "notice")),
                file_ext=infer_file_ext(target_url),
            )
        )
        if len(records) >= max_items:
            break

    # Fallback if a district portal uses list layout instead of table
    if not records:
        return _extract_generic_pdf_links(page, source, max_items=max_items)
    return records


def _extract_cm_press_release(page: Any, source: dict[str, Any], *, max_items: int) -> list[DocumentRecord]:
    """Extract Chief Minister Secretariat press releases (date, Hindi/EN title, download URL)."""
    base_url = str(getattr(page, "url", source["url"]) or source["url"])
    records: list[DocumentRecord] = []
    seen: set[str] = set()

    for row in page.css("table tr"):
        cells = row.css("td")
        if len(cells) < 2:
            continue
        date_text = _clean_text(cells[0].get_all_text(strip=True))
        date_iso = parse_date_iso(date_text)
        title = _clean_text(cells[1].get_all_text(strip=True))
        href = row.css("a[href*='downloadrelease']::attr(href)").get("") or row.css("a[href]::attr(href)").get("")
        if not title or len(title) < 5 or not href:
            continue
        full_url = _safe_url_join(base_url, href)
        if full_url in seen:
            continue
        seen.add(full_url)
        records.append(
            _make_record(
                source,
                title=title,
                url=full_url,
                page_url=base_url,
                published_date=date_iso,
                doc_type="press_release",
                file_ext=infer_file_ext(full_url) or "pdf",
            )
        )
        if len(records) >= max_items:
            break
    return records


def _extract_bpsc_notices(page: Any, source: dict[str, Any], *, max_items: int) -> list[DocumentRecord]:
    """Extract BPSC notice PDFs from homepage/notice sections."""
    return _extract_generic_pdf_links(page, source, max_items=max_items)


def _extract_pib_index(page: Any, source: dict[str, Any], *, max_items: int) -> list[DocumentRecord]:
    """Extract Press Information Bureau central press release links for Bihar filtering."""
    base_url = str(getattr(page, "url", source["url"]) or source["url"])
    records: list[DocumentRecord] = []
    seen: set[str] = set()

    for a in page.css("a[href*='PressReleaseDetail'], a[href*='PRID=']"):
        href = a.attrib.get("href", "").strip()
        if not href:
            continue
        full_url = _safe_url_join(base_url, href)
        if full_url in seen:
            continue
        title = _clean_text(a.get_all_text(strip=True))
        if len(title) < 8:
            continue
        seen.add(full_url)
        records.append(
            _make_record(
                source,
                title=title,
                url=full_url,
                page_url=base_url,
                published_date=parse_date_iso(title),
                doc_type="press_release",
            )
        )
        # Note: scan more candidates on PIB so Bihar-only filtering catches every relevant release
        if len(records) >= max_items * 4:
            break
    return records


def _extract_rss_feed(page: Any, source: dict[str, Any], *, max_items: int) -> list[DocumentRecord]:
    """Parse RSS/Atom XML feeds using feedparser."""
    raw = page.body or b""
    parsed = feedparser.parse(raw)
    records: list[DocumentRecord] = []
    for entry in parsed.entries[: max_items * 4]:
        title = _clean_text(getattr(entry, "title", ""))
        link = (getattr(entry, "link", "") or "").strip()
        if not title or not link:
            continue
        summary = _clean_text(html.unescape(re.sub(r"<[^>]+>", " ", getattr(entry, "summary", "") or "")))
        pub_raw = getattr(entry, "published", "") or getattr(entry, "updated", "")
        pub_iso = ""
        if getattr(entry, "published_parsed", None):
            try:
                pub_iso = datetime(*entry.published_parsed[:6]).strftime("%Y-%m-%d")
            except Exception:
                pub_iso = parse_date_iso(pub_raw)
        else:
            pub_iso = parse_date_iso(pub_raw)

        records.append(
            _make_record(
                source,
                title=title,
                url=link,
                page_url=source["url"],
                published_date=pub_iso,
                summary=summary,
                file_ext=infer_file_ext(link),
            )
        )
    return records


def _extract_generic_pdf_links(page: Any, source: dict[str, Any], *, max_items: int) -> list[DocumentRecord]:
    """Adaptive fallback extractor capturing document links and clean titles."""
    base_url = str(getattr(page, "url", source["url"]) or source["url"])
    records: list[DocumentRecord] = []
    seen: set[str] = set()

    for a in page.css("a[href]"):
        href = a.attrib.get("href", "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        full_url = _safe_url_join(base_url, href)
        if not _is_document_url(full_url):
            continue
        if full_url in seen:
            continue
        title = _clean_text(a.get_all_text(strip=True))
        if len(title) < 6 or title.lower() in _SKIP_LINK_TEXT:
            # Try parent row/li text when anchor only says "View" or "PDF"
            parent = getattr(a, "parent", None)
            if parent is not None:
                pt = _clean_text(parent.get_all_text(strip=True))
                if len(pt) >= 8:
                    title = pt[:220]
        if len(title) < 6 or title.lower() in _SKIP_LINK_TEXT:
            continue
        seen.add(full_url)
        records.append(
            _make_record(
                source,
                title=title,
                url=full_url,
                page_url=base_url,
                published_date=parse_date_iso(title) or parse_date_iso(full_url),
                doc_type=_guess_doc_type(title, source.get("doc_type", "notification")),
                file_ext=infer_file_ext(full_url),
            )
        )
        if len(records) >= max_items:
            break
    return records


def _guess_doc_type(text: str, default: str) -> str:
    low = (text or "").lower()
    if "tender" in low or "nit" in low or "rfp" in low or "निविदा" in text:
        return "tender"
    if "press" in low or "vigyapti" in low or "विज्ञप्ति" in text:
        return "press_release"
    if "gazette" in low or "गजट" in text:
        return "gazette"
    if "recruitment" in low or "vacancy" in low or "advt" in low or "appointment" in low or "नियुक्ति" in text:
        return "notification"
    if "order" in low or "letter" in low or "आदेश" in text or "पत्रांक" in text:
        return "notification"
    return default


def discover_bihar_districts(page: Any, fallback_districts: list[dict[str, str]]) -> list[dict[str, str]]:
    """Discover all 38 Bihar district S3WaaS URLs from https://bihar.s3waas.gov.in/."""
    discovered: list[dict[str, str]] = []
    seen_hosts: set[str] = set()

    if page is not None:
        for a in page.css("a[href]"):
            href = a.attrib.get("href", "").strip()
            if not href.startswith("http"):
                continue
            host = urlsplit(href).netloc.lower()
            if not host.endswith(".nic.in") or "s3waas" in host or host in {"gov.bih.nic.in", "bihar.nic.in", "governor.bih.nic.in"}:
                continue
            # Skip Hindi duplicate links `/hi/`
            if "/hi/" in href.lower():
                continue
            name = _clean_text(a.get_all_text(strip=True))
            if not name or not name.isascii():
                continue
            if host in seen_hosts:
                continue
            seen_hosts.add(host)
            origin = f"https://{host}"
            discovered.append({"name": name, "url": origin})

    if len(discovered) >= 30:
        return sorted(discovered, key=lambda d: d["name"])
    return fallback_districts


def extract_for_source(
    page: Any,
    source: dict[str, Any],
    *,
    max_items: int = 40,
    max_cms_resolves: int = 10,
) -> list[DocumentRecord]:
    """Dispatch extraction to the configured Scrapling parser."""
    kind = source.get("extractor", "generic_pdf_links")
    if kind == "bihar_cms":
        return _extract_bihar_cms(page, source, max_items=max_items, max_resolves=max_cms_resolves)
    if kind == "s3waas_table":
        return _extract_s3waas_table(page, source, max_items=max_items)
    if kind == "cm_press_release":
        return _extract_cm_press_release(page, source, max_items=max_items)
    if kind == "bpsc_notices":
        return _extract_bpsc_notices(page, source, max_items=max_items)
    if kind == "pib_index":
        return _extract_pib_index(page, source, max_items=max_items)
    if kind == "rss_feed":
        return _extract_rss_feed(page, source, max_items=max_items)
    return _extract_generic_pdf_links(page, source, max_items=max_items)
