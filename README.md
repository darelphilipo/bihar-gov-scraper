# OpenBihar 3D — Civic Digital Twin & Automated Gov Pipeline

**SimCity meets GitHub** for Bihar. Twice-daily automated scraping feeds a lightweight, schema-validated **Three.js / React Three Fiber 3D Civic Digital Twin** covering all **38 districts of Bihar**.

> **Live Data Pipeline:** [`darelphilipo/bihar-gov-scraper`](https://github.com/darelphilipo/bihar-gov-scraper) · **Agent Protocol:** [`AGENTS.md`](AGENTS.md) · **3D Frontend:** [`web/`](web/)

---

## Architecture (Zero-Cost Stack)

| Layer | Location | Purpose |
| --- | --- | --- |
| **1. Raw & ML Layer** | GitHub Releases (`docs-YYYY-MM-DD-HHMM`) + [`scripts/export_huggingface.py`](scripts/export_huggingface.py) | Downloaded PDFs/Office docs bundled with SHA-256 manifests + Hugging Face Datasets exporter (`documents.jsonl`, optional `documents.parquet`, Dataset Card) |
| **2. Scraper Layer** | [`scraper/`](scraper/) + [`.github/workflows/scrape.yml`](.github/workflows/scrape.yml) | Twice-daily Scrapling crawler across Bihar state departments, apex offices, central-gov (strictly Bihar-filtered), and all 38 district S3WaaS portals. Backfills un-archived PDFs and rebuilds twin data automatically. |
| **3. Normalized State Layer** | `data/twin/*.json`, `data/twin/projects.geojson`, `data/geo/bihar_districts.geojson`, [`schemas/`](schemas/) | Lightweight GeoJSON & JSON validated on every human or AI agent PR via [`.github/workflows/validate-pr.yml`](.github/workflows/validate-pr.yml) |
| **4. 3D Frontend** | [`web/`](web/) + [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml) | Static React Three Fiber + Three.js (`InstancedMesh`) board-game map deployed via GitHub Pages (works on Cloudflare Pages too) |

---

## OpenBihar 3D Features

- **38 Extruded Bihar Districts:** Simplified official WGS84 boundaries (`74.1 KB`) with Ganga River spline and 4 lens modes (*Activity*, *Digitization*, *Progress*, *Anomalies*).
- **Visual Project States (`InstancedMesh`):** Completed emerald towers, active/tender cobalt markers, pulsing amber delayed blocks, and red wireframe stalled/flagged beacons.
- **Fog of War Mechanic:** Low-poly cloud puffs hover over districts with unparsed PDFs or missing geo-coordinates — citizens and AI agents clear the fog by opening schema-validated PRs.
- **Time-Travel Slider (2018 → 2026):** Native accessible range scrubber with Play/Pause playback. Includes a **Live Only / Live + Demo** toggle clearly separating live scraped 2025–2026 government records from clearly-labeled `sample_demo` historical projects.
- **Pull Requests for Reality:** Side drawer with *Official Record* (EN / HI / भोजपुरी / मैथिली summaries), *Ground Truth* (audit flags + pre-filled GitHub Issue dispute flow using [`.github/ISSUE_TEMPLATE/reality-check.yml`](.github/ISSUE_TEMPLATE/reality-check.yml)), and *RTI Draft* (one-click English & Hindi **RTI Act, 2005** application generator).
- **BYOA Ecosystem:** [`AGENTS.md`](AGENTS.md) documents 5 community agent archetypes (*OCR/VLM Parsers*, *Anomaly Auditors*, *Satellite Verifiers*, *Localizers*, *Geo-Coders*) with automated PR schema & Bihar bounding-box checks.

---

## Local Development

```bash
# 1. Python scraper + data compiler + validator
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 scripts/build_twin_data.py
python3 scripts/validate_schemas.py
python3 -m unittest discover -s tests -v

# 2. Hugging Face dataset export
python3 scripts/export_huggingface.py --out-dir tmp/hf_dataset

# 3. OpenBihar 3D frontend
cd web
npm install
npm run dev      # http://localhost:5173
npm run build    # Type-check + sync data + build static dist/
```

## Enable GitHub Pages
In repository **Settings → Pages → Build and deployment**, set **Source** to **GitHub Actions**. Every push updating `web/` or `data/twin/` deploys automatically via [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml).

## Scraper Attribution & Compliance
Built on **`scrapling-official`** from [awesome-web-scraping-skills](https://github.com/The-Web-Scraping-Insider/awesome-web-scraping-skills) (free, open-source, no API keys). Rate-limited per host; never bypasses CAPTCHAs or anti-bot gates.
