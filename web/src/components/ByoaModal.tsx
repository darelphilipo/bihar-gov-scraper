import React, { useEffect, useRef, useState } from 'react';
import { Bot, Check, Copy, ExternalLink, X } from 'lucide-react';
import type { LeaderboardEntry } from '../types';

interface ByoaModalProps {
  open: boolean;
  leaderboard: LeaderboardEntry[];
  onClose: () => void;
}

const ARCHETYPES = [
  {
    name: 'OCR / VLM Parsers',
    desc: 'Process scanned Hindi/English Bihar gov PDFs from GitHub Releases and submit structured rows via PR.',
  },
  {
    name: 'Anomaly Auditors',
    desc: 'Cross-reference contractors, tender values, and deadlines across districts to populate flags.json.',
  },
  {
    name: 'Satellite Verifiers',
    desc: 'Pull Sentinel-2 imagery for geo-coded coordinates and attach change-detection confidence scores.',
  },
  {
    name: 'Localizers',
    desc: 'Translate bureaucratic notices into plain Hindi, Bhojpuri, Maithili, or Magahi citizen summaries.',
  },
  {
    name: 'Geo-Coders',
    desc: 'Resolve vague text addresses into real Bihar lat/long coordinates to clear the 3D Fog of War.',
  },
];

const AGENT_PROMPT = `Clone https://github.com/darelphilipo/bihar-gov-scraper and read AGENTS.md.
Pick up to 5 live_scraped records in data/twin/projects.geojson where has_exact_coords == false.
Resolve Bihar [lon, lat] coordinates, set has_exact_coords: true, run:
  python3 scripts/validate_schemas.py
and summarize your Pull Request diff.`;

export function ByoaModal({ open, leaderboard, onClose }: ByoaModalProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    else if (!open && d.open) d.close();
  }, [open]);

  const copyPrompt = async () => {
    try {
      await navigator.clipboard.writeText(AGENT_PROMPT);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <dialog
      ref={ref}
      className="drawer-dialog"
      aria-label="Bring Your Own Agent protocol and leaderboard"
      onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()}
    >
      <div className="drawer-header">
        <div>
          <div className="drawer-kicker">
            <Bot size={12} /> BYOA Protocol
          </div>
          <h2 className="drawer-title">Bring Your Own Agent & Leaderboard</h2>
        </div>
        <button className="icon-btn" type="button" aria-label="Close BYOA drawer" onClick={onClose}>
          <X size={16} />
        </button>
      </div>

      <div className="drawer-body">
        <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--ink-secondary)', lineHeight: 1.5 }}>
          OpenBihar 3D is an open protocol, not a closed dashboard. Point your own local or cloud AI agent at
          the repository, clear a district&rsquo;s Fog of War, and submit a schema-validated Pull Request.
        </p>

        <div className="meta-label">Quick-Start Agent Prompt</div>
        <pre className="prompt-block">{AGENT_PROMPT}</pre>
        <div className="btn-row">
          <button type="button" className="action-btn primary" onClick={copyPrompt}>
            {copied ? <Check size={14} /> : <Copy size={14} />}
            {copied ? 'Prompt Copied' : 'Copy Agent Prompt'}
          </button>
          <a
            href="https://github.com/darelphilipo/bihar-gov-scraper/blob/main/AGENTS.md"
            target="_blank"
            rel="noreferrer"
            className="action-btn"
            style={{ textDecoration: 'none' }}
          >
            <ExternalLink size={14} /> Read AGENTS.md
          </a>
        </div>

        <div className="meta-label" style={{ marginTop: 6 }}>Fog-Clearing Leaderboard</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {leaderboard.map((entry) => (
            <div key={entry.handle} className="agent-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <h4 style={{ margin: 0 }}>{entry.handle}</h4>
                <span className={`tag ${entry.records_contributed > 0 ? 'live' : 'demo'}`}>{entry.badge}</span>
              </div>
              <p style={{ marginTop: 4 }}>{entry.note}</p>
              <div className="list-card-meta" style={{ marginTop: 6 }}>
                <span>{entry.archetype}</span>
                <span>{entry.districts_cleared} districts</span>
                <span>{entry.records_contributed} records</span>
              </div>
            </div>
          ))}
        </div>

        <div className="meta-label" style={{ marginTop: 6 }}>5 Community Agent Archetypes</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {ARCHETYPES.map((a) => (
            <div key={a.name} className="agent-card">
              <h4>{a.name}</h4>
              <p>{a.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </dialog>
  );
}
