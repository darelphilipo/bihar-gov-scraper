"""Incremental catalog storage (JSONL, JSON, CSV, source health & summary README)."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .models import DocumentRecord, utc_now_iso

CSV_FIELDS = [
    "doc_id",
    "source_id",
    "source_name",
    "source_group",
    "department",
    "district",
    "title",
    "url",
    "page_url",
    "published_date",
    "doc_type",
    "language",
    "file_ext",
    "file_size_bytes",
    "file_sha256",
    "text_path",
    "release_asset",
    "bihar_score",
    "matched_terms",
    "first_seen",
    "last_seen",
    "summary",
]


def load_existing_records(jsonl_path: Path) -> dict[str, DocumentRecord]:
    """Load existing catalog indexed by doc_id so runs are incremental and idempotent."""
    records: dict[str, DocumentRecord] = {}
    if not jsonl_path.exists():
        return records
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
            doc_id = raw["doc_id"]
            records[doc_id] = DocumentRecord(**{k: v for k, v in raw.items() if k in DocumentRecord.__dataclass_fields__})
        except Exception:
            continue
    return records


def merge_records(
    existing: dict[str, DocumentRecord],
    new_records: list[DocumentRecord],
) -> tuple[dict[str, DocumentRecord], list[DocumentRecord]]:
    """Merge new records into existing catalog, preserving first_seen and downloaded metadata."""
    merged = dict(existing)
    added: list[DocumentRecord] = []
    for rec in new_records:
        if rec.doc_id in merged:
            prev = merged[rec.doc_id]
            prev.last_seen = utc_now_iso()
            if rec.title and len(rec.title) > len(prev.title):
                prev.title = rec.title
            if rec.published_date and not prev.published_date:
                prev.published_date = rec.published_date
            if rec.summary and len(rec.summary) > len(prev.summary):
                prev.summary = rec.summary
            if rec.district and not prev.district:
                prev.district = rec.district
            if rec.file_sha256 and not prev.file_sha256:
                prev.file_sha256 = rec.file_sha256
                prev.file_size_bytes = rec.file_size_bytes
            if rec.local_file:
                prev.local_file = rec.local_file
            if rec.text_path and not prev.text_path:
                prev.text_path = rec.text_path
            if rec.release_asset and not prev.release_asset:
                prev.release_asset = rec.release_asset
            if rec.bihar_score > prev.bihar_score:
                prev.bihar_score = rec.bihar_score
                prev.matched_terms = rec.matched_terms
        else:
            merged[rec.doc_id] = rec
            added.append(rec)
    return merged, added


def write_catalog(
    data_dir: Path,
    records: dict[str, DocumentRecord],
    source_statuses: list[dict[str, Any]],
    run_meta: dict[str, Any],
) -> None:
    """Persist documents.jsonl, index.json, index.csv, status.json, and data/README.md."""
    data_dir.mkdir(parents=True, exist_ok=True)
    ordered = sorted(
        records.values(),
        key=lambda r: (r.published_date or r.first_seen[:10], r.first_seen, r.doc_id),
        reverse=True,
    )

    # 1. Canonical JSONL (git-diff friendly)
    jsonl_path = data_dir / "documents.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for rec in sorted(records.values(), key=lambda r: r.doc_id):
            d = rec.to_dict()
            d.pop("local_file", None)  # ephemeral runner path; never leak into git
            fh.write(json.dumps(d, ensure_ascii=False, sort_keys=True) + "\n")

    # 2. Full snapshot JSON
    group_counts = Counter(r.source_group for r in ordered)
    type_counts = Counter(r.doc_type for r in ordered)
    lang_counts = Counter(r.language for r in ordered)
    snapshot = {
        "generated_at": utc_now_iso(),
        "total_documents": len(ordered),
        "counts_by_group": dict(sorted(group_counts.items())),
        "counts_by_type": dict(sorted(type_counts.items())),
        "counts_by_language": dict(sorted(lang_counts.items())),
        "run_meta": run_meta,
        "documents": [{k: v for k, v in r.to_dict().items() if k != "local_file"} for r in ordered],
    }
    (data_dir / "index.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 3. Spreadsheet-ready CSV
    csv_path = data_dir / "index.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for rec in ordered:
            writer.writerow(rec.to_csv_row())

    # 4. Source health status
    status_payload = {
        "generated_at": utc_now_iso(),
        "run_meta": run_meta,
        "sources": source_statuses,
    }
    (data_dir / "status.json").write_text(
        json.dumps(status_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 5. Human-readable data summary README
    _write_data_readme(data_dir / "README.md", ordered, group_counts, source_statuses, run_meta)


def _write_data_readme(
    path: Path,
    ordered: list[DocumentRecord],
    group_counts: Counter[str],
    source_statuses: list[dict[str, Any]],
    run_meta: dict[str, Any],
) -> None:
    lines = [
        "# Bihar Government Scraped Index",
        "",
        f"- **Last updated (UTC):** `{run_meta.get('finished_at', utc_now_iso())}`",
        f"- **Total unique Bihar documents:** **{len(ordered)}**",
        f"- **New documents in last run:** **{run_meta.get('new_documents', 0)}**",
        f"- **PDFs downloaded in last run:** **{run_meta.get('pdfs_downloaded', 0)}**",
        "",
        "## Counts by Source Group",
        "",
        "| Group | Documents |",
        "| --- | ---: |",
    ]
    for grp, cnt in sorted(group_counts.items()):
        lines.append(f"| `{grp}` | {cnt} |")

    lines.extend(
        [
            "",
            "## Source Health (Last Run)",
            "",
            "| Source | Group | Status | Kept / Found | Notes |",
            "| --- | --- | --- | ---: | --- |",
        ]
    )
    for st in source_statuses:
        icon = "OK" if st.get("status") == "ok" else ("SKIP" if st.get("status") == "skipped" else "FAIL")
        note = (st.get("error") or st.get("skipped_reason") or "").replace("|", "/").replace("\n", " ")[:90]
        if st.get("ssl_insecure_fallback"):
            note = (note + " (SSL chain fallback)").strip()
        lines.append(
            f"| {st['source_name']} | `{st['source_group']}` | {icon} | "
            f"{st.get('items_kept', 0)} / {st.get('items_found', 0)} | {note} |"
        )

    lines.extend(
        [
            "",
            "## Latest 20 Documents",
            "",
            "| Date | Source | Title | Type | District |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for rec in ordered[:20]:
        safe_title = rec.title.replace("|", "/").replace("\n", " ")[:110]
        lines.append(
            f"| {rec.published_date or rec.first_seen[:10]} | {rec.source_name} | "
            f"[{safe_title}]({rec.url}) | `{rec.doc_type}` | {rec.district or '-'} |"
        )
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
