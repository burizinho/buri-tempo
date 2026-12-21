import {
  LIMITS,
  MODEL_PRODUCTS,
  MODEL_VARIABLES,
} from '../config/index.ts';
import type {
  ModelProduct,
  ModelVariableKey,
  Product,
} from '../config/index.ts';
import { degreesToCompassSector } from './format.ts';
import {
  formatDayLabel,
  formatIntervalLabel,
  formatLocalTime,
  getCivilHoursCountForDateKey,
  getIntervalStartUtc,
  getLocalDateKey,
  getLocalParts,
  getPrecipLocalDateKey,
} from './time.ts';
import type {
  ConsensusCoverage,
  DailyMaxProbability,
  DailyPrecipitationSummary,
  DailySummary,
  DailyTempExtreme,
  ForecastCycle,
  ForecastSeries,
  HourlyConsensus,
  PrecipitationDetail,
  ScalarConsensus,
  WindDirectionConsensus,
  WindDirectionModelEntry,
} from './types.ts';

function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

/**
 * Calcula a mediana exata de valores finitos (antes de arredondar).
 * Com quantidade par, retorna a média dos dois centrais.
 */
export function calculateMedian(values: readonly (number | null | undefined)[]): number | null {
  const finite = values.filter(isFiniteNumber).sort((a, b) => a - b);
  const n = finite.length;
  if (n === 0) return null;
  const mid = Math.floor(n / 2);
  if (n % 2 === 1) {
    return finite[mid] ?? null;
  }
  const left = finite[mid - 1];
  const right = finite[mid];
  if (left === undefined || right === undefined) return null;
  return (left + right) / 2;
}

function getCoverage(count: number): ConsensusCoverage {
  if (count === 0) return 'unavailable';
  if (count === 1) return 'single';
  if (count < MODEL_PRODUCTS.length) return 'partial';
  return 'full';
}

function buildHourLookup(
  series: ForecastSeries | undefined,
): Map<string, ForecastSeries['hours'][number]['values']> {
  const map = new Map<string, ForecastSeries['hours'][number]['values']>();
  if (!series) return map;
  for (const h of series.hours) {
    map.set(h.validAtUtc, h.values);
  }
  return map;
}

function computeScalarConsensus(
  variable: ModelVariableKey,
  valuesByModel: Record<ModelProduct, number | null>,
): ScalarConsensus {
  const participants: ModelProduct[] = [];
  const finiteValues: number[] = [];

  for (const model of MODEL_PRODUCTS) {
    const val = valuesByModel[model];
    if (isFiniteNumber(val)) {
      participants.push(model);
      finiteValues.push(val);
    }
  }

  const count = participants.length;
  const coverage = getCoverage(count);

  if (count === 0) {
    return {
      variable,
      median: null,
      min: null,
      max: null,
      count: 0,
      participants: [],
      coverage,
      valuesByModel,
    };
  }

  const median = calculateMedian(finiteValues);
  const min = Math.min(...finiteValues);
  const max = Math.max(...finiteValues);

  return {
    variable,
    median,
    min: count === 1 ? null : min,
    max: count === 1 ? null : max,
    count,
    participants,
    coverage,
    valuesByModel,
  };
}

function computePrecipitationConsensus(
  valuesByModel: Record<ModelProduct, number | null>,
): PrecipitationDetail {
  const base = computeScalarConsensus('precipitation', valuesByModel);
  const wetModels: ModelProduct[] = [];
  for (const model of MODEL_PRODUCTS) {
    const v = valuesByModel[model];
    if (isFiniteNumber(v) && v > 0) {
      wetModels.push(model);
    }
  }
  return {
    ...base,
    variable: 'precipitation',
    wetModelsCount: wetModels.length,
    wetModels,
    medianIsZeroWithWetModel: base.median === 0 && wetModels.length > 0,
  };
}

/**
 * Nunca faz mediana aritmética de ângulos!
 * Retorna os modelos separadamente e sinaliza vento calmo.
 */
