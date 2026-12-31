"""Export OpenBihar scraped records & extracted Markdown to a Hugging Face Datasets-ready bundle.

Produces:
- `documents.jsonl` (enriched with extracted text body when available)
- `projects.jsonl`  (flattened GeoJSON records from data/twin/projects.geojson)
- `README.md`       (Hugging Face Dataset Card YAML frontmatter + metadata)
Optionally writes `documents.parquet` if `pyarrow` is installed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def export_bundle(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    index_path = REPO_ROOT / "data" / "index.json"
    projects_path = REPO_ROOT / "data" / "twin" / "projects.geojson"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    docs = index.get("documents", [])

    enriched_rows = []
    docs_jsonl = out_dir / "documents.jsonl"
    with docs_jsonl.open("w", encoding="utf-8") as fh:
        for d in docs:
            row = dict(d)
            tp = d.get("text_path") or ""
            if tp:
                fp = REPO_ROOT / tp
                if fp.exists():
                    row["extracted_markdown"] = fp.read_text(encoding="utf-8")
            enriched_rows.append(row)
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    proj_count = 0
    if projects_path.exists():
        gj = json.loads(projects_path.read_text(encoding="utf-8"))
        with (out_dir / "projects.jsonl").open("w", encoding="utf-8") as fh:
            for feat in gj.get("features", []):
                p = dict(feat.get("properties", {}))
                coords = feat.get("geometry", {}).get("coordinates", [None, None])
                p["lon"], p["lat"] = coords[0], coords[1]
                fh.write(json.dumps(p, ensure_ascii=False) + "\n")
                proj_count += 1

    # Optional Parquet export if pyarrow is available
    parquet_note = ""
    try:
        import pyarrow as pa  # type: ignore
        import pyarrow.parquet as pq  # type: ignore

        table = pa.Table.from_pylist(enriched_rows)
        pq.write_table(table, out_dir / "documents.parquet")
        parquet_note = "- `documents.parquet`: Columnar dataset ready for `datasets.load_dataset`.\n"
    except Exception:
        parquet_note = "- Tip: install `pyarrow` to also emit `documents.parquet`.\n"

    card = f"""---
license: cc-by-4.0
language:
  - en
  - hi
tags:
  - bihar
  - india
  - civic-data
  - government
  - public-works
  - openbihar-3d
pretty_name: OpenBihar 3D Government & Civic Documents
---

# OpenBihar 3D — Government & Civic Documents Dataset

Normalized public notifications, tenders, press releases, gazettes, and extracted Markdown text collected from official Bihar Government portals, all 38 Bihar district S3WaaS portals, and Bihar-filtered Indian Central Government feeds.

- **Documents:** {len(enriched_rows)}
- **Normalized 3D Twin Pins:** {proj_count}
- **Source Pipeline:** https://github.com/darelphilipo/bihar-gov-scraper

## Files
- `documents.jsonl`: Full scraped catalog with extracted Markdown text where available.
- `projects.jsonl`: Flattened GeoJSON feature rows powering OpenBihar 3D.
{parquet_note}
## Quick Start
```python
from datasets import load_dataset
ds = load_dataset("json", data_files="documents.jsonl")
```
"""
    (out_dir / "README.md").write_text(card, encoding="utf-8")
    print(f"Exported HF dataset bundle -> {out_dir} ({len(enriched_rows)} docs, {proj_count} pins)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export OpenBihar dataset for Hugging Face Datasets")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "tmp" / "hf_dataset")
    args = parser.parse_args()
    export_bundle(args.out_dir)


if __name__ == "__main__":
    main()
