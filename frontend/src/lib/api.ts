import { z } from 'zod';
import {
  CleanResponseSchema,
  DeleteJobResponseSchema,
  ErrorResponseSchema,
  HealthResponseSchema,
  HistoryResponseSchema,
  InspectResponseSchema,
  JobDetailSchema,
  type ApiErrorBody,
  type CleanCategory,
  type CleanResponse,
  type HealthResponse,
  type HistoryResponse,
  type JobDetail,
  type VerdictType,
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

export interface HistoryQueryParams {
  search?: string;
  verdict?: VerdictType | '';
  date_from?: string;
  date_to?: string;
  sort_by?: 'created_at' | 'filename' | 'size' | 'verdict';
  sort_dir?: 'asc' | 'desc';
  page?: number;
  page_size?: number;
}

export function fetchHistory(params: HistoryQueryParams = {}): Promise<HistoryResponse> {
  const qs = new URLSearchParams();
  if (params.search) qs.set('search', params.search);
  if (params.verdict) qs.set('verdict', params.verdict);
  if (params.date_from) qs.set('date_from', params.date_from);
  if (params.date_to) qs.set('date_to', params.date_to);
  if (params.sort_by) qs.set('sort_by', params.sort_by);
  if (params.sort_dir) qs.set('sort_dir', params.sort_dir);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const query = qs.toString();
  return apiFetch(`/api/history${query ? `?${query}` : ''}`, HistoryResponseSchema);
}

export function deleteJob(jobId: string): Promise<{ deleted: boolean; id: string }> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}`, DeleteJobResponseSchema, {
    method: 'DELETE',
  });
}

export function cleanJobMetadata(
  jobId: string,
  remove: CleanCategory[],
): Promise<CleanResponse> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/clean`, CleanResponseSchema, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ remove }),
  });
}