function computeWindDirectionConsensus(
  dirValues: Record<ModelProduct, number | null>,
  speedValues: Record<ModelProduct, number | null>,
): WindDirectionConsensus {
  const entries: WindDirectionModelEntry[] = MODEL_PRODUCTS.map((product) => {
    const rawDeg = dirValues[product];
    const speedKmh = speedValues[product];
    const isCalm =
      isFiniteNumber(speedKmh) && speedKmh < LIMITS.CALM_WIND_THRESHOLD_KMH;
    const validDeg = isFiniteNumber(rawDeg) ? rawDeg : null;
    return {
      product,
      degrees: validDeg,
      sector: isCalm ? null : degreesToCompassSector(validDeg),
      speedKmh: isFiniteNumber(speedKmh) ? speedKmh : null,
      isCalm,
    };
  });

  const availableCount = entries.filter((e) => e.degrees !== null).length;
  const nonCalmEntries = entries.filter((e) => !e.isCalm && e.speedKmh !== null);
  const allCalm =
    entries.some((e) => e.isCalm) && nonCalmEntries.length === 0;

  let note = 'Direção de origem exibida por modelo, sem mediana angular.';
  if (allCalm) {
    note = 'Vento calmo nos modelos disponíveis; sem direção predominante.';
  } else if (availableCount === 0) {
    note = 'Direção do vento indisponível.';
  }

  return {
    variable: 'wind_direction_10m',
    entries,
    availableCount,
    allCalm,
    note,
  };
}

/**
 * Calcula o consenso horário (mediana dos 4 modelos individuais, excluindo `auto`)
 * para cada instante da janela do ciclo.
 */
export function computeHourlyConsensusList(
  cycle: ForecastCycle,
  nowUtc: Date | string | number = cycle.referenceAtUtc,
): HourlyConsensus[] {
  const lookups: Record<Product, Map<string, ForecastSeries['hours'][number]['values']>> = {
    ecmwf_ifs: buildHourLookup(cycle.seriesByProduct.ecmwf_ifs),
    gfs_global: buildHourLookup(cycle.seriesByProduct.gfs_global),
    icon_global: buildHourLookup(cycle.seriesByProduct.icon_global),
    gem_global: buildHourLookup(cycle.seriesByProduct.gem_global),
    auto: buildHourLookup(cycle.seriesByProduct.auto),
  };

  const nowMs =
    nowUtc instanceof Date
      ? nowUtc.getTime()
      : typeof nowUtc === 'number'
        ? nowUtc
        : new Date(nowUtc).getTime();

  const scalarKeys = MODEL_VARIABLES.filter(
    (k): k is Exclude<ModelVariableKey, 'wind_direction_10m' | 'precipitation'> =>
      k !== 'wind_direction_10m' && k !== 'precipitation',
  );

  return cycle.windowHoursUtc.map((validAtUtc) => {
    const intervalStartUtc = getIntervalStartUtc(validAtUtc);
    const intervalStartMs = new Date(intervalStartUtc).getTime();
    const validMs = new Date(validAtUtc).getTime();
    const isFirstOngoingWindow = nowMs >= intervalStartMs && nowMs < validMs;

    const scalars = {} as HourlyConsensus['scalars'];
    for (const key of scalarKeys) {
      const byModel = {
        ecmwf_ifs: lookups.ecmwf_ifs.get(validAtUtc)?.[key] ?? null,
        gfs_global: lookups.gfs_global.get(validAtUtc)?.[key] ?? null,
        icon_global: lookups.icon_global.get(validAtUtc)?.[key] ?? null,
        gem_global: lookups.gem_global.get(validAtUtc)?.[key] ?? null,
      };
      scalars[key] = computeScalarConsensus(key, byModel);
    }

    const precipByModel: Record<ModelProduct, number | null> = {
      ecmwf_ifs: lookups.ecmwf_ifs.get(validAtUtc)?.precipitation ?? null,
      gfs_global: lookups.gfs_global.get(validAtUtc)?.precipitation ?? null,
      icon_global: lookups.icon_global.get(validAtUtc)?.precipitation ?? null,
      gem_global: lookups.gem_global.get(validAtUtc)?.precipitation ?? null,
    };
    const precipitation = computePrecipitationConsensus(precipByModel);

    const dirByModel: Record<ModelProduct, number | null> = {
      ecmwf_ifs: lookups.ecmwf_ifs.get(validAtUtc)?.wind_direction_10m ?? null,
      gfs_global: lookups.gfs_global.get(validAtUtc)?.wind_direction_10m ?? null,
      icon_global: lookups.icon_global.get(validAtUtc)?.wind_direction_10m ?? null,
      gem_global: lookups.gem_global.get(validAtUtc)?.wind_direction_10m ?? null,
    };
    const speedByModel: Record<ModelProduct, number | null> = {
      ecmwf_ifs: lookups.ecmwf_ifs.get(validAtUtc)?.wind_speed_10m ?? null,
      gfs_global: lookups.gfs_global.get(validAtUtc)?.wind_speed_10m ?? null,
      icon_global: lookups.icon_global.get(validAtUtc)?.wind_speed_10m ?? null,
      gem_global: lookups.gem_global.get(validAtUtc)?.wind_speed_10m ?? null,
    };
    const windDirection = computeWindDirectionConsensus(dirByModel, speedByModel);

    const probRaw = lookups.auto.get(validAtUtc)?.precipitation_probability ?? null;
    const validProb = isFiniteNumber(probRaw) ? probRaw : null;

    return {
      validAtUtc,
      localDateKey: getLocalDateKey(validAtUtc),
      precipLocalDateKey: getPrecipLocalDateKey(validAtUtc),
      intervalStartUtc,
      intervalEndUtc: validAtUtc,
      localTimeLabel: formatLocalTime(validAtUtc),
      intervalLabel: formatIntervalLabel(validAtUtc),
      isFirstOngoingWindow,
      scalars,
      precipitation,
      windDirection,
      precipitationProbability: {
        value: validProb,
        source: 'auto',
        status: validProb !== null ? 'ok' : 'unavailable',
      },
    };
  });
}

