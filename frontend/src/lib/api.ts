import { z } from 'zod';
import {
  BatchSummarySchema,
  CleanResponseSchema,
  DeleteJobResponseSchema,
  ErrorResponseSchema,
  HealthResponseSchema,
  HistoryResponseSchema,
  InspectResponseSchema,
  JobDetailSchema,
  LogsResponseSchema,
  PrivacyPreviewResponseSchema,
  type ApiErrorBody,
  type BatchSummary,
  type CleanCategory,
  type CleanResponse,
  type HealthResponse,
  type HistoryResponse,
  type JobDetail,
  type LogsResponse,
  type PrivacyPreviewResponse,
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
  schema: z.ZodType<T>,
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

export async function uploadMedia(
  file: File,
  operation = 'inspect',
): Promise<{ jobId: string }> {
  const form = new FormData();
  form.append('file', file);
  form.append('operation', operation);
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

export function deleteJob(
  jobId: string,
  deleteFiles = true,
): Promise<{ deleted: boolean; id: string; files_deleted: boolean }> {
  return apiFetch(
    `/api/jobs/${encodeURIComponent(jobId)}?delete_files=${deleteFiles}`,
    DeleteJobResponseSchema,
    { method: 'DELETE' },
  );
}

export function fetchPrivacyPreview(jobId: string): Promise<PrivacyPreviewResponse> {
  return apiFetch(
    `/api/jobs/${encodeURIComponent(jobId)}/privacy-preview`,
    PrivacyPreviewResponseSchema,
  );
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

export function createBatch(files: File[], name = 'Media Batch'): Promise<BatchSummary> {
  const form = new FormData();
  form.append('name', name);
  for (const file of files) {
    form.append('files', file);
  }
  return apiFetch('/api/batches', BatchSummarySchema, {
    method: 'POST',
    body: form,
  });
}

export function fetchBatches(): Promise<BatchSummary[]> {
  return apiFetch('/api/batches', z.array(BatchSummarySchema));
}

export function batchAction(
  batchId: string,
  action: 'pause' | 'resume' | 'cancel' | 'retry',
): Promise<BatchSummary> {
  return apiFetch(
    `/api/batches/${encodeURIComponent(batchId)}/${action}`,
    BatchSummarySchema,
    { method: 'POST' },
  );
}

export interface LogsQueryParams {
  severity?: string;
  search?: string;
  job_id?: string;
  date_from?: string;
  date_to?: string;
  limit?: number;
}

export function fetchLogs(params: LogsQueryParams = {}): Promise<LogsResponse> {
  const qs = new URLSearchParams();
  if (params.severity) qs.set('severity', params.severity);
  if (params.search) qs.set('search', params.search);
  if (params.job_id) qs.set('job_id', params.job_id);
  if (params.date_from) qs.set('date_from', params.date_from);
  if (params.date_to) qs.set('date_to', params.date_to);
  if (params.limit) qs.set('limit', String(params.limit));
  const query = qs.toString();
  return apiFetch(`/api/logs${query ? `?${query}` : ''}`, LogsResponseSchema);
}
