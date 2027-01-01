import { useEffect, useState } from 'react';
import { CheckCircle2, ShieldAlert, ShieldCheck, Trash2 } from 'lucide-react';
import type {
  JobRecord,
  MetadataFieldsState,
  PrivacyOptionsState,
  ProvenanceReport,
} from '../types';
import { ApiError, api } from '../api';
import { Dropzone } from '../components/Dropzone';
import {
  DEFAULT_METADATA_STATE,
  DEFAULT_PRIVACY_STATE,
} from '../components/MediaControlsPanel';
import { ConfirmModal } from '../components/ConfirmModal';

interface MetadataPageProps {
  initialJobId?: string | null;
  onClearInitial?: () => void;
  onNotify: (msg: string, kind: 'success' | 'error' | 'warning') => void;
}

export function MetadataPage({ initialJobId, onClearInitial, onNotify }: MetadataPageProps) {
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string>(initialJobId || '');
  const [source, setSource] = useState<'input' | 'output'>('input');
  const [inspectedTitle, setInspectedTitle] = useState<string>('');
  const [report, setReport] = useState<ProvenanceReport | null>(null);
  const [loading, setLoading] = useState(false);

  const [metaFields, setMetaFields] = useState<MetadataFieldsState>(DEFAULT_METADATA_STATE);
  const [privacy, setPrivacy] = useState<PrivacyOptionsState>(DEFAULT_PRIVACY_STATE);
  const [c2paModalOpen, setC2paModalOpen] = useState(false);

  useEffect(() => {
    api
      .listJobs({ page: 1, page_size: 20 })
      .then((res) => setJobs(res.items))
      .catch(() => {});
  }, []);

  const inspectJob = async (jid: string, src: 'input' | 'output') => {
    if (!jid) return;
    setLoading(true);
    try {
      const res = await api.inspectJobMetadata(jid, src);
      setReport(res.provenance);
      setInspectedTitle(`${res.filename} (${src})`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Metadata inspection failed', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialJobId) {
      setSelectedJobId(initialJobId);
      inspectJob(initialJobId, 'input');
      onClearInitial?.();
    }
  }, [initialJobId, onClearInitial]);

  const handleStandaloneInspect = async (files: File[]) => {
    setLoading(true);
    try {
      const res = await api.inspectUploadedMetadata(files[0]);
      setSelectedJobId('');
      setReport(res.provenance);
      setInspectedTitle(`${res.filename} (direct inspection)`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Inspection failed', 'error');
    } finally {
      setLoading(false);
    }
  };

  const applyChanges = async (confirmC2pa: boolean) => {
    if (!selectedJobId) return;
    setC2paModalOpen(false);
    try {
      const res = await api.editMetadata({
        job_id: selectedJobId,
        metadata: metaFields,
        privacy: { ...privacy, confirm_c2pa_invalidation: confirmC2pa },
      });
      setReport(res.provenance);
      onNotify(
        res.updated
          ? 'Updated metadata / applied privacy cleanup on job output.'
          : 'No metadata changes were applied.',
        res.updated ? 'success' : 'warning',
      );
    } catch (err) {
      if (err instanceof ApiError && (err.requiresC2paConfirmation || err.status === 409)) {
        if (err.message.toLowerCase().includes('c2pa')) {
          setC2paModalOpen(true);
          return;
        }
      }
      onNotify(err instanceof Error ? err.message : 'Metadata update failed', 'error');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="page-header">
        <div>
          <h2 className="page-title">AI Provenance &amp; Metadata Inspector</h2>
          <p className="page-desc">
            Inspect C2PA Content Credentials, IPTC, EXIF, XMP, and visible corner markers with
            selective privacy scrubbing.
          </p>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 10 }}>
            Inspect Local File Directly
          </h3>
          <Dropzone
            title="Drop any image or video to inspect metadata"
            subtitle="Read-only inspection: C2PA JUMBF, EXIF, XMP, IPTC & visible corner scan"
            accept=".jpg,.jpeg,.png,.webp,.bmp,.mp4,.mov,.mkv"
            onFiles={handleStandaloneInspect}
          />
        </div>

        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <h3 className="card-title">Inspect Job History Copy</h3>
          <label className="field">
            <span className="field-label">Select Job</span>
            <select
              className="select"
              value={selectedJobId}
              onChange={(e) => {
                setSelectedJobId(e.target.value);
                if (e.target.value) inspectJob(e.target.value, source);
              }}
            >
              <option value="">Choose a job...</option>
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.filename} ({j.status})
                </option>
              ))}
            </select>
          </label>
          <div className="pill-group">
            <button
              type="button"
              className={`seg-pill ${source === 'input' ? 'active' : ''}`}
              onClick={() => {
                setSource('input');
                if (selectedJobId) inspectJob(selectedJobId, 'input');
              }}
            >
              Original Input Metadata
            </button>
            <button
              type="button"
              className={`seg-pill ${source === 'output' ? 'active' : ''}`}
              onClick={() => {
                setSource('output');
                if (selectedJobId) inspectJob(selectedJobId, 'output');
              }}
            >
              Processed Output Metadata
            </button>
          </div>
          <div className="notice-box">
            Original metadata snapshots are retained in job history even after applying privacy
            cleanup to an exported copy.
          </div>
        </div>
      </div>

      {loading && <div className="card">Inspecting embedded headers &amp; provenance boxes...</div>}

      {report && (
        <>
          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Provenance &amp; Marker Evidence · {inspectedTitle}</h3>
                <p className="card-subtitle">
                  ExifTool: {report.exiftool_available ? 'Active' : 'Not installed (pure-Python scanner active)'}
                </p>
              </div>
              <span className={`pill ${report.c2pa.present ? 'skipped' : 'completed'}`}>
                {report.c2pa.present ? 'C2PA Manifest Found' : 'No C2PA Box'}
              </span>
            </div>

            <div className="grid-2">
              {report.evidence.map((ev, i) => (
                <div
                  key={i}
                  className="notice-box"
                  style={{ display: 'flex', flexDirection: 'column', gap: 5 }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <strong>{ev.marker_type}</strong>
                    <span
                      className={`pill ${
                        ev.status === 'present' || ev.status === 'detected'
                          ? 'completed'
                          : 'skipped'
                      }`}
                    >
                      {ev.status}
                      {ev.confidence !== null ? ` (${Math.round(ev.confidence * 100)}%)` : ''}
                    </span>
                  </div>
                  <div className="mono" style={{ fontSize: 11.5 }}>
                    Source: {ev.evidence_source} · Field: {ev.field}
                  </div>
                  <div className="mono" style={{ fontSize: 12 }}>
                    Value: {ev.value}
                  </div>
                  <div>{ev.explanation}</div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    Recommendation: {ev.recommendation}
                  </div>
                </div>
              ))}
            </div>

            <div className="notice-box info" style={{ marginTop: 14 }}>
              <strong>Honest Provenance Disclaimers</strong>
              <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>
                {report.disclaimers.map((d, idx) => (
                  <li key={idx}>{d}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="grid-2">
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="card-header" style={{ marginBottom: 0 }}>
                <div>
                  <h3 className="card-title">Privacy &amp; Metadata Controls (Output Copy)</h3>
                  <p className="card-subtitle">
                    Selectively remove sensitive EXIF/XMP/IPTC tags while preserving AI credentials
                    by default
                  </p>
                </div>
                {report.c2pa.present ? (
                  <ShieldAlert size={18} className="text-warning" />
                ) : (
                  <ShieldCheck size={18} className="text-success" />
                )}
              </div>

              {!selectedJobId ? (
                <div className="notice-box">
                  Select a completed job above to modify metadata or apply privacy scrubbing to its
                  processed output copy.
                </div>
              ) : (
                <>
                  <div className="field-row">
                    <label className="check-row">
                      <input
                        type="checkbox"
                        checked={privacy.strip_gps}
                        onChange={(e) =>
                          setPrivacy((p) => ({ ...p, strip_gps: e.target.checked }))
                        }
                      />
                      Remove GPS coordinates
                    </label>
                    <label className="check-row">
                      <input
                        type="checkbox"
                        checked={privacy.strip_device_ids}
                        onChange={(e) =>
                          setPrivacy((p) => ({ ...p, strip_device_ids: e.target.checked }))
                        }
                      />
                      Remove device serial IDs
                    </label>
                    <label className="check-row">
                      <input
                        type="checkbox"
                        checked={privacy.strip_camera_details}
                        onChange={(e) =>
                          setPrivacy((p) => ({ ...p, strip_camera_details: e.target.checked }))
                        }
                      />
                      Remove camera details
                    </label>
                    <label className="check-row">
                      <input
                        type="checkbox"
                        checked={privacy.strip_personal}
                        onChange={(e) =>
                          setPrivacy((p) => ({ ...p, strip_personal: e.target.checked }))
                        }
                      />
                      Remove personal/author tags
                    </label>
                    <label className="check-row">
                      <input
                        type="checkbox"
                        checked={privacy.strip_location}
                        onChange={(e) =>
                          setPrivacy((p) => ({ ...p, strip_location: e.target.checked }))
                        }
                      />
                      Remove location names
                    </label>
                    <label className="check-row text-warning">
                      <input
                        type="checkbox"
                        checked={privacy.strip_c2pa}
                        onChange={(e) =>
                          setPrivacy((p) => ({ ...p, strip_c2pa: e.target.checked }))
                        }
                      />
                      Strip C2PA manifest (requires confirm)
                    </label>
                  </div>

                  <div className="field-row">
                    <label className="field">
                      <span className="field-label">Title</span>
                      <input
                        type="text"
                        className="input"
                        value={metaFields.title}
                        onChange={(e) => setMetaFields((m) => ({ ...m, title: e.target.value }))}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">Author</span>
                      <input
                        type="text"
                        className="input"
                        value={metaFields.author}
                        onChange={(e) => setMetaFields((m) => ({ ...m, author: e.target.value }))}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">Copyright</span>
                      <input
                        type="text"
                        className="input"
                        value={metaFields.copyright}
                        onChange={(e) =>
                          setMetaFields((m) => ({ ...m, copyright: e.target.value }))
                        }
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">Comment</span>
                      <input
                        type="text"
                        className="input"
                        value={metaFields.comment}
                        onChange={(e) => setMetaFields((m) => ({ ...m, comment: e.target.value }))}
                      />
                    </label>
                  </div>

                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => applyChanges(false)}
                  >
                    <CheckCircle2 size={14} />
                    Apply Metadata &amp; Privacy Controls
                  </button>
                </>
              )}
            </div>

            <div className="card">
              <h3 className="card-title" style={{ marginBottom: 10 }}>
                Extracted Tag Directory ({Object.keys(report.all_tags).length})
              </h3>
              {Object.keys(report.all_tags).length === 0 ? (
                <div className="empty-state" style={{ padding: 20 }}>
                  <Trash2 size={20} />
                  <div>No EXIF, XMP, or IPTC tags present in this file.</div>
                </div>
              ) : (
                <div style={{ maxHeight: 360, overflowY: 'auto' }}>
                  <dl className="kv-list">
                    {Object.entries(report.all_tags).map(([k, v]) => (
                      <div key={k} style={{ display: 'contents' }}>
                        <dt>{k}</dt>
                        <dd>{typeof v === 'string' ? v : JSON.stringify(v)}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )}
            </div>
          </div>
        </>
      )}

      <ConfirmModal
        open={c2paModalOpen}
        title="Confirm C2PA Signature Invalidation"
        message="This file contains embedded C2PA Content Credentials. Modifying container tags or stripping C2PA boxes will invalidate the cryptographic signature. Proceed on the processed output copy?"
        confirmLabel="Confirm & Apply"
        onConfirm={() => applyChanges(true)}
        onCancel={() => setC2paModalOpen(false)}
      />
    </div>
  );
}
