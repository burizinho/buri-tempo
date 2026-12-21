import type { PointId } from '../../config/index.ts';
import {
  DEFAULT_LOCAL_API_BASE_URL,
  DEFAULT_LOCAL_API_TIMEOUT_MS,
} from './client.ts';
import type {
  LocalApiErrorPayload,
  LocalApiRequestOptions,
  LocalApiResult,
} from './types.ts';

export type ArchiveSourceId =
  | 'reanalysis'
  | 'stitched_forecast'
  | 'fixed_lead_forecast'
  | 'single_run_forecast';

export type ArchiveProfileId =
  | 'piloto'
  | 'base-climatica'
  | 'previsoes'
  | 'rodadas';

export type ArchiveJobStatus =
  | 'planned'
  | 'queued'
  | 'running'
  | 'paused'
  | 'waiting_quota'
  | 'partial'
  | 'completed'
  | 'cancelled'
  | 'failed';

export type ArchiveCoverageStatusLabel =
  | 'completo'
  | 'parcial'
  | 'sem_dados'
  | 'nao_aplicavel';

export type ArchiveExportFormat = 'csv' | 'json';

export interface ArchiveSourceDescriptor {
  id: ArchiveSourceId;
  label: string;
  description: string;
  endpoint: string;
  models: string[];
  supportsLeads: boolean;
  supportsRun: boolean;
  defaultVariables: string[];
  attribution: string;
}

export interface ArchiveProfileDescriptor {
  id: ArchiveProfileId;
  label: string;
  description: string;
  nominalRequests: number;
}

export interface ArchiveCapability {
  id: string;
  source: ArchiveSourceId;
  model: string;
  variable: string;
  nominalLeadHours: number | null;
  status: string;
  verifiedFromUtc: string | null;
  verifiedToUtc: string | null;
  checkedAtUtc: string | null;
}

export interface ArchiveCatalogResponse {
  sources: ArchiveSourceDescriptor[];
  profiles: ArchiveProfileDescriptor[];
  capabilities: ArchiveCapability[];
  attributions: Array<Record<string, unknown>>;
}

export interface ArchivePlanInput {
  profile: ArchiveProfileId;
  points?: PointId[];
  source?: ArchiveSourceId;
  model?: string;
  startDate?: string;
  endDate?: string;
  runInitAtUtc?: string;
  leads?: number[];
  fields?: string[];
}

export interface ArchiveCreateJobInput extends ArchivePlanInput {
  idempotencyKey?: string;
  startImmediately?: boolean;
}

export interface ArchivePlanChunkItem {
  signature: string;
  source: ArchiveSourceId;
  model: string;
  pointId: PointId;
  startDate: string;
  endDate: string;
  runInitAtUtc: string | null;
  nominalLeadHours: number | null;
  fields: string[];
  alreadyCompleted: boolean;
}

export interface ArchivePlanPreviewResponse {
  planSignature: string;
  profile: ArchiveProfileId;
  points: PointId[];
  items: ArchivePlanChunkItem[];
  totalChunks: number;
  pendingChunks: number;
  reusedChunks: number;
  estimatedRequests: number;
  estimatedWeightedCost: number;
  freeBytes: number;
  minFreeBytes: number;
  budget: {
    dailyUsed: number;
    dailyLimit: number;
    reservedForCollector: number;
    availableForArchive: number;
  };
  warnings: string[];
}

export interface ArchiveChunk {
  id: string;
  signature: string;
  source: ArchiveSourceId;
  model: string;
  pointId: PointId;
  startDate: string;
  endDate: string;
  runInitAtUtc: string | null;
  nominalLeadHours: number | null;
  fields: string[];
  status: string;
  attempts: number;
  httpStatus: number | null;
  validCount: number;
  nullCount: number;
  invalidCount: number;
  errorType: string | null;
  errorMessage: string | null;
  nextRetryAtUtc: string | null;
}

export interface ArchiveJobProgress {
  totalChunks: number;
  completedChunks: number;
  failedChunks: number;
  pendingChunks: number;
  waitingQuotaChunks: number;
  validValues: number;
  nullValues: number;
  invalidValues: number;
  duplicateValues: number;
  revisedValues: number;
}

