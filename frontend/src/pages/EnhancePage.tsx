import { useEffect, useState } from 'react';
import { Download, Play, Sparkles } from 'lucide-react';
import type {
  EditOptionsState,
  JobRecord,
  MetadataFieldsState,
  PrivacyOptionsState,
  StagedMedia,
} from '../types';
import { api, uploadWithProgress } from '../api';
import { Dropzone } from '../components/Dropzone';
import { ImageCompare } from '../components/ImageCompare';
import { VideoCompare } from '../components/VideoCompare';
import {
  DEFAULT_EDIT_STATE,
  DEFAULT_METADATA_STATE,
  DEFAULT_PRIVACY_STATE,
  DEFAULT_WM_CONFIG,
  MediaControlsPanel,
} from '../components/MediaControlsPanel';
import { formatDimensions, formatStatusLabel, inferMediaTypeFromName } from '../utils/format';

interface EnhancePageProps {
  onOpenLog: (jobId: string) => void;
  onRefreshGlobal: () => void;
  onNotify: (msg: string, kind: 'success' | 'error' | 'warning') => void;
}

export function EnhancePage({ onOpenLog, onRefreshGlobal, onNotify }: EnhancePageProps) {
  const [recentJobs, setRecentJobs] = useState<JobRecord[]>([]);
  const [selectedJob, setSelectedJob] = useState<JobRecord | null>(null);
  const [staged, setStaged] = useState<StagedMedia | null>(null);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [edit, setEdit] = useState<EditOptionsState>({
    ...DEFAULT_EDIT_STATE,
    resolution: '1080p',
    clarity_preset: 'crisp',
    clarity: 0.85,
    sharpness: 1.35,
    contrast: 1.12,
    brightness: 1.02,
    saturation: 1.08,
    denoise: 'light',
    auto_tone: true,
  });
  const [metadata, setMetadata] = useState<MetadataFieldsState>(DEFAULT_METADATA_STATE);
  const [privacy, setPrivacy] = useState<PrivacyOptionsState>(DEFAULT_PRIVACY_STATE);
  const [resultJob, setResultJob] = useState<JobRecord | null>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    api
      .listJobs({ page: 1, page_size: 12 })
      .then((res) => setRecentJobs(res.items.filter((j) => ['completed', 'skipped'].includes(j.status))))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!resultJob || !['queued', 'running'].includes(resultJob.status)) return;
    const t = window.setInterval(async () => {
      const fresh = await api.getJob(resultJob.id);
      setResultJob(fresh);
      if (!['queued', 'running'].includes(fresh.status)) onRefreshGlobal();
    }, 850);
    return () => window.clearInterval(t);
  }, [resultJob, onRefreshGlobal]);

  const activeMediaType = resultJob?.media_type || selectedJob?.media_type || staged?.media_type || 'image';

  const handleUpload = async (files: File[]) => {
    const f = files[0];
    if (!inferMediaTypeFromName(f.name)) {
      onNotify('Unsupported file format.', 'error');
      return;
    }
    setUploadPct(0);
    try {
      const st = await uploadWithProgress(f, setUploadPct);
      setStaged(st);
      setSelectedJob(null);
      setResultJob(null);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Upload failed', 'error');
    } finally {
      setUploadPct(null);
    }
  };

  const handleEnhance = async () => {
    setRunning(true);
    try {
      if (selectedJob) {
        const job = await api.enhanceJob(selectedJob.id, {
          edit,
          metadata,
          privacy,
          use_source: selectedJob.has_output ? 'output' : 'input',
        });
        setResultJob(job);
        onOpenLog(job.id);
      } else if (staged) {
        const opts = { mode: 'edit', edit, metadata, privacy };
        const job =
          staged.media_type === 'image'
            ? await api.processImage(staged.media_id, opts)
            : await api.processVideo(staged.media_id, opts);
        setResultJob(job);
        onOpenLog(job.id);
      }
      onRefreshGlobal();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Enhancement failed', 'error');
    } finally {
      setRunning(false);
    }
  };

  const beforeUrl = resultJob
    ? `/api/jobs/${encodeURIComponent(resultJob.id)}/input`
    : selectedJob
      ? selectedJob.has_output
        ? `/api/jobs/${encodeURIComponent(selectedJob.id)}/output`
        : `/api/jobs/${encodeURIComponent(selectedJob.id)}/input`
      : staged
        ? `/api/media/${encodeURIComponent(staged.media_id)}/preview`
        : '';
  const afterUrl =
    resultJob && resultJob.has_output
      ? `/api/jobs/${encodeURIComponent(resultJob.id)}/output?t=${encodeURIComponent(resultJob.finished_at || '')}`
      : null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="page-header">
        <div>
          <h2 className="page-title">Media Enhancement</h2>
          <p className="page-desc">
            Upscale cleanly to 480p–2160p 4K / 1K–4K, sharpen local detail with OpenCV LAB CLAHE
            or FFmpeg CAS, and tune color &amp; exposure without watermark processing.
          </p>
        </div>
      </div>

      <div className="studio-grid">
        <div className="studio-main">
          <div className="card">
            <Dropzone
              title="Upload any image or video for enhancement"
              subtitle="Or pick an existing processed job below to scale and sharpen it further"
              accept=".jpg,.jpeg,.png,.webp,.bmp,.mp4,.mov,.mkv"
              uploadingPct={uploadPct}
              onFiles={handleUpload}
            />
          </div>

          {recentJobs.length > 0 && (
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Enhance Existing Job</h3>
              </div>
              <div className="pill-group">
                {recentJobs.slice(0, 8).map((j) => (
                  <button
                    key={j.id}
                    type="button"
                    className={`seg-pill ${selectedJob?.id === j.id ? 'active' : ''}`}
                    onClick={() => {
                      setSelectedJob(j);
                      setStaged(null);
                      setResultJob(null);
                    }}
                  >
                    {j.filename} ({formatDimensions(j.output_info?.width ? j.output_info : j.input_info)})
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Enhancement Preview</h3>
                <p className="card-subtitle">
                  {resultJob
                    ? `${resultJob.filename} · ${formatStatusLabel(resultJob.status)}`
                    : selectedJob
                      ? `Source job: ${selectedJob.filename}`
                      : staged
                        ? `Staged: ${staged.filename}`
                        : 'Select or upload media'}
                </p>
              </div>
              {resultJob?.has_output && (
                <a
                  className="btn btn-primary btn-sm"
                  href={`/api/jobs/${encodeURIComponent(resultJob.id)}/output?download=1`}
                >
                  <Download size={13} />
                  Download
                </a>
              )}
            </div>

            {!beforeUrl ? (
              <div className="empty-state">
                <Sparkles size={28} />
                <div>Upload a file or select an existing job to preview enhancement.</div>
              </div>
            ) : activeMediaType === 'image' ? (
              <ImageCompare
                beforeUrl={beforeUrl}
                afterUrl={afterUrl}
                inputInfo={resultJob?.input_info || selectedJob?.input_info || staged?.info}
                outputInfo={resultJob?.output_info}
              />
            ) : (
              <VideoCompare
                beforeUrl={beforeUrl}
                afterUrl={afterUrl}
                inputInfo={resultJob?.input_info || selectedJob?.input_info || staged?.info}
                outputInfo={resultJob?.output_info}
                inputSizeBytes={resultJob?.size_bytes ?? selectedJob?.size_bytes ?? staged?.size_bytes}
                outputSizeBytes={resultJob?.output_size_bytes}
              />
            )}
          </div>
        </div>

        <aside className="studio-side">
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 className="card-title">Enhancement Controls</h3>
            <MediaControlsPanel
              mediaType={activeMediaType}
              mode="edit"
              lockEditOnly
              onModeChange={() => {}}
              edit={edit}
              onEditChange={(patch) => setEdit((prev) => ({ ...prev, ...patch }))}
              wm={DEFAULT_WM_CONFIG}
              onWmChange={() => {}}
              metadata={metadata}
              onMetadataChange={(patch) => setMetadata((prev) => ({ ...prev, ...patch }))}
              privacy={privacy}
              onPrivacyChange={(patch) => setPrivacy((prev) => ({ ...prev, ...patch }))}
            />
            <button
              type="button"
              className="btn btn-primary"
              disabled={(!selectedJob && !staged) || running}
              onClick={handleEnhance}
            >
              <Play size={14} />
              {running ? 'Running Enhancement...' : 'Apply Enhancement'}
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
}
