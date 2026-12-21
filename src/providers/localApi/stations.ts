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

export type StationSourceId =
  | 'sp-aguas'
  | 'inmet'
  | 'cemaden'
  | 'ana-hidroweb';

export type StationCapabilityStatus =
  | 'validada_com_dados_reais'
  | 'implementada_com_amostra'
  | 'somente_catalogo'
  | 'indisponivel'
  | 'requer_acao_externa'
  | 'nao_suportada';

export type StationClassification = 'local' | 'regional' | 'remota';

export type ObservationQuality =
  | 'valid'
  | 'suspect'
  | 'invalid'
  | 'missing'
  | 'pending_interpretation';

export type ObservationCoverageStatusLabel =
  | 'completo'
  | 'parcial'
  | 'sem_dados'
  | 'nao_aplicavel';

export interface StationSourceCapabilities {
  catalog: StationCapabilityStatus;
  fileImport: StationCapabilityStatus;
  historicalDownload: StationCapabilityStatus;
  livePoll: StationCapabilityStatus;
}

export interface StationSourceItem {
  id: StationSourceId;
  name: string;
  shortName: string;
  url: string;
  license: string;
  capabilities: StationSourceCapabilities;
  statusNote: string;
  lastVerifiedDate: string | null;
}

export interface StationSourcesResponse {
  items: StationSourceItem[];
}

export interface StationLatestReadingSummary {
  observedAtUtc: string;
  variable: string;
  value: number | null;
  unit: string;
  quality: ObservationQuality;
}

export interface StationItem {
  id: string;
  sourceId: StationSourceId;
  externalCode: string;
  name: string;
  municipality: string;
  state: string;
  latitude: number;
  longitude: number;
  elevationM: number | null;
  elevationReference: string | null;
  status: string;
  stationType: string;
  distanceKm: number | null;
  elevationDeltaM: number | null;
  classification: StationClassification;
  adapterStatus: StationCapabilityStatus;
  variables: string[];
  latestObservation: StationLatestReadingSummary | null;
  possibleDuplicateOf: string | null;
}

export interface StationsListResponse {
  pointId: PointId | null;
  radiusKm: number | null;
  items: StationItem[];
}

export interface StationDetailResponse extends StationItem {
  versions: Array<Record<string, unknown>>;
  sensors: Array<Record<string, unknown>>;
  links: Array<Record<string, unknown>>;
  pointLinks: Array<Record<string, unknown>>;
  latestObservations: ObservationLatestItem[];
}

export interface StationImportInput {
  sourceId?: StationSourceId;
  stationId?: string;
  filename?: string;
  contentText?: string;
  encoding?: string;
  delimiter?: string;
  decimal?: string;
  mapping?: Record<string, string>;
  defaultVariable?: string;
}

export interface StationImportCommitInput extends StationImportInput {
  dryRun?: boolean;
  idempotencyKey?: string;
}

export interface StationImportPreviewRow {
  rowNumber: number;
  raw: Record<string, unknown>;
  normalized: {
    observedAtUtc: string | null;
    intervalStartUtc: string | null;
    intervalEndUtc: string | null;
    variable: string | null;
    value: number | null;
    unit: string | null;
    quality: ObservationQuality;
    flags: string[];
  };
}

export interface StationImportPreviewResponse {
  ok: boolean;
  sha256: string;
  detectedEncoding: string;
  detectedDelimiter: string;
  detectedDecimal: string;
  columns: string[];
  totalRows: number;
  previewRows: StationImportPreviewRow[];
  warnings: string[];
  errors: string[];
}

export interface StationImportBatch {
  id: string;
  sourceId: StationSourceId | null;
  stationId: string | null;
  filename: string | null;
  sha256: string;
  status: string;
  encoding: string | null;
  delimiter: string | null;
  decimal: string | null;
  totalRows: number;
  validRows: number;
  suspectRows: number;
  invalidRows: number;
  missingRows: number;
  pendingRows: number;
  duplicateRows: number;
  revisedRows: number;
  warnings: string[];
  errorSummary: string | null;
  createdAtUtc: string;
}

export interface StationImportCommitResponse {
  importBatch: StationImportBatch;
  created: boolean;
  summary: {
    totalRows: number;
    validRows: number;
    suspectRows: number;
    invalidRows: number;
    missingRows: number;
    pendingRows: number;
    duplicateRows: number;
    revisedRows: number;
  };
}

export interface StationImportsListResponse {
  items: StationImportBatch[];
  totalCount: number;
}

export interface ObservationLatestItem {
  stationId: string;
  stationName: string;
  externalCode: string;
  sourceId: StationSourceId;
  variable: string;
  value: number | null;
  unit: string;
  observedAtUtc: string;
  intervalStartUtc: string | null;
  intervalEndUtc: string | null;
  quality: ObservationQuality;
  flags: string[];
  revision: number;
}

export interface ObservationsLatestResponse {
  items: ObservationLatestItem[];
}

export interface ObservationSeriesPoint {
  id: string;
  observedAtUtc: string;
  intervalStartUtc: string | null;
  intervalEndUtc: string | null;
  value: number | null;
  unit: string;
  rawValue: string | number | null;
  rawUnit: string | null;
  quality: ObservationQuality;
  flags: string[];
  revision: number;
  importId: string | null;
  payloadSha256: string | null;
}

export interface ObservationsSeriesResponse {
  stationId: string;
  variable: string;
  unit: string;
  items: ObservationSeriesPoint[];
  totalCount: number;
  limit: number;
  offset: number;
}