export interface ArchiveJob {
  id: string;
  idempotencyKey: string | null;
  planSignature: string;
  profile: ArchiveProfileId;
  status: ArchiveJobStatus;
  progress: ArchiveJobProgress;
  budget: {
    httpRequests: number;
    bytesRaw: number;
    bytesCompressed: number;
  };
  errorSummary: string | null;
  createdAtUtc: string;
  startedAtUtc: string | null;
  finishedAtUtc: string | null;
  chunks?: ArchiveChunk[];
}

export interface ArchiveJobMutationResponse {
  job: ArchiveJob;
  created?: boolean;
}

export interface ArchiveJobsListResponse {
  items: ArchiveJob[];
  totalCount: number;
}

export interface ArchiveCoverageGap {
  startUtc: string;
  endUtc: string;
  durationHours: number;
}

export interface ArchiveCoverageItem {
  seriesId: string;
  source: ArchiveSourceId;
  model: string;
  pointId: PointId;
  variable: string;
  unit: string;
  nominalLeadHours: number | null;
  runInitAtUtc: string | null;
  windowStartUtc: string;
  windowEndUtc: string;
  expectedHours: number;
  validUniqueHours: number;
  nullHours: number;
  missingAxisHours: number;
  invalidHours: number;
  duplicateCount: number;
  coveragePct: number | null;
  statusLabel: ArchiveCoverageStatusLabel;
  sameCellWarning: boolean;
  gaps: ArchiveCoverageGap[];
}

export interface ArchiveCoverageResponse {
  items: ArchiveCoverageItem[];
}

export interface ArchiveSeriesMeta {
  id: string;
  source: ArchiveSourceId;
  model: string;
  pointId: PointId;
  variable: string;
  unit: string;
  aggregation: string;
  nominalLeadHours: number | null;
  runInitAtUtc: string | null;
  returnedLat: number | null;
  returnedLon: number | null;
  elevationM: number | null;
  sameCellWarning: boolean;
  isRetrospective: true;
}

export interface ArchiveSeriesPoint {
  validAtUtc: string;
  intervalStartUtc: string | null;
  intervalEndUtc: string | null;
  value: number | null;
  quality: string;
  revision: number;
  payloadSha256: string | null;
  importedAtUtc: string;
}

export interface ArchiveSeriesResponse {
  series: ArchiveSeriesMeta;
  items: ArchiveSeriesPoint[];
  totalCount: number;
  limit: number;
  offset: number;
}

export interface ArchiveSummaryBucket {
  bucket: string;
  expectedHours: number;
  validUniqueHours: number;
  coveragePct: number | null;
  isPartial: boolean;
  sum: number | null;
  min: number | null;
  mean: number | null;
  max: number | null;
  label: string;
}

export interface ArchiveSummaryResponse {
  pointId: PointId;
  source: ArchiveSourceId;
  model: string;
  variable: string;
  unit: string;
  group: 'daily' | 'monthly';
  timezone: 'America/Sao_Paulo' | 'UTC';
  items: ArchiveSummaryBucket[];
}

export interface ArchiveCoverageParams {
  point?: PointId;
  source?: ArchiveSourceId;
  model?: string;
  from?: string;
  to?: string;
}

export interface ArchiveSeriesParams {
  point: PointId;
  source: ArchiveSourceId;
  model: string;
  variable: string;
  from?: string;
  to?: string;
  leadHours?: number | null;
  run?: string | null;
  limit?: number;
  offset?: number;
}

export interface ArchiveSummaryParams {
  point: PointId;
  source: ArchiveSourceId;
  model: string;
  variable: string;
  from?: string;
  to?: string;
  group?: 'daily' | 'monthly';
  timezone?: 'America/Sao_Paulo' | 'UTC';
}

export interface ArchiveExportParams {
  format: ArchiveExportFormat;
  jobId?: string;
  point?: PointId;
  source?: ArchiveSourceId;
  model?: string;
  variable?: string;
  from?: string;
  to?: string;
}

export interface ArchiveExportResult {
  filename: string;
  contentType: string;
  text: string;
  blob: Blob | null;
}

