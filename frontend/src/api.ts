import type {
  BatchSummary,
  DetectionResult,
  EditOptionsState,
  HealthResponse,
  JobRecord,
  MetadataFieldsState,
  PrivacyOptionsState,
  ProvenanceReport,
  SettingsPayload,
  StagedMedia,
  SystemInfoResponse,
} from './types';

let csrfToken = '';

export function setCsrfToken(token: string) {
  csrfToken = token || '';
}

export class ApiError extends Error {
  status: number;
  requiresC2paConfirmation?: boolean;

  constructor(message: string, status: number, requiresC2paConfirmation = false) {
    super(message);
    this.status = status;
    this.requiresC2paConfirmation = requiresC2paConfirmation;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers || {});
  const method = (init?.method || 'GET').toUpperCase();
  if (csrfToken && method !== 'GET' && method !== 'HEAD') {
    headers.set('X-CSRF-Token', csrfToken);
  }
  const resp = await fetch(url, { ...init, headers });
  let payload: Record<string, unknown> | null = null;
  try {
    payload = (await resp.json()) as Record<string, unknown>;
  } catch {
    payload = null;
  }
  if (!resp.ok) {
    const detail = payload?.detail;
    if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
      const obj = detail as Record<string, unknown>;
      throw new ApiError(
        String(obj.message || obj.error || `Request failed (${resp.status})`),
        resp.status,
        Boolean(obj.requires_confirmation),
      );
    }
    const msg =
      (typeof detail === 'string' && detail) ||
      (typeof payload?.error === 'string' && payload.error) ||
      `Request failed (${resp.status})`;
    throw new ApiError(msg, resp.status);
  }
  return payload as T;
}

export function uploadWithProgress(
  file: File,
  onProgress?: (pct: number) => void,
): Promise<StagedMedia> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/media/upload');
    if (csrfToken) xhr.setRequestHeader('X-CSRF-Token', csrfToken);
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && onProgress) {
        onProgress(Math.round((ev.loaded / ev.total) * 100));
      }
    };
    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed as StagedMedia);
        } else {
          reject(new ApiError(String(parsed.detail || 'Upload failed'), xhr.status));
        }
      } catch {
        reject(new ApiError(`Upload failed (${xhr.status})`, xhr.status));
      }
    };
    xhr.onerror = () => reject(new ApiError('Network error uploading file.', 0));
    const form = new FormData();
    form.append('file', file);
    xhr.send(form);
  });
}