/**
 * Calcula extremos diários de temperatura (mín/máx) usando extremos horários de cada modelo
 * no período e depois mediana dos extremos por tipo.
 */
function computeDailyTempExtreme(
  hours: readonly HourlyConsensus[],
  mode: 'min' | 'max',
  expectedCivilHours: number,
): DailyTempExtreme {
  const extremes: number[] = [];
  const participants: ModelProduct[] = [];
  let maxHoursAvailableForAnyModel = 0;

  for (const model of MODEL_PRODUCTS) {
    const modelVals: number[] = [];
    for (const h of hours) {
      const v = h.scalars.temperature_2m.valuesByModel[model];
      if (isFiniteNumber(v)) {
        modelVals.push(v);
      }
    }
    if (modelVals.length > maxHoursAvailableForAnyModel) {
      maxHoursAvailableForAnyModel = modelVals.length;
    }
    if (modelVals.length > 0) {
      const extreme = mode === 'min' ? Math.min(...modelVals) : Math.max(...modelVals);
      extremes.push(extreme);
      participants.push(model);
    }
  }

  const isPartial = hours.length < expectedCivilHours;
  const count = participants.length;

  if (count === 0) {
    return {
      median: null,
      min: null,
      max: null,
      count: 0,
      participants: [],
      isPartial: true,
      coverageLabel: `0/${expectedCivilHours} h`,
    };
  }

  return {
    median: calculateMedian(extremes),
    min: count === 1 ? null : Math.min(...extremes),
    max: count === 1 ? null : Math.max(...extremes),
    count,
    participants,
    isPartial,
    coverageLabel: `${maxHoursAvailableForAnyModel}/${expectedCivilHours} h`,
  };
}

/**
 * Acumulado diário de chuva:
 * - Soma os intervalos completos de cada modelo em uma janela comum explícita.
 * - Calcula a mediana dos totais comparáveis.
 * - Em dia parcial, delimita a janela comum e exclui modelos com buracos nessa janela.
 * - Não extrapola o restante do dia.
 */
