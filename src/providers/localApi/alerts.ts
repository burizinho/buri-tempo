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

export type AlertSeverity = 'info' | 'aviso' | 'alerta' | 'critico';

export interface AlertEventItem {
  id: string;
  ruleId: string;
  pointId: PointId;
  severity: AlertSeverity;
  title: string;
  message: string;
  eventKey: string;
  transport: string;
  quietHoursSuppressed: boolean;
  triggeredAtUtc: string;
  validAtUtc: string | null;
}

export interface AlertsListResponse {
  items: AlertEventItem[];
}

export interface AlertEvaluateResponse {
  evaluatedAtUtc: string;
  transport: string;
  createdCount: number;
  deduplicatedCount: number;
  suppressedQuietCount: number;
  /** Pontos não avaliados porque a última coleta tem mais de 6 h. */
  stalePointIds?: PointId[];
  items: AlertEventItem[];
}

export interface AlertRuleItem {
  id: string;
  name: string;
  category: string;
  variable: string;
  operator: string;
  threshold: number | null;
  severity: AlertSeverity;
  cooldownMinutes: number;
  enabled: boolean;
}

export interface AlertRulesResponse {
  items: AlertRuleItem[];
}

export interface AlertPreferences {
  quietStartLocal: string;
  quietEndLocal: string;
  minSeverity: AlertSeverity;
  enabled: boolean;
  timezone: string;
  updatedAtUtc: string | null;
}

export interface AlertPreferencesInput {
  quietStartLocal?: string;
  quietEndLocal?: string;
  minSeverity?: AlertSeverity;
  enabled?: boolean;
}

export interface PushStatusResponse {
  pushEnabled: boolean;
  transport: string;
  httpsRequiredForMobile: boolean;
  subscriptionsCount: number;
  note: string;
}

export interface PushSubscriptionItem {
  id: string;
  label: string | null;
  endpointMasked: string;
  status: string;
  createdAtUtc: string;
}

export interface PushSubscriptionsResponse {
  items: PushSubscriptionItem[];
}

export interface PushSubscriptionCreateResponse {
  subscription: PushSubscriptionItem;
  pushEnabled: boolean;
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

async function reqAlerts<T>(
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
          ? 'Tempo esgotado ao conectar à API de avisos.'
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

export function fetchAlerts(
  params: { point?: PointId; limit?: number } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<AlertsListResponse>> {
  const qs = new URLSearchParams();
  if (params.point) qs.set('point', params.point);
  if (typeof params.limit === 'number') qs.set('limit', String(params.limit));
  return reqAlerts<AlertsListResponse>(`/alerts${qs.toString() ? `?${qs}` : ''}`, {}, options);
}

export function evaluateAlerts(
  input: { pointId?: PointId; dryRun?: boolean } = {},
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<AlertEvaluateResponse>> {
  return reqAlerts<AlertEvaluateResponse>(
    '/alerts/evaluate',
    { method: 'POST', body: { dryRun: true, ...input } },
    options,
  );
}

export function fetchAlertRules(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<AlertRulesResponse>> {
  return reqAlerts<AlertRulesResponse>('/alert-rules', {}, options);
}

export function fetchAlertPreferences(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<AlertPreferences>> {
  return reqAlerts<AlertPreferences>('/alert-preferences', {}, options);
}

export function saveAlertPreferences(
  input: AlertPreferencesInput,
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<AlertPreferences>> {
  return reqAlerts<AlertPreferences>('/alert-preferences', { method: 'POST', body: input }, options);
}

export function fetchPushStatus(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<PushStatusResponse>> {
  return reqAlerts<PushStatusResponse>('/push/status', {}, options);
}

export function fetchPushSubscriptions(
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<PushSubscriptionsResponse>> {
  return reqAlerts<PushSubscriptionsResponse>('/push/subscriptions', {}, options);
}

export function registerPushSubscription(
  input: { endpoint: string; label?: string },
  options?: LocalApiRequestOptions,
): Promise<LocalApiResult<PushSubscriptionCreateResponse>> {
  return reqAlerts<PushSubscriptionCreateResponse>(
    '/push/subscriptions',
    { method: 'POST', body: input },
    options,
  );
}
