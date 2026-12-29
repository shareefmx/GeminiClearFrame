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
  has_output: z.boolean(),
  error_message: z.string().nullable().optional(),
});

export type JobDetail = z.infer<typeof JobDetailSchema>;
