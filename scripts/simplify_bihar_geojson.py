"""Simplify Bihar 38-district GeoJSON polygons with pure-Python Douglas-Peucker."""

from __future__ import annotations

import json
import math
from pathlib import Path


def _perp_dist(pt: list[float], a: list[float], b: list[float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == 0 and dy == 0:
        return math.hypot(pt[0] - a[0], pt[1] - a[1])
    t = ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dy))


def rdp(points: list[list[float]], eps: float) -> list[list[float]]:
    if len(points) < 3:
        return points
    dmax = 0.0
    idx = 0
    for i in range(1, len(points) - 1):
        d = _perp_dist(points[i], points[0], points[-1])
        if d > dmax:
            dmax = d
            idx = i
    if dmax > eps:
        left = rdp(points[: idx + 1], eps)
        right = rdp(points[idx:], eps)
        return left[:-1] + right
    return [points[0], points[-1]]


def simplify_ring(ring: list[list[float]], eps: float = 0.0065) -> list[list[float]]:
    if len(ring) <= 6:
        return [[round(p[0], 4), round(p[1], 4)] for p in ring]
    closed = ring[0] == ring[-1]
    pts = ring[:-1] if closed else ring
    # Split closed ring at farthest vertex so RDP preserves overall hull
    far_idx = max(range(1, len(pts)), key=lambda i: math.hypot(pts[i][0] - pts[0][0], pts[i][1] - pts[0][1]))
    h1 = rdp(pts[: far_idx + 1], eps)
    h2 = rdp(pts[far_idx:] + [pts[0]], eps)
    out = h1[:-1] + h2
    rounded = [[round(p[0], 4), round(p[1], 4)] for p in out]
    if rounded[0] != rounded[-1]:
        rounded.append(rounded[0])
    if len(rounded) < 4:
        return [[round(p[0], 4), round(p[1], 4)] for p in ring]
    return rounded


def ring_centroid(ring: list[list[float]]) -> tuple[float, float]:
    area = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(len(ring) - 1):
        x0, y0 = ring[i][0], ring[i][1]
        x1, y1 = ring[i + 1][0], ring[i + 1][1]
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(area) < 1e-9:
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        return (sum(xs) / len(xs), sum(ys) / len(ys))
    area *= 0.5
    return (cx / (6 * area), cy / (6 * area))


def main() -> None:
    src = Path("/tmp/bihar_raw.geojson")
    dst = Path("data/geo/bihar_districts.geojson")
    dst.parent.mkdir(parents=True, exist_ok=True)
    raw = json.loads(src.read_text(encoding="utf-8"))

    # Division lookup for authentic Bihar administrative grouping
    divisions = {
        "Patna": "Patna", "Nalanda": "Patna", "Bhojpur": "Patna", "Buxar": "Patna", "Rohtas": "Patna", "Kaimur": "Patna",
        "Gaya": "Magadh", "Nawada": "Magadh", "Aurangabad": "Magadh", "Jehanabad": "Magadh", "Arwal": "Magadh",
        "Muzaffarpur": "Tirhut", "Vaishali": "Tirhut", "Sitamarhi": "Tirhut", "Sheohar": "Tirhut", "East Champaran": "Tirhut", "West Champaran": "Tirhut",
        "Saran": "Saran", "Siwan": "Saran", "Gopalganj": "Saran",
        "Darbhanga": "Darbhanga", "Madhubani": "Darbhanga", "Samastipur": "Darbhanga",
        "Saharsa": "Kosi", "Supaul": "Kosi", "Madhepura": "Kosi",
        "Purnia": "Purnia", "Araria": "Purnia", "Katihar": "Purnia", "Kishanganj": "Purnia",
        "Bhagalpur": "Bhagalpur", "Banka": "Bhagalpur",
        "Munger": "Munger", "Begusarai": "Munger", "Khagaria": "Munger", "Jamui": "Munger", "Lakhisarai": "Munger", "Sheikhpura": "Munger",
    }

    features = []
    for f in sorted(raw["features"], key=lambda x: x["properties"]["district"]):
        props = f["properties"]
        name = props["district"]
        geom = f["geometry"]
        if geom["type"] == "Polygon":
            new_coords = [simplify_ring(r) for r in geom["coordinates"]]
            main_ring = new_coords[0]
        else:
            new_coords = [[simplify_ring(r) for r in poly] for poly in geom["coordinates"]]
            main_ring = max((poly[0] for poly in new_coords), key=len)
        cx, cy = ring_centroid(main_ring)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "district": name,
                    "dt_code": str(props.get("dt_code", "")),
                    "st_code": "10",
                    "division": divisions.get(name, "Bihar"),
                    "centroid": [round(cx, 5), round(cy, 5)],
                },
                "geometry": {
                    "type": geom["type"],
                    "coordinates": new_coords,
                },
            }
        )

    out = {"type": "FeatureCollection", "features": features}
    dst.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {len(features)} districts to {dst} ({dst.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
