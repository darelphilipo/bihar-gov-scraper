"""CLI entrypoint orchestrating the Bihar government Scrapling pipeline."""

from __future__ import annotations

import argparse
import logging
import re
from pathlib import Path
from typing import Any

import yaml

from .bihar_filter import BiharRelevanceFilter
from .extractors import discover_bihar_districts, extract_for_source
from .fetcher import PoliteScraplingFetcher
from .models import DocumentRecord, utc_now_iso
from .pdf_handler import DOCUMENT_EXTENSIONS, download_document, save_text_markdown
from .storage import load_existing_records, merge_records, write_catalog

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = REPO_ROOT / "config" / "sources.yaml"
DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_DOWNLOADS_DIR = REPO_ROOT / "downloads"

VALID_GROUPS = ("all", "bihar_departments", "bihar_apex", "central_gov", "bihar_districts")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("bihar_scraper")


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")


def load_config(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def build_district_sources(
    fetcher: PoliteScraplingFetcher,
    cfg: dict[str, Any],
    *,
    max_districts: int,
) -> list[dict[str, Any]]:
    dc = cfg.get("district_discovery") or {}
    if not dc.get("enabled", True):
        return []

    portal_url = dc.get("portal_url", "https://bihar.s3waas.gov.in/")
    fallback = dc.get("fallback_districts", [])
    outcome = fetcher.fetch(portal_url)
    districts = discover_bihar_districts(outcome.page if outcome.ok else None, fallback)
    if max_districts > 0:
        districts = districts[:max_districts]

    paths = dc.get("paths", ["/notice_category/public-notice/"])
    max_items = int(dc.get("max_items_per_district", 15))
    sources: list[dict[str, Any]] = []
    for d in districts:
        dname = d["name"]
        durl = d["url"].rstrip("/")
        slug = _slugify(dname)
        for p in paths:
            cat = p.strip("/").split("/")[-1]
            sources.append(
                {
                    "id": f"dist_{slug}_{_slugify(cat)}",
                    "name": f"{dname} District ({cat.replace('-', ' ').title()})",
                    "group": "bihar_districts",
                    "extractor": "s3waas_table",
                    "url": f"{durl}{p}",
                    "department": f"District Administration, {dname}",
                    "district": dname,
                    "doc_type": "tender" if "tender" in cat else "notice",
                    "max_items": max_items,
                    "enabled": True,
                }
            )
    logger.info("Prepared %d district notice endpoints across %d Bihar districts", len(sources), len(districts))
    return sources


def run_pipeline(args: argparse.Namespace) -> int:
    started_at = utc_now_iso()
    cfg = load_config(args.config)
    defaults = cfg.get("defaults") or {}

    selected_group = args.group
    selected_sources: list[dict[str, Any]] = [
        s for s in (cfg.get("sources") or []) if s.get("enabled", True)
    ]
    if selected_group != "all":
        selected_sources = [s for s in selected_sources if s.get("group") == selected_group]
    if args.source_id:
        selected_sources = [s for s in selected_sources if s.get("id") == args.source_id]

    fetcher = PoliteScraplingFetcher(
        timeout=int(defaults.get("timeout_seconds", 25)),
        delay_seconds=float(defaults.get("delay_seconds", 1.0)),
        max_retries=int(defaults.get("max_retries", 2)),
        respect_robots=bool(defaults.get("respect_robots", False)),
        allow_insecure_ssl_fallback=bool(defaults.get("allow_insecure_ssl_fallback", True)),
    )

    if selected_group in ("all", "bihar_districts") and not args.source_id:
        max_d = args.max_districts
        if max_d is None:
            max_d = int((cfg.get("district_discovery") or {}).get("default_max_districts", 38))
        selected_sources.extend(build_district_sources(fetcher, cfg, max_districts=max_d))

    if args.dry_run:
        print(f"DRY RUN: {len(selected_sources)} source endpoints selected for group='{selected_group}'")
        for s in selected_sources[:20]:
            print(f"  - [{s['group']}] {s['id']} -> {s['url']} ({s['extractor']})")
        if len(selected_sources) > 20:
            print(f"  ... and {len(selected_sources) - 20} more")
        return 0

    bihar_filter = BiharRelevanceFilter()
    data_dir: Path = args.data_dir
    downloads_dir: Path = args.downloads_dir
    text_dir = data_dir / "docs_text"
    existing = load_existing_records(data_dir / "documents.jsonl")

    all_kept: list[DocumentRecord] = []
    source_statuses: list[dict[str, Any]] = []
    max_items_default = int(defaults.get("max_items_per_source", 40))
    max_cms_resolves = int(defaults.get("max_cms_pdf_resolves_per_dept", 10))

    for src in selected_sources:
        sid = src["id"]
        sname = src["name"]
        sgroup = src["group"]
        surl = src["url"]
        max_items = int(src.get("max_items", max_items_default))

        logger.info("Fetching [%s] %s (%s)", sgroup, sid, surl)
        outcome = fetcher.fetch(surl)
        status_entry: dict[str, Any] = {
            "source_id": sid,
            "source_name": sname,
            "source_group": sgroup,
            "url": surl,
            "http_status": outcome.status,
            "ssl_insecure_fallback": outcome.ssl_insecure_fallback,
            "items_found": 0,
            "items_kept": 0,
            "status": "ok",
            "skipped_reason": outcome.skipped_reason,
            "error": outcome.error,
        }

        if not outcome.ok:
            if sgroup == "bihar_districts" and outcome.status == 404 and not outcome.skipped_reason:
                status_entry["skipped_reason"] = "category_not_present"
                status_entry["status"] = "skipped"
            else:
                status_entry["status"] = "skipped" if outcome.skipped_reason else "failed"
            logger.warning("  -> %s (%s)", status_entry["status"].upper(), status_entry["skipped_reason"] or outcome.error)
            source_statuses.append(status_entry)
            continue

        try:
            candidates = extract_for_source(
                outcome.page,
                src,
                max_items=max_items,
                max_cms_resolves=max_cms_resolves,
            )
        except Exception as exc:
            status_entry["status"] = "failed"
            status_entry["error"] = f"extractor error: {str(exc)[:200]}"
            logger.exception("Extractor error for %s", sid)
            source_statuses.append(status_entry)
            continue

        status_entry["items_found"] = len(candidates)
        kept: list[DocumentRecord] = []
        for rec in candidates:
            if bihar_filter.filter_record(rec):
                kept.append(rec)

        status_entry["items_kept"] = len(kept)
        all_kept.extend(kept)
        source_statuses.append(status_entry)
        logger.info("  -> found=%d, kept_bihar=%d", len(candidates), len(kept))

    merged, newly_added = merge_records(existing, all_kept)

    # Download PDFs/Office docs for newly added records first, then backfill older un-archived PDFs
    pdfs_downloaded = 0
    if args.download_pdfs and args.max_pdfs > 0:
        priority = {"bihar_apex": 0, "bihar_departments": 1, "central_gov": 2, "bihar_districts": 3}
        new_ids = {r.doc_id for r in newly_added}
        fresh_candidates = [
            r
            for r in newly_added
            if (r.file_ext and f".{r.file_ext}" in DOCUMENT_EXTENSIONS)
        ]
        fresh_candidates.sort(key=lambda r: (priority.get(r.source_group, 9), r.published_date or ""))
        backfill_candidates = [
            r
            for r in merged.values()
            if r.doc_id not in new_ids
            and not r.file_sha256
            and (r.file_ext and f".{r.file_ext}" in DOCUMENT_EXTENSIONS)
        ]
        backfill_candidates.sort(key=lambda r: (priority.get(r.source_group, 9), r.published_date or ""))
        download_candidates = fresh_candidates + backfill_candidates

        for rec in download_candidates:
            if pdfs_downloaded >= args.max_pdfs:
                break
            ok = download_document(
                rec,
                downloads_dir=downloads_dir,
                text_dir=text_dir,
                allow_insecure_ssl_fallback=True,
            )
            if ok:
                pdfs_downloaded += 1
                if args.release_tag:
                    rec.release_asset = f"{args.release_tag}"
                # Sync updated fields into merged catalog
                merged[rec.doc_id] = rec

    # For non-PDF press releases (e.g. PIB / RBI), still save a clean summary Markdown card
    for rec in newly_added:
        if not rec.text_path and rec.summary and len(rec.summary) >= 40:
            save_text_markdown(rec, rec.summary, text_dir)
            merged[rec.doc_id] = rec

    finished_at = utc_now_iso()
    run_meta = {
        "started_at": started_at,
        "finished_at": finished_at,
        "group": selected_group,
        "sources_attempted": len(selected_sources),
        "sources_ok": sum(1 for s in source_statuses if s["status"] == "ok"),
        "sources_skipped": sum(1 for s in source_statuses if s["status"] == "skipped"),
        "sources_failed": sum(1 for s in source_statuses if s["status"] == "failed"),
        "new_documents": len(newly_added),
        "total_documents": len(merged),
        "pdfs_downloaded": pdfs_downloaded,
        "release_tag": args.release_tag or "",
    }
    write_catalog(data_dir, merged, source_statuses, run_meta)

    logger.info(
        "DONE: sources ok=%d/%d | new=%d | total=%d | pdfs=%d",
        run_meta["sources_ok"],
        run_meta["sources_attempted"],
        run_meta["new_documents"],
        run_meta["total_documents"],
        run_meta["pdfs_downloaded"],
    )
    # Fail only if zero sources succeeded when attempting >0 sources
    if selected_sources and run_meta["sources_ok"] == 0:
        return 1
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="bihar-gov-scraper",
        description="Scrapling-based Bihar & Central-Gov (Bihar-filtered) document pipeline",
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--downloads-dir", type=Path, default=DEFAULT_DOWNLOADS_DIR)
    parser.add_argument("--group", choices=VALID_GROUPS, default="all")
    parser.add_argument("--source-id", default="", help="Run a single source ID only")
    parser.add_argument("--max-districts", type=int, default=None, help="Limit number of Bihar districts (default: 38)")
    parser.add_argument("--download-pdfs", dest="download_pdfs", action="store_true", default=True)
    parser.add_argument("--no-download-pdfs", dest="download_pdfs", action="store_false")
    parser.add_argument("--max-pdfs", type=int, default=25, help="Max binary documents to download per run")
    parser.add_argument("--release-tag", default="", help="GitHub Release tag hosting this run's PDF archive")
    parser.add_argument("--dry-run", action="store_true", help="Print selected sources and exit without fetching")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    return run_pipeline(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
