import type { ModelProduct, PointId } from '../../config/index.ts';
import {
  DEFAULT_LOCAL_API_BASE_URL,
  DEFAULT_LOCAL_API_TIMEOUT_MS,
} from './client.ts';
import type {
  LocalApiErrorPayload,
  LocalApiRequestOptions,
  LocalApiResult,
} from './types.ts';

export type RainDiaryModel = ModelProduct | 'median';

export interface RainDiaryItem {
  /** Dia em que a leitura foi feita (AAAA-MM-DD, horário de Buri). */
  date: string;
  mm: number;
  revision: number;
  updatedAtUtc: string;
  periodStartUtc: string;
  periodEndUtc: string;
  /** Total previsto nas mesmas 24 h; `null` quando falta alguma hora. */
  forecastMm: Record<RainDiaryModel, number | null>;
}

export interface RainDiaryRankingItem {
  model: RainDiaryModel;
  mae: number;
  bias: number;
  rainDaysRight: number;
  falseAlarms: number;
  misses: number;
}

export interface RainDiaryResponse {
  pointId: PointId;
  items: RainDiaryItem[];
  comparison: {
    comparedDays: number;
    minDays: number;
    rainDayMm: number;
    status: 'ok' | 'amostra_insuficiente';
    bestModel: ModelProduct | null;
    items: RainDiaryRankingItem[];
  };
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

function parseError(raw: unknown, status: number): LocalApiErrorPayload {
  if (typeof raw === 'object' && raw !== null && 'error' in raw) {
    const e = (raw as { error?: unknown }).error as Partial<LocalApiErrorPayload> | undefined;
    if (typeof e?.code === 'string' && typeof e?.message === 'string') {
      return { code: e.code, message: e.message };
    }
  }
  return { code: `HTTP_${status}`, message: `API local respondeu com status ${status}.` };
}

async function reqRainDiary<T>(
  path: string,
  init: { method?: 'GET' | 'POST'; body?: unknown } = {},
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
    const headers: Record<string, string> = { Accept: 'application/json' };
    const fetchInit: RequestInit = { method: init.method ?? 'GET', headers, signal: controller.signal };
    if (init.body !== undefined) {
      headers['Content-Type'] = 'application/json';
      fetchInit.body = JSON.stringify(init.body);
    }
    const res = await fetchFn(`${resolveBaseUrl(options.baseUrl)}${path}`, fetchInit);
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
          ? 'Tempo esgotado ao conectar à API do diário de chuva.'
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

export function fetchRainDiary(
  point: PointId,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RainDiaryResponse>> {
  return reqRainDiary<RainDiaryResponse>(
    `/rain-diary?${new URLSearchParams({ point }).toString()}`,
    {},
    options,
  );
}

/** Salva ou corrige a leitura do dia; `mm: null` a remove. */
export function saveRainReading(
  input: { pointId: PointId; date: string; mm: number | null },
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<RainDiaryResponse>> {
  return reqRainDiary<RainDiaryResponse>('/rain-diary', { method: 'POST', body: input }, options);
}