function resolveBaseUrl(override?: string): string {
  const fromEnv =
    typeof import.meta !== 'undefined' &&
    import.meta.env &&
    typeof import.meta.env.VITE_LOCAL_API_BASE_URL === 'string'
      ? import.meta.env.VITE_LOCAL_API_BASE_URL
      : '';
  const raw = (override ?? fromEnv) || DEFAULT_LOCAL_API_BASE_URL;
  return raw.replace(/\/+$/, '');
}

function createAbortError(message = 'Requisição cancelada.'): Error {
  if (typeof DOMException !== 'undefined') {
    return new DOMException(message, 'AbortError');
  }
  const err = new Error(message);
  err.name = 'AbortError';
  return err;
}

function parseErrorPayload(raw: unknown, status: number): LocalApiErrorPayload {
  if (typeof raw === 'object' && raw !== null && 'error' in raw) {
    const errObj = (raw as { error?: unknown }).error;
    if (
      typeof errObj === 'object' &&
      errObj !== null &&
      typeof (errObj as { code?: unknown }).code === 'string' &&
      typeof (errObj as { message?: unknown }).message === 'string'
    ) {
      return {
        code: (errObj as { code: string }).code,
        message: (errObj as { message: string }).message,
      };
    }
  }
  return {
    code: `HTTP_${status}`,
    message: `API local respondeu com status ${status}.`,
  };
}

async function requestArchiveJson<T>(
  path: string,
  init: {
    method?: 'GET' | 'POST';
    body?: unknown;
    headers?: Record<string, string>;
  } = {},
  options: LocalApiRequestOptions = {},
): Promise<LocalApiResult<T>> {
  const fetchFn = options.fetchFn ?? fetch.bind(globalThis);
  const timeoutMs = options.timeoutMs ?? DEFAULT_LOCAL_API_TIMEOUT_MS;
  const baseUrl = resolveBaseUrl(options.baseUrl);
  const url = `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`;

  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => {
    controller.abort(options.signal?.reason ?? createAbortError());
  };
  if (options.signal?.aborted) {
    throw createAbortError();
  }
  options.signal?.addEventListener('abort', onExternalAbort, { once: true });

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort(createAbortError('Tempo limite ao consultar o arquivo local.'));
  }, timeoutMs);

  try {
    const method = init.method ?? 'GET';
    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...init.headers,
    };
    const fetchInit: RequestInit = {
      method,
      headers,
      signal: controller.signal,
    };
    if (init.body !== undefined) {
      headers['Content-Type'] = 'application/json';
      fetchInit.body = JSON.stringify(init.body);
    }

    const response = await fetchFn(url, fetchInit);

    if (!response.ok) {
      let body: unknown = null;
      try {
        body = await response.json();
      } catch {
        // resposta não JSON (ex.: erro de proxy)
      }
      const unavailable =
        response.status === 502 || response.status === 503 || response.status === 504;
      return {
        ok: false,
        error: parseErrorPayload(body, response.status),
        unavailable,
        status: response.status,
      };
    }

    const contentType = response.headers.get('content-type') ?? '';
    if (!contentType.includes('application/json')) {
      return {
        ok: false,
        error: {
          code: 'INVALID_CONTENT_TYPE',
          message: 'API local indisponível ou retornou resposta não JSON.',
        },
        unavailable: true,
        status: response.status,
      };
    }

    const data = (await response.json()) as T;
    return { ok: true, data, status: response.status };
  } catch (err) {
    if (options.signal?.aborted) {
      throw createAbortError();
    }
    return {
      ok: false,
      error: {
        code: timedOut ? 'LOCAL_API_TIMEOUT' : 'LOCAL_API_UNAVAILABLE',
        message: timedOut
          ? 'Tempo esgotado ao conectar ao arquivo local.'
          : err instanceof Error
            ? `API local indisponível (${err.message}).`
            : 'API local indisponível.',
      },
      unavailable: true,
      status: null,
    };
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener('abort', onExternalAbort);
  }
}

