# bihar-gov-scraper

Automated **GitHub Actions** pipeline that scrapes official **Bihar Government** and **Indian Central Government** websites, filters **strictly for Bihar-related documents**, extracts searchable Markdown text, and archives binary PDFs to **GitHub Releases** and Actions artifacts.

Built using the **`scrapling-official`** framework recommended by [awesome-web-scraping-skills](https://github.com/The-Web-Scraping-Insider/awesome-web-scraping-skills) — free, open-source, no API keys required.

## What It Collects (4 Source Groups)

| Group | Sources | Notes |
| --- | --- | --- |
| `bihar_departments` | GAD, Finance, Home, Education, Health, Industries, Rural Development, PRD Bihar, WRD (`state.bihar.gov.in`, `wrd.bihar.gov.in`) | Isolates per-department sessions, handles `.bihar.gov.in` Sectigo intermediate cert chains, and resolves Mainet CMS `downloadFile(...)` CSRF POST forms into direct `/cache/.../*.pdf` URLs |
| `bihar_apex` | CM Secretariat Press Releases, Governor/Lok Bhavan (Notifications & Press Releases), BPSC, State Health Society Bihar (SHSB), e-Gazette Bihar, Bihar Police | Extracts structured tables & PDF links in both Hindi and English |
| `central_gov` | Press Information Bureau (PIB) English & Hindi, RBI Press Releases RSS & Notifications RSS | **Strictly filtered for Bihar only** using all 38 districts (EN + Devanagari), state terms, institutions, and disambiguation rules (e.g., rejects `Aurangabad, Maharashtra`) |
| `bihar_districts` | **All 38 Bihar District S3WaaS portals** (`patna.nic.in`, `gaya.nic.in`, `muzaffarpur.nic.in`, ...) | Dynamically discovered from `https://bihar.s3waas.gov.in/` (with full 38-district fallback list); scans public notices, tenders, and recruitment |

## Storage Strategy (Git-Friendly)

- **Committed to Git (`data/`):**
  - `data/documents.jsonl` — Canonical deduplicated catalog (diff-friendly, sorted by `doc_id`)
  - `data/index.json` — Full snapshot with summary counts by group, type, and language
  - `data/index.csv` — Flat spreadsheet-ready export
  - `data/status.json` — Per-source health, HTTP status, SSL fallback flag, and skip/error reason
  - `data/docs_text/<group>/<doc_id>.md` — Extracted clean text from downloaded PDFs and press releases
  - `data/README.md` — Auto-generated dashboard table
- **Stored in GitHub Releases & Actions Artifacts (not Git):**
  - Downloaded binary PDFs/Office docs (`downloads/` is gitignored) are zipped per run with a SHA-256 manifest (`scripts/package_release.py`) and attached to dated GitHub Releases (`docs-YYYY-MM-DD`) plus 30-day Actions artifacts.

## GitHub Actions Schedule & Manual Triggers

The workflow [`.github/workflows/scrape.yml`](.github/workflows/scrape.yml) runs automatically twice daily (`01:00 UTC` and `13:00 UTC` — 06:30 & 18:30 IST).

You can also trigger it manually under **Actions → Bihar Government Scraper Pipeline → Run workflow** with inputs:
- `group`: `all` | `bihar_departments` | `bihar_apex` | `central_gov` | `bihar_districts`
- `source_id`: optional single source ID (e.g., `bihar_cm_press`, `bihar_gad`, `pib_india_en`)
- `max_districts`: `1`–`38` (default `38`)
- `max_pdfs`: max new binary files to download per run (default `30`)
- `download_pdfs`: toggle binary PDF download + text extraction

## Run Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Validate config & inspect selected endpoints
python -m scraper --group all --dry-run

# Run a quick smoke crawl across apex + central + 3 districts (metadata + up to 5 PDFs)
python -m scraper --group all --max-districts 3 --max-pdfs 5

# Scrape a single source without downloading PDFs
python -m scraper --source-id bihar_cm_press --no-download-pdfs

# Run unit tests
python -m unittest discover -s tests -v
```

## Polite Scraping & Compliance

- Rate-limited per host (`delay_seconds: 1.0`) with bounded retries and timeouts.
- Never attempts to solve or bypass CAPTCHAs/anti-bot challenges — gated pages are cleanly marked `skipped` in `data/status.json`.
- Only collects publicly published government notifications, gazettes, press releases, tenders, and official documents.
- Source isolation guarantees one temporarily unreachable `.gov.in` portal never breaks the rest of the run.
- To add a new Bihar or central-government source, simply append an entry to [`config/sources.yaml`](config/sources.yaml).
