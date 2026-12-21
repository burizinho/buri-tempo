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

export type RemoteSourceId = 'ipmet-unesp' | 'inpe-cptec' | 'noaa-goes19';

export type RemoteState =
  | 'sem_cobertura'
  | 'dados_antigos'
  | 'sem_sinal_acima_limiar'
  | 'movimento_indeterminado'
  | 'ok';

export type RemoteNowcastMethod =
  | 'persistence'
  | 'translation'
  | 'local_blocks';

export interface RemoteSourceItem {
  id: RemoteSourceId;
  name: string;
  productType: string;
  url: string;
  license: string;
  capabilities: Record<string, unknown>;
  status: string;
  attribution: string;
}

export interface RemoteSourcesResponse {
  items: RemoteSourceItem[];
}

export interface RemoteStatusResponse {
  pointId: PointId;
  state: RemoteState;
  lastFrameAtUtc: string | null;
  ageMinutes: number | null;
  sourcesCount: number;
  activeFramesCount: number;
  note: string;
}

export interface RemoteFrameItem {
  id: string;
  sourceId: RemoteSourceId;
  product: string;
  observedAtUtc: string;
  availableAtUtc: string;
  unit: string;
  width: number;
  height: number;
  minValue: number | null;
  maxValue: number | null;
  state: RemoteState;
}

export interface RemoteFramesResponse {
  items: RemoteFrameItem[];
}

export interface RemoteSampleResponse {
  frameId: string;
  pointId: PointId;
  radiusKm: number;
  state: RemoteState;
  unit: string;
  valueMax: number | null;
  valueMean: number | null;
  fractionAboveThreshold: number | null;
  threshold: number | null;
  note: string;
}

export interface RemoteTimelineItem {
  frameId: string;
  sourceId: RemoteSourceId;
  observedAtUtc: string;
  valueMax: number | null;
  fractionAboveThreshold: number | null;
  unit: string;
}

export interface RemoteTimelineResponse {
  pointId: PointId;
  radiusKm: number;
  state: RemoteState;
  items: RemoteTimelineItem[];
}

export interface RemoteNowcastHorizon {
  leadMinutes: number;
  validAtUtc: string;
  state: RemoteState;
  signalDetected: boolean;
  valueMax: number | null;
  fractionAboveThreshold: number | null;
  unit: string;
  note: string;
}

export interface RemoteNowcastsResponse {
  pointId: PointId;
  method: RemoteNowcastMethod;
  state: RemoteState;
  directionToDeg: number | null;
  speedKmH: number | null;
  horizons: RemoteNowcastHorizon[];
}

export interface RemoteArrivalResponse {
  pointId: PointId;
  radiusKm: number;
  state: RemoteState;
  estimatedArrivalMinutes: number | null;
  directionToDeg: number | null;
  speedKmH: number | null;
  note: string;
}

export interface RemoteVerificationResponse {
  pointId: PointId;
  method: RemoteNowcastMethod;
  state: RemoteState;
  sampleCount: number;
  hits: number;
  falseAlarms: number;
  misses: number;
  correctNegatives: number;
  pod: number | null;
  far: number | null;
  csi: number | null;
  mae: number | null;
  fss: number | null;
  baselineCsi: number | null;
  baselineFss: number | null;
  note: string;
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

async function requestRemoteGet<T>(
  path: string,
  options: LocalApiRequestOptions = {},
): Promise<LocalApiResult<T>> {
  const fetchFn = options.fetchFn ?? fetch.bind(globalThis);
  const timeoutMs = options.timeoutMs ?? DEFAULT_LOCAL_API_TIMEOUT_MS;
  const url = `${resolveBaseUrl(options.baseUrl)}${path}`;
  const controller = new AbortController();
  let timedOut = false;

  const onAbort = () => controller.abort(options.signal?.reason);
  if (options.signal?.aborted) {
    throw new DOMException('Requisição cancelada.', 'AbortError');
  }
  options.signal?.addEventListener('abort', onAbort, { once: true });

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort(new DOMException('Timeout.', 'AbortError'));
  }, timeoutMs);

  try {
    const response = await fetchFn(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    if (!response.ok) {
      let body: unknown = null;
      try {
        body = await response.json();
      } catch {
        // non-JSON
      }
      return {
        ok: false,
        error: parseErrorPayload(body, response.status),
        unavailable:
          response.status === 502 || response.status === 503 || response.status === 504,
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
    return { ok: true, data: (await response.json()) as T, status: response.status };
  } catch (err) {
    if (options.signal?.aborted) {
      throw new DOMException('Requisição cancelada.', 'AbortError');
    }
    return {
      ok: false,
      error: {
        code: timedOut ? 'LOCAL_API_TIMEOUT' : 'LOCAL_API_UNAVAILABLE',
        message: timedOut
          ? 'Tempo esgotado ao conectar à API de radar/satélite.'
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

export function fetchRemoteSources(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RemoteSourcesResponse>> {
  return requestRemoteGet<RemoteSourcesResponse>('/remote/sources', options);
}

export function fetchRemoteStatus(
  point: PointId = 'buri-sede',
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RemoteStatusResponse>> {
  return requestRemoteGet<RemoteStatusResponse>(
    `/remote/status?${new URLSearchParams({ point }).toString()}`,
    options,
  );
}

export function fetchRemoteFrames(
  params: { source?: RemoteSourceId; limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RemoteFramesResponse>> {
  const qs = new URLSearchParams();
  if (params.source) qs.set('source', params.source);
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestRemoteGet<RemoteFramesResponse>(`/remote/frames${suffix}`, options);
}

export function fetchRemoteSample(
  params: { frameId: string; point?: PointId; radiusKm?: number },
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RemoteSampleResponse>> {
  const qs = new URLSearchParams({ frame_id: params.frameId });
  if (params.point) qs.set('point', params.point);
  if (typeof params.radiusKm === 'number') qs.set('radius_km', String(params.radiusKm));
  return requestRemoteGet<RemoteSampleResponse>(
    `/remote/sample?${qs.toString()}`,
    options,
  );
}

export function fetchRemoteTimeline(
  params: { point?: PointId; radiusKm?: number; limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RemoteTimelineResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (typeof params.radiusKm === 'number') qs.set('radius_km', String(params.radiusKm));
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestRemoteGet<RemoteTimelineResponse>(
    `/remote/timeline${suffix}`,
    options,
  );
}

export function fetchRemoteNowcasts(
  params: { point?: PointId; method?: RemoteNowcastMethod } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RemoteNowcastsResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (params.method) qs.set('method', params.method);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestRemoteGet<RemoteNowcastsResponse>(
    `/remote/nowcasts${suffix}`,
    options,
  );
}

export function fetchRemoteArrival(
  params: { point?: PointId; radiusKm?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RemoteArrivalResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (typeof params.radiusKm === 'number') qs.set('radius_km', String(params.radiusKm));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestRemoteGet<RemoteArrivalResponse>(
    `/remote/arrival${suffix}`,
    options,
  );
}

export function fetchRemoteVerification(
  params: { point?: PointId; method?: RemoteNowcastMethod } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RemoteVerificationResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (params.method) qs.set('method', params.method);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestRemoteGet<RemoteVerificationResponse>(
    `/remote/verification${suffix}`,
    options,
  );
}
