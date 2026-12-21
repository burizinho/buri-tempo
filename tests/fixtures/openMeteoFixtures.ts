import { MODEL_VARIABLES } from '../../src/config/index.ts';
import type {
  ModelProduct,
  ModelVariableKey,
  PointId,
  Product,
} from '../../src/config/index.ts';
import { buildForecastWindowUtc } from '../../src/domain/time.ts';
import type {
  ForecastCycle,
  ForecastSeries,
  RawOpenMeteoPayload,
  SeriesHour,
} from '../../src/domain/types.ts';
import { createFailedSeries } from '../../src/providers/openMeteo/validate.ts';

/**
 * Fixtures estritamente sintéticas para testes automatizados.
 * Nunca são incluídas no app em produção.
 */
export function makeRawModelPayload(
  timesUnixSec: number[],
  overrides: Partial<Record<ModelVariableKey, (number | null)[]>> = {},
  options: { lat?: number; lon?: number; elevation?: number } = {},
): RawOpenMeteoPayload {
  const hourly: Record<string, unknown> = { time: timesUnixSec };
  const hourly_units: Record<string, string> = {};

  const defaults: Record<ModelVariableKey, { val: number | null; unit: string }> = {
    temperature_2m: { val: 25.0, unit: '°C' },
    relative_humidity_2m: { val: 65, unit: '%' },
    dew_point_2m: { val: 18.0, unit: '°C' },
    apparent_temperature: { val: 26.5, unit: '°C' },
    precipitation: { val: 0, unit: 'mm' },
    pressure_msl: { val: 1013.2, unit: 'hPa' },
    cloud_cover: { val: 40, unit: '%' },
    wind_speed_10m: { val: 10, unit: 'km/h' },
    wind_direction_10m: { val: 120, unit: '°' },
    wind_gusts_10m: { val: 18, unit: 'km/h' },
    shortwave_radiation: { val: 350, unit: 'W/m²' },
    cape: { val: 200, unit: 'J/kg' },
  };

  for (const v of MODEL_VARIABLES) {
    hourly_units[v] = defaults[v].unit;
    hourly[v] = overrides[v] ?? timesUnixSec.map(() => defaults[v].val);
  }

  return {
    latitude: options.lat ?? -23.75,
    longitude: options.lon ?? -48.5,
    elevation: options.elevation ?? 610,
    generationtime_ms: 0.4,
    utc_offset_seconds: 0,
    timezone: 'GMT',
    timezone_abbreviation: 'GMT',
    hourly_units,
    hourly,
  };
}

export function makeRawAutoPayload(
  timesUnixSec: number[],
  probabilities: (number | null)[],
): RawOpenMeteoPayload {
  return {
    latitude: -23.75,
    longitude: -48.5,
    elevation: 610,
    generationtime_ms: 0.2,
    utc_offset_seconds: 0,
    timezone: 'GMT',
    timezone_abbreviation: 'GMT',
    hourly_units: { precipitation_probability: '%' },
    hourly: {
      time: timesUnixSec,
      precipitation_probability: probabilities,
    },
  };
}

export function makeModelSeries(
  pointId: PointId,
  product: ModelProduct,
  hoursUtc: string[],
  valueBuilder: (
    iso: string,
    index: number,
  ) => Partial<Record<ModelVariableKey, number | null>>,
  fetchedAtUtc = '2026-12-21T15:20:00.000Z',
): ForecastSeries {
  const hours: SeriesHour[] = hoursUtc.map((iso, i) => ({
    validAtUtc: iso,
    values: {
      temperature_2m: 25,
      relative_humidity_2m: 60,
      dew_point_2m: 16,
      apparent_temperature: 25,
      precipitation: 0,
      pressure_msl: 1013,
      cloud_cover: 30,
      wind_speed_10m: 10,
      wind_direction_10m: 90,
      wind_gusts_10m: 15,
      shortwave_radiation: 200,
      cape: 100,
      ...valueBuilder(iso, i),
    },
  }));

  return {
    pointId,
    product,
    requested:
      pointId === 'buri-sede'
        ? { lat: -23.8, lon: -48.58333 }
        : { lat: -23.71667, lon: -48.48333 },
    returned: { lat: -23.75, lon: -48.5, elevationM: 610 },
    fetchedAtUtc,
    attemptedAtUtc: fetchedAtUtc,
    issuedAtUtc: null,
    status: 'ok',
    httpStatus: 200,
    retryAfterMs: null,
    units: {
      temperature_2m: '°C',
      precipitation: 'mm',
      wind_speed_10m: 'km/h',
      wind_direction_10m: '°',
    },
    hours,
    issues: [],
    rawResponse: null,
  };
}

