import { z } from 'zod';
import {
  ErrorResponseSchema,
  HealthResponseSchema,
  InspectResponseSchema,
  JobDetailSchema,
  type ApiErrorBody,
  type HealthResponse,
  type JobDetail,
} from './schemas';

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly hint: string;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = body.code;
    this.hint = body.hint;
  }
}

export async function apiFetch<T>(
  path: string,
  schema: z.ZodType<T, z.ZodTypeDef, unknown>,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(path, init);
  const text = await response.text();
  let json: unknown = null;
  if (text) {
    try {
      json = JSON.parse(text);
    } catch {
      throw new ApiClientError(response.status, {
        code: 'INVALID_RESPONSE',
        message: 'Server returned non-JSON response.',
        hint: 'Check that the backend API is running and reachable.',
      });
    }
  }

  if (!response.ok) {
    const parsedErr = ErrorResponseSchema.safeParse(json);
    if (parsedErr.success) {
      throw new ApiClientError(response.status, parsedErr.data);
    }
    throw new ApiClientError(response.status, {
      code: `HTTP_${response.status}`,
      message: response.statusText || 'Request failed.',
      hint: 'Verify the server logs and try again.',
    });
  }

  return schema.parse(json);
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiFetch('/api/health', HealthResponseSchema);
}

export async function uploadMedia(file: File): Promise<{ jobId: string }> {
  const form = new FormData();
  form.append('file', file);
  return apiFetch('/api/inspect', InspectResponseSchema, {
    method: 'POST',
    body: form,
  });
}

export function fetchJob(jobId: string): Promise<JobDetail> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}`, JobDetailSchema);
}
