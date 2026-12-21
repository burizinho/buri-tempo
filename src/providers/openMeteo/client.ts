import { ALL_PRODUCTS, LIMITS } from '../../config/index.ts';
import type { PointId, Product } from '../../config/index.ts';
import { buildForecastWindowUtc } from '../../domain/time.ts';
import type { ForecastCycle, ForecastSeries } from '../../domain/types.ts';
import { buildOpenMeteoUrl } from './url.ts';
import {
  adaptOpenMeteoResponse,
  createFailedSeries,
  sanitizeErrorMessage,
} from './validate.ts';

export type FetchLike = (
  input: string | URL | Request,
  init?: RequestInit,
) => Promise<Response>;

export interface FetchProductOptions {
  signal?: AbortSignal;
  fetchFn?: FetchLike;
  now?: () => Date;
  timeoutMs?: number;
  maxRetries?: number;
  sleepFn?: (ms: number, signal?: AbortSignal) => Promise<void>;
  randomFn?: () => number;
}

export interface FetchCycleOptions extends FetchProductOptions {
  products?: readonly Product[];
  storageAvailable?: boolean;
}

function defaultSleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason ?? new DOMException('Aborted', 'AbortError'));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(signal?.reason ?? new DOMException('Aborted', 'AbortError'));
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

function parseRetryAfterMs(headerValue: string | null, nowMs: number): number | null {
  if (!headerValue) return null;
  const trimmed = headerValue.trim();
  const seconds = Number(trimmed);
  if (Number.isFinite(seconds) && seconds >= 0) {
    return Math.round(seconds * 1000);
  }
  const dateMs = Date.parse(trimmed);
  if (Number.isFinite(dateMs)) {
    return Math.max(0, dateMs - nowMs);
  }
  return null;
}

function createAbortError(message = 'Requisição cancelada.'): Error {
  if (typeof DOMException !== 'undefined') {
    return new DOMException(message, 'AbortError');
  }
  const err = new Error(message);
  err.name = 'AbortError';
  return err;
}

function isAbortError(error: unknown): boolean {
  return (
    (error instanceof Error && error.name === 'AbortError') ||
    (typeof DOMException !== 'undefined' &&
      error instanceof DOMException &&
      error.name === 'AbortError')
  );
}

/**
 * Consulta um único produto para um ponto no Open-Meteo.
 * Regras de rede da Etapa 01:
 * - Prazo de 25 s por tentativa.
 * - No máximo 1 repetição automática para erro transitório de rede ou HTTP 5xx (com jitter).
 * - Em HTTP 429, respeita `Retry-After` e não repete imediatamente.
 * - Em HTTP 4xx (ex.: 400), não repete automaticamente.
 */
export async function fetchOpenMeteoProduct(
  pointId: PointId,
  product: Product,
  options: FetchProductOptions = {},
): Promise<ForecastSeries> {
  const fetchFn: FetchLike = options.fetchFn ?? fetch.bind(globalThis);
  const nowFn = options.now ?? (() => new Date());
  const timeoutMs = options.timeoutMs ?? LIMITS.REQUEST_TIMEOUT_MS;
  const maxRetries = options.maxRetries ?? LIMITS.MAX_TRANSIENT_RETRIES;
  const sleepFn = options.sleepFn ?? defaultSleep;
  const randomFn = options.randomFn ?? Math.random;
  const externalSignal = options.signal;

  const url = buildOpenMeteoUrl(pointId, product);
  let lastSeries: ForecastSeries | null = null;

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    if (externalSignal?.aborted) {
      throw createAbortError('Consulta cancelada pelo usuário ou troca de ponto.');
    }

    const attemptController = new AbortController();
    let timedOut = false;

    const onExternalAbort = () => {
      attemptController.abort(externalSignal?.reason ?? createAbortError());
    };
    externalSignal?.addEventListener('abort', onExternalAbort, { once: true });

    const timeoutId = setTimeout(() => {
      timedOut = true;
      attemptController.abort(createAbortError(`Tempo esgotado após ${timeoutMs / 1000}s.`));
    }, timeoutMs);

    try {
      const response = await fetchFn(url, {
        method: 'GET',
        headers: { Accept: 'application/json' },
        signal: attemptController.signal,
      });

      const nowIso = nowFn().toISOString();

      if (!response.ok) {
        let errorReason = `HTTP ${response.status} ${response.statusText || ''}`.trim();
        try {
          const body = (await response.json()) as { reason?: string };
          if (body && typeof body.reason === 'string' && body.reason.trim()) {
            errorReason = `${errorReason}: ${body.reason.trim()}`;
          }
        } catch {
          // ignora corpo não JSON em erro HTTP
        }

        if (response.status === 429) {
          const retryAfterMs = parseRetryAfterMs(
            response.headers.get('Retry-After'),
            nowFn().getTime(),
          );
          return createFailedSeries(
            pointId,
            product,
            nowIso,
            `Limite de requisições atingido (HTTP 429). ${retryAfterMs ? `Tente novamente em ${Math.ceil(retryAfterMs / 1000)}s.` : 'Aguarde antes de tentar novamente.'}`,
            429,
            retryAfterMs,
          );
        }

        // Não repete erro 4xx (parâmetros / cliente)
        if (response.status >= 400 && response.status < 500) {
          return createFailedSeries(
            pointId,
            product,
            nowIso,
            errorReason,
            response.status,
          );
        }

        // Erro 5xx: elegível para até 1 retry transitório
        lastSeries = createFailedSeries(
          pointId,
          product,
          nowIso,
          errorReason,
          response.status,
        );
        if (attempt < maxRetries) {
          const delay =
            LIMITS.RETRY_BASE_DELAY_MS +
            Math.floor(randomFn() * LIMITS.RETRY_JITTER_MS);
          await sleepFn(delay, externalSignal);
          continue;
        }
        return lastSeries;
      }

      const json: unknown = await response.json();
      return adaptOpenMeteoResponse(pointId, product, json, nowIso, response.status);
    } catch (error) {
      if (externalSignal?.aborted) {
        throw createAbortError('Consulta cancelada pelo usuário ou troca de ponto.');
      }
      const nowIso = nowFn().toISOString();
      const message = timedOut
        ? `Tempo limite excedido (${Math.round(timeoutMs / 1000)} s).`
        : isAbortError(error)
          ? 'Requisição cancelada.'
          : sanitizeErrorMessage(error);

      lastSeries = createFailedSeries(pointId, product, nowIso, message, null);
      if (attempt < maxRetries) {
        const delay =
          LIMITS.RETRY_BASE_DELAY_MS +
          Math.floor(randomFn() * LIMITS.RETRY_JITTER_MS);
        await sleepFn(delay, externalSignal);
        continue;
      }
      return lastSeries;
    } finally {
      clearTimeout(timeoutId);
      externalSignal?.removeEventListener('abort', onExternalAbort);
    }
  }

  return (
    lastSeries ??
    createFailedSeries(
      pointId,
      product,
      nowFn().toISOString(),
      'Falha desconhecida na consulta.',
    )
  );
}

