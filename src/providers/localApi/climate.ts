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

export type ClimateSourceId = 'ecmwf-ec46' | 'ecmwf-seas5' | 'era5-baseline';
export type ClimateHorizon = 'weekly' | 'monthly' | 'seasonal';

export interface ClimateSourceItem {
  id: ClimateSourceId;
  name: string;
  horizon: string;
  status: string;
  attribution: string;
}

export interface ClimateSourcesResponse {
  items: ClimateSourceItem[];
}

export interface ClimateStatusResponse {
  pointId: PointId;
  state: 'sem_dados' | 'ok';
  sourcesCount: number;
  outlooksCount: number;
  bulletinsCount: number;
  note: string;
}

export interface ClimateTerciles {
  below: number;
  near: number;
  above: number;
}

export interface ClimateOutlookItem {
  id: string;
  sourceId: ClimateSourceId;
  variable: string;
  horizon: ClimateHorizon;
  periodLabel: string;
  anomalyValue: number | null;
  anomalyUnit: string;
  anomalyPct: number | null;
  terciles: ClimateTerciles;
  editorialLabel: string;
  note: string;
}

export interface ClimateOutlooksResponse {
  pointId: PointId;
  horizon: ClimateHorizon | null;
  items: ClimateOutlookItem[];
}

export interface ClimateBaselineResponse {
  pointId: PointId;
  period: string;
  origin: string;
  items: Array<Record<string, unknown>>;
  note: string;
}

export interface ClimateVerificationResponse {
  pointId: PointId;
  status: 'amostra_insuficiente' | 'ok';
  rps: number | null;
  rpss: number | null;
  note: string;
}

export interface ClimateBulletinItem {
  id: string;
  pointId: PointId;
  title: string;
  summary: string;
  createdAtUtc: string;
}

export interface ClimateBulletinsResponse {
  pointId: PointId;
  category: string;
  items: ClimateBulletinItem[];
}

function resolveBaseUrl(override?: string): string {
  const fromEnv =
    typeof import.meta !== 'undefined' &&
    import.meta.env &&
    typeof import.meta.env.VITE_LOCAL_API_BASE_URL === 'string'
      ? import.meta.env.VITE_LOCAL_API_BASE_URL
      : '';
  return ((override ?? fromEnv) || DEFAULT_LOCAL_API_BASE_URL).replace(/\/+$/, '');
}

function parseError(raw: unknown, status: number): LocalApiErrorPayload {
  if (typeof raw === 'object' && raw !== null && 'error' in raw) {
    const e = (raw as { error?: unknown }).error as Partial<LocalApiErrorPayload> | undefined;
    if (typeof e?.code === 'string' && typeof e?.message === 'string') {
      return { code: e.code, message: e.message };
    }
  }
  return { code: `HTTP_${status}`, message: `API local respondeu com status ${status}.` };
}

async function reqClimateGet<T>(
  path: string,
  options: LocalApiRequestOptions = {},
): Promise<LocalApiResult<T>> {
  const fetchFn = options.fetchFn ?? fetch.bind(globalThis);
  const timeoutMs = options.timeoutMs ?? DEFAULT_LOCAL_API_TIMEOUT_MS;
  const controller = new AbortController();
  let timedOut = false;
  const onAbort = () => controller.abort(options.signal?.reason);
  if (options.signal?.aborted) throw new DOMException('Requisição cancelada.', 'AbortError');
  options.signal?.addEventListener('abort', onAbort, { once: true });
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort(new DOMException('Timeout.', 'AbortError'));
  }, timeoutMs);

  try {
    const res = await fetchFn(`${resolveBaseUrl(options.baseUrl)}${path}`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    if (!res.ok) {
      let body: unknown = null;
      try { body = await res.json(); } catch { /* non-JSON */ }
      return {
        ok: false,
        error: parseError(body, res.status),
        unavailable: res.status === 502 || res.status === 503 || res.status === 504,
        status: res.status,
      };
    }
    const ct = res.headers.get('content-type') ?? '';
    if (!ct.includes('application/json')) {
      return {
        ok: false,
        error: { code: 'INVALID_CONTENT_TYPE', message: 'API local indisponível.' },
        unavailable: true,
        status: res.status,
      };
    }
    return { ok: true, data: (await res.json()) as T, status: res.status };
  } catch (err) {
    if (options.signal?.aborted) throw new DOMException('Requisição cancelada.', 'AbortError');
    return {
      ok: false,
      error: {
        code: timedOut ? 'LOCAL_API_TIMEOUT' : 'LOCAL_API_UNAVAILABLE',
        message: timedOut
          ? 'Tempo esgotado ao conectar à API climática.'
          : err instanceof Error
            ? `API local indisponível (${err.message}).`
            : 'API local indisponível.',
      },
      unavailable: true,
      status: null,
    };
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener('abort', onAbort);
  }
}

export function fetchClimateSources(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ClimateSourcesResponse>> {
  return reqClimateGet<ClimateSourcesResponse>('/climate/sources', options);
}

export function fetchClimateStatus(
  point: PointId = 'buri-sede',
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ClimateStatusResponse>> {
  return reqClimateGet<ClimateStatusResponse>(
    `/climate/status?${new URLSearchParams({ point }).toString()}`,
    options,
  );
}

export function fetchClimateOutlooks(
  params: { point?: PointId; horizon?: ClimateHorizon } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ClimateOutlooksResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (params.horizon) qs.set('horizon', params.horizon);
  return reqClimateGet<ClimateOutlooksResponse>(
    `/climate/outlooks${qs.toString() ? `?${qs}` : ''}`,
    options,
  );
}

export function fetchClimateBaseline(
  point: PointId = 'buri-sede',
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ClimateBaselineResponse>> {
  return reqClimateGet<ClimateBaselineResponse>(
    `/climate/baseline?${new URLSearchParams({ point }).toString()}`,
    options,
  );
}

export function fetchClimateVerification(
  point: PointId = 'buri-sede',
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ClimateVerificationResponse>> {
  return reqClimateGet<ClimateVerificationResponse>(
    `/climate/verification?${new URLSearchParams({ point }).toString()}`,
    options,
  );
}

export function fetchClimateBulletins(
  point: PointId = 'buri-sede',
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ClimateBulletinsResponse>> {
  return reqClimateGet<ClimateBulletinsResponse>(
    `/climate/bulletins?${new URLSearchParams({ point }).toString()}`,
    options,
  );
}
