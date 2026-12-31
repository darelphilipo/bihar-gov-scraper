import React, { useEffect, useRef } from 'react';
import { Calendar, Pause, Play } from 'lucide-react';

interface TimelineDockProps {
  year: number;
  playing: boolean;
  visibleCount: number;
  onYearChange: (year: number) => void;
  onTogglePlay: () => void;
}

const YEARS = [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026];

export function TimelineDock({
  year,
  playing,
  visibleCount,
  onYearChange,
  onTogglePlay,
}: TimelineDockProps) {
  const sliderRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const el = sliderRef.current;
    if (!el) return;
    el.style.setProperty('--attr-min', '2018');
    el.style.setProperty('--attr-max', '2026');
    el.style.setProperty('--control-value', String(year));
  }, [year]);

  return (
    <div className="hud-bottom">
      <div className="legend-pill" aria-label="Project status legend">
        <span className="legend-item">
          <span className="swatch" style={{ background: '#1f8a65' }} /> Completed
        </span>
        <span className="legend-item">
          <span className="swatch" style={{ background: '#2f6da8' }} /> Active / Tender
        </span>
        <span className="legend-item">
          <span className="swatch" style={{ background: '#d98a1c' }} /> Delayed
        </span>
        <span className="legend-item">
          <span className="swatch ring" /> Stalled / Flagged
        </span>
      </div>

      <section className="timeline-dock" aria-label="Time-travel timeline">
        <div className="timeline-head">
          <label htmlFor="timeline-year-slider" className="timeline-label">
            <Calendar size={13} /> Budget Cycle Time-Travel · {visibleCount} visible pins
          </label>
          <span className="timeline-year">{year}</span>
        </div>
        <div className="timeline-row">
          <button
            type="button"
            className="icon-btn"
            aria-label={playing ? 'Pause timeline playback' : 'Play timeline from 2018 to 2026'}
            onClick={onTogglePlay}
          >
            {playing ? <Pause size={15} /> : <Play size={15} />}
          </button>
          <input
            ref={sliderRef}
            id="timeline-year-slider"
            className="timeline-slider"
            type="range"
            min={2018}
            max={2026}
            step={1}
            value={year}
            aria-valuetext={`Year ${year}, showing ${visibleCount} records up to ${year}`}
            onChange={(e) => onYearChange(Number(e.target.value))}
          />
        </div>
        <div className="timeline-ticks" aria-hidden="true">
          {YEARS.map((y) => (
            <span key={y} style={{ fontWeight: y === year ? 700 : 500, color: y === year ? 'var(--accent)' : undefined }}>
              {y}
            </span>
          ))}
        </div>
      </section>

      <div className="legend-pill" aria-hidden="true">
        <span>Drag: Orbit · Scroll: Zoom · Click tile or pin</span>
      </div>
    </div>
  );
}