export function makeAutoSeries(
  pointId: PointId,
  hoursUtc: string[],
  probBuilder: (iso: string, index: number) => number | null,
  fetchedAtUtc = '2026-12-21T15:20:00.000Z',
): ForecastSeries {
  return {
    pointId,
    product: 'auto',
    requested:
      pointId === 'buri-sede'
        ? { lat: -23.8, lon: -48.58333 }
        : { lat: -23.71667, lon: -48.48333 },
    returned: { lat: -23.75, lon: -48.5, elevationM: 610 },
    fetchedAtUtc,
    attemptedAtUtc: fetchedAtUtc,
    issuedAtUtc: null,
    status: 'ok',
    httpStatus: 200,
    retryAfterMs: null,
    units: { precipitation_probability: '%' },
    hours: hoursUtc.map((iso, i) => ({
      validAtUtc: iso,
      values: { precipitation_probability: probBuilder(iso, i) },
    })),
    issues: [],
    rawResponse: null,
  };
}

export function makeCycle(
  pointId: PointId,
  referenceAtUtc: string,
  seriesOverrides: Partial<Record<Product, ForecastSeries>> = {},
  hoursCount = 4,
): ForecastCycle {
  const windowHoursUtc = buildForecastWindowUtc(referenceAtUtc, hoursCount);
  const seriesByProduct: Record<Product, ForecastSeries> = {
    ecmwf_ifs:
      seriesOverrides.ecmwf_ifs ??
      makeModelSeries(pointId, 'ecmwf_ifs', windowHoursUtc, () => ({}), referenceAtUtc),
    gfs_global:
      seriesOverrides.gfs_global ??
      makeModelSeries(pointId, 'gfs_global', windowHoursUtc, () => ({}), referenceAtUtc),
    icon_global:
      seriesOverrides.icon_global ??
      makeModelSeries(pointId, 'icon_global', windowHoursUtc, () => ({}), referenceAtUtc),
    gem_global:
      seriesOverrides.gem_global ??
      makeModelSeries(pointId, 'gem_global', windowHoursUtc, () => ({}), referenceAtUtc),
    auto:
      seriesOverrides.auto ??
      makeAutoSeries(pointId, windowHoursUtc, () => 20, referenceAtUtc),
  };

  const anyOk = Object.values(seriesByProduct).some(
    (s) => s.status !== 'failed' && s.hours.length > 0,
  );

  return {
    cycleId: `${pointId}_${referenceAtUtc}`,
    pointId,
    referenceAtUtc,
    fetchedAtUtc: anyOk ? referenceAtUtc : null,
    attemptedAtUtc: referenceAtUtc,
    windowStartUtc: windowHoursUtc[0] ?? referenceAtUtc,
    windowEndUtc: windowHoursUtc[windowHoursUtc.length - 1] ?? referenceAtUtc,
    windowHoursUtc,
    seriesByProduct,
    fromCache: false,
    storageAvailable: true,
    issues: [],
  };
}

export function makeFailedCycle(
  pointId: PointId,
  attemptedAtUtc: string,
): ForecastCycle {
  const windowHoursUtc = buildForecastWindowUtc(attemptedAtUtc, 4);
  return {
    cycleId: `${pointId}_${attemptedAtUtc}`,
    pointId,
    referenceAtUtc: attemptedAtUtc,
    fetchedAtUtc: null,
    attemptedAtUtc,
    windowStartUtc: windowHoursUtc[0] ?? attemptedAtUtc,
    windowEndUtc: windowHoursUtc[windowHoursUtc.length - 1] ?? attemptedAtUtc,
    windowHoursUtc,
    seriesByProduct: {
      ecmwf_ifs: createFailedSeries(pointId, 'ecmwf_ifs', attemptedAtUtc, 'Sem rede'),
      gfs_global: createFailedSeries(pointId, 'gfs_global', attemptedAtUtc, 'Sem rede'),
      icon_global: createFailedSeries(pointId, 'icon_global', attemptedAtUtc, 'Sem rede'),
      gem_global: createFailedSeries(pointId, 'gem_global', attemptedAtUtc, 'Sem rede'),
      auto: createFailedSeries(pointId, 'auto', attemptedAtUtc, 'Sem rede'),
    },
    fromCache: false,
    storageAvailable: true,
    issues: ['Sem rede'],
  };
}
