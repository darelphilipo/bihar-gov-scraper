export type LensMode = 'activity' | 'fog' | 'progress' | 'anomalies';

export type ProjectCategory =
  | 'road'
  | 'bridge'
  | 'school'
  | 'health'
  | 'water'
  | 'tender'
  | 'notification'
  | 'press_release'
  | 'gazette';

export type ProjectStatus = 'completed' | 'in_progress' | 'delayed' | 'stalled' | 'unverified';

export type SourceKind = 'live_scraped' | 'community_verified' | 'sample_demo';

export interface GeoFeature {
  type: 'Feature';
  properties: {
    district: string;
    dt_code: string;
    st_code: string;
    division: string;
    centroid: [number, number];
  };
  geometry: {
    type: 'Polygon' | 'MultiPolygon';
    coordinates: number[][][] | number[][][][];
  };
}

export interface DistrictsGeoJSON {
  type: 'FeatureCollection';
  features: GeoFeature[];
}

export interface DistrictMetric {
  district: string;
  dt_code: string;
  division: string;
  centroid: [number, number];
  doc_count: number;
  project_count: number;
  tender_count: number;
  parsed_text_count: number;
  fog_density: number;
  digitization_pct: number;
  utilization_pct: number;
  budget_allocated_crore: number;
  anomaly_count: number;
  portal_url: string;
}

export interface ProjectProperties {
  id: string;
  title: string;
  district: string;
  block: string;
  department: string;
  category: ProjectCategory;
  status: ProjectStatus;
  year: number;
  published_date: string;
  budget_crore: number | null;
  contractor: string;
  deadline: string;
  completion_pct: number;
  has_exact_coords: boolean;
  digitized: boolean;
  source_kind: SourceKind;
  source_url: string;
  release_asset: string;
  language: string;
  summaries?: {
    en?: string;
    hi?: string;
    bho?: string;
    mai?: string;
  };
  satellite_confidence: number | null;
  anomaly_flag: boolean;
}

export interface ProjectFeature {
  type: 'Feature';
  geometry: {
    type: 'Point';
    coordinates: [number, number];
  };
  properties: ProjectProperties;
}

export interface ProjectsGeoJSON {
  type: 'FeatureCollection';
  generated_at: string;
  features: ProjectFeature[];
}

export interface AuditFlag {
  flag_id: string;
  project_id: string;
  district: string;
  flag_type: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  score: number;
  agent_archetype: string;
  summary: string;
  evidence_url?: string;
  created_at: string;
  source_kind: SourceKind;
}

export interface LeaderboardEntry {
  handle: string;
  archetype: string;
  districts_cleared: number;
  records_contributed: number;
  badge: string;
  note: string;
}

export interface TwinSummary {
  generated_at: string;
  total_districts: number;
  districts_with_live_data: number;
  live_scraped_documents: number;
  sample_demo_projects: number;
  total_map_pins: number;
  total_flags: number;
  avg_digitization_pct: number;
  total_demo_budget_crore: number;
}

export interface TwinDataBundle {
  geo: DistrictsGeoJSON;
  districts: DistrictMetric[];
  projects: ProjectFeature[];
  flags: AuditFlag[];
  leaderboard: LeaderboardEntry[];
  summary: TwinSummary;
}
