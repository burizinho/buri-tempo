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

export type MlVariableId = 'temperature_2m' | 'precipitation_probability';

export type MlCandidateType =
  | 'auto'
  | 'ridge_residual'
  | 'convex_blend'
  | 'logistic_l2';

export type MlReadinessStatus = 'pronto' | 'amostra_insuficiente';

export type MlExperimentStatus = 'completed' | 'amostra_insuficiente' | 'failed';

export type MlModelStatus =
  | 'candidate'
  | 'shadow'
  | 'active'
  | 'suspended'
  | 'rolled_back';

export type MlDeploymentMode = 'shadow' | 'active';

export type MlDeploymentStatus = 'running' | 'suspended' | 'rolled_back';

export interface MlReadinessItem {
  pointId: PointId;
  variable: MlVariableId | string;
  eligiblePairs: number;
  minRequiredPairs: number;
  status: MlReadinessStatus;
  note: string;
}

export interface MlReadinessResponse {
  pointId: PointId | null;
  items: MlReadinessItem[];
}

export interface MlExperimentInput {
  pointId: PointId;
  variable: MlVariableId;
  candidateType?: MlCandidateType;
  seed?: number;
  minPairs?: number;
}

export interface MlExperiment {
  id: string;
  pointId: PointId;
  variable: MlVariableId | string;
  candidateType: MlCandidateType | string;
  status: MlExperimentStatus;
  seed: number;
  folds: number;
  pairCount: number;
  summary: Record<string, unknown>;
  createdAtUtc: string;
}

export interface MlModel {
  id: string;
  experimentId: string;
  pointId: PointId;
  variable: MlVariableId | string;
  modelType: string;
  artifactSha256: string;
  status: MlModelStatus;
  eligibleForActivation: boolean;
  baselineMetric: number | null;
  candidateMetric: number | null;
  relativeGainPct: number | null;
  bootstrapCi95Low: number | null;
  bootstrapCi95High: number | null;
  metricName: 'MAE' | 'Brier' | string;
  sampleCount: number;
  reason: string;
  createdAtUtc: string;
}

export interface MlDeployment {
  id: string;
  modelId: string;
  pointId: PointId;
  variable: MlVariableId | string;
  mode: MlDeploymentMode;
  status: MlDeploymentStatus;
  consecutiveFailures: number;
  authorized: boolean;
  createdAtUtc: string;
  updatedAtUtc: string;
}

export interface MlExperimentCreateResponse {
  experiment: MlExperiment;
  model: MlModel | null;
}

export interface MlExperimentsListResponse {
  items: MlExperiment[];
  totalCount: number;
}

export interface MlModelsListResponse {
  items: MlModel[];
}

export interface MlModelDetailResponse extends MlModel {
  evaluations: Array<Record<string, unknown>>;
  deployment: MlDeployment | null;
}

export interface MlDeploymentMutationResponse {
  deployment: MlDeployment;
  model: MlModel;
}

export interface MlPredictionItem {
  id: string;
  modelId: string;
  deploymentId: string | null;
  mode: MlDeploymentMode;
  pointId: PointId;
  variable: MlVariableId | string;
  validAtUtc: string;
  referenceValue: number | null;
  predictedValue: number | null;
  fallbackUsed: boolean;
  errorReason: string | null;
  createdAtUtc: string;
}

export interface MlPredictionsResponse {
  items: MlPredictionItem[];
}

export interface MlMonitoringEvent {
  id: string;
  deploymentId: string | null;
  modelId: string | null;
  eventType: string;
  severity: string;
  message: string;
  createdAtUtc: string;
}

export interface MlMonitoringResponse {
  deployments: MlDeployment[];
  events: MlMonitoringEvent[];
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

async function requestMlJson<T>(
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
    controller.abort(createAbortError('Tempo limite ao consultar IA local.'));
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
          ? 'Tempo esgotado ao conectar à API de IA local.'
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

export function fetchMlReadiness(
  params: { point?: PointId } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlReadinessResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestMlJson<MlReadinessResponse>(`/ml/readiness${suffix}`, {}, options);
}

export function createMlExperiment(
  input: MlExperimentInput,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlExperimentCreateResponse>> {
  return requestMlJson<MlExperimentCreateResponse>(
    '/ml/experiments',
    { method: 'POST', body: input },
    options,
  );
}

export function fetchMlExperiments(
  params: { limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlExperimentsListResponse>> {
  const qs = new URLSearchParams();
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestMlJson<MlExperimentsListResponse>(
    `/ml/experiments${suffix}`,
    {},
    options,
  );
}

export function fetchMlExperimentDetail(
  experimentId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlExperiment>> {
  return requestMlJson<MlExperiment>(
    `/ml/experiments/${encodeURIComponent(experimentId)}`,
    {},
    options,
  );
}

export function fetchMlModels(
  params: { point?: PointId; variable?: string } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlModelsListResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (params.variable) qs.set('variable', params.variable);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestMlJson<MlModelsListResponse>(`/ml/models${suffix}`, {}, options);
}

export function fetchMlModelDetail(
  modelId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlModelDetailResponse>> {
  return requestMlJson<MlModelDetailResponse>(
    `/ml/models/${encodeURIComponent(modelId)}`,
    {},
    options,
  );
}

export function startMlModelShadow(
  modelId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlDeploymentMutationResponse>> {
  return requestMlJson<MlDeploymentMutationResponse>(
    `/ml/models/${encodeURIComponent(modelId)}/shadow`,
    { method: 'POST', body: {} },
    options,
  );
}

export function activateMlModel(
  modelId: string,
  input: { authorized: true; note?: string },
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlDeploymentMutationResponse>> {
  return requestMlJson<MlDeploymentMutationResponse>(
    `/ml/models/${encodeURIComponent(modelId)}/activate`,
    { method: 'POST', body: input },
    options,
  );
}

export function rollbackMlDeployment(
  deploymentId: string,
  input: { reason?: string } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlDeploymentMutationResponse>> {
  return requestMlJson<MlDeploymentMutationResponse>(
    `/ml/deployments/${encodeURIComponent(deploymentId)}/rollback`,
    { method: 'POST', body: input },
    options,
  );
}

export function fetchMlPredictions(
  params: { modelId?: string; limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlPredictionsResponse>> {
  const qs = new URLSearchParams();
  if (params.modelId) qs.set('model_id', params.modelId);
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestMlJson<MlPredictionsResponse>(
    `/ml/predictions${suffix}`,
    {},
    options,
  );
}

export function fetchMlMonitoring(
  params: { limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<MlMonitoringResponse>> {
  const qs = new URLSearchParams();
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestMlJson<MlMonitoringResponse>(
    `/ml/monitoring${suffix}`,
    {},
    options,
  );
}
