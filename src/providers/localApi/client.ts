import type { PointId, Product } from '../../config/index.ts';
import type {
  LocalApiErrorPayload,
  LocalApiHealth,
  LocalApiRequestOptions,
  LocalApiResult,
  LocalCollectorStatusResponse,
  LocalHistoryResponse,
  LocalLatestForecastResponse,
  LocalPointsResponse,
  LocalPublicationDetail,
  LocalRevisionsResponse,
} from './types.ts';

export const DEFAULT_LOCAL_API_BASE_URL = '/api/v1';
export const DEFAULT_LOCAL_API_TIMEOUT_MS = 5_000;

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

async function requestLocalApi<T>(
  path: string,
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
    controller.abort(createAbortError('Tempo limite ao consultar a API local.'));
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
        // resposta não JSON (ex.: erro de proxy quando backend está offline)
      }
      const unavailable = response.status === 502 || response.status === 503 || response.status === 504;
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
          ? 'Tempo esgotado ao conectar à API local.'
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

export function fetchLocalHealth(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<LocalApiHealth>> {
  return requestLocalApi<LocalApiHealth>('/health', options);
}

export function fetchLocalPoints(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<LocalPointsResponse>> {
  return requestLocalApi<LocalPointsResponse>('/points', options);
}

export function fetchLocalLatestForecast(
  pointId: PointId,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<LocalLatestForecastResponse>> {
  const qs = new URLSearchParams({ point: pointId });
  return requestLocalApi<LocalLatestForecastResponse>(
    `/forecast/latest?${qs.toString()}`,
    options,
  );
}

export function fetchLocalForecastAsOf(
  pointId: PointId,
  atUtc: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<LocalLatestForecastResponse>> {
  const qs = new URLSearchParams({ point: pointId, at: atUtc });
  return requestLocalApi<LocalLatestForecastResponse>(
    `/forecast/as-of?${qs.toString()}`,
    options,
  );
}

export function fetchLocalHistory(
  pointId: PointId,
  params: { limit?: number; cursor?: string | null } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<LocalHistoryResponse>> {
  const qs = new URLSearchParams({ point: pointId });
  if (typeof params.limit === 'number') {
    qs.set('limit', String(params.limit));
  }
  if (params.cursor) {
    qs.set('cursor', params.cursor);
  }
  return requestLocalApi<LocalHistoryResponse>(
    `/history?${qs.toString()}`,
    options,
  );
}

export function fetchLocalPublication(
  publicationId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<LocalPublicationDetail>> {
  return requestLocalApi<LocalPublicationDetail>(
    `/publications/${encodeURIComponent(publicationId)}`,
    options,
  );
}

export function fetchLocalPublicationExport(
  publicationId: string,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<Record<string, unknown>>> {
  return requestLocalApi<Record<string, unknown>>(
    `/publications/${encodeURIComponent(publicationId)}/export`,
    options,
  );
}

export function fetchLocalRevisions(
  params: { pointId: PointId; product: Product; validAtUtc: string },
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<LocalRevisionsResponse>> {
  const qs = new URLSearchParams({
    point: params.pointId,
    product: params.product,
    valid_at: params.validAtUtc,
  });
  return requestLocalApi<LocalRevisionsResponse>(
    `/revisions?${qs.toString()}`,
    options,
  );
}

export function fetchLocalCollectorStatus(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<LocalCollectorStatusResponse>> {
  return requestLocalApi<LocalCollectorStatusResponse>(
    '/collector/status',
    options,
  );
}
