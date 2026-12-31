"""Compile live scraped Bihar gov records + Bihar 38-district GeoJSON into OpenBihar 3D twin data.

Outputs validated, frontend-ready static files under `data/twin/`:
- `districts.json`     : 38-district rollups (doc counts, fog density, digitization %, utilization %)
- `projects.geojson`   : GeoJSON Points combining REAL `live_scraped` records (2025-2026)
                         with clearly-tagged `sample_demo` historical infrastructure records (2018-2024)
                         so the 3D Time-Travel slider & low-poly project states work out of the box.
- `flags.json`         : Real pipeline audit flags (unparsed PDFs, missing geo-coords) + sample anomaly flags
- `leaderboard.json`   : BYOA & citizen contributor leaderboard seed
- `summary.json`       : Aggregate counters for the HUD
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
GEO_PATH = REPO_ROOT / "data" / "geo" / "bihar_districts.geojson"
INDEX_PATH = REPO_ROOT / "data" / "index.json"
OUT_DIR = REPO_ROOT / "data" / "twin"

# Name normalization between scraper taxonomy and GeoJSON property names
DISTRICT_ALIASES = {
    "purnea": "Purnia",
    "east champaran": "East Champaran",
    "purba champaran": "East Champaran",
    "west champaran": "West Champaran",
    "pashchim champaran": "West Champaran",
    "kaimur (bhabua)": "Kaimur",
    "bhojpur (ara)": "Bhojpur",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _det_offset(seed: str, radius_deg: float = 0.14) -> tuple[float, float]:
    """Deterministic scatter offset inside a district polygon using SHA-256 hash."""
    h = hashlib.sha256(seed.encode("utf-8")).digest()
    angle = (int.from_bytes(h[:2], "big") / 65535.0) * math.tau
    r = math.sqrt(int.from_bytes(h[2:4], "big") / 65535.0) * radius_deg
    return math.cos(angle) * r * 1.15, math.sin(angle) * r * 0.85


def _infer_category(title: str, doc_type: str, dept: str) -> str:
    t = f"{title} {dept}".lower()
    if any(k in t for k in ("bridge", "pul ", "flyover", "rob", "पुल")):
        return "bridge"
    if any(k in t for k in ("road", "highway", "nh-", "sh-", "path", "सड़क", "मार्ग", "culvert")):
        return "road"
    if any(k in t for k in ("school", "education", "university", "college", "teacher", "vidyalaya", "शिक्षा", "पुस्तकालय", "विश्वविद्यालय")):
        return "school"
    if any(k in t for k in ("health", "hospital", "doctor", "medical", "phc", "aiims", "shsb", "swasthya", "स्वास्थ्य", "अस्पताल", "ayush")):
        return "health"
    if any(k in t for k in ("water", "drainage", "canal", "flood", "wrd", "irrigation", "जल", "सिंचाई", "नहर")):
        return "water"
    if doc_type in ("tender", "gazette", "press_release", "notification"):
        return doc_type
    return "notification"


def _infer_status(doc: dict[str, Any]) -> str:
    t = (doc.get("title") or "").lower()
    if any(k in t for k in ("cancel", "rejected", "corrigendum", "stay", "terminated", "रद्द")):
        return "stalled"
    if any(k in t for k in ("extension", "delay", "revised", "pending", "objection", "विस्तार")):
        return "delayed"
    if any(k in t for k in ("final result", "final selection", "completed", "approved", "sanction", "posting order", "appointment")):
        return "completed"
    if doc.get("doc_type") == "tender":
        return "in_progress"
    return "unverified"


def _build_summaries(title: str, dept: str, district: str, doc_type: str, lang: str) -> dict[str, str]:
    en = (
        f"Official {doc_type.replace('_', ' ')} from {dept}"
        + (f" ({district} district)" if district else "")
        + f": {title[:180]}"
    )
    hi = f"{dept} ({district or 'बिहार'}) की आधिकारिक सूचना: {title[:180]}"
    if lang == "hi":
        return {"en": en, "hi": title[:220]}
    return {"en": en, "hi": hi}


# Curated illustrative historical showcase (explicitly tagged source_kind="sample_demo")
# so users can immediately explore the 2018-2026 Time-Travel Slider, 3D Bridges/Schools/Roads,
# Ground Truth disputes, and Anomaly Flags while real historical PDFs are digitized by agents.
SAMPLE_DEMO_PROJECTS = [
    ("Patna", "JP Ganga Path Phase II Elevated Corridor (Demo)", "Road Construction Dept", "bridge", "completed", 2021, 3160.0, 96, "Patna Sadar", "Sample Infra Corp"),
    ("Patna", "Danapur-Bihta Elevated Approach Viaduct (Demo)", "Road Construction Dept", "bridge", "delayed", 2023, 1969.0, 58, "Bihta", "Demo Buildcon JV"),
    ("Begusarai", "NH-31 Four-Lane Expansion & Drainage Culverts (Demo)", "MoRTH / NHAI", "road", "delayed", 2022, 845.0, 64, "Barauni", "Sample Highways Ltd"),
    ("Bhagalpur", "Aguwani Ghat-Sultanganj Bridge Reconstruction (Demo)", "Bihar Rajya Pul Nirman", "bridge", "stalled", 2019, 1710.0, 42, "Sultanganj", "Demo Infra EPC"),
    ("Darbhanga", "Darbhanga AIIMS Campus & Approach Road (Demo)", "MoHFW / Health Dept", "health", "in_progress", 2024, 1264.0, 35, "Bahadurpur", "Demo Health Infra"),
    ("Gaya", "Phalgu River Rubber Dam & Water Retention (Demo)", "Water Resources Dept", "water", "completed", 2020, 324.0, 100, "Gaya Town", "Demo Hydro Tech"),
    ("Muzaffarpur", "Smart City Storm-Water Drainage Package III (Demo)", "Urban Development Dept", "water", "stalled", 2021, 218.0, 31, "Musahri", "Sample Civic Works"),
    ("Nalanda", "Rajgir International Sports Complex Link Road (Demo)", "Building Construction Dept", "road", "completed", 2022, 412.0, 94, "Rajgir", "Demo State Build"),
    ("Purnia", "Model Secondary School Upgrade Cluster (18 Schools) (Demo)", "Education Dept, Bihar", "school", "in_progress", 2023, 64.0, 72, "Purnia East", "Sample EduWorks"),
    ("Rohtas", "Sasaram Rural Water Supply Grid (Demo)", "PHED, Bihar", "water", "delayed", 2020, 142.0, 55, "Sasaram", "Demo Aqua Systems"),
    ("Samastipur", "Burhi Gandak Riverbank Embankment Strengthening (Demo)", "Water Resources Dept", "water", "in_progress", 2024, 188.0, 48, "Samastipur", "Demo Flood Control"),
    ("Saran", "Chhapra-Rewa Ghat Rural Feeder Bridge (Demo)", "Rural Works Dept", "bridge", "stalled", 2018, 96.0, 22, "Parsa", "Sample Bridge Co"),
    ("West Champaran", "Bettiah District Hospital 200-Bed Wing (Demo)", "Health Dept, Bihar", "health", "completed", 2021, 155.0, 100, "Bettiah", "Demo MedBuild"),
    ("East Champaran", "Motihari High School Sanitation & Labs (Demo)", "Education Dept, Bihar", "school", "delayed", 2022, 48.0, 46, "Motihari", "Demo Civic Edu"),
    ("Katihar", "Mahananda Flood Protection Spur Repairs (Demo)", "Water Resources Dept", "water", "in_progress", 2023, 129.0, 61, "Barsoi", "Demo River Works"),
    ("Kishanganj", "Border Block Rural Road Resurfacing (Demo)", "Rural Works Dept", "road", "stalled", 2020, 74.0, 28, "Thakurganj", "Demo Rural Infra"),
    ("Madhubani", "Kamla Balan Canal Desilting & Culverts (Demo)", "Water Resources Dept", "water", "delayed", 2019, 108.0, 52, "Jhanjharpur", "Demo Canal EPC"),
    ("Munger", "Munger Ganga Bridge Approach Highway Link (Demo)", "NHAI / RCD", "bridge", "completed", 2021, 696.0, 100, "Munger Sadar", "Sample Highway JV"),
    ("Saharsa", "Kosi Belt Primary Health Centres Upgrade (Demo)", "State Health Society Bihar", "health", "in_progress", 2024, 52.0, 58, "Kahara", "Demo Rural Health"),
    ("Vaishali", "Hajipur Industrial Park Internal Roads (Demo)", "Industries Dept, Bihar", "road", "completed", 2023, 165.0, 91, "Hajipur", "Demo BIADA Infra"),
    ("Sitamarhi", "Bairgania Flood Drainage & School Shelter (Demo)", "Disaster Mgmt / Education", "school", "delayed", 2021, 39.0, 50, "Bairgania", "Sample Shelter Co"),
    ("Siwan", "Siwan Sadar Model College Science Block (Demo)", "Education Dept, Bihar", "school", "completed", 2019, 34.0, 100, "Siwan", "Demo Academic Build"),
    ("Banka", "Chandan Reservoir Irrigation Modernization (Demo)", "Water Resources Dept", "water", "in_progress", 2022, 117.0, 66, "Katoria", "Demo Irrigation Ltd"),
    ("Aurangabad", "Son River Feeder Canal & Rural Bridge (Demo)", "Rural Works Dept", "bridge", "delayed", 2020, 88.0, 44, "Obra", "Demo Magadh Civil"),
    ("Buxar", "Buxar-Chausa Power Plant Link Road (Demo)", "Road Construction Dept", "road", "completed", 2022, 238.0, 95, "Chausa", "Sample Link Roads"),
    ("Araria", "Kosi-Araria Rural Road Package IV (Demo)", "Rural Works Dept", "road", "stalled", 2018, 61.0, 19, "Forbesganj", "Demo Rural Civil"),
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    geo = json.loads(GEO_PATH.read_text(encoding="utf-8"))
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8")) if INDEX_PATH.exists() else {"documents": []}

    district_meta: dict[str, dict[str, Any]] = {}
    for feat in geo["features"]:
        p = feat["properties"]
        district_meta[p["district"]] = {
            "district": p["district"],
            "dt_code": p["dt_code"],
            "division": p["division"],
            "centroid": p["centroid"],
        }

    def canon_district(raw: str) -> str:
        s = (raw or "").strip()
        if not s:
            return ""
        if s in district_meta:
            return s
        low = s.lower()
        if low in DISTRICT_ALIASES:
            return DISTRICT_ALIASES[low]
        for k in district_meta:
            if k.lower() == low:
                return k
        return ""

    # Track real scraped docs per district
    live_docs = index.get("documents", [])
    doc_counts: Counter[str] = Counter()
    tender_counts: Counter[str] = Counter()
    parsed_counts: Counter[str] = Counter()
    anomaly_counts: Counter[str] = Counter()
    district_portals: dict[str, str] = {}
    features: list[dict[str, Any]] = []
    flags: list[dict[str, Any]] = []
    now_iso = utc_now_iso()

    # 1. Add ALL live scraped documents with a matched district (or assign state-level docs to Patna HQ)
    per_dist_budget_hint: defaultdict[str, float] = defaultdict(float)
    for d in live_docs:
        dname = canon_district(d.get("district", ""))
        is_statewide = False
        if not dname:
            dname = "Patna"
            is_statewide = True

        doc_counts[dname] += 1
        if d.get("doc_type") == "tender":
            tender_counts[dname] += 1
        if d.get("text_path"):
            parsed_counts[dname] += 1
        if d.get("source_group") == "bihar_districts" and d.get("page_url") and dname not in district_portals:
            # Origin URL for the district S3WaaS portal
            parts = d["page_url"].split("/")
            if len(parts) >= 3:
                district_portals[dname] = "/".join(parts[:3])

        cx, cy = district_meta[dname]["centroid"]
        dx, dy = _det_offset(d["doc_id"], 0.11 if not is_statewide else 0.06)
        pub = d.get("published_date") or (d.get("first_seen") or "")[:10]
        try:
            yr = int(pub[:4])
            yr = min(max(yr, 2018), 2026)
        except Exception:
            yr = 2026

        cat = _infer_category(d.get("title", ""), d.get("doc_type", "notification"), d.get("department", ""))
        status = _infer_status(d)
        digitized = bool(d.get("text_path"))
        anomaly_flag = status in ("stalled", "delayed")

        if status == "stalled":
            anomaly_counts[dname] += 1
            flags.append(
                {
                    "flag_id": f"fl_{d['doc_id'][:10]}",
                    "project_id": d["doc_id"],
                    "district": dname,
                    "flag_type": "repeat_delay",
                    "severity": "medium",
                    "score": 62,
                    "agent_archetype": "pipeline_audit",
                    "summary": f"Title signals cancellation, rejection, or hold: {d.get('title', '')[:120]}",
                    "evidence_url": d.get("url", ""),
                    "created_at": now_iso,
                    "source_kind": "live_scraped",
                }
            )
        elif d.get("file_ext") == "pdf" and not digitized and len(flags) < 90:
            flags.append(
                {
                    "flag_id": f"fp_{d['doc_id'][:10]}",
                    "project_id": d["doc_id"],
                    "district": dname,
                    "flag_type": "unparsed_pdf",
                    "severity": "low",
                    "score": 30,
                    "agent_archetype": "ocr_vlm",
                    "summary": "PDF linked from official portal awaits OCR/VLM text extraction.",
                    "evidence_url": d.get("url", ""),
                    "created_at": now_iso,
                    "source_kind": "live_scraped",
                }
            )

        # Keep project GeoJSON crisp & fast: include all district-level + all apex/tenders + up to 220 total live pins
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(cx + dx, 5), round(cy + dy, 5)],
                },
                "properties": {
                    "id": d["doc_id"],
                    "title": d.get("title", "Untitled Notice"),
                    "district": dname,
                    "block": "State HQ (Bihar)" if is_statewide else f"{dname} District",
                    "department": d.get("department") or d.get("source_name") or "Government of Bihar",
                    "category": cat,
                    "status": status,
                    "year": yr,
                    "published_date": pub,
                    "budget_crore": None,
                    "contractor": "",
                    "deadline": "",
                    "completion_pct": 100 if status == "completed" else (50 if status == "in_progress" else (25 if status == "delayed" else 10)),
                    "has_exact_coords": False,
                    "digitized": digitized,
                    "source_kind": "live_scraped",
                    "source_url": d.get("url", ""),
                    "release_asset": d.get("release_asset", ""),
                    "language": d.get("language", "en"),
                    "summaries": _build_summaries(
                        d.get("title", ""),
                        d.get("department") or "Govt of Bihar",
                        "" if is_statewide else dname,
                        d.get("doc_type", "notice"),
                        d.get("language", "en"),
                    ),
                    "satellite_confidence": None,
                    "anomaly_flag": anomaly_flag,
                },
            }
        )

    # 2. Add clearly tagged SAMPLE DEMO infrastructure projects (2018-2024 timeline & 3D icons)
    for idx, row in enumerate(SAMPLE_DEMO_PROJECTS, start=1):
        dname, title, dept, cat, status, yr, budget, pct, block, contractor = row
        cx, cy = district_meta[dname]["centroid"]
        pid = f"demo-{dname.lower().replace(' ', '')}-{idx:02d}"
        dx, dy = _det_offset(pid, 0.14)
        per_dist_budget_hint[dname] += budget
        if status in ("stalled", "delayed"):
            anomaly_counts[dname] += 1
            flags.append(
                {
                    "flag_id": f"fd_{pid}",
                    "project_id": pid,
                    "district": dname,
                    "flag_type": "satellite_mismatch" if status == "stalled" else "cost_overrun",
                    "severity": "high" if status == "stalled" else "medium",
                    "score": 84 if status == "stalled" else 58,
                    "agent_archetype": "satellite_verifier" if status == "stalled" else "anomaly_auditor",
                    "summary": (
                        f"[DEMO] Sentinel-2 change detection suggests incomplete deck/earthwork despite {pct}% reported status."
                        if status == "stalled"
                        else f"[DEMO] Revised estimate exceeds original sanction window for {title}."
                    ),
                    "evidence_url": f"https://github.com/darelphilipo/bihar-gov-scraper/blob/main/AGENTS.md",
                    "created_at": now_iso,
                    "source_kind": "sample_demo",
                }
            )
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(cx + dx, 5), round(cy + dy, 5)],
                },
                "properties": {
                    "id": pid,
                    "title": title,
                    "district": dname,
                    "block": block,
                    "department": dept,
                    "category": cat,
                    "status": status,
                    "year": yr,
                    "published_date": f"{yr}-06-15",
                    "budget_crore": budget,
                    "contractor": contractor,
                    "deadline": f"{yr + 2}-03-31",
                    "completion_pct": pct,
                    "has_exact_coords": True,
                    "digitized": True,
                    "source_kind": "sample_demo",
                    "source_url": f"https://github.com/darelphilipo/bihar-gov-scraper",
                    "release_asset": "",
                    "language": "en",
                    "summaries": {
                        "en": f"[DEMO RECORD] Illustrative infrastructure entry for OpenBihar 3D timeline preview: {title} ({block}, {dname}). Replace via agent PR with verified tender data.",
                        "hi": f"[डेमो रिकॉर्ड] OpenBihar 3D टाइमलाइन के लिए उदाहरण परियोजना: {title} ({block}, {dname})।",
                        "bho": f"[डेमो] ई एगो उदाहरण प्रोजेक्ट बा — {dname} के {block} में {title}।",
                        "mai": f"[डेमो] ई एकटा उदाहरण परियोजना अछि — {dname} केर {block} मे {title}।",
                    },
                    "satellite_confidence": 0.41 if status == "stalled" else (0.76 if status == "delayed" else 0.92),
                    "anomaly_flag": status in ("stalled", "delayed"),
                },
            }
        )

    # 3. Compute 38-district rollups (Fog of War = inverse of digitization + live coverage!)
    districts_out: list[dict[str, Any]] = []
    for dname in sorted(district_meta.keys()):
        meta = district_meta[dname]
        dcnt = doc_counts[dname]
        pcnt = parsed_counts[dname]
        tcnt = tender_counts[dname]
        acnt = anomaly_counts[dname]
        demo_cnt = sum(1 for f in features if f["properties"]["district"] == dname and f["properties"]["source_kind"] == "sample_demo")
        dist_feats = [f for f in features if f["properties"]["district"] == dname]
        avg_pct = (
            sum(f["properties"]["completion_pct"] for f in dist_feats) / len(dist_feats)
            if dist_feats
            else 0.0
        )
        # Digitization score combines parsed text ratio + live record presence
        raw_ratio = (pcnt / dcnt) if dcnt > 0 else 0.0
        coverage_boost = min(dcnt / 20.0, 1.0) * 0.45
        digitization_pct = round(min(100.0, (raw_ratio * 55.0) + (coverage_boost * 100.0)), 1)
        fog_density = round(max(0.05, min(0.95, 1.0 - (digitization_pct / 100.0))), 2)

        districts_out.append(
            {
                "district": dname,
                "dt_code": meta["dt_code"],
                "division": meta["division"],
                "centroid": meta["centroid"],
                "doc_count": dcnt,
                "project_count": dcnt + demo_cnt,
                "tender_count": tcnt,
                "parsed_text_count": pcnt,
                "fog_density": fog_density,
                "digitization_pct": digitization_pct,
                "utilization_pct": round(avg_pct, 1),
                "budget_allocated_crore": round(per_dist_budget_hint[dname], 1),
                "anomaly_count": acnt,
                "portal_url": district_portals.get(dname, f"https://{dname.lower().replace(' ', '')}.nic.in"),
            }
        )

    # 4. Seed contributor & AI agent leaderboard (clearly framed as open protocol slots)
    leaderboard = {
        "generated_at": now_iso,
        "entries": [
            {
                "handle": "bihar-gov-scraper[bot]",
                "archetype": "ocr_vlm",
                "districts_cleared": 37,
                "records_contributed": len(live_docs),
                "badge": "Core Pipeline",
                "note": "Automated twice-daily Scrapling crawler across Bihar departments, apex offices, and 38 S3WaaS portals.",
            },
            {
                "handle": "open-slot-ocr-agent",
                "archetype": "ocr_vlm",
                "districts_cleared": 0,
                "records_contributed": 0,
                "badge": "Open Bounty",
                "note": "Run a Hindi/English VLM parser on scanned BPSC/GAD/SHSB PDFs from GitHub Releases and submit a PR!",
            },
            {
                "handle": "open-slot-geocoder",
                "archetype": "geo_coder",
                "districts_cleared": 0,
                "records_contributed": 0,
                "badge": "Open Bounty",
                "note": "Resolve vague tender text addresses into accurate lat/long coordinates to clear district Fog of War.",
            },
            {
                "handle": "open-slot-sentinel",
                "archetype": "satellite_verifier",
                "districts_cleared": 0,
                "records_contributed": 0,
                "badge": "Open Bounty",
                "note": "Attach Sentinel-2 before/after change scores for bridges, roads, and drainage tenders.",
            },
            {
                "handle": "open-slot-localizer",
                "archetype": "localizer",
                "districts_cleared": 0,
                "records_contributed": 0,
                "badge": "Open Bounty",
                "note": "Translate dense bureaucratic notices into plain Hindi, Bhojpuri, Maithili, or Magahi.",
            },
        ],
    }

    summary = {
        "generated_at": now_iso,
        "total_districts": len(districts_out),
        "districts_with_live_data": sum(1 for d in districts_out if d["doc_count"] > 0),
        "live_scraped_documents": len(live_docs),
        "sample_demo_projects": len(SAMPLE_DEMO_PROJECTS),
        "total_map_pins": len(features),
        "total_flags": len(flags),
        "avg_digitization_pct": round(sum(d["digitization_pct"] for d in districts_out) / len(districts_out), 1),
        "total_demo_budget_crore": round(sum(d["budget_allocated_crore"] for d in districts_out), 1),
    }

    (OUT_DIR / "districts.json").write_text(
        json.dumps({"generated_at": now_iso, "districts": districts_out}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "projects.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "generated_at": now_iso, "features": features}, ensure_ascii=False),
        encoding="utf-8",
    )
    (OUT_DIR / "flags.json").write_text(
        json.dumps({"generated_at": now_iso, "flags": flags}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "leaderboard.json").write_text(
        json.dumps(leaderboard, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(
        f"Compiled OpenBihar 3D twin data -> {OUT_DIR}: "
        f"{len(districts_out)} districts, {len(features)} pins "
        f"({len(live_docs)} live + {len(SAMPLE_DEMO_PROJECTS)} sample_demo), {len(flags)} flags"
    )


if __name__ == "__main__":
    main()
