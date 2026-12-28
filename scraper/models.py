"""Data models and canonical normalization for scraped government records."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Tracking parameters stripped during URL canonicalization
_STRIP_QUERY_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
    }
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def canonicalize_url(url: str) -> str:
    """Normalize a URL for reliable deduplication."""
    raw = (url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    # Normalize trailing duplicate slashes while preserving root "/"
    path = re.sub(r"/{2,}", "/", parts.path) or "/"
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in _STRIP_QUERY_PARAMS
    ]
    query_pairs.sort()
    query = urlencode(query_pairs)
    return urlunsplit((scheme, netloc, path, query, ""))


def make_doc_id(source_id: str, url: str, title: str = "") -> str:
    """Generate a stable 16-char hex ID from canonical URL (or source + title)."""
    key = canonicalize_url(url) or f"{source_id}::{title.strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


@dataclass
class DocumentRecord:
    """Canonical record representing one Bihar-related government document or notice."""

    doc_id: str
    source_id: str
    source_name: str
    source_group: str  # bihar_departments | bihar_apex | central_gov | bihar_districts
    title: str
    url: str
    page_url: str
    published_date: str = ""
    doc_type: str = "notice"  # pdf | notification | press_release | gazette | tender | webpage
    department: str = ""
    district: str = ""
    summary: str = ""
    language: str = "en"  # en | hi | bilingual | unknown
    file_ext: str = ""
    file_size_bytes: int | None = None
    file_sha256: str = ""
    local_file: str = ""
    text_path: str = ""
    release_asset: str = ""
    bihar_score: int = 0
    matched_terms: list[str] = field(default_factory=list)
    first_seen: str = field(default_factory=utc_now_iso)
    last_seen: str = field(default_factory=utc_now_iso)

    @classmethod
    def build(
        cls,
        *,
        source_id: str,
        source_name: str,
        source_group: str,
        title: str,
        url: str,
        page_url: str,
        published_date: str = "",
        doc_type: str = "notice",
        department: str = "",
        district: str = "",
        summary: str = "",
        file_ext: str = "",
    ) -> "DocumentRecord":
        clean_title = re.sub(r"\s+", " ", (title or "")).strip()
        clean_summary = re.sub(r"\s+", " ", (summary or "")).strip()[:1000]
        canon_url = canonicalize_url(url)
        now = utc_now_iso()
        return cls(
            doc_id=make_doc_id(source_id, canon_url, clean_title),
            source_id=source_id,
            source_name=source_name,
            source_group=source_group,
            title=clean_title,
            url=canon_url,
            page_url=canonicalize_url(page_url),
            published_date=(published_date or "").strip(),
            doc_type=doc_type,
            department=department or source_name,
            district=district,
            summary=clean_summary,
            language=detect_language(f"{clean_title} {clean_summary}"),
            file_ext=file_ext.lower().lstrip("."),
            first_seen=now,
            last_seen=now,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_csv_row(self) -> dict[str, Any]:
        data = self.to_dict()
        data["matched_terms"] = "|".join(self.matched_terms)
        return data


def detect_language(text: str) -> str:
    """Detect whether text is primarily English, Hindi (Devanagari), or bilingual."""
    if not text:
        return "unknown"
    deva = len(re.findall(r"[\u0900-\u097F]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    total = deva + latin
    if total == 0:
        return "unknown"
    ratio = deva / total
    if ratio >= 0.70:
        return "hi"
    if ratio >= 0.15:
        return "bilingual"
    return "en"
