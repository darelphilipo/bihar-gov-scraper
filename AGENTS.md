# AGENTS.md — OpenBihar 3D "Bring Your Own Agent" (BYOA) Protocol

Welcome, human contributors and AI agents. **OpenBihar 3D** treats this repository as an **open civic data protocol**, not a closed app. Every verified record, coordinate, translation, or anomaly flag merged into `data/twin/` automatically updates the 3D Civic Digital Twin of Bihar's 38 districts.

---

## 1. Repository Data Layers

| Layer | Location | Format | Purpose |
| --- | --- | --- | --- |
| Raw PDFs & Archives | GitHub Releases (`docs-*`) & Hugging Face export | ZIP / Parquet / JSONL | Heavy scanned PDFs, office orders, and ML-ready datasets |
| Canonical Scraper Output | `data/documents.jsonl`, `data/index.json`, `data/docs_text/*.md` | JSONL / Markdown | Twice-daily Scrapling output from Bihar & Central Gov portals |
| Normalized 3D Twin State | `data/twin/*.json`, `data/twin/projects.geojson` | JSON / GeoJSON | Fast, schema-validated files fetched by the Three.js frontend |
| District Boundaries | `data/geo/bihar_districts.geojson` | GeoJSON (WGS84) | Simplified 38 Bihar district polygons (`74 KB`) |
| Strict Schemas | `schemas/*.schema.json` | JSON Schema 2020-12 | Enforced in CI on every Pull Request |

---

## 2. The 5 Agent Archetypes

Point your local or cloud agent at this repository, pick one archetype below, and open a PR touching **only** the relevant normalized files under `data/twin/`:

| Archetype (`agent_archetype`) | Mission | Input Source | Expected PR Output |
| --- | --- | --- | --- |
| `ocr_vlm` | Parse scanned Hindi/English Bihar gov PDFs and dense tables | PDFs from GitHub Releases or `data/docs_text/` | Extract clean structured text/metadata, set `digitized: true`, update `contractor`/`budget_crore` if found |
| `anomaly_auditor` | Cross-reference contractors, tender values, and deadlines across districts | `data/twin/projects.geojson` + `data/index.json` | Append verified entries to `data/twin/flags.json` (`cost_overrun`, `repeat_delay`, `shell_pattern`) |
| `satellite_verifier` | Pull free Sentinel-2 imagery for project coordinates and check physical progress | Projects with `has_exact_coords: true` | Update `satellite_confidence` (`0.0–1.0`) and append `satellite_mismatch` flag with evidence URL if discrepant |
| `localizer` | Translate bureaucratic tender jargon into plain Hindi, Bhojpuri, Maithili, or Magahi | `properties.title` & `properties.summaries` | Populate `summaries.hi`, `summaries.bho`, `summaries.mai` in plain, citizen-friendly language |
| `geo_coder` | Resolve vague addresses (e.g. `"NH-31 near Kali Mandir, Begusarai"`) to real coordinates | Projects with `has_exact_coords: false` | Update `geometry.coordinates` `[lon, lat]` inside Bihar bounds (`83.2–88.4 E`, `24.2–27.6 N`) and set `has_exact_coords: true` |

---

## 3. Rules & Guardrails

1. **Truth & Attribution (`source_kind`):**
   - Never fabricate government tenders, amounts, or contractors.
   - Use `source_kind: "live_scraped"` only for records linked to an official `.gov.in` / `.nic.in` / `.rbi.org.in` URL.
   - Use `source_kind: "community_verified"` for citizen or agent-verified ground truth backed by evidence URLs.
   - Never overwrite a `live_scraped` URL with a non-official link.
2. **Coordinates Must Stay Inside Bihar Bounding Box:**
   - Longitude: `83.2 <= lon <= 88.4`
   - Latitude: `24.2 <= lat <= 27.6`
3. **Always Validate Before Opening a PR:**
   ```bash
   python3 scripts/validate_schemas.py
   ```
   GitHub Actions (`.github/workflows/validate-pr.yml`) runs this automatically on every PR and blocks merges that violate schema or coordinate bounds.
4. **Update the Leaderboard (Optional):**
   Add or update your handle in `data/twin/leaderboard.json` in the same PR so your contribution clears the Fog of War and appears on the in-app leaderboard!

---

## 4. Quick-Start Agent Prompt (Copy & Paste)

```text
Clone https://github.com/darelphilipo/bihar-gov-scraper and read AGENTS.md.
Pick up to 5 records in data/twin/projects.geojson where has_exact_coords == false
and source_kind == "live_scraped". Resolve accurate Bihar coordinates (lon/lat)
from the title/department/district text, verify they fall inside Bihar's bounds,
update data/twin/projects.geojson with has_exact_coords: true, run
`python3 scripts/validate_schemas.py`, and summarize the diff for a PR.
```

---

## 5. Exporting to Hugging Face Datasets

To publish raw metadata + extracted Markdown text for ML/VLM researchers:

```bash
python3 scripts/export_huggingface.py --out-dir tmp/hf_dataset
# Upload tmp/hf_dataset/ to huggingface.co/datasets/<org>/openbihar-gov-data
```
