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

export type VerificationSourceId =
  | 'prospective_live'
  | 'fixed_lead_forecast'
  | 'single_run_forecast'
  | 'stitched_forecast';

export type VerificationStatus = 'ok' | 'amostra_insuficiente';

export type VerificationContingency = 'H' | 'F' | 'M' | 'C';

export type VerificationExportFormat = 'csv' | 'json';

export interface VerificationRunInput {
  pointId: PointId;
  source: VerificationSourceId;
  stationId?: string;
  variable?: string;
  thresholdMm?: number;
  minSampleSize?: number;
  leadHours?: number;
  cutoffUtc?: string;
  fromDate?: string;
  toDate?: string;
  label?: string;
}

export interface VerificationRun {
  id: string;
  pointId: PointId;
  stationId: string | null;
  source: VerificationSourceId;
  variable: string;
  thresholdMm: number;
  minSampleSize: number;
  leadHours: number | null;
  cutoffUtc: string | null;
  fromDate: string | null;
  toDate: string | null;
  status: VerificationStatus;
  pairCount: number;
  createdAtUtc: string;
  label: string | null;
}

export interface VerificationRunMutationResponse {
  run: VerificationRun;
}

export interface VerificationRunsListResponse {
  items: VerificationRun[];
  totalCount: number;
}

export interface VerificationMetricItem {
  model: string;
  sampleCount: number;
  status: VerificationStatus;
  mae: number | null;
  rmse: number | null;
  /** Viés = previsto - observado */
  bias: number | null;
  absErrorP90: number | null;
  /** Brier sempre na escala 0–1 (probabilidade % / 100) */
  brier: number | null;
  hits: number;
  falseAlarms: number;
  misses: number;
  correctNegatives: number;
  pod: number | null;
  far: number | null;
  csi: number | null;
}

export interface VerificationMetricsResponse {
  runId: string;
  pointId: PointId;
  variable: string;
  status: VerificationStatus;
  thresholdMm: number;
  minSampleSize: number;
  items: VerificationMetricItem[];
}

export interface VerificationPairItem {
  id: string;
  pointId: PointId;
  stationId: string | null;
  source: VerificationSourceId;
  model: string;
  variable: string;
  validAtUtc: string;
  forecastAvailableAtUtc: string;
  forecastValue: number | null;
  observedValue: number;
  error: number | null;
  absError: number | null;
  contingency: VerificationContingency | null;
  observedQuality: string;
  leadHours: number | null;
}

export interface VerificationPairsResponse {
  runId: string;
  items: VerificationPairItem[];
  totalCount: number;
  limit: number;
  offset: number;
}

export interface VerificationRankingItem {
  rank: number;
  model: string;
  sampleCount: number;
  mae: number | null;
  rmse: number | null;
  csi: number | null;
  brier: number | null;
}

export interface VerificationRankingResponse {
  runId: string;
  pointId: PointId;
  variable: string;
  status: VerificationStatus;
  minSampleSize: number;
  rankingAllowed: boolean;
  note: string;
  items: VerificationRankingItem[];
}

export interface VerificationMetricsParams {
  runId: string;
  point?: PointId;
  variable?: string;
}

export interface VerificationPairsParams {
  runId: string;
  point?: PointId;
  model?: string;
  limit?: number;
  offset?: number;
}

export interface VerificationExportParams {
  runId: string;
  format: VerificationExportFormat;
}

export interface VerificationExportResult {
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

async function requestVerificationJson<T>(
  path: string,
  init: {
    method?: 'GET' | 'POST';
    body?: unknown;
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
    controller.abort(createAbortError('Tempo limite ao consultar verificação local.'));
  }, timeoutMs);

  try {
    const method = init.method ?? 'GET';
    const headers: Record<string, string> = {
      Accept: 'application/json',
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
          ? 'Tempo esgotado ao conectar à API de verificação.'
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

export function createVerificationRun(
  input: VerificationRunInput,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<VerificationRunMutationResponse>> {
  return requestVerificationJson<VerificationRunMutationResponse>(
    '/verification/runs',
    { method: 'POST', body: input },
    options,
  );
}

export function fetchVerificationRuns(
  params: { limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<VerificationRunsListResponse>> {
  const qs = new URLSearchParams();
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestVerificationJson<VerificationRunsListResponse>(
    `/verification/runs${suffix}`,
    {},
    options,
  );
}

export function fetchVerificationRunDetail(
  runId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<VerificationRun>> {
  return requestVerificationJson<VerificationRun>(
    `/verification/runs/${encodeURIComponent(runId)}`,
    {},
    options,
  );
}

export function fetchVerificationMetrics(
  params: VerificationMetricsParams,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<VerificationMetricsResponse>> {
  const qs = new URLSearchParams({ run_id: params.runId });
  if (params.point) qs.set('point', params.point);
  if (params.variable) qs.set('variable', params.variable);
  return requestVerificationJson<VerificationMetricsResponse>(
    `/verification/metrics?${qs.toString()}`,
    {},
    options,
  );
}

export function fetchVerificationPairs(
  params: VerificationPairsParams,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<VerificationPairsResponse>> {
  const qs = new URLSearchParams({ run_id: params.runId });
  if (params.point) qs.set('point', params.point);
  if (params.model) qs.set('model', params.model);
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  if (typeof params.offset === 'number') qs.set('offset', String(params.offset));
  return requestVerificationJson<VerificationPairsResponse>(
    `/verification/pairs?${qs.toString()}`,
    {},
    options,
  );
}

export function fetchVerificationRanking(
  params: VerificationMetricsParams,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<VerificationRankingResponse>> {
  const qs = new URLSearchParams({ run_id: params.runId });
  if (params.point) qs.set('point', params.point);
  if (params.variable) qs.set('variable', params.variable);
  return requestVerificationJson<VerificationRankingResponse>(
    `/verification/ranking?${qs.toString()}`,
    {},
    options,
  );
}

export function buildVerificationExportUrl(
  params: VerificationExportParams,
  baseUrlOverride?: string,
): string {
  const baseUrl = resolveBaseUrl(baseUrlOverride);
  const qs = new URLSearchParams({
    run_id: params.runId,
    format: params.format,
  });
  return `${baseUrl}/verification/export?${qs.toString()}`;
}

export async function fetchVerificationExport(
  params: VerificationExportParams,
  options: LocalApiRequestOptions = {},
): Promise<LocalApiResult<VerificationExportResult>> {
  const fetchFn = options.fetchFn ?? fetch.bind(globalThis);
  const timeoutMs = options.timeoutMs ?? 15_000;
  const url = buildVerificationExportUrl(params, options.baseUrl);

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
    controller.abort(createAbortError('Tempo limite ao exportar verificação.'));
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
    const filename = `buri-tempo_verificacao_${params.runId.slice(0, 12)}.${params.format}`;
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
          ? 'Tempo esgotado ao exportar verificação.'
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

export async function downloadVerificationExport(
  params: VerificationExportParams,
  options: LocalApiRequestOptions = {},
): Promise<LocalApiResult<VerificationExportResult>> {
  const result = await fetchVerificationExport(params, options);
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
