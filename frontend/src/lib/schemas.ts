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
