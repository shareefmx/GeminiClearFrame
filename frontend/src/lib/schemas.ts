import { z } from 'zod';

export const ErrorResponseSchema = z.object({
  code: z.string(),
  message: z.string(),
  hint: z.string(),
});

export type ApiErrorBody = z.infer<typeof ErrorResponseSchema>;

export const ToolStatusSchema = z.object({
  available: z.boolean(),
  version: z.string().nullable().optional(),
  detail: z.string().nullable().optional(),
});

export const StorageStatusSchema = z.object({
  ready: z.boolean(),
  uploads_bytes: z.number(),
  outputs_bytes: z.number(),
  retained_hours: z.number(),
});

export const HealthResponseSchema = z.object({
  status: z.enum(['ok', 'degraded']),
  app: z.string(),
  subtitle: z.string(),
  version: z.string(),
  c2pa: ToolStatusSchema,
  exiftool: ToolStatusSchema,
  ffprobe: ToolStatusSchema,
  storage: StorageStatusSchema,
});

export type HealthResponse = z.infer<typeof HealthResponseSchema>;

export const VerdictSchema = z.enum([
  'could_not_verify',
  'ai_generated',
  'ai_edited',
  'likely_ai_generated',
  'no_markers_found',
]);

export type VerdictType = z.infer<typeof VerdictSchema>;

export const EvidenceItemSchema = z.object({
  source: z.enum([
    'c2pa',
    'iptc',
    'xmp',
    'exif',
    'png',
    'video',
    'visible_watermark',
  ]),
  field: z.string(),
  value: z.string(),
  strength: z.enum(['signed', 'unsigned']),
});

export type EvidenceItem = z.infer<typeof EvidenceItemSchema>;

export const EventItemSchema = z.object({
  seq: z.number(),
  time: z.string(),
  level: z.enum(['info', 'success', 'warning', 'error']),
  step: z.string(),
  message: z.string(),
  progress: z.number(),
});

export type EventItem = z.infer<typeof EventItemSchema>;

export const InspectResponseSchema = z.object({
  jobId: z.string(),
});

export const WatermarkBoxSchema = z.object({
  x: z.number(),
  y: z.number(),
  width: z.number(),
  height: z.number(),
  image_width: z.number(),
  image_height: z.number(),
  frame_index: z.number().nullable().optional(),
});

export const WatermarkSummarySchema = z.object({
  detected: z.boolean(),
  kind: z.enum(['gemini_watermark', 'veo_watermark']).nullable().optional(),
  confidence: z.number(),
  frames_sampled: z.number(),
  box: WatermarkBoxSchema.nullable().optional(),
});

export type WatermarkSummary = z.infer<typeof WatermarkSummarySchema>;

export const C2paSummarySchema = z.object({
  manifest_present: z.boolean(),
  manifest_valid: z.boolean(),
  signature_trusted: z.boolean(),
  validation_state: z.string().nullable().optional(),
  issuer: z.string().nullable().optional(),
  common_name: z.string().nullable().optional(),
  claim_generator: z.string().nullable().optional(),
  signing_time: z.string().nullable().optional(),
  failure_reasons: z.array(z.string()).default([]),
  untrusted_signing_credential: z.boolean().default(false),
});

export type C2paSummary = z.infer<typeof C2paSummarySchema>;

export const JobDetailSchema = z.object({
  id: z.string(),
  filename: z.string(),
  mime: z.string(),
  size: z.number(),
  sha256: z.string(),
  status: z.enum(['queued', 'running', 'completed', 'failed']),
  verdict: VerdictSchema.nullable().optional(),
  explanation: z.string().nullable().optional(),
  created_at: z.string(),
  evidence: z.array(EvidenceItemSchema),
  events: z.array(EventItemSchema),
  c2pa: C2paSummarySchema.nullable().optional(),
  metadata: z.record(z.string(), z.unknown()).default({}),
  watermark: WatermarkSummarySchema.nullable().optional(),
  has_output: z.boolean(),
  error_message: z.string().nullable().optional(),
});

export type JobDetail = z.infer<typeof JobDetailSchema>;

export const HistoryItemSchema = z.object({
  id: z.string(),
  filename: z.string(),
  mime: z.string(),
  size: z.number(),
  sha256: z.string(),
  status: z.enum(['queued', 'running', 'completed', 'failed']),
  verdict: VerdictSchema.nullable().optional(),
  created_at: z.string(),
  has_output: z.boolean(),
});

export type HistoryItem = z.infer<typeof HistoryItemSchema>;

export const HistoryStatsSchema = z.object({
  total_inspected: z.number(),
  ai_generated: z.number(),
  ai_edited: z.number(),
  likely_ai_generated: z.number(),
  could_not_verify: z.number(),
  no_markers_found: z.number(),
});

export const RecentActivitySchema = z.object({
  job_id: z.string(),
  filename: z.string(),
  level: z.enum(['info', 'success', 'warning', 'error']),
  step: z.string(),
  message: z.string(),
  created_at: z.string(),
});

export const HistoryResponseSchema = z.object({
  items: z.array(HistoryItemSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
  stats: HistoryStatsSchema,
  recent_activity: z.array(RecentActivitySchema).default([]),
});

export type HistoryResponse = z.infer<typeof HistoryResponseSchema>;

export const DeleteJobResponseSchema = z.object({
  deleted: z.boolean(),
  id: z.string(),
});

export type CleanCategory = 'gps' | 'serial' | 'owner';

export const TagDiffItemSchema = z.object({
  tag: z.string(),
  before: z.string().nullable().optional(),
  after: z.string().nullable().optional(),
  status: z.enum(['removed', 'preserved']),
});

export type TagDiffItem = z.infer<typeof TagDiffItemSchema>;

export const CleanResponseSchema = z.object({
  job_id: z.string(),
  original_sha256: z.string(),
  output_sha256: z.string(),
  removed_tags: z.array(z.string()),
  preserved_evidence_count: z.number(),
  diff: z.array(TagDiffItemSchema),
  download_url: z.string(),
});

export type CleanResponse = z.infer<typeof CleanResponseSchema>;
