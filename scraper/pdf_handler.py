"""Streaming binary document downloader and PDF text extractor.

Binary PDFs are saved into the gitignored `downloads/` folder (to be bundled
into GitHub Releases / Actions artifacts), while clean extracted text is saved
under `data/docs_text/` so it is searchable directly inside the repository.
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path

import requests
import urllib3
from pypdf import PdfReader

from .models import DocumentRecord

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)

DOCUMENT_EXTENSIONS = frozenset({".pdf", ".doc", ".docx", ".xls", ".xlsx"})


def infer_file_ext(url: str, content_type: str = "") -> str:
    clean_url = url.split("?", 1)[0].split("#", 1)[0].lower()
    for ext in DOCUMENT_EXTENSIONS:
        if clean_url.endswith(ext):
            return ext.lstrip(".")
    ct = (content_type or "").lower()
    if "application/pdf" in ct:
        return "pdf"
    if "wordprocessingml" in ct or "msword" in ct:
        return "docx" if "wordprocessingml" in ct else "doc"
    if "spreadsheetml" in ct or "ms-excel" in ct:
        return "xlsx" if "spreadsheetml" in ct else "xls"
    return ""


def _safe_filename(record: DocumentRecord, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", record.source_id).strip("-")[:32] or "doc"
    return f"{slug}_{record.doc_id}.{ext}"


def extract_pdf_text(pdf_path: Path, *, max_pages: int = 25, max_chars: int = 30000) -> str:
    """Extract readable text from a PDF file using pypdf (safe bounded size)."""
    try:
        reader = PdfReader(str(pdf_path))
        chunks: list[str] = []
        total_len = 0
        for page in reader.pages[:max_pages]:
            txt = (page.extract_text() or "").strip()
            if txt:
                chunks.append(txt)
                total_len += len(txt)
                if total_len >= max_chars:
                    break
        result = "\n\n".join(chunks).strip()
        if len(result) > max_chars:
            result = result[:max_chars] + "\n\n[truncated]"
        return result
    except Exception as exc:
        logger.warning("PDF text extraction failed for %s: %s", pdf_path.name, exc)
        return ""


def download_document(
    record: DocumentRecord,
    *,
    downloads_dir: Path,
    text_dir: Path,
    timeout: int = 30,
    max_file_mb: int = 15,
    allow_insecure_ssl_fallback: bool = True,
) -> bool:
    """Download a PDF/Office document, compute SHA-256, and extract text if PDF.

    Returns True when a file was successfully downloaded (or already existed locally).
    """
    ext = record.file_ext or infer_file_ext(record.url)
    if not ext or f".{ext}" not in DOCUMENT_EXTENSIONS:
        return False

    downloads_dir.mkdir(parents=True, exist_ok=True)
    text_dir.mkdir(parents=True, exist_ok=True)

    target_dir = downloads_dir / record.source_group / record.source_id
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / _safe_filename(record, ext)

    if dest.exists() and dest.stat().st_size > 0:
        record.local_file = str(dest)
        record.file_size_bytes = dest.stat().st_size
        record.file_sha256 = _sha256_file(dest)
        return True

    max_bytes = max_file_mb * 1024 * 1024
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/pdf,application/octet-stream,*/*;q=0.8",
        "Referer": record.page_url or record.url,
    }

    verify_ssl = True
    resp = None
    for attempt in range(2):
        try:
            resp = requests.get(
                record.url,
                headers=headers,
                timeout=timeout,
                stream=True,
                verify=verify_ssl,
            )
            break
        except requests.exceptions.SSLError:
            if verify_ssl and allow_insecure_ssl_fallback:
                verify_ssl = False
                continue
            return False
        except Exception as exc:
            logger.warning("Download failed for %s: %s", record.url, exc)
            return False

    if resp is None or resp.status_code != 200:
        logger.warning(
            "Skipping download %s (HTTP %s)",
            record.url,
            resp.status_code if resp is not None else "ERR",
        )
        return False

    content_type = resp.headers.get("Content-Type", "")
    # Avoid saving HTML error pages with .pdf extension
    if "text/html" in content_type.lower():
        logger.warning("Skipping %s: server returned text/html instead of document", record.url)
        return False

    content_length = resp.headers.get("Content-Length")
    if content_length and content_length.isdigit() and int(content_length) > max_bytes:
        logger.info("Skipping %s: %d bytes exceeds max %d MB", record.url, int(content_length), max_file_mb)
        return False

    hasher = hashlib.sha256()
    written = 0
    tmp_path = dest.with_suffix(f".{ext}.part")
    try:
        with tmp_path.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                written += len(chunk)
                if written > max_bytes:
                    tmp_path.unlink(missing_ok=True)
                    logger.info("Aborted %s: exceeded %d MB limit", record.url, max_file_mb)
                    return False
                hasher.update(chunk)
                fh.write(chunk)
        if written == 0:
            tmp_path.unlink(missing_ok=True)
            return False
        tmp_path.replace(dest)
    except Exception as exc:
        tmp_path.unlink(missing_ok=True)
        logger.warning("Stream error downloading %s: %s", record.url, exc)
        return False

    record.file_ext = ext
    record.local_file = str(dest)
    record.file_size_bytes = written
    record.file_sha256 = hasher.hexdigest()

    # Extract clean Markdown/text for git-searchable indexing
    if ext == "pdf":
        text = extract_pdf_text(dest)
        if text:
            save_text_markdown(record, text, text_dir)
    return True


def save_text_markdown(record: DocumentRecord, body_text: str, text_dir: Path) -> Path:
    """Save clean Markdown representation of a document under data/docs_text/."""
    group_dir = text_dir / record.source_group
    group_dir.mkdir(parents=True, exist_ok=True)
    out_path = group_dir / f"{record.doc_id}.md"
    lines = [
        "---",
        f"doc_id: {record.doc_id}",
        f"source_id: {record.source_id}",
        f"source_group: {record.source_group}",
        f"department: {record.department}",
        f"district: {record.district}",
        f"published_date: {record.published_date}",
        f"doc_type: {record.doc_type}",
        f"language: {record.language}",
        f"url: {record.url}",
        f"file_sha256: {record.file_sha256}",
        "---",
        "",
        f"# {record.title}",
        "",
        body_text.strip(),
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    # Store repo-relative POSIX path when inside data/docs_text
    try:
        rel = out_path.relative_to(text_dir.parent.parent)
        record.text_path = rel.as_posix()
    except ValueError:
        record.text_path = str(out_path)
    return out_path


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
