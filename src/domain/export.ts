import {
  ALL_PRODUCTS,
  APP_VERSION,
  ATTRIBUTIONS,
  MODEL_VARIABLES,
  POINTS,
  PRODUCTS,
  SCHEMA_VERSION,
  TIMEZONE_LOCAL,
} from '../config/index.ts';
import type { ModelVariableKey, Product } from '../config/index.ts';
import {
  evaluateFreshness,
  formatFilenameTimestampUtc,
} from './time.ts';
import type {
  DailySummary,
  ExportPayload,
  ExportProductRecord,
  ForecastCycle,
  HourlyConsensus,
} from './types.ts';

export function getExportFilename(cycle: ForecastCycle): string {
  const timestamp = formatFilenameTimestampUtc(
    cycle.fetchedAtUtc ?? cycle.attemptedAtUtc,
  );
  return `buri-tempo_${cycle.pointId}_${timestamp}.json`;
}

export function buildExportPayload(
  cycle: ForecastCycle,
  hourlyConsensus: readonly HourlyConsensus[],
  dailySummaries: readonly DailySummary[],
  exportedAtUtc: string = new Date().toISOString(),
): ExportPayload {
  const pointCfg = POINTS[cycle.pointId];
  const freshness = evaluateFreshness(
    cycle.fetchedAtUtc,
    cycle.windowHoursUtc,
    exportedAtUtc,
  );

  const products = {} as Record<Product, ExportProductRecord>;
  for (const product of ALL_PRODUCTS) {
    const series = cycle.seriesByProduct[product];
    const prodCfg = PRODUCTS[product];
    products[product] = {
      product,
      role: prodCfg.role,
      status: series.status,
      requested: series.requested,
      returned: series.returned,
      fetchedAtUtc: series.fetchedAtUtc,
      attemptedAtUtc: series.attemptedAtUtc,
      issuedAtUtc: series.issuedAtUtc,
      httpStatus: series.httpStatus,
      units: series.units,
      hourCount: series.hours.length,
      issues: series.issues,
      normalizedHours: series.hours,
      rawResponse: series.rawResponse ?? null,
    };
  }

  const scalarKeys = MODEL_VARIABLES.filter(
    (k): k is Exclude<ModelVariableKey, 'wind_direction_10m' | 'precipitation'> =>
      k !== 'wind_direction_10m' && k !== 'precipitation',
  );

  return {
    schemaVersion: SCHEMA_VERSION,
    appVersion: APP_VERSION,
    exportedAtUtc,
    algorithm: {
      name: 'median-uncalibrated',
      description:
        'Mediana escalar simples entre os 4 modelos numéricos individuais (ECMWF IFS, NOAA GFS, DWD ICON e ECCC GEM), sem calibração local. O produto automático Open-Meteo é excluído da mediana.',
      calibrated: false,
      autoIncludedInConsensus: false,
      windDirectionMethod: 'per_model_no_angular_median',
    },
    point: {
      id: pointCfg.id,
      name: pointCfg.name,
      latitude: pointCfg.latitude,
      longitude: pointCfg.longitude,
      cadastralRef: pointCfg.cadastralRef,
      altCadastralRefs: pointCfg.altCadastralRefs,
    },
    timezone: TIMEZONE_LOCAL,
    fromCache: cycle.fromCache,
    freshness,
    cycle: {
      cycleId: cycle.cycleId,
      referenceAtUtc: cycle.referenceAtUtc,
      fetchedAtUtc: cycle.fetchedAtUtc,
      attemptedAtUtc: cycle.attemptedAtUtc,
      windowStartUtc: cycle.windowStartUtc,
      windowEndUtc: cycle.windowEndUtc,
      expectedHours: cycle.windowHoursUtc.length,
    },
    attributions: ATTRIBUTIONS.map((a) => ({ ...a })),
    products,
    automaticProbability: hourlyConsensus.map((h) => ({
      validAtUtc: h.validAtUtc,
      intervalStartUtc: h.intervalStartUtc,
      precipitation_probability: h.precipitationProbability.value,
    })),
    consensusByHour: hourlyConsensus.map((h) => {
      const variables = {} as ExportPayload['consensusByHour'][number]['variables'];
      for (const key of scalarKeys) {
        const s = h.scalars[key];
        variables[key] = {
          median: s.median,
          min: s.min,
          max: s.max,
          count: s.count,
          participants: s.participants,
          coverage: s.coverage,
          valuesByModel: s.valuesByModel,
        };
      }
      return {
        validAtUtc: h.validAtUtc,
        localDateKey: h.localDateKey,
        precipLocalDateKey: h.precipLocalDateKey,
        intervalLabel: h.intervalLabel,
        precipitationProbability: h.precipitationProbability.value,
        precipitation: {
          median: h.precipitation.median,
          min: h.precipitation.min,
          max: h.precipitation.max,
          count: h.precipitation.count,
          participants: h.precipitation.participants,
          wetModelsCount: h.precipitation.wetModelsCount,
          wetModels: h.precipitation.wetModels,
          valuesByModel: h.precipitation.valuesByModel,
        },
        variables,
        windDirection: h.windDirection.entries,
      };
    }),
    dailySummaries: [...dailySummaries],
    notes: [
      'Valores null indicam ausência real de dado; nunca são convertidos em zero.',
      'A faixa min–max expressa divergência entre modelos, não margem de erro nem intervalo de confiança.',
      'Previsões representam a célula de grade do modelo e não equivalem a medições dos postos cadastrais.',
      'Dados não arredondados são preservados nesta exportação em UTF-8.',
    ],
  };
}

export function serializeExportPayload(payload: ExportPayload): string {
  return JSON.stringify(payload, null, 2);
}

export function downloadExportJson(
  cycle: ForecastCycle,
  hourlyConsensus: readonly HourlyConsensus[],
  dailySummaries: readonly DailySummary[],
  exportedAtUtc?: string,
): { filename: string; json: string } {
  const payload = buildExportPayload(
    cycle,
    hourlyConsensus,
    dailySummaries,
    exportedAtUtc,
  );
  const json = serializeExportPayload(payload);
  const filename = getExportFilename(cycle);

  if (typeof document !== 'undefined' && typeof URL.createObjectURL === 'function') {
    const blob = new Blob([json], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  return { filename, json };
}