function computeDailyPrecipitationSummary(
  precipHours: readonly HourlyConsensus[],
  expectedCivilHours: number,
): DailyPrecipitationSummary {
  if (precipHours.length === 0) {
    return {
      totalMedianMm: null,
      totalMinMm: null,
      totalMaxMm: null,
      comparableModelsCount: 0,
      participants: [],
      excludedModels: [...MODEL_PRODUCTS],
      windowStartUtc: null,
      windowEndUtc: null,
      windowStartLocalLabel: null,
      windowEndLocalLabel: null,
      expectedHours: expectedCivilHours,
      coveredHours: 0,
      isPartial: true,
      note: 'Sem intervalos de chuva disponíveis para este dia.',
    };
  }

  // Define a janela comum com as horas em que ao menos 1 modelo reporta dado.
  const hoursWithAnyData = precipHours.filter((h) => h.precipitation.count > 0);
  if (hoursWithAnyData.length === 0) {
    return {
      totalMedianMm: null,
      totalMinMm: null,
      totalMaxMm: null,
      comparableModelsCount: 0,
      participants: [],
      excludedModels: [...MODEL_PRODUCTS],
      windowStartUtc: null,
      windowEndUtc: null,
      windowStartLocalLabel: null,
      windowEndLocalLabel: null,
      expectedHours: expectedCivilHours,
      coveredHours: 0,
      isPartial: true,
      note: 'Nenhum modelo reportou precipitação válida neste período.',
    };
  }

  // Tenta usar o maior conjunto de horas com dados completos em pelo menos 1 modelo.
  const targetHours = hoursWithAnyData;
  const firstHour = targetHours[0]!;
  const lastHour = targetHours[targetHours.length - 1]!;
  const windowStartUtc = firstHour.intervalStartUtc;
  const windowEndUtc = lastHour.intervalEndUtc;
  const windowStartLocalLabel = formatLocalTime(windowStartUtc);
  const windowEndLocalLabel = formatLocalTime(windowEndUtc);
  const isPartial = targetHours.length < expectedCivilHours;

  const totals: number[] = [];
  const participants: ModelProduct[] = [];
  const excludedModels: ModelProduct[] = [];

  for (const model of MODEL_PRODUCTS) {
    let complete = true;
    let sum = 0;
    for (const h of targetHours) {
      const val = h.precipitation.valuesByModel[model];
      if (!isFiniteNumber(val)) {
        complete = false;
        break;
      }
      sum += val;
    }
    if (complete) {
      participants.push(model);
      totals.push(sum);
    } else {
      excludedModels.push(model);
    }
  }

  if (participants.length === 0) {
    return {
      totalMedianMm: null,
      totalMinMm: null,
      totalMaxMm: null,
      comparableModelsCount: 0,
      participants: [],
      excludedModels,
      windowStartUtc,
      windowEndUtc,
      windowStartLocalLabel,
      windowEndLocalLabel,
      expectedHours: expectedCivilHours,
      coveredHours: targetHours.length,
      isPartial,
      note: 'Nenhum modelo cobre integralmente a janela comum do dia sem lacunas.',
    };
  }

  let note: string | null = null;
  if (isPartial) {
    note = `Período parcial (${windowStartLocalLabel}–${windowEndLocalLabel}, ${targetHours.length}/${expectedCivilHours} h). Sem extrapolação.`;
  } else if (excludedModels.length > 0) {
    note = `Comparação baseada em ${participants.length} modelo(s) com janela completa.`;
  }

  return {
    totalMedianMm: calculateMedian(totals),
    totalMinMm: participants.length === 1 ? null : Math.min(...totals),
    totalMaxMm: participants.length === 1 ? null : Math.max(...totals),
    comparableModelsCount: participants.length,
    participants,
    excludedModels,
    windowStartUtc,
    windowEndUtc,
    windowStartLocalLabel,
    windowEndLocalLabel,
    expectedHours: expectedCivilHours,
    coveredHours: targetHours.length,
    isPartial,
    note,
  };
}

function computeDailyMaxProbability(
  precipHours: readonly HourlyConsensus[],
): DailyMaxProbability {
  let maxVal: number | null = null;
  let maxHour: HourlyConsensus | null = null;

  for (const h of precipHours) {
    const p = h.precipitationProbability.value;
    if (isFiniteNumber(p) && (maxVal === null || p > maxVal)) {
      maxVal = p;
      maxHour = h;
    }
  }

  if (maxVal === null || !maxHour) {
    return {
      value: null,
      validAtUtc: null,
      intervalLabel: null,
      label: 'Chance indisponível',
    };
  }

  return {
    value: maxVal,
    validAtUtc: maxHour.validAtUtc,
    intervalLabel: maxHour.intervalLabel,
    label: `Maior chance em uma hora (${maxHour.intervalLabel})`,
  };
}