export interface ObservationCoverageItem {
  stationId: string;
  externalCode: string;
  sourceId: StationSourceId;
  variable: string;
  windowStartUtc: string | null;
  windowEndUtc: string | null;
  expectedCount: number;
  validCount: number;
  suspectCount: number;
  invalidCount: number;
  missingCount: number;
  pendingCount: number;
  coveragePct: number | null;
  statusLabel: ObservationCoverageStatusLabel;
}

export interface ObservationsCoverageResponse {
  items: ObservationCoverageItem[];
}

export interface ObservationCompatibilityItem {
  stationId: string;
  externalCode: string;
  sourceId: StationSourceId;
  variable: string;
  forecastVariable: string | null;
  unitCompatible: boolean;
  temporalRule: string;
  conversionNote: string | null;
  distanceKm: number | null;
  elevationDeltaM: number | null;
  compatible: boolean;
  reason: string;
}

export interface ObservationsCompatibilityResponse {
  pointId: PointId;
  items: ObservationCompatibilityItem[];
}

export interface StationsQueryParams {
  point?: PointId;
  radiusKm?: number;
  source?: StationSourceId;
  includeInactive?: boolean;
}

export interface ObservationSeriesParams {
  stationId: string;
  variable: string;
  from?: string;
  to?: string;
  limit?: number;
  offset?: number;
}

export interface ObservationCoverageParams {
  stationId?: string;
  point?: PointId;
  from?: string;
  to?: string;
}

export interface ObservationCompatibilityParams {
  point: PointId;
  stationId?: string;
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

async function requestStationsJson<T>(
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
    controller.abort(createAbortError('Tempo limite ao consultar estações locais.'));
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
          ? 'Tempo esgotado ao conectar à API de estações.'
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

export function fetchStationSources(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<StationSourcesResponse>> {
  return requestStationsJson<StationSourcesResponse>('/stations/sources', {}, options);
}

export function fetchStations(
  params: StationsQueryParams = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<StationsListResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (typeof params.radiusKm === 'number') qs.set('radius_km', String(params.radiusKm));
  if (params.source) qs.set('source', params.source);
  if (params.includeInactive !== undefined) {
    qs.set('include_inactive', String(params.includeInactive));
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestStationsJson<StationsListResponse>(`/stations${suffix}`, {}, options);
}

export function fetchStationDetail(
  stationId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<StationDetailResponse>> {
  return requestStationsJson<StationDetailResponse>(
    `/stations/${encodeURIComponent(stationId)}`,
    {},
    options,
  );
}

export function previewStationImport(
  input: StationImportInput,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<StationImportPreviewResponse>> {
  return requestStationsJson<StationImportPreviewResponse>(
    '/station-imports/preview',
    { method: 'POST', body: input },
    options,
  );
}

export function commitStationImport(
  input: StationImportCommitInput,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<StationImportCommitResponse>> {
  const headers: Record<string, string> = {};
  if (input.idempotencyKey) {
    headers['Idempotency-Key'] = input.idempotencyKey;
  }
  return requestStationsJson<StationImportCommitResponse>(
    '/station-imports',
    { method: 'POST', body: input, headers },
    options,
  );
}

export function fetchStationImports(
  params: { limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<StationImportsListResponse>> {
  const qs = new URLSearchParams();
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestStationsJson<StationImportsListResponse>(
    `/station-imports${suffix}`,
    {},
    options,
  );
}

export function fetchStationImportDetail(
  importId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<StationImportBatch>> {
  return requestStationsJson<StationImportBatch>(
    `/station-imports/${encodeURIComponent(importId)}`,
    {},
    options,
  );
}

export function fetchObservationsLatest(
  params: { stationId?: string; point?: PointId } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ObservationsLatestResponse>> {
  const qs = new URLSearchParams();
  if (params.stationId) qs.set('station_id', params.stationId);
  if (params.point) qs.set('point', params.point);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestStationsJson<ObservationsLatestResponse>(
    `/observations/latest${suffix}`,
    {},
    options,
  );
}

export function fetchObservationsSeries(
  params: ObservationSeriesParams,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ObservationsSeriesResponse>> {
  const qs = new URLSearchParams({
    station_id: params.stationId,
    variable: params.variable,
  });
  if (params.from) qs.set('from', params.from);
  if (params.to) qs.set('to', params.to);
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  if (typeof params.offset === 'number') qs.set('offset', String(params.offset));
  return requestStationsJson<ObservationsSeriesResponse>(
    `/observations/series?${qs.toString()}`,
    {},
    options,
  );
}

export function fetchObservationsCoverage(
  params: ObservationCoverageParams = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ObservationsCoverageResponse>> {
  const qs = new URLSearchParams();
  if (params.stationId) qs.set('station_id', params.stationId);
  if (params.point) qs.set('point', params.point);
  if (params.from) qs.set('from', params.from);
  if (params.to) qs.set('to', params.to);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestStationsJson<ObservationsCoverageResponse>(
    `/observations/coverage${suffix}`,
    {},
    options,
  );
}

export function fetchObservationsCompatibility(
  params: ObservationCompatibilityParams,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<ObservationsCompatibilityResponse>> {
  const qs = new URLSearchParams({ point: params.point });
  if (params.stationId) qs.set('station_id', params.stationId);
  return requestStationsJson<ObservationsCompatibilityResponse>(
    `/observations/compatibility?${qs.toString()}`,
    {},
    options,
  );
}
