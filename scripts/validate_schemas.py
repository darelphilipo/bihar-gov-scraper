"""Validate OpenBihar 3D normalized twin data files against strict JSON Schemas.

Zero external dependencies required — validates structure, enums, types,
required keys, Bihar geographic bounding box, and uniqueness rules on every PR.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TWIN_DIR = REPO_ROOT / "data" / "twin"
GEO_PATH = REPO_ROOT / "data" / "geo" / "bihar_districts.geojson"

# Generous Bihar state bounding box (WGS84)
BIHAR_LON = (83.2, 88.4)
BIHAR_LAT = (24.2, 27.6)

VALID_CATEGORIES = frozenset(
    {"road", "bridge", "school", "health", "water", "tender", "notification", "press_release", "gazette"}
)
VALID_STATUSES = frozenset({"completed", "in_progress", "delayed", "stalled", "unverified"})
VALID_SOURCE_KINDS = frozenset({"live_scraped", "community_verified", "sample_demo"})
VALID_FLAG_TYPES = frozenset(
    {"cost_overrun", "repeat_delay", "missing_coords", "unparsed_pdf", "shell_pattern", "satellite_mismatch", "citizen_dispute"}
)
VALID_SEVERITIES = frozenset({"low", "medium", "high", "critical"})
VALID_ARCHETYPES = frozenset(
    {"ocr_vlm", "anomaly_auditor", "satellite_verifier", "localizer", "geo_coder", "citizen_reporter", "pipeline_audit"}
)


def validate_geo(errors: list[str]) -> set[str]:
    if not GEO_PATH.exists():
        errors.append(f"Missing {GEO_PATH}")
        return set()
    data = json.loads(GEO_PATH.read_text(encoding="utf-8"))
    if data.get("type") != "FeatureCollection":
        errors.append("bihar_districts.geojson must be a FeatureCollection")
        return set()
    feats = data.get("features", [])
    if len(feats) != 38:
        errors.append(f"bihar_districts.geojson must have 38 districts, found {len(feats)}")
    names = set()
    for f in feats:
        d = f.get("properties", {}).get("district", "")
        if d:
            names.add(d)
    return names


def validate_districts(valid_names: set[str], errors: list[str]) -> int:
    path = TWIN_DIR / "districts.json"
    if not path.exists():
        errors.append(f"Missing {path}")
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    districts = data.get("districts", [])
    if len(districts) != 38:
        errors.append(f"districts.json must contain 38 districts, found {len(districts)}")
    req = ("district", "dt_code", "division", "centroid", "doc_count", "project_count", "fog_density", "digitization_pct", "utilization_pct", "anomaly_count")
    for idx, d in enumerate(districts):
        for k in req:
            if k not in d:
                errors.append(f"districts[{idx}] missing '{k}'")
        if valid_names and d.get("district") not in valid_names:
            errors.append(f"districts[{idx}] unknown district '{d.get('district')}'")
        fog = d.get("fog_density", -1)
        if not (0 <= fog <= 1):
            errors.append(f"districts[{idx}] fog_density out of range [0,1]: {fog}")
    return len(districts)


def validate_projects(valid_names: set[str], errors: list[str]) -> int:
    path = TWIN_DIR / "projects.geojson"
    if not path.exists():
        errors.append(f"Missing {path}")
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("type") != "FeatureCollection":
        errors.append("projects.geojson must be a FeatureCollection")
        return 0
    feats = data.get("features", [])
    seen_ids: set[str] = set()
    req_props = ("id", "title", "district", "department", "category", "status", "year", "source_kind", "source_url")
    for idx, feat in enumerate(feats):
        if feat.get("type") != "Feature":
            errors.append(f"projects[{idx}] type must be Feature")
            continue
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        if geom.get("type") != "Point" or len(coords) != 2:
            errors.append(f"projects[{idx}] geometry must be Point [lon, lat]")
        else:
            lon, lat = coords
            if not (isinstance(lon, (int, float)) and isinstance(lat, (int, float))):
                errors.append(f"projects[{idx}] coordinates must be numeric")
            elif not (BIHAR_LON[0] <= lon <= BIHAR_LON[1] and BIHAR_LAT[0] <= lat <= BIHAR_LAT[1]):
                errors.append(f"projects[{idx}] coordinates ({lon}, {lat}) outside Bihar bounding box")
        p = feat.get("properties") or {}
        for k in req_props:
            if k not in p or p[k] in ("", None):
                errors.append(f"projects[{idx}] missing required property '{k}'")
        pid = p.get("id", "")
        if pid in seen_ids:
            errors.append(f"projects[{idx}] duplicate id '{pid}'")
        seen_ids.add(pid)
        if p.get("category") not in VALID_CATEGORIES:
            errors.append(f"projects[{idx}] invalid category '{p.get('category')}'")
        if p.get("status") not in VALID_STATUSES:
            errors.append(f"projects[{idx}] invalid status '{p.get('status')}'")
        if p.get("source_kind") not in VALID_SOURCE_KINDS:
            errors.append(f"projects[{idx}] invalid source_kind '{p.get('source_kind')}'")
        yr = p.get("year")
        if not isinstance(yr, int) or not (2018 <= yr <= 2030):
            errors.append(f"projects[{idx}] year out of range [2018, 2030]: {yr}")
        if valid_names and p.get("district") not in valid_names:
            errors.append(f"projects[{idx}] unknown district '{p.get('district')}'")
    return len(feats)


def validate_flags(errors: list[str]) -> int:
    path = TWIN_DIR / "flags.json"
    if not path.exists():
        errors.append(f"Missing {path}")
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    flags = data.get("flags", [])
    req = ("flag_id", "project_id", "district", "flag_type", "severity", "agent_archetype", "summary", "created_at")
    seen_ids: set[str] = set()
    for idx, fl in enumerate(flags):
        for k in req:
            if k not in fl:
                errors.append(f"flags[{idx}] missing '{k}'")
        fid = fl.get("flag_id", "")
        if fid in seen_ids:
            errors.append(f"flags[{idx}] duplicate flag_id '{fid}'")
        seen_ids.add(fid)
        if fl.get("flag_type") not in VALID_FLAG_TYPES:
            errors.append(f"flags[{idx}] invalid flag_type '{fl.get('flag_type')}'")
        if fl.get("severity") not in VALID_SEVERITIES:
            errors.append(f"flags[{idx}] invalid severity '{fl.get('severity')}'")
        if fl.get("agent_archetype") not in VALID_ARCHETYPES:
            errors.append(f"flags[{idx}] invalid agent_archetype '{fl.get('agent_archetype')}'")
    return len(flags)


def main() -> int:
    errors: list[str] = []
    valid_names = validate_geo(errors)
    d_cnt = validate_districts(valid_names, errors)
    p_cnt = validate_projects(valid_names, errors)
    f_cnt = validate_flags(errors)

    if errors:
        print(f"Schema validation FAILED with {len(errors)} error(s):")
        for e in errors[:25]:
            print(f"  - {e}")
        return 1
    print(f"Schema validation OK: {d_cnt} districts, {p_cnt} projects, {f_cnt} flags")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
