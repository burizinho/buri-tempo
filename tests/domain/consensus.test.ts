import { describe, expect, it } from 'vitest';
import {
  buildForecastWindowUtc,
  calculateMedian,
  computeDailySummaries,
  computeHourlyConsensusList,
  computeTotalsMedian,
  degreesToCompassSector,
  formatPrecipitation,
  formatProbability,
  formatVariableValue,
  getPrecipLocalDateKey,
  getLocalDateKey,
} from '../../src/domain/index.ts';
import { createFailedSeries } from '../../src/providers/openMeteo/validate.ts';
import {
  makeAutoSeries,
  makeCycle,
  makeModelSeries,
} from '../fixtures/openMeteoFixtures.ts';

describe('Domínio — Consenso, tempo e formatação (T01–T05, T08–T11, T20, T22)', () => {
  it('T01: temperaturas 28, 30, 31 e 33 resultam em mediana 30,5 °C, faixa 28–33 e 4 participantes', () => {
    const ref = '2026-12-21T15:20:00.000Z';
    const [h0] = buildForecastWindowUtc(ref, 1);
    const cycle = makeCycle(
      'buri-sede',
      ref,
      {
        ecmwf_ifs: makeModelSeries('buri-sede', 'ecmwf_ifs', [h0!], () => ({ temperature_2m: 28 })),
        gfs_global: makeModelSeries('buri-sede', 'gfs_global', [h0!], () => ({ temperature_2m: 30 })),
        icon_global: makeModelSeries('buri-sede', 'icon_global', [h0!], () => ({ temperature_2m: 31 })),
        gem_global: makeModelSeries('buri-sede', 'gem_global', [h0!], () => ({ temperature_2m: 33 })),
      },
      1,
    );

    const [consensus] = computeHourlyConsensusList(cycle, ref);
    expect(consensus!.scalars.temperature_2m.median).toBe(30.5);
    expect(consensus!.scalars.temperature_2m.min).toBe(28);
    expect(consensus!.scalars.temperature_2m.max).toBe(33);
    expect(consensus!.scalars.temperature_2m.count).toBe(4);
    expect(consensus!.scalars.temperature_2m.coverage).toBe('full');
  });

  it('T02: chuva 0, 0, 0 e 1,7 mm com chance automática 31% preserva mediana zero, 1 modelo com chuva e chance 31%', () => {
    const ref = '2026-12-21T15:20:00.000Z';
    const [h0] = buildForecastWindowUtc(ref, 1);
    const cycle = makeCycle(
      'buri-sede',
      ref,
      {
        ecmwf_ifs: makeModelSeries('buri-sede', 'ecmwf_ifs', [h0!], () => ({ precipitation: 0 })),
        gfs_global: makeModelSeries('buri-sede', 'gfs_global', [h0!], () => ({ precipitation: 0 })),
        icon_global: makeModelSeries('buri-sede', 'icon_global', [h0!], () => ({ precipitation: 0 })),
        gem_global: makeModelSeries('buri-sede', 'gem_global', [h0!], () => ({ precipitation: 1.7 })),
        auto: makeAutoSeries('buri-sede', [h0!], () => 31),
      },
      1,
    );

    const [consensus] = computeHourlyConsensusList(cycle, ref);
    expect(consensus!.precipitation.median).toBe(0);
    expect(consensus!.precipitation.wetModelsCount).toBe(1);
    expect(consensus!.precipitation.wetModels).toEqual(['gem_global']);
    expect(consensus!.precipitation.medianIsZeroWithWetModel).toBe(true);
    expect(consensus!.precipitation.min).toBe(0);
    expect(consensus!.precipitation.max).toBe(1.7);
    expect(consensus!.precipitationProbability.value).toBe(31);
    expect(consensus!.precipitationProbability.source).toBe('auto');
  });

  it('T03: valores null, 0, 2 e 4 resultam em mediana 2 com 3 participantes', () => {
    expect(calculateMedian([null, 0, 2, 4])).toBe(2);
    const ref = '2026-12-21T15:20:00.000Z';
    const [h0] = buildForecastWindowUtc(ref, 1);
    const cycle = makeCycle(
      'buri-sede',
      ref,
      {
        ecmwf_ifs: makeModelSeries('buri-sede', 'ecmwf_ifs', [h0!], () => ({ precipitation: null })),
        gfs_global: makeModelSeries('buri-sede', 'gfs_global', [h0!], () => ({ precipitation: 0 })),
        icon_global: makeModelSeries('buri-sede', 'icon_global', [h0!], () => ({ precipitation: 2 })),
        gem_global: makeModelSeries('buri-sede', 'gem_global', [h0!], () => ({ precipitation: 4 })),
      },
      1,
    );

    const [consensus] = computeHourlyConsensusList(cycle, ref);
    expect(consensus!.precipitation.median).toBe(2);
    expect(consensus!.precipitation.count).toBe(3);
    expect(consensus!.precipitation.coverage).toBe('partial');
  });

  it('T04: apenas uma leitura gera cobertura single sem faixa; nenhuma gera unavailable', () => {
    const ref = '2026-12-21T15:20:00.000Z';
    const [h0] = buildForecastWindowUtc(ref, 1);
    const singleCycle = makeCycle(
      'buri-sede',
      ref,
      {
        ecmwf_ifs: makeModelSeries('buri-sede', 'ecmwf_ifs', [h0!], () => ({ temperature_2m: 24 })),
        gfs_global: createFailedSeries('buri-sede', 'gfs_global', ref, 'falha'),
        icon_global: createFailedSeries('buri-sede', 'icon_global', ref, 'falha'),
        gem_global: createFailedSeries('buri-sede', 'gem_global', ref, 'falha'),
      },
      1,
    );

    const [c1] = computeHourlyConsensusList(singleCycle, ref);
    expect(c1!.scalars.temperature_2m.median).toBe(24);
    expect(c1!.scalars.temperature_2m.min).toBeNull();
    expect(c1!.scalars.temperature_2m.max).toBeNull();
    expect(c1!.scalars.temperature_2m.coverage).toBe('single');

    const emptyCycle = makeCycle(
      'buri-sede',
      ref,
      {
        ecmwf_ifs: createFailedSeries('buri-sede', 'ecmwf_ifs', ref, 'falha'),
        gfs_global: createFailedSeries('buri-sede', 'gfs_global', ref, 'falha'),
        icon_global: createFailedSeries('buri-sede', 'icon_global', ref, 'falha'),
        gem_global: createFailedSeries('buri-sede', 'gem_global', ref, 'falha'),
      },
      1,
    );
    const [c0] = computeHourlyConsensusList(emptyCycle, ref);
    expect(c0!.scalars.temperature_2m.median).toBeNull();
    expect(c0!.scalars.temperature_2m.count).toBe(0);
    expect(c0!.scalars.temperature_2m.coverage).toBe('unavailable');
  });

  it('T05: vento de 359° e 1° é exibido separadamente por modelo, nunca virando direção sul (180°)', () => {
    const ref = '2026-12-21T15:20:00.000Z';
    const [h0] = buildForecastWindowUtc(ref, 1);
    const cycle = makeCycle(
      'buri-sede',
      ref,
      {
        ecmwf_ifs: makeModelSeries('buri-sede', 'ecmwf_ifs', [h0!], () => ({
          wind_direction_10m: 359,
          wind_speed_10m: 12,
        })),
        gfs_global: makeModelSeries('buri-sede', 'gfs_global', [h0!], () => ({
          wind_direction_10m: 1,
          wind_speed_10m: 12,
        })),
        icon_global: makeModelSeries('buri-sede', 'icon_global', [h0!], () => ({
          wind_direction_10m: null,
          wind_speed_10m: 1,
        })),
        gem_global: makeModelSeries('buri-sede', 'gem_global', [h0!], () => ({
          wind_direction_10m: null,
          wind_speed_10m: null,
        })),
      },
      1,
    );

    const [consensus] = computeHourlyConsensusList(cycle, ref);
    expect(degreesToCompassSector(359)).toBe('N');
    expect(degreesToCompassSector(1)).toBe('N');
    expect(consensus!.windDirection.entries.find((e) => e.product === 'ecmwf_ifs')?.sector).toBe('N');
    expect(consensus!.windDirection.entries.find((e) => e.product === 'gfs_global')?.sector).toBe('N');
    expect(consensus!.windDirection.entries.find((e) => e.product === 'icon_global')?.isCalm).toBe(true);
    expect(consensus!.windDirection.entries.find((e) => e.product === 'icon_global')?.sector).toBeNull();
    expect(consensus!.windDirection.entries.some((e) => e.sector === 'S')).toBe(false);
  });

  it('T08: 21/12/2026 às 15h20 UTC gera primeira previsão às 13h de Buri, com chuva de 12h–13h', () => {
    const ref = '2026-12-21T15:20:00.000Z';
    const cycle = makeCycle('buri-sede', ref, {}, 2);
    const [first] = computeHourlyConsensusList(cycle, ref);
    expect(first!.validAtUtc).toBe('2026-12-21T16:00:00.000Z');
    expect(first!.localTimeLabel).toBe('13:00');
    expect(first!.intervalLabel).toBe('12h–13h');
    expect(first!.isFirstOngoingWindow).toBe(true);
  });

  it('T09: precipitação em 22/12/2026 às 03h UTC conta no intervalo 23h–00h de 21/12 em Buri', () => {
    const iso = '2026-12-22T03:00:00.000Z';
    expect(getLocalDateKey(iso)).toBe('2026-12-22'); // instante: 00h de 22/12
    expect(getPrecipLocalDateKey(iso)).toBe('2026-12-21'); // intervalo 23h–00h de 21/12
  });

  it('T10: totais A=[0,10], B=[10,0], C=[0,0] geram mediana dos totais igual a 10 mm', () => {
    const result = computeTotalsMedian([
      { model: 'ecmwf_ifs', intervals: [0, 10] },
      { model: 'gfs_global', intervals: [10, 0] },
      { model: 'icon_global', intervals: [0, 0] },
      { model: 'gem_global', intervals: [0, null] },
    ]);
    expect(result.median).toBe(10);
    expect(result.participants).toEqual(['ecmwf_ifs', 'gfs_global', 'icon_global']);
    expect(result.excluded).toEqual(['gem_global']);
  });

  it('T11: janela de 168 h preserva lacunas quando um modelo tem horizonte menor', () => {
    const ref = '2026-12-21T15:20:00.000Z';
    const fullWindow = buildForecastWindowUtc(ref, 168);
    const shortWindow = fullWindow.slice(0, 72);

    const cycle = makeCycle(
      'buri-sede',
      ref,
      {
        gem_global: makeModelSeries('buri-sede', 'gem_global', shortWindow, () => ({
          temperature_2m: 22,
        })),
      },
      168,
    );

    const hourly = computeHourlyConsensusList(cycle, ref);
    expect(hourly).toHaveLength(168);
    expect(hourly[71]!.scalars.temperature_2m.count).toBe(4);
    expect(hourly[72]!.scalars.temperature_2m.count).toBe(3);
    expect(hourly[72]!.scalars.temperature_2m.valuesByModel.gem_global).toBeNull();

    const daily = computeDailySummaries(hourly, ref);
    // 168h a partir das 13h de 21/12 alcança 8 datas civis
    expect(daily.length).toBeGreaterThanOrEqual(7);
    expect(daily.length).toBeLessThanOrEqual(8);
  });

  it('T20: quando só o produto automático responde, exibe chance sem fabricar temperaturas', () => {
    const ref = '2026-12-21T15:20:00.000Z';
    const [h0] = buildForecastWindowUtc(ref, 1);
    const cycle = makeCycle(
      'buri-sede',
      ref,
      {
        ecmwf_ifs: createFailedSeries('buri-sede', 'ecmwf_ifs', ref, 'offline'),
        gfs_global: createFailedSeries('buri-sede', 'gfs_global', ref, 'offline'),
        icon_global: createFailedSeries('buri-sede', 'icon_global', ref, 'offline'),
        gem_global: createFailedSeries('buri-sede', 'gem_global', ref, 'offline'),
        auto: makeAutoSeries('buri-sede', [h0!], () => 45),
      },
      1,
    );

    const [consensus] = computeHourlyConsensusList(cycle, ref);
    expect(consensus!.precipitationProbability.value).toBe(45);
    expect(consensus!.scalars.temperature_2m.median).toBeNull();
    expect(consensus!.precipitation.median).toBeNull();
  });

  it('T22: diferencia 0%, chuva ausente, traço < 0,1 mm e temperatura negativa válida', () => {
    expect(formatProbability(0)).toBe('0%');
    expect(formatProbability(null)).toBe('Chance indisponível');
    expect(formatPrecipitation(0)).toBe('0,0 mm');
    expect(formatPrecipitation(0.04)).toBe('< 0,1 mm');
    expect(formatPrecipitation(null)).toBe('—');
    expect(formatVariableValue('temperature_2m', -2.3)).toBe('-2,3 °C');
  });
});