/**
 * Executa um ciclo completo de até 5 requisições (4 modelos + produto automático)
 * para um ponto usando `Promise.allSettled`. Nunca mistura séries de ciclos anteriores.
 */
export async function fetchForecastCycle(
  pointId: PointId,
  options: FetchCycleOptions = {},
): Promise<ForecastCycle> {
  const nowFn = options.now ?? (() => new Date());
  const referenceDate = nowFn();
  const referenceAtUtc = referenceDate.toISOString();
  const windowHoursUtc = buildForecastWindowUtc(
    referenceDate,
    LIMITS.MAX_FORECAST_HOURS,
  );
  const products = options.products ?? ALL_PRODUCTS;

  const settled = await Promise.allSettled(
    products.map((product) => fetchOpenMeteoProduct(pointId, product, options)),
  );

  // Se o sinal externo foi cancelado durante o ciclo, propaga o cancelamento
  if (options.signal?.aborted) {
    throw createAbortError('Ciclo cancelado devido a nova consulta ou troca de ponto.');
  }

  const seriesByProduct = {} as Record<Product, ForecastSeries>;
  const issues: string[] = [];
  let fetchedAtUtc: string | null = null;

  ALL_PRODUCTS.forEach((product) => {
    const idx = products.indexOf(product);
    if (idx === -1) {
      seriesByProduct[product] = createFailedSeries(
        pointId,
        product,
        referenceAtUtc,
        'Produto não solicitado neste ciclo.',
      );
      return;
    }
    const res = settled[idx]!;
    if (res.status === 'fulfilled') {
      seriesByProduct[product] = res.value;
      if (res.value.fetchedAtUtc && res.value.status !== 'failed') {
        if (!fetchedAtUtc || res.value.fetchedAtUtc > fetchedAtUtc) {
          fetchedAtUtc = res.value.fetchedAtUtc;
        }
      }
      if (res.value.status === 'failed') {
        issues.push(`${product}: ${res.value.issues[0] ?? 'falha na consulta'}`);
      }
    } else {
      if (isAbortError(res.reason)) {
        throw createAbortError('Ciclo cancelado.');
      }
      const msg = sanitizeErrorMessage(res.reason);
      seriesByProduct[product] = createFailedSeries(
        pointId,
        product,
        referenceAtUtc,
        msg,
      );
      issues.push(`${product}: ${msg}`);
    }
  });

  const cycleId = `${pointId}_${referenceAtUtc}`;

  return {
    cycleId,
    pointId,
    referenceAtUtc,
    fetchedAtUtc,
    attemptedAtUtc: nowFn().toISOString(),
    windowStartUtc: windowHoursUtc[0] ?? referenceAtUtc,
    windowEndUtc: windowHoursUtc[windowHoursUtc.length - 1] ?? referenceAtUtc,
    windowHoursUtc,
    seriesByProduct,
    fromCache: false,
    storageAvailable: options.storageAvailable ?? true,
    issues,
  };
}