/**
 * Agrupa as previsões horárias por data local em America/Sao_Paulo:
 * - Temperatura/instante usa `localDateKey`
 * - Chuva/probabilidade usa `precipLocalDateKey` (00h fecha o dia anterior)
 * Preserva até oito datas civis quando a janela móvel de 168 h alcança o oitavo dia.
 */
export function computeDailySummaries(
  hourlyList: readonly HourlyConsensus[],
  nowUtc: Date | string | number = Date.now(),
): DailySummary[] {
  const todayDateKey = getLocalParts(nowUtc).dateKey;
  const instantMap = new Map<string, HourlyConsensus[]>();
  const precipMap = new Map<string, HourlyConsensus[]>();
  const dateKeySet = new Set<string>();

  for (const h of hourlyList) {
    dateKeySet.add(h.localDateKey);
    dateKeySet.add(h.precipLocalDateKey);

    const instArr = instantMap.get(h.localDateKey);
    if (instArr) instArr.push(h);
    else instantMap.set(h.localDateKey, [h]);

    const prArr = precipMap.get(h.precipLocalDateKey);
    if (prArr) prArr.push(h);
    else precipMap.set(h.precipLocalDateKey, [h]);
  }

  const sortedDateKeys = Array.from(dateKeySet).sort();

  return sortedDateKeys.map((dateKey) => {
    const instantHours = instantMap.get(dateKey) ?? [];
    const precipHours = precipMap.get(dateKey) ?? [];
    const expectedCivilHours = getCivilHoursCountForDateKey(dateKey);
    const { label, weekdayShort, dayMonthLabel, isToday } = formatDayLabel(
      dateKey,
      todayDateKey,
    );

    const tempMin = computeDailyTempExtreme(instantHours, 'min', expectedCivilHours);
    const tempMax = computeDailyTempExtreme(instantHours, 'max', expectedCivilHours);
    const precipitation = computeDailyPrecipitationSummary(
      precipHours,
      expectedCivilHours,
    );
    const maxProbability = computeDailyMaxProbability(precipHours);

    const isPartial =
      instantHours.length < expectedCivilHours ||
      precipHours.length < expectedCivilHours ||
      precipitation.isPartial;

    return {
      dateKey,
      label,
      weekdayShort,
      dayMonthLabel,
      isToday,
      isPartial,
      instantHoursUtc: instantHours.map((h) => h.validAtUtc),
      precipHoursUtc: precipHours.map((h) => h.validAtUtc),
      instantHoursCount: instantHours.length,
      precipHoursCount: precipHours.length,
      expectedCivilHours,
      tempMin,
      tempMax,
      precipitation,
      maxProbability,
    };
  });
}

/**
 * Helper direto para calcular a mediana dos totais diários de chuva a partir de
 * vetores por modelo (útil para testes como T10).
 */
export function computeTotalsMedian(
  totalsByModel: ReadonlyArray<{ model: ModelProduct; intervals: readonly (number | null)[] }>,
): {
  median: number | null;
  min: number | null;
  max: number | null;
  participants: ModelProduct[];
  excluded: ModelProduct[];
} {
  const totals: number[] = [];
  const participants: ModelProduct[] = [];
  const excluded: ModelProduct[] = [];

  for (const entry of totalsByModel) {
    if (entry.intervals.length === 0 || entry.intervals.some((v) => !isFiniteNumber(v))) {
      excluded.push(entry.model);
      continue;
    }
    const sum = entry.intervals.reduce<number>((acc, v) => acc + (v as number), 0);
    participants.push(entry.model);
    totals.push(sum);
  }

  if (participants.length === 0) {
    return { median: null, min: null, max: null, participants, excluded };
  }

  return {
    median: calculateMedian(totals),
    min: participants.length === 1 ? null : Math.min(...totals),
    max: participants.length === 1 ? null : Math.max(...totals),
    participants,
    excluded,
  };
}
