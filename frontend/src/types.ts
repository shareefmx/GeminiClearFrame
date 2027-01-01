export type PageId =
  | 'overview'
  | 'image-studio'
  | 'video-studio'
  | 'batch'
  | 'enhance'
  | 'metadata'
  | 'history'
  | 'settings'
  | 'about';

export type ThemeMode = 'dark' | 'light';
export type MediaType = 'image' | 'video';
export type JobMode = 'watermark' | 'edit' | 'watermark_and_edit';
export type JobStatus = 'queued' | 'running' | 'completed' | 'skipped' | 'failed' | 'cancelled';

export interface MediaInfo {
  width?: number;
  height?: number;
  format?: string;
  mode?: string;
  has_audio?: boolean;
  codec?: string;
  audio_codec?: string;
  audio_channels?: number;
  sample_rate?: string;
  bitrate_kbps?: number;
  fps?: number;
  duration?: number;
}

export interface DetectionResult {
  detected: boolean;
  marker_type: string;
  profile: string;
  confidence: number;
  threshold: number;
  region: [number, number, number, number] | null;
  region_str: string | null;
  spatial_score: number;
  gradient_score: number;
  evidence: string[];
  recommendation: string;
  inconclusive_reason: string | null;
}

export interface ProvenanceEvidenceItem {
  marker_type: string;
  status: string;
  evidence_source: string;
  confidence: number | null;
  field: string;
  value: string;
  explanation: string;
  recommendation: string;
}

export interface ProvenanceReport {
  exiftool_available: boolean;
  c2pa: {
    present: boolean;
    manifest_count: number;
    claim_generators: string[];
    assertions: string[];
    ai_tokens?: string[];
  };
  exif: Record<string, unknown>;
  xmp: Record<string, unknown>;
  xmp_namespaces: string[];
  iptc: Record<string, unknown>;
  other: Record<string, unknown>;
  all_tags: Record<string, unknown>;
  privacy_summary: {
    has_gps: boolean;
    has_camera_details: boolean;
    has_device_ids: boolean;
    has_personal: boolean;
    has_location: boolean;
    c2pa_present: boolean;
  };
  visible_detection: DetectionResult | null;
  evidence: ProvenanceEvidenceItem[];
  disclaimers: string[];
}

export interface StagedMedia {
  media_id: string;
  filename: string;
  media_type: MediaType;
  ext: string;
  size_bytes: number;
  sha256: string;
  info: MediaInfo;
  provenance: ProvenanceReport;
  created_at: string;
}

export interface JobEvent {
  seq: number;
  level: 'info' | 'warning' | 'error' | 'success';
  message: string;
  progress: number;
  created_at: string;
}

export interface JobRecord {
  id: string;
  filename: string;
  media_type: MediaType;
  ext: string;
  size_bytes: number;
  sha256: string;
  status: JobStatus;
  progress: number;
  options: Record<string, unknown>;
  mode?: JobMode;
  batch_id?: string | null;
  input_info?: MediaInfo;
  output_info?: MediaInfo;
  output_size_bytes?: number | null;
  duration_ms?: number | null;
  detection_evidence?: Record<string, unknown>;
  provenance_summary?: Record<string, unknown>;
  exit_code?: number | null;
  metadata_preserved: boolean;
  has_output: boolean;
  error_message?: string | null;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  events?: JobEvent[];
}

export interface DashboardStats {
  total: number;
  processed: number;
  succeeded: number;
  skipped: number;
  failed: number;
  cancelled: number;
  queued: number;
  running: number;
  active: number;
  images_count: number;
  videos_count: number;
  batches_count: number;
  storage_bytes: number;
  queue_paused: boolean;
}

export interface EngineStatus {
  installed: boolean;
  version: string | null;
  asset: string | null;
  sha256: string | null;
  executable: string | null;
  installed_at: string | null;
  supported: boolean;
  error?: string;
  platform: string;
}

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  author: string;
  homepage: string;
  data_dir: string;
  engines: Record<string, EngineStatus>;
  media_tools: {
    pillow?: { available: boolean; version: string };
    opencv?: { available: boolean; version: string | null };
    numpy?: { available: boolean; version: string | null };
    ffmpeg?: { available: boolean; path: string | null };
    ffprobe?: { available: boolean; path: string | null };
  };
  dashboard_stats: DashboardStats;
  csrf_token?: string;
}

export interface SystemInfoResponse {
  app: string;
  version: string;
  author: string;
  homepage: string;
  python_version: string;
  platform: string;
  os_release: string;
  sqlite_version: string;
  data_dir: string;
  jobs_dir: string;
  staged_dir: string;
  disk: { total_bytes: number; used_bytes: number; free_bytes: number };
  app_storage_bytes: number;
  engines: Record<string, EngineStatus>;
  tools: Record<string, { available: boolean; version?: string | null; path?: string | null }>;
  dashboard_stats: DashboardStats;
}

export interface EditOptionsState {
  resolution: 'original' | '480p' | '720p' | '1080p' | '2160p' | '1k' | '2k' | '4k';
  clarity_preset: 'off' | 'natural' | 'crisp' | 'ultra' | 'vivid' | 'custom';
  clarity: number;
  sharpness: number;
  contrast: number;
  brightness: number;
  saturation: number;
  exposure: number;
  denoise: 'off' | 'light' | 'medium';
  auto_tone: boolean;
  aspect_ratio: 'original' | '16:9' | '9:16' | '1:1' | '4:5' | '4:3' | '3:2';
  crop_x: number | null;
  crop_y: number | null;
  crop_w: number | null;
  crop_h: number | null;
  rotate: 0 | 90 | 180 | 270;
  flip_h: boolean;
  flip_v: boolean;
  trim_start: number | null;
  trim_end: number | null;
  speed: number;
  output_format: string;
  video_codec: 'auto' | 'h264' | 'hevc' | 'vp9' | 'copy';
  preserve_audio: boolean;
  image_quality: number;
  video_crf: number;
  video_preset: 'ultrafast' | 'veryfast' | 'fast' | 'medium' | 'slow';
}

export interface MetadataFieldsState {
  title: string;
  author: string;
  copyright: string;
  comment: string;
}

export interface PrivacyOptionsState {
  strip_gps: boolean;
  strip_device_ids: boolean;
  strip_camera_details: boolean;
  strip_personal: boolean;
  strip_location: boolean;
  strip_c2pa: boolean;
  confirm_c2pa_invalidation: boolean;
}

export interface BatchSummary {
  id: string;
  name: string;
  total_count: number;
  created_at: string;
  overall_progress: number;
  completed: number;
  failed: number;
  skipped: number;
  cancelled: number;
  active: number;
  jobs: JobRecord[];
}

export interface SettingsPayload {
  settings: {
    image: Record<string, unknown>;
    video: Record<string, unknown>;
    edit: Partial<EditOptionsState>;
    app: {
      theme: ThemeMode;
      default_resolution: EditOptionsState['resolution'];
      default_output_format: string;
      output_folder: string;
      image_quality: number;
      video_crf: number;
      ffmpeg_preset: EditOptionsState['video_preset'];
      image_concurrency: number;
      preserve_c2pa: boolean;
      strip_gps_by_default: boolean;
      auto_clean_temp: boolean;
    };
  };
  data_dir: string;
  jobs_dir: string;
  engines: Record<string, EngineStatus>;
  media_tools: HealthResponse['media_tools'];
}