export const api = {
  async getHealth(): Promise<HealthResponse> {
    const data = await requestJson<HealthResponse>('/api/health');
    if (data.csrf_token) setCsrfToken(data.csrf_token);
    return data;
  },

  getSystemInfo(): Promise<SystemInfoResponse> {
    return requestJson<SystemInfoResponse>('/api/system/info');
  },

  cleanupTemp(): Promise<{ cleaned: { temp_files_removed: number; staged_items_removed: number } }> {
    return requestJson('/api/system/cleanup', { method: 'POST' });
  },

  getSettings(): Promise<SettingsPayload> {
    return requestJson<SettingsPayload>('/api/settings');
  },

  saveSettings(body: Record<string, unknown>): Promise<{ settings: SettingsPayload['settings'] }> {
    return requestJson('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  },

  reinstallEngines(): Promise<{ engines: HealthResponse['engines'] }> {
    return requestJson('/api/engines/reinstall', { method: 'POST' });
  },

  processImage(mediaId: string, options: Record<string, unknown>): Promise<JobRecord> {
    return requestJson<JobRecord>('/api/images/process', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ media_id: mediaId, options }),
    });
  },

  processVideo(mediaId: string, options: Record<string, unknown>): Promise<JobRecord> {
    return requestJson<JobRecord>('/api/videos/process', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ media_id: mediaId, options }),
    });
  },

  inspectWatermark(
    params: { mediaId?: string; jobId?: string; threshold?: number; region?: string },
  ): Promise<{ detection: DetectionResult }> {
    const qs = new URLSearchParams();
    if (params.mediaId) qs.set('media_id', params.mediaId);
    if (params.jobId) qs.set('job_id', params.jobId);
    if (params.threshold !== undefined) qs.set('threshold', String(params.threshold));
    if (params.region) qs.set('region', params.region);
    return requestJson(`/api/watermark/inspect?${qs.toString()}`, { method: 'POST' });
  },

  listJobs(params: {
    search?: string;
    status?: string;
    media_type?: string;
    batch_id?: string;
    sort_by?: string;
    sort_dir?: string;
    page?: number;
    page_size?: number;
  }): Promise<{
    items: JobRecord[];
    total: number;
    page: number;
    page_size: number;
    stats: Record<string, number>;
  }> {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== '') qs.set(k, String(v));
    }
    return requestJson(`/api/jobs?${qs.toString()}`);
  },

  getJob(jobId: string): Promise<JobRecord> {
    return requestJson<JobRecord>(`/api/jobs/${encodeURIComponent(jobId)}`);
  },

  cancelJob(jobId: string): Promise<JobRecord> {
    return requestJson<JobRecord>(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: 'POST',
    });
  },

  retryJob(jobId: string): Promise<JobRecord> {
    return requestJson<JobRecord>(`/api/jobs/${encodeURIComponent(jobId)}/retry`, {
      method: 'POST',
    });
  },

  deleteJob(jobId: string): Promise<{ deleted: boolean }> {
    return requestJson(`/api/jobs/${encodeURIComponent(jobId)}`, { method: 'DELETE' });
  },

  revealJob(jobId: string): Promise<{ revealed: boolean; reason?: string }> {
    return requestJson(`/api/jobs/${encodeURIComponent(jobId)}/reveal`, { method: 'POST' });
  },

  enhanceJob(
    jobId: string,
    payload: {
      edit: Partial<EditOptionsState>;
      metadata: MetadataFieldsState;
      privacy?: PrivacyOptionsState;
      use_source?: 'output' | 'input';
      confirm_c2pa_invalidation?: boolean;
    },
  ): Promise<JobRecord> {
    return requestJson<JobRecord>(`/api/jobs/${encodeURIComponent(jobId)}/enhance`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  },

  createBatch(payload: {
    name: string;
    shared_options: Record<string, unknown>;
    items: Array<{ media_id: string; options?: Record<string, unknown> }>;
    confirm_c2pa_invalidation?: boolean;
  }): Promise<BatchSummary> {
    return requestJson<BatchSummary>('/api/batches', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  },

  listBatches(): Promise<{ items: BatchSummary[]; total: number }> {
    return requestJson('/api/batches');
  },

  cancelBatch(batchId: string): Promise<BatchSummary> {
    return requestJson(`/api/batches/${encodeURIComponent(batchId)}/cancel`, { method: 'POST' });
  },

  retryBatch(batchId: string): Promise<BatchSummary> {
    return requestJson(`/api/batches/${encodeURIComponent(batchId)}/retry`, { method: 'POST' });
  },

  pauseQueue(): Promise<{ paused: boolean }> {
    return requestJson('/api/queue/pause', { method: 'POST' });
  },

  resumeQueue(): Promise<{ paused: boolean; resumed_jobs: number }> {
    return requestJson('/api/queue/resume', { method: 'POST' });
  },

  inspectJobMetadata(
    jobId: string,
    source: 'input' | 'output' = 'input',
  ): Promise<{ provenance: ProvenanceReport; filename: string; media_type: string }> {
    return requestJson(
      `/api/metadata/inspect?job_id=${encodeURIComponent(jobId)}&source=${encodeURIComponent(source)}`,
    );
  },

  inspectStagedMetadata(
    mediaId: string,
  ): Promise<{ provenance: ProvenanceReport; filename: string; media_type: string }> {
    return requestJson(`/api/metadata/inspect?media_id=${encodeURIComponent(mediaId)}`);
  },

  async inspectUploadedMetadata(file: File): Promise<{
    filename: string;
    media_type: string;
    size_bytes: number;
    sha256: string;
    provenance: ProvenanceReport;
  }> {
    const form = new FormData();
    form.append('file', file);
    return requestJson('/api/metadata/inspect', { method: 'POST', body: form });
  },

  editMetadata(payload: {
    job_id?: string;
    media_id?: string;
    metadata: MetadataFieldsState;
    privacy: PrivacyOptionsState;
  }): Promise<{
    updated: boolean;
    privacy_result: { changed: boolean; c2pa_present: boolean; removed_categories: string[] };
    provenance: ProvenanceReport;
  }> {
    return requestJson('/api/metadata/edit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  },
};