export function fetchArchiveCatalog(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveCatalogResponse>> {
  return requestArchiveJson<ArchiveCatalogResponse>('/archive/catalog', {}, options);
}

export function previewArchivePlan(
  plan: ArchivePlanInput,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchivePlanPreviewResponse>> {
  return requestArchiveJson<ArchivePlanPreviewResponse>(
    '/archive/plans/preview',
    { method: 'POST', body: plan },
    options,
  );
}

export function createArchiveJob(
  input: ArchiveCreateJobInput,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveJobMutationResponse>> {
  const headers: Record<string, string> = {};
  if (input.idempotencyKey) {
    headers['Idempotency-Key'] = input.idempotencyKey;
  }
  return requestArchiveJson<ArchiveJobMutationResponse>(
    '/archive/jobs',
    { method: 'POST', body: input, headers },
    options,
  );
}

export function fetchArchiveJobs(
  params: { limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveJobsListResponse>> {
  const qs = new URLSearchParams();
  if (typeof params.limit === 'number') {
    qs.set('limit', String(params.limit));
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestArchiveJson<ArchiveJobsListResponse>(
    `/archive/jobs${suffix}`,
    {},
    options,
  );
}

export function fetchArchiveJobDetail(
  jobId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveJob>> {
  return requestArchiveJson<ArchiveJob>(
    `/archive/jobs/${encodeURIComponent(jobId)}`,
    {},
    options,
  );
}

export function pauseArchiveJob(
  jobId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveJobMutationResponse>> {
  return requestArchiveJson<ArchiveJobMutationResponse>(
    `/archive/jobs/${encodeURIComponent(jobId)}/pause`,
    { method: 'POST', body: {} },
    options,
  );
}

export function resumeArchiveJob(
  jobId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveJobMutationResponse>> {
  return requestArchiveJson<ArchiveJobMutationResponse>(
    `/archive/jobs/${encodeURIComponent(jobId)}/resume`,
    { method: 'POST', body: {} },
    options,
  );
}

export function cancelArchiveJob(
  jobId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveJobMutationResponse>> {
  return requestArchiveJson<ArchiveJobMutationResponse>(
    `/archive/jobs/${encodeURIComponent(jobId)}/cancel`,
    { method: 'POST', body: {} },
    options,
  );
}

export function fetchArchiveCoverage(
  params: ArchiveCoverageParams = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveCoverageResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (params.source) qs.set('source', params.source);
  if (params.model) qs.set('model', params.model);
  if (params.from) qs.set('from', params.from);
  if (params.to) qs.set('to', params.to);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestArchiveJson<ArchiveCoverageResponse>(
    `/archive/coverage${suffix}`,
    {},
    options,
  );
}

export function fetchArchiveSeries(
  params: ArchiveSeriesParams,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveSeriesResponse>> {
  const qs = new URLSearchParams({
    point: params.point,
    source: params.source,
    model: params.model,
    variable: params.variable,
  });
  if (params.from) qs.set('from', params.from);
  if (params.to) qs.set('to', params.to);
  if (params.leadHours !== undefined && params.leadHours !== null) {
    qs.set('lead_hours', String(params.leadHours));
  }
  if (params.run) qs.set('run', params.run);
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  if (typeof params.offset === 'number') qs.set('offset', String(params.offset));
  return requestArchiveJson<ArchiveSeriesResponse>(
    `/archive/series?${qs.toString()}`,
    {},
    options,
  );
}

export function fetchArchiveSummary(
  params: ArchiveSummaryParams,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ArchiveSummaryResponse>> {
  const qs = new URLSearchParams({
    point: params.point,
    source: params.source,
    model: params.model,
    variable: params.variable,
  });
  if (params.from) qs.set('from', params.from);
  if (params.to) qs.set('to', params.to);
  if (params.group) qs.set('group', params.group);
  if (params.timezone) qs.set('timezone', params.timezone);
  return requestArchiveJson<ArchiveSummaryResponse>(
    `/archive/summary?${qs.toString()}`,
    {},
    options,
  );
}

export function buildArchiveExportUrl(
  params: ArchiveExportParams,
  baseUrlOverride?: string,
): string {
  const baseUrl = resolveBaseUrl(baseUrlOverride);
  const qs = new URLSearchParams({ format: params.format });
  if (params.jobId) qs.set('job_id', params.jobId);
  if (params.point) qs.set('point', params.point);
  if (params.source) qs.set('source', params.source);
  if (params.model) qs.set('model', params.model);
  if (params.variable) qs.set('variable', params.variable);
  if (params.from) qs.set('from', params.from);
  if (params.to) qs.set('to', params.to);
  return `${baseUrl}/archive/export?${qs.toString()}`;
}

function defaultExportFilename(params: ArchiveExportParams): string {
  const parts = ['buri-tempo_arquivo'];
  if (params.point) parts.push(params.point);
  if (params.source) parts.push(params.source);
  if (params.jobId) parts.push(params.jobId.slice(0, 12));
  return `${parts.join('_')}.${params.format}`;
}

function parseFilenameFromHeader(header: string | null): string | null {
  if (!header) return null;
  const utfMatch = header.match(/filename\*=UTF-8''([^;]+)/i);
  if (utfMatch?.[1]) {
    try {
      return decodeURIComponent(utfMatch[1]);
    } catch {
      return utfMatch[1];
    }
  }
  const plainMatch = header.match(/filename="?([^";]+)"?/i);
  return plainMatch?.[1] ?? null;
}

export async function fetchArchiveExport(
  params: ArchiveExportParams,
  options: LocalApiRequestOptions = {},
): Promise<LocalApiResult<ArchiveExportResult>> {
  const fetchFn = options.fetchFn ?? fetch.bind(globalThis);
  const timeoutMs = options.timeoutMs ?? 15_000;
  const url = buildArchiveExportUrl(params, options.baseUrl);

  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => {
    controller.abort(options.signal?.reason ?? createAbortError());
  };
  if (options.signal?.aborted) {
    throw createAbortError();
  }
  options.signal?.addEventListener('abort', onExternalAbort, { once: true });

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort(createAbortError('Tempo limite ao exportar arquivo local.'));
  }, timeoutMs);

  try {
    const response = await fetchFn(url, {
      method: 'GET',
      headers: {
        Accept: params.format === 'csv' ? 'text/csv, text/plain' : 'application/json',
      },
      signal: controller.signal,
    });

    if (!response.ok) {
      let body: unknown = null;
      try {
        body = await response.json();
      } catch {
        // resposta não JSON
      }
      const unavailable =
        response.status === 502 || response.status === 503 || response.status === 504;
      return {
        ok: false,
        error: parseErrorPayload(body, response.status),
        unavailable,
        status: response.status,
      };
    }

    const contentType =
      response.headers.get('content-type') ??
      (params.format === 'csv'
        ? 'text/csv; charset=utf-8'
        : 'application/json; charset=utf-8');
    const text = await response.text();
    const filename =
      parseFilenameFromHeader(response.headers.get('content-disposition')) ??
      defaultExportFilename(params);
    const blob =
      typeof Blob !== 'undefined' ? new Blob([text], { type: contentType }) : null;

    return {
      ok: true,
      data: { filename, contentType, text, blob },
      status: response.status,
    };
  } catch (err) {
    if (options.signal?.aborted) {
      throw createAbortError();
    }
    return {
      ok: false,
      error: {
        code: timedOut ? 'LOCAL_API_TIMEOUT' : 'LOCAL_API_UNAVAILABLE',
        message: timedOut
          ? 'Tempo esgotado ao exportar dados do arquivo.'
          : err instanceof Error
            ? `API local indisponível (${err.message}).`
            : 'API local indisponível.',
      },
      unavailable: true,
      status: null,
    };
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener('abort', onExternalAbort);
  }
}

export async function downloadArchiveExport(
  params: ArchiveExportParams,
  options: LocalApiRequestOptions = {},
): Promise<LocalApiResult<ArchiveExportResult>> {
  const result = await fetchArchiveExport(params, options);
  if (
    result.ok &&
    result.data.blob &&
    typeof document !== 'undefined' &&
    typeof URL.createObjectURL === 'function'
  ) {
    const objectUrl = URL.createObjectURL(result.data.blob);
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = result.data.filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(objectUrl);
  }
  return result;
}
