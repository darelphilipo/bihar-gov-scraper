import React, { useEffect, useMemo, useState } from 'react';
import { Bot, Cloud, Eye, Layers } from 'lucide-react';
import { BiharScene } from './components/BiharScene';
import { ByoaModal } from './components/ByoaModal';
import { InspectorDrawer } from './components/InspectorDrawer';
import { TimelineDock } from './components/TimelineDock';
import type {
  DistrictsGeoJSON,
  LensMode,
  ProjectFeature,
  ProjectsGeoJSON,
  TwinDataBundle,
} from './types';

interface HoverInfo {
  label: string;
  detail: string;
  x: number;
  y: number;
}

const LENSES: { id: LensMode; label: string }[] = [
  { id: 'activity', label: 'Activity' },
  { id: 'fog', label: 'Digitization' },
  { id: 'progress', label: 'Progress' },
  { id: 'anomalies', label: 'Anomalies' },
];

export default function App() {
  const [data, setData] = useState<TwinDataBundle | null>(null);
  const [error, setError] = useState('');
  const [lensMode, setLensMode] = useState<LensMode>('activity');
  const [year, setYear] = useState<number>(2026);
  const [playing, setPlaying] = useState<boolean>(false);
  const [showFog, setShowFog] = useState<boolean>(true);
  const [liveOnly, setLiveOnly] = useState<boolean>(false);
  const [selectedDistrict, setSelectedDistrict] = useState<string | null>(null);
  const [selectedProject, setSelectedProject] = useState<ProjectFeature | null>(null);
  const [byoaOpen, setByoaOpen] = useState<boolean>(false);
  const [hoverInfo, setHoverInfo] = useState<HoverInfo | null>(null);

  useEffect(() => {
    let active = true;
    async function loadAll() {
      try {
        const [geoRes, distRes, projRes, flagRes, lbRes, sumRes] = await Promise.all([
          fetch('./data/geo/bihar_districts.geojson'),
          fetch('./data/twin/districts.json'),
          fetch('./data/twin/projects.geojson'),
          fetch('./data/twin/flags.json'),
          fetch('./data/twin/leaderboard.json'),
          fetch('./data/twin/summary.json'),
        ]);
        if (!geoRes.ok || !distRes.ok || !projRes.ok) {
          throw new Error('Failed to load OpenBihar 3D datasets.');
        }
        const geo = (await geoRes.json()) as DistrictsGeoJSON;
        const distJson = await distRes.json();
        const projJson = (await projRes.json()) as ProjectsGeoJSON;
        const flagJson = await flagRes.json();
        const lbJson = await lbRes.json();
        const sumJson = await sumRes.json();

        if (!active) return;
        setData({
          geo,
          districts: distJson.districts || [],
          projects: projJson.features || [],
          flags: flagJson.flags || [],
          leaderboard: lbJson.entries || [],
          summary: sumJson,
        });
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Unable to load datasets.');
      }
    }
    loadAll();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      setYear((prev) => {
        if (prev >= 2026) {
          setPlaying(false);
          return 2026;
        }
        return prev + 1;
      });
    }, 1050);
    return () => window.clearInterval(id);
  }, [playing]);

  const visibleProjects = useMemo(() => {
    if (!data) return [];
    return data.projects.filter((p) => {
      if (p.properties.year > year) return false;
      if (liveOnly && p.properties.source_kind === 'sample_demo') return false;
      return true;
    });
  }, [data, year, liveOnly]);

  const activeDistrictMetric = useMemo(() => {
    if (!data || !selectedDistrict) return null;
    return data.districts.find((d) => d.district === selectedDistrict) ?? null;
  }, [data, selectedDistrict]);

  const districtProjects = useMemo(() => {
    if (!activeDistrictMetric) return [];
    return visibleProjects
      .filter((p) => p.properties.district === activeDistrictMetric.district)
      .sort((a, b) => (b.properties.published_date || '').localeCompare(a.properties.published_date || ''));
  }, [visibleProjects, activeDistrictMetric]);

  if (error) {
    return (
      <main className="loading-screen">
        <h1>OpenBihar 3D</h1>
        <p>{error}</p>
      </main>
    );
  }

  if (!data) {
    return (
      <main className="loading-screen">
        <h1>OpenBihar 3D</h1>
        <p>Loading 38 districts and civic records&hellip;</p>
      </main>
    );
  }

  const drawerOpen = Boolean(selectedDistrict || selectedProject);

  return (
    <main className="app-shell">
      <div className="canvas-layer" role="application" aria-label="Interactive 3D map of Bihar's 38 districts">
        <BiharScene
          data={data}
          lensMode={lensMode}
          year={year}
          showFog={showFog}
          selectedDistrict={selectedDistrict}
          selectedProjectId={selectedProject?.properties.id ?? null}
          visibleProjects={visibleProjects}
          onSelectDistrict={(name) => {
            setSelectedDistrict(name);
            setSelectedProject(null);
            setHoverInfo(null);
          }}
          onSelectProject={(proj) => {
            setSelectedDistrict(proj.properties.district);
            setSelectedProject(proj);
            setHoverInfo(null);
          }}
          onHover={setHoverInfo}
        />
      </div>

      <header className="hud-top">
        <div className="brand-card">
          <div className="brand-row">
            <span className="brand-mark" aria-hidden="true">OB</span>
            <div>
              <h1 className="brand-title">OpenBihar 3D</h1>
              <p className="brand-sub">Civic Digital Twin &middot; SimCity meets GitHub</p>
            </div>
          </div>
          <div className="brand-stats">
            <span><strong>{data.summary.total_districts}</strong> districts</span>
            <span><strong>{data.summary.live_scraped_documents}</strong> live gov docs</span>
            <span><strong>{data.summary.sample_demo_projects}</strong> demo works</span>
            <span><strong>{data.summary.total_flags}</strong> audit flags</span>
          </div>
        </div>

        <div className="hud-controls">
          <div className="control-strip" role="group" aria-label="Map lens mode">
            <span style={{ padding: '0 6px 0 8px', color: 'var(--ink-muted)', display: 'inline-flex', alignItems: 'center' }}>
              <Layers size={14} />
            </span>
            {LENSES.map((l) => (
              <button
                key={l.id}
                type="button"
                className="seg-btn"
                aria-pressed={lensMode === l.id}
                onClick={() => setLensMode(l.id)}
              >
                {l.label}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
            <button
              type="button"
              className="action-btn"
              aria-pressed={showFog}
              onClick={() => setShowFog((v) => !v)}
            >
              <Cloud size={14} /> Fog of War: {showFog ? 'On' : 'Off'}
            </button>
            <button
              type="button"
              className="action-btn"
              aria-pressed={liveOnly}
              onClick={() => setLiveOnly((v) => !v)}
            >
              <Eye size={14} /> {liveOnly ? 'Live Only' : 'Live + Demo'}
            </button>
            <button
              type="button"
              className="action-btn primary"
              onClick={() => {
                setSelectedDistrict(null);
                setSelectedProject(null);
                setByoaOpen(true);
              }}
            >
              <Bot size={14} /> BYOA &amp; Leaderboard
            </button>
          </div>
        </div>
      </header>

      <TimelineDock
        year={year}
        playing={playing}
        visibleCount={visibleProjects.length}
        onYearChange={(y) => {
          setPlaying(false);
          setYear(y);
        }}
        onTogglePlay={() => {
          if (!playing && year >= 2026) setYear(2018);
          setPlaying((v) => !v);
        }}
      />

      {hoverInfo && !drawerOpen && !byoaOpen && (
        <div
          className="map-tooltip"
          style={{ left: hoverInfo.x, top: hoverInfo.y }}
          role="tooltip"
        >
          <strong>{hoverInfo.label}</strong>
          <span>{hoverInfo.detail}</span>
        </div>
      )}

      <InspectorDrawer
        open={drawerOpen}
        district={activeDistrictMetric}
        districtProjects={districtProjects}
        project={selectedProject}
        flags={data.flags}
        onClose={() => {
          setSelectedDistrict(null);
          setSelectedProject(null);
        }}
        onSelectProject={(proj) => setSelectedProject(proj)}
        onBackToDistrict={() => setSelectedProject(null)}
      />

      <ByoaModal
        open={byoaOpen}
        leaderboard={data.leaderboard}
        onClose={() => setByoaOpen(false)}
      />
    </main>
  );
}
