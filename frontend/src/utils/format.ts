import type { JobStatus, MediaInfo } from '../types';

export function formatBytes(bytes?: number | null): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function formatDurationMs(ms?: number | null): string {
  if (!ms || !Number.isFinite(ms)) return '—';
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export function formatDimensions(info?: MediaInfo | null): string {
  if (!info || !info.width || !info.height) return '—';
  return `${info.width} × ${info.height}`;
}

export function formatStatusLabel(status: JobStatus): string {
  switch (status) {
    case 'queued':
      return 'Queued';
    case 'running':
      return 'Processing';
    case 'completed':
      return 'Completed';
    case 'skipped':
      return 'Skipped';
    case 'failed':
      return 'Failed';
    case 'cancelled':
      return 'Cancelled';
    default:
      return status;
  }
}

export function formatModeLabel(mode?: string): string {
  switch (mode) {
    case 'watermark':
      return 'Watermark';
    case 'watermark_and_edit':
      return 'Clean + Enhance';
    case 'edit':
      return 'Enhance Only';
    default:
      return mode || 'Watermark';
  }
}

export function inferMediaTypeFromName(filename: string): 'image' | 'video' | null {
  const dot = filename.lastIndexOf('.');
  const ext = dot >= 0 ? filename.slice(dot).toLowerCase() : '';
  if (['.jpg', '.jpeg', '.png', '.webp', '.bmp'].includes(ext)) return 'image';
  if (['.mp4', '.mov', '.mkv'].includes(ext)) return 'video';
  return null;
}

export function computeTargetDimensions(
  w: number,
  h: number,
  preset: string,
  ensureEven = false,
): [number, number] {
  const shortMap: Record<string, number> = {
    '480p': 480,
    '720p': 720,
    '1080p': 1080,
    '2160p': 2160,
  };
  const longMap: Record<string, number> = {
    '1k': 1024,
    '2k': 2048,
    '4k': 4096,
  };
  let nw = w;
  let nh = h;
  const key = preset.toLowerCase();
  if (key in longMap) {
    const t = longMap[key];
    if (w >= h) {
      nw = t;
      nh = Math.max(2, Math.round(h * (t / w)));
    } else {
      nh = t;
      nw = Math.max(2, Math.round(w * (t / h)));
    }
  } else if (key in shortMap) {
    const t = shortMap[key];
    if (w >= h) {
      nh = t;
      nw = Math.max(2, Math.round(w * (t / h)));
    } else {
      nw = t;
      nh = Math.max(2, Math.round(h * (t / w)));
    }
  }
  if (ensureEven) {
    nw = Math.max(2, Math.ceil(nw / 2) * 2);
    nh = Math.max(2, Math.ceil(nh / 2) * 2);
  }
  return [nw, nh];
}
