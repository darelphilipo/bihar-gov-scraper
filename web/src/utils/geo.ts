import * as THREE from 'three';
import type { DistrictMetric, LensMode } from '../types';

// Projection anchor centered on Bihar (Patna / middle Ganga plain)
const CENTER_LON = 85.75;
const CENTER_LAT = 25.88;
const SCALE = 2.65;
const COS_LAT = Math.cos((CENTER_LAT * Math.PI) / 180);

/**
 * Project WGS84 [lon, lat] onto Three.js tabletop plane [x, z].
 * Note: +x = East, -z = North (so Bihar renders upright from the front camera).
 */
export function projectLonLat(lon: number, lat: number): [number, number] {
  const x = (lon - CENTER_LON) * COS_LAT * SCALE;
  const z = -(lat - CENTER_LAT) * SCALE;
  return [x, z];
}

/**
 * Build a Three.js Shape in local (x, -z) coordinates so rotating by -PI/2 around X
 * places the extruded polygon accurately on the tabletop (up = +Y).
 */
export function ringToShape(ring: number[][]): THREE.Shape {
  const shape = new THREE.Shape();
  ring.forEach(([lon, lat], i) => {
    const [x, z] = projectLonLat(lon, lat);
    // In Shape XY before rotation.x = -PI/2, shapeY = -z
    const sy = -z;
    if (i === 0) shape.moveTo(x, sy);
    else shape.lineTo(x, sy);
  });
  return shape;
}

export function polygonToShapes(coords: number[][][]): THREE.Shape[] {
  if (!coords.length) return [];
  const outer = ringToShape(coords[0]);
  for (let i = 1; i < coords.length; i++) {
    const hole = new THREE.Path();
    coords[i].forEach(([lon, lat], idx) => {
      const [x, z] = projectLonLat(lon, lat);
      const sy = -z;
      if (idx === 0) hole.moveTo(x, sy);
      else hole.lineTo(x, sy);
    });
    outer.holes.push(hole);
  }
  return [outer];
}

// Curated cartographic daylight palette (earthy sage, slate teal, warm ochre, terracotta)
export function getDistrictHeight(metric: DistrictMetric | undefined, mode: LensMode): number {
  if (!metric) return 0.14;
  switch (mode) {
    case 'activity':
      return 0.16 + Math.min(metric.doc_count / 36, 1) * 0.92;
    case 'fog':
      return 0.16 + (metric.digitization_pct / 100) * 0.85;
    case 'progress':
      return 0.16 + (metric.utilization_pct / 100) * 0.85;
    case 'anomalies':
      return 0.16 + Math.min(metric.anomaly_count / 8, 1) * 0.95;
  }
}

function lerpColor(hexA: string, hexB: string, t: number): string {
  const a = new THREE.Color(hexA);
  const b = new THREE.Color(hexB);
  a.lerp(b, Math.max(0, Math.min(1, t)));
  return `#${a.getHexString()}`;
}

export function getDistrictColor(metric: DistrictMetric | undefined, mode: LensMode): string {
  if (!metric) return '#d4d9d0';
  switch (mode) {
    case 'activity': {
      const t = Math.min(metric.doc_count / 32, 1);
      if (t < 0.5) return lerpColor('#dce4d9', '#6fa49a', t * 2);
      return lerpColor('#6fa49a', '#1d6b63', (t - 0.5) * 2);
    }
    case 'fog': {
      const t = metric.digitization_pct / 100;
      if (t < 0.45) return lerpColor('#c8ccc8', '#e5b970', t / 0.45);
      return lerpColor('#e5b970', '#2b8a6e', (t - 0.45) / 0.55);
    }
    case 'progress': {
      const t = metric.utilization_pct / 100;
      if (t < 0.5) return lerpColor('#d46c59', '#e2ad54', t * 2);
      return lerpColor('#e2ad54', '#2c8c68', (t - 0.5) * 2);
    }
    case 'anomalies': {
      const t = Math.min(metric.anomaly_count / 7, 1);
      if (t < 0.4) return lerpColor('#dfe6dd', '#e3a552', t / 0.4);
      return lerpColor('#e3a552', '#c84b3e', (t - 0.4) / 0.6);
    }
  }
}

export const STATUS_COLORS = {
  completed: '#1f8a65',
  in_progress: '#2f6da8',
  delayed: '#d98a1c',
  stalled: '#c84034',
  unverified: '#697875',
} as const;

// Approximate main Ganga River polyline through Bihar (Buxar -> Bhagalpur)
export const GANGA_PATH: [number, number][] = [
  [83.95, 25.56],
  [84.42, 25.72],
  [84.82, 25.74],
  [85.15, 25.63],
  [85.46, 25.51],
  [85.85, 25.43],
  [86.18, 25.38],
  [86.48, 25.37],
  [86.78, 25.27],
  [87.02, 25.25],
  [87.38, 25.34],
  [87.64, 25.31],
];
