import React, { useEffect, useRef, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  Flag,
  MapPin,
  ShieldAlert,
  X,
} from 'lucide-react';
import type { AuditFlag, DistrictMetric, ProjectFeature } from '../types';
import { buildRealityCheckIssueUrl, buildRtiIssueUrl, generateRtiDraft } from '../utils/rti';

interface InspectorDrawerProps {
  open: boolean;
  district: DistrictMetric | null;
  districtProjects: ProjectFeature[];
  project: ProjectFeature | null;
  flags: AuditFlag[];
  onClose: () => void;
  onSelectProject: (p: ProjectFeature) => void;
  onBackToDistrict: () => void;
}

type DrawerTab = 'official' | 'ground' | 'rti';

export function InspectorDrawer({
  open,
  district,
  districtProjects,
  project,
  flags,
  onClose,
  onSelectProject,
  onBackToDistrict,
}: InspectorDrawerProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [tab, setTab] = useState<DrawerTab>('official');
  const [summaryLang, setSummaryLang] = useState<'en' | 'hi' | 'bho' | 'mai'>('en');
  const [disputeType, setDisputeType] = useState('Marked completed on portal, actually incomplete/damaged');
  const [observation, setObservation] = useState('');
  const [evidence, setEvidence] = useState('');
  const [rtiLang, setRtiLang] = useState<'en' | 'hi'>('en');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open]);

  useEffect(() => {
    setTab('official');
    setSummaryLang('en');
    setObservation('');
    setEvidence('');
    setCopied(false);
  }, [project?.properties.id, district?.district]);

  const handleBackdropClick = (e: React.MouseEvent<HTMLDialogElement>) => {
    if (e.target === dialogRef.current) onClose();
  };

  const p = project?.properties;
  const projectFlags = p ? flags.filter((f) => f.project_id === p.id) : [];
  const districtFlags = district ? flags.filter((f) => f.district === district.district) : [];
  const rtiText = p ? generateRtiDraft(p, rtiLang) : '';

  const copyDraft = async () => {
    try {
      await navigator.clipboard.writeText(rtiText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const downloadDraft = () => {
    if (!p) return;
    const blob = new Blob([rtiText], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `RTI_${p.district}_${p.id}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <dialog
      ref={dialogRef}
      className="drawer-dialog"
      aria-label={p ? p.title : district ? `${district.district} District Inspector` : 'Inspector'}
      onClose={onClose}
      onClick={handleBackdropClick}
    >
      <div className="drawer-header">
        <div>
          <div className="drawer-kicker">
            <MapPin size={12} />
            {p ? `${p.district} · ${p.category.replace('_', ' ')}` : district ? `${district.division} Division` : 'Inspector'}
          </div>
          <h2 className="drawer-title">
            {p ? p.title : district ? `${district.district} District` : 'Select a district or pin'}
          </h2>
        </div>
        <button className="icon-btn" type="button" aria-label="Close inspector" onClick={onClose}>
          <X size={16} />
        </button>
      </div>

      {p ? (
        <>
          <div className="tablist" role="tablist" aria-label="Record details tabs">
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={tab === 'official'}
              onClick={() => setTab('official')}
            >
              Official Record
            </button>
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={tab === 'ground'}
              onClick={() => setTab('ground')}
            >
              Ground Truth {projectFlags.length > 0 ? `(${projectFlags.length})` : ''}
            </button>
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={tab === 'rti'}
              onClick={() => setTab('rti')}
            >
              RTI Draft
            </button>
          </div>

          <div className="drawer-body">
            <div className="btn-row">
              <span className={`tag ${p.source_kind === 'sample_demo' ? 'demo' : 'live'}`}>
                {p.source_kind === 'sample_demo' ? 'Sample Demo' : 'Live Gov Record'}
              </span>
              <span className={`tag ${p.status}`}>{p.status.replace('_', ' ')}</span>
              {district && (
                <button
                  type="button"
                  className="action-btn"
                  style={{ marginLeft: 'auto', padding: '4px 9px', fontSize: '0.72rem' }}
                  onClick={onBackToDistrict}
                >
                  All in {district.district}
                </button>
              )}
            </div>

            {tab === 'official' && (
              <>
                <div className="meta-grid">
                  <div className="meta-cell">
                    <div className="meta-label">Department</div>
                    <div className="meta-val">{p.department}</div>
                  </div>
                  <div className="meta-cell">
                    <div className="meta-label">Published / Year</div>
                    <div className="meta-val">{p.published_date || p.year}</div>
                  </div>
                  <div className="meta-cell">
                    <div className="meta-label">Budget Allocation</div>
                    <div className="meta-val">{p.budget_crore ? `₹${p.budget_crore} Cr` : 'Unparsed (PDF)'}</div>
                  </div>
                  <div className="meta-cell">
                    <div className="meta-label">Contractor</div>
                    <div className="meta-val">{p.contractor || 'Needs OCR/PR'}</div>
                  </div>
                  <div className="meta-cell">
                    <div className="meta-label">Location / Coords</div>
                    <div className="meta-val">
                      {project.geometry.coordinates[1].toFixed(4)}°N, {project.geometry.coordinates[0].toFixed(4)}°E
                      {!p.has_exact_coords && ' (centroid)'}
                    </div>
                  </div>
                  <div className="meta-cell">
                    <div className="meta-label">Satellite Confidence</div>
                    <div className="meta-val">
                      {p.satellite_confidence !== null ? `${Math.round(p.satellite_confidence * 100)}%` : 'Awaiting agent'}
                    </div>
                  </div>
                </div>

                <div>
                  <div className="meta-label" style={{ marginBottom: 6 }}>
                    Plain-Language Summary
                  </div>
                  <div className="lang-row" style={{ marginBottom: 8 }}>
                    {(['en', 'hi', 'bho', 'mai'] as const).map((lng) => (
                      <button
                        key={lng}
                        type="button"
                        className="seg-btn"
                        aria-pressed={summaryLang === lng}
                        onClick={() => setSummaryLang(lng)}
                        style={{ border: '1px solid var(--border)', padding: '4px 9px', fontSize: '0.72rem' }}
                      >
                        {lng === 'en' ? 'English' : lng === 'hi' ? 'हिन्दी' : lng === 'bho' ? 'भोजपुरी' : 'मैथिली'}
                      </button>
                    ))}
                  </div>
                  <div className="summary-box">
                    {p.summaries?.[summaryLang] ||
                      p.summaries?.en ||
                      `No ${summaryLang.toUpperCase()} summary yet — open a Localizer Agent PR per AGENTS.md!`}
                  </div>
                </div>

                <div className="btn-row">
                  <a
                    href={p.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="action-btn primary"
                    style={{ textDecoration: 'none' }}
                  >
                    <ExternalLink size={14} /> Open Official Source
                  </a>
                  {p.release_asset && (
                    <a
                      href={`https://github.com/darelphilipo/bihar-gov-scraper/releases/tag/${p.release_asset}`}
                      target="_blank"
                      rel="noreferrer"
                      className="action-btn"
                      style={{ textDecoration: 'none' }}
                    >
                      <Download size={14} /> Release Archive ({p.release_asset})
                    </a>
                  )}
                </div>
              </>
            )}

            {tab === 'ground' && (
              <>
                {projectFlags.length > 0 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    <div className="meta-label">Automated & Agent Audit Flags</div>
                    {projectFlags.map((fl) => (
                      <div key={fl.flag_id} className="flag-card">
                        <strong>
                          <ShieldAlert size={13} style={{ verticalAlign: 'text-bottom', marginRight: 4 }} />
                          {fl.flag_type.replace('_', ' ')} ({fl.severity})
                        </strong>
                        <p style={{ margin: '4px 0 0' }}>{fl.summary}</p>
                        <small style={{ color: 'var(--ink-muted)' }}>Source agent: {fl.agent_archetype}</small>
                      </div>
                    ))}
                  </div>
                )}

                <div style={{ borderTop: '1px solid var(--border)', paddingTop: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div className="drawer-kicker" style={{ margin: 0 }}>
                    <Flag size={12} /> Pull Request for Reality
                  </div>
                  <p style={{ margin: 0, fontSize: '0.8rem', color: 'var(--ink-secondary)', lineHeight: 1.45 }}>
                    Dispute this record publicly via a structured GitHub Issue (immutable, auditable, zero custom backend).
                  </p>
                  <div className="field-group">
                    <label htmlFor="dispute-type">Issue Category</label>
                    <select
                      id="dispute-type"
                      value={disputeType}
                      onChange={(e) => setDisputeType(e.target.value)}
                    >
                      <option>Marked completed on portal, actually incomplete/damaged</option>
                      <option>Stalled or abandoned work</option>
                      <option>Missing or inaccurate geo-coordinates</option>
                      <option>Quality defect / pothole / drainage failure</option>
                      <option>Cost overrun / tender irregularity</option>
                      <option>Data correction / OCR error</option>
                    </select>
                  </div>
                  <div className="field-group">
                    <label htmlFor="dispute-obs">Field Observation</label>
                    <textarea
                      id="dispute-obs"
                      placeholder="Describe what you saw on the ground, landmark, date visited..."
                      value={observation}
                      onChange={(e) => setObservation(e.target.value)}
                    />
                  </div>
                  <div className="field-group">
                    <label htmlFor="dispute-ev">Photo / Evidence URL (optional)</label>
                    <input
                      id="dispute-ev"
                      type="url"
                      placeholder="https://... (or drag & drop photos in GitHub)"
                      value={evidence}
                      onChange={(e) => setEvidence(e.target.value)}
                    />
                  </div>
                  <a
                    href={buildRealityCheckIssueUrl(
                      p,
                      project.geometry.coordinates,
                      disputeType,
                      observation,
                      evidence
                    )}
                    target="_blank"
                    rel="noreferrer"
                    className="action-btn primary"
                    style={{ textDecoration: 'none', justifyContent: 'center' }}
                  >
                    <ExternalLink size={14} /> Open Reality Check on GitHub
                  </a>
                </div>
              </>
            )}

            {tab === 'rti' && (
              <>
                <div className="lang-row">
                  <button
                    type="button"
                    className="seg-btn"
                    aria-pressed={rtiLang === 'en'}
                    onClick={() => setRtiLang('en')}
                    style={{ border: '1px solid var(--border)', padding: '5px 11px' }}
                  >
                    English (RTI Act 2005)
                  </button>
                  <button
                    type="button"
                    className="seg-btn"
                    aria-pressed={rtiLang === 'hi'}
                    onClick={() => setRtiLang('hi')}
                    style={{ border: '1px solid var(--border)', padding: '5px 11px' }}
                  >
                    हिन्दी (आरटीआई आवेदन)
                  </button>
                </div>
                <textarea className="rti-preview" readOnly value={rtiText} aria-label="Generated RTI application draft" />
                <div className="btn-row">
                  <button type="button" className="action-btn primary" onClick={copyDraft}>
                    {copied ? <Check size={14} /> : <Copy size={14} />}
                    {copied ? 'Copied' : 'Copy Draft'}
                  </button>
                  <button type="button" className="action-btn" onClick={downloadDraft}>
                    <Download size={14} /> Download .txt
                  </button>
                  <a
                    href={buildRtiIssueUrl(p, rtiText)}
                    target="_blank"
                    rel="noreferrer"
                    className="action-btn"
                    style={{ textDecoration: 'none' }}
                  >
                    <ExternalLink size={14} /> File Proposal Issue
                  </a>
                </div>
              </>
            )}
          </div>
        </>
      ) : district ? (
        <div className="drawer-body">
          <div className="meta-grid">
            <div className="meta-cell">
              <div className="meta-label">Live Gov Records</div>
              <div className="meta-val">{district.doc_count}</div>
            </div>
            <div className="meta-cell">
              <div className="meta-label">Digitization Score</div>
              <div className="meta-val">{district.digitization_pct}%</div>
            </div>
            <div className="meta-cell">
              <div className="meta-label">Fog Density</div>
              <div className="meta-val">{Math.round(district.fog_density * 100)}%</div>
            </div>
            <div className="meta-cell">
              <div className="meta-label">Flagged Items</div>
              <div className="meta-val">{district.anomaly_count}</div>
            </div>
            <div className="meta-cell">
              <div className="meta-label">Tenders Tracked</div>
              <div className="meta-val">{district.tender_count}</div>
            </div>
            <div className="meta-cell">
              <div className="meta-label">Demo Budget Tracked</div>
              <div className="meta-val">
                {district.budget_allocated_crore > 0 ? `₹${district.budget_allocated_crore} Cr` : '—'}
              </div>
            </div>
          </div>

          <div className="summary-box">
            {district.fog_density >= 0.45
              ? `This district is covered by Fog of War because ${district.doc_count - district.parsed_text_count} records still lack parsed text or exact coordinates. Clear the fog by submitting an OCR or Geo-Coder PR!`
              : `Strong digitization coverage in ${district.district}. Click any project below to inspect details, file a Reality Check, or draft an RTI.`}
          </div>

          <div className="btn-row">
            <a
              href={district.portal_url}
              target="_blank"
              rel="noreferrer"
              className="action-btn primary"
              style={{ textDecoration: 'none' }}
            >
              <ExternalLink size={14} /> Official {district.district} Portal
            </a>
            <a
              href="https://github.com/darelphilipo/bihar-gov-scraper/blob/main/AGENTS.md"
              target="_blank"
              rel="noreferrer"
              className="action-btn"
              style={{ textDecoration: 'none' }}
            >
              Clear Fog (AGENTS.md)
            </a>
          </div>

          {districtFlags.length > 0 && (
            <div className="meta-label" style={{ marginTop: 4 }}>
              Active Flags: {districtFlags.length} in {district.district}
            </div>
          )}

          <div className="meta-label" style={{ marginTop: 4 }}>
            Records & Projects ({districtProjects.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {districtProjects.slice(0, 40).map((item) => (
              <button
                key={item.properties.id}
                type="button"
                className="list-card"
                onClick={() => onSelectProject(item)}
              >
                <div className="list-card-title">{item.properties.title}</div>
                <div className="list-card-meta">
                  <span className={`tag ${item.properties.source_kind === 'sample_demo' ? 'demo' : 'live'}`}>
                    {item.properties.source_kind === 'sample_demo' ? 'Demo' : 'Live'}
                  </span>
                  <span className={`tag ${item.properties.status}`}>
                    {item.properties.status.replace('_', ' ')}
                  </span>
                  <span>{item.properties.published_date || item.properties.year}</span>
                </div>
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </dialog>
  );
}
