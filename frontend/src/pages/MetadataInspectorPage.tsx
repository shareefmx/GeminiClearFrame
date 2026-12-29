import { Download, Search } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { Dropzone } from '../components/Dropzone';
import { useInspectionJob } from '../features/inspect/useInspectionJob';

type SectionTab = 'all' | 'image' | 'iptc_xmp' | 'video' | 'provenance';

export function MetadataInspectorPage() {
  const { activeJobId, job, uploading, uploadError, uploadSingle } =
    useInspectionJob('metadata_inspect');
  const [search, setSearch] = useState('');
  const [tab, setTab] = useState<SectionTab>('all');
  const [showRawJson, setShowRawJson] = useState(false);

  const entries = useMemo(() => {
    if (!job) return [];
    const all = Object.entries(job.metadata ?? {}).map(([key, val]) => ({
      key,
      value: typeof val === 'string' ? val : JSON.stringify(val),
    }));
    const filteredTab = all.filter(({ key }) => {
      const k = key.toLowerCase();
      if (tab === 'image') return k.includes('exif') || k.includes('ifd') || k.includes('gps') || k.includes('icc') || k.includes('png');
      if (tab === 'iptc_xmp') return k.includes('iptc') || k.includes('xmp');
      if (tab === 'video') return k.includes('video_container') || k.includes('quicktime') || k.includes('track');
      if (tab === 'provenance') return k.includes('digitalsourcetype') || k.includes('software') || k.includes('parameters') || k.includes('prompt');
      return true;
    });
    if (!search.trim()) return filteredTab;
    const q = search.toLowerCase();
    return filteredTab.filter(
      (item) => item.key.toLowerCase().includes(q) || item.value.toLowerCase().includes(q),
    );
  }, [job, search, tab]);

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Metadata Inspector</h1>
          <p className="page-description">
            Structured EXIF, IPTC, XMP, ICC, GPS, video container, and C2PA inspection with JSON &amp; CSV exports.
          </p>
        </div>
        {activeJobId && job?.status === 'completed' && (
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <a href={`/api/jobs/${encodeURIComponent(activeJobId)}/report?format=json`} download className="btn">
              <Download size={14} aria-hidden="true" />
              <span>Export JSON</span>
            </a>
            <a href={`/api/jobs/${encodeURIComponent(activeJobId)}/report?format=csv`} download className="btn">
              <Download size={14} aria-hidden="true" />
              <span>Export CSV</span>
            </a>
          </div>
        )}
      </div>

      <div className="two-col-grid">
        <Card title="Load Media" subtitle="Inspect embedded metadata locally">
          <Dropzone onFileSelected={(f) => void uploadSingle(f)} disabled={uploading} />
          {uploadError && (
            <div role="alert" style={{ marginTop: 10, padding: 10, borderRadius: 9, background: 'var(--danger-soft)', color: 'var(--danger)' }}>
              {uploadError}
            </div>
          )}
        </Card>

        <Card title="Provenance & File Summary" subtitle={job ? job.filename : 'No file selected'}>
          {!job ? (
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              Upload a file or select a job from Processing History to inspect metadata.
            </p>
          ) : (
            <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '6px 12px', fontSize: 12.5 }}>
              <dt style={{ color: 'var(--muted)' }}>MIME / Size</dt>
              <dd style={{ margin: 0 }} className="mono">{job.mime} · {job.size} bytes</dd>
              <dt style={{ color: 'var(--muted)' }}>SHA-256</dt>
              <dd style={{ margin: 0, wordBreak: 'break-all' }} className="mono">{job.sha256}</dd>
              <dt style={{ color: 'var(--muted)' }}>C2PA Status</dt>
              <dd style={{ margin: 0 }} className="mono">
                {job.c2pa?.manifest_present
                  ? `${job.c2pa.validation_state ?? 'present'} (${job.c2pa.claim_generator ?? 'unknown generator'})`
                  : 'No C2PA manifest'}
              </dd>
              <dt style={{ color: 'var(--muted)' }}>SynthID Verification</dt>
              <dd style={{ margin: 0 }} className="mono">Not available in local open-source inspector</dd>
            </dl>
          )}
        </Card>
      </div>

      {job && (
        <Card
          title="Searchable Metadata Table"
          subtitle={`${entries.length} matching field(s)`}
          actions={
            <Button onClick={() => setShowRawJson((v) => !v)}>
              {showRawJson ? 'Hide Raw JSON' : 'Show Raw JSON'}
            </Button>
          }
        >
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
            {(
              [
                ['all', 'All'],
                ['image', 'Image / EXIF / GPS'],
                ['iptc_xmp', 'IPTC / XMP'],
                ['video', 'Video Streams'],
                ['provenance', 'AI Provenance'],
              ] as [SectionTab, string][]
            ).map(([id, label]) => (
              <Button
                key={id}
                variant={tab === id ? 'primary' : 'default'}
                onClick={() => setTab(id)}
              >
                {label}
              </Button>
            ))}

            <div style={{ position: 'relative', flex: '1 1 200px' }}>
              <Search
                size={14}
                aria-hidden="true"
                style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--muted)' }}
              />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search metadata keys or values..."
                aria-label="Search metadata fields"
                style={{
                  width: '100%',
                  height: 38,
                  padding: '0 10px 0 30px',
                  borderRadius: 9,
                  border: '1px solid var(--border)',
                  background: 'var(--surface)',
                  color: 'var(--text)',
                  font: 'inherit',
                }}
              />
            </div>
          </div>

          {showRawJson && (
            <pre
              className="log-terminal"
              style={{ maxHeight: 240, overflow: 'auto', marginBottom: 14 }}
            >
              {JSON.stringify({ technical: job.technical, c2pa: job.c2pa, metadata: job.metadata }, null, 2)}
            </pre>
          )}

          <div style={{ maxHeight: 380, overflowY: 'auto', border: '1px solid var(--border)', borderRadius: 10 }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--muted)' }}>
                  <th style={{ padding: '8px 10px' }}>Field</th>
                  <th style={{ padding: '8px 10px' }}>Value</th>
                </tr>
              </thead>
              <tbody>
                {entries.length === 0 ? (
                  <tr>
                    <td colSpan={2} style={{ padding: 16, textAlign: 'center', color: 'var(--muted)' }}>
                      No metadata tags match the current filter.
                    </td>
                  </tr>
                ) : (
                  entries.map((entry) => (
                    <tr key={entry.key} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td className="mono" style={{ padding: '7px 10px', fontWeight: 600, verticalAlign: 'top' }}>
                        {entry.key}
                      </td>
                      <td className="mono" style={{ padding: '7px 10px', color: 'var(--muted)', wordBreak: 'break-word' }}>
                        {entry.value}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
