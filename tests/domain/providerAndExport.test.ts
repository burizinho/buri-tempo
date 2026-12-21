import { describe, expect, it, vi } from 'vitest';
import {
  buildExportPayload,
  computeDailySummaries,
  computeHourlyConsensusList,
  getExportFilename,
  serializeExportPayload,
} from '../../src/domain/index.ts';
import {
  adaptOpenMeteoResponse,
  buildOpenMeteoUrl,
  createFailedSeries,
  fetchForecastCycle,
  fetchOpenMeteoProduct,
} from '../../src/providers/openMeteo/index.ts';
import {
  makeAutoSeries,
  makeCycle,
  makeModelSeries,
  makeRawAutoPayload,
  makeRawModelPayload,
} from '../fixtures/openMeteoFixtures.ts';

describe('Provedor Open-Meteo e Exportação JSON (T06, T07, T12, T15, T16, T17)', () => {
  it('constrói URLs exatas com um único hourly e omite models para auto', () => {
    const ecmwfUrl = new URL(buildOpenMeteoUrl('buri-sede', 'ecmwf_ifs'));
    expect(ecmwfUrl.searchParams.get('latitude')).toBe('-23.8');
    expect(ecmwfUrl.searchParams.get('longitude')).toBe('-48.58333');
    expect(ecmwfUrl.searchParams.get('timezone')).toBe('GMT');
    expect(ecmwfUrl.searchParams.get('timeformat')).toBe('unixtime');
    expect(ecmwfUrl.searchParams.get('forecast_days')).toBe('8');
    expect(ecmwfUrl.searchParams.get('models')).toBe('ecmwf_ifs');
    expect(ecmwfUrl.searchParams.getAll('hourly')).toHaveLength(1);
    expect(ecmwfUrl.searchParams.get('hourly')).toContain('temperature_2m');

    const autoUrl = new URL(buildOpenMeteoUrl('aracacu', 'auto'));
    expect(autoUrl.searchParams.get('models')).toBeNull();
    expect(autoUrl.searchParams.get('hourly')).toBe('precipitation_probability');
    expect(autoUrl.searchParams.get('latitude')).toBe('-23.71667');
  });

  it('T06: produto automático fora do ar preserva comparação dos 4 modelos com chance ausente', async () => {
    const ref = new Date('2026-12-21T15:20:00.000Z');
    const t0 = Math.floor(new Date('2026-12-21T16:00:00.000Z').getTime() / 1000);
    const fetchFn = vi.fn(async (input: string | URL | Request) => {
      const url = String(input);
      if (url.includes('precipitation_probability')) {
        return new Response('down', { status: 503 });
      }
      return new Response(JSON.stringify(makeRawModelPayload([t0])), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    const cycle = await fetchForecastCycle('buri-sede', {
      fetchFn,
      now: () => ref,
      sleepFn: async () => undefined,
    });

    expect(cycle.seriesByProduct.auto.status).toBe('failed');
    expect(cycle.seriesByProduct.ecmwf_ifs.status).toBe('ok');
    const [h0] = computeHourlyConsensusList(cycle, ref);
    expect(h0!.scalars.temperature_2m.count).toBe(4);
    expect(h0!.precipitationProbability.value).toBeNull();
    expect(h0!.precipitationProbability.status).toBe('unavailable');
  });

  it('T07: ordena timestamps, remove duplicatas idênticas, sinaliza conflitos e isola vetor desalinhado', () => {
    const t1 = Math.floor(new Date('2026-12-21T16:00:00.000Z').getTime() / 1000);
    const t2 = Math.floor(new Date('2026-12-21T17:00:00.000Z').getTime() / 1000);

    const payload = makeRawModelPayload([t2, t1, t1], {
      // desalinhado: tem apenas 2 itens para 3 timestamps -> cape isolado
      cape: [100, 200],
      // conflito no instante t1 para temperature_2m -> deve virar null e avisar
      temperature_2m: [30, 20, 25],
      // valor negativo inválido para precipitation -> deve virar null e avisar
      precipitation: [1.5, -2, -2],
    });

    const series = adaptOpenMeteoResponse(
      'buri-sede',
      'ecmwf_ifs',
      payload,
      '2026-12-21T15:20:00.000Z',
    );

    expect(series.status).toBe('partial');
    expect(series.hours).toHaveLength(2);
    expect(series.hours[0]!.validAtUtc).toBe('2026-12-21T16:00:00.000Z');
    expect(series.hours[0]!.values.temperature_2m).toBeNull(); // conflito
    expect(series.hours[0]!.values.precipitation).toBeNull(); // negativo inválido
    expect(series.hours[1]!.values.temperature_2m).toBe(30);
    expect(series.hours[1]!.values.precipitation).toBe(1.5);
    expect(series.hours[0]!.values.cape).toBeNull(); // série desalinhada isolada
    expect(series.issues.some((i) => i.includes('cape'))).toBe(true);
    expect(series.issues.some((i) => i.includes('conflito'))).toBe(true);
  });

  it('T12: AbortSignal cancela consulta obsoleta sem contaminar outro ponto', async () => {
    const controller = new AbortController();
    const fetchFn = vi.fn(
      (_input: string | URL | Request, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            reject(new DOMException('Aborted', 'AbortError'));
          });
        }),
    );

    const pending = fetchForecastCycle('buri-sede', {
      fetchFn,
      signal: controller.signal,
    });
    controller.abort();
    await expect(pending).rejects.toThrow();
  });

  it('T15: HTTP 400 não repete; HTTP 429 respeita Retry-After sem repetir; HTTP 500 repete 1 vez', async () => {
    // 400: 1 chamada apenas
    const fetch400 = vi.fn(
      async () => new Response(JSON.stringify({ reason: 'bad param' }), { status: 400 }),
    );
    const res400 = await fetchOpenMeteoProduct('buri-sede', 'ecmwf_ifs', {
      fetchFn: fetch400,
      sleepFn: async () => undefined,
    });
    expect(fetch400).toHaveBeenCalledTimes(1);
    expect(res400.status).toBe('failed');
    expect(res400.httpStatus).toBe(400);

    // 429: 1 chamada apenas, extrai Retry-After
    const fetch429 = vi.fn(
      async () =>
        new Response('rate limited', {
          status: 429,
          headers: { 'Retry-After': '120' },
        }),
    );
    const res429 = await fetchOpenMeteoProduct('buri-sede', 'ecmwf_ifs', {
      fetchFn: fetch429,
      sleepFn: async () => undefined,
    });
    expect(fetch429).toHaveBeenCalledTimes(1);
    expect(res429.httpStatus).toBe(429);
    expect(res429.retryAfterMs).toBe(120_000);

    // 500: tenta 2 vezes (inicial + 1 retry)
    const fetch500 = vi.fn(async () => new Response('server err', { status: 500 }));
    const res500 = await fetchOpenMeteoProduct('buri-sede', 'ecmwf_ifs', {
      fetchFn: fetch500,
      sleepFn: async () => undefined,
    });
    expect(fetch500).toHaveBeenCalledTimes(2);
    expect(res500.status).toBe('failed');
    expect(res500.httpStatus).toBe(500);
  });

  it('T16: atualização parcial não mistura modelos de ciclo anterior', async () => {
    const ref = new Date('2026-12-21T16:20:00.000Z');
    const t0 = Math.floor(new Date('2026-12-21T17:00:00.000Z').getTime() / 1000);
    const fetchFn = vi.fn(async (input: string | URL | Request) => {
      const url = String(input);
      if (url.includes('models=ecmwf_ifs')) {
        return new Response(JSON.stringify(makeRawModelPayload([t0])), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('precipitation_probability')) {
        return new Response(JSON.stringify(makeRawAutoPayload([t0], [60])), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response('err', { status: 400 });
    });

    const partialCycle = await fetchForecastCycle('buri-sede', {
      fetchFn,
      now: () => ref,
      sleepFn: async () => undefined,
    });
    const [h0] = computeHourlyConsensusList(partialCycle, ref);
    expect(h0!.scalars.temperature_2m.count).toBe(1);
    expect(h0!.scalars.temperature_2m.participants).toEqual(['ecmwf_ifs']);
    expect(h0!.precipitationProbability.value).toBe(60);
  });

  it('T17: exportação JSON gera schemaVersion, preserva null e usa o ponto correto', () => {
    const ref = '2026-12-21T15:20:00.000Z';
    const hourIso = '2026-12-21T16:00:00.000Z';
    const cycle = makeCycle(
      'aracacu',
      ref,
      {
        ecmwf_ifs: makeModelSeries('aracacu', 'ecmwf_ifs', [hourIso], () => ({
          temperature_2m: 26.4,
          precipitation: null,
        })),
        gfs_global: createFailedSeries('aracacu', 'gfs_global', ref, 'timeout'),
        icon_global: makeModelSeries('aracacu', 'icon_global', [hourIso], () => ({
          temperature_2m: 27.0,
          precipitation: 0,
        })),
        gem_global: makeModelSeries('aracacu', 'gem_global', [hourIso], () => ({
          temperature_2m: 28.0,
          precipitation: 0.4,
        })),
        auto: makeAutoSeries('aracacu', [hourIso], () => null),
      },
      1,
    );

    const hourly = computeHourlyConsensusList(cycle, ref);
    const daily = computeDailySummaries(hourly, ref);
    const payload = buildExportPayload(cycle, hourly, daily, '2026-12-21T15:25:00.000Z');
    const json = serializeExportPayload(payload);
    const parsed = JSON.parse(json) as typeof payload;

    expect(getExportFilename(cycle)).toBe('buri-tempo_aracacu_20261221T152000Z.json');
    expect(parsed.schemaVersion).toBe('1.0.0');
    expect(parsed.point.id).toBe('aracacu');
    expect(parsed.algorithm.calibrated).toBe(false);
    expect(parsed.algorithm.autoIncludedInConsensus).toBe(false);
    expect(parsed.consensusByHour[0]!.precipitationProbability).toBeNull();
    expect(parsed.consensusByHour[0]!.precipitation.valuesByModel.ecmwf_ifs).toBeNull();
    expect(parsed.products.gfs_global.status).toBe('failed');
  });
});
