import type {
  ModelProduct,
  ModelVariableKey,
  PointId,
  Product,
  WeatherVariableKey,
} from '../config/index.ts';

export type SeriesStatus = 'ok' | 'partial' | 'failed' | 'cached';

export type DataFreshness =
  | 'fresh'
  | 'pending_refresh'
  | 'stale'
  | 'expired'
  | 'empty';

export interface Coordinates {
  lat: number;
  lon: number;
}

export interface ReturnedLocation {
  lat: number;
  lon: number;
  elevationM: number | null;
}

export interface SeriesHour {
  validAtUtc: string;
  values: Partial<Record<WeatherVariableKey, number | null>>;
}

export interface RawOpenMeteoPayload {
  latitude?: number;
  longitude?: number;
  elevation?: number;
  generationtime_ms?: number;
  utc_offset_seconds?: number;
  timezone?: string;
  timezone_abbreviation?: string;
  hourly_units?: Record<string, string>;
  hourly?: Record<string, unknown>;
  error?: boolean;
  reason?: string;
}

export interface ForecastSeries {
  pointId: PointId;
  product: Product;
  requested: Coordinates;
  returned: ReturnedLocation | null;
  fetchedAtUtc: string | null;
  attemptedAtUtc: string;
  issuedAtUtc: string | null;
  status: SeriesStatus;
  httpStatus: number | null;
  retryAfterMs: number | null;
  units: Record<string, string>;
  hours: SeriesHour[];
  issues: string[];
  rawResponse?: RawOpenMeteoPayload | null;
}

export interface ForecastCycle {
  cycleId: string;
  pointId: PointId;
  referenceAtUtc: string;
  fetchedAtUtc: string | null;
  attemptedAtUtc: string;
  windowStartUtc: string;
  windowEndUtc: string;
  windowHoursUtc: string[];
  seriesByProduct: Record<Product, ForecastSeries>;
  fromCache: boolean;
  storageAvailable: boolean;
  issues: string[];
}

export type ConsensusCoverage = 'full' | 'partial' | 'single' | 'unavailable';

export interface ScalarConsensus {
  variable: ModelVariableKey;
  median: number | null;
  min: number | null;
  max: number | null;
  count: number;
  participants: ModelProduct[];
  coverage: ConsensusCoverage;
  valuesByModel: Record<ModelProduct, number | null>;
}

export interface PrecipitationDetail extends ScalarConsensus {
  variable: 'precipitation';
  wetModelsCount: number;
  wetModels: ModelProduct[];
  medianIsZeroWithWetModel: boolean;
}

export interface WindDirectionModelEntry {
  product: ModelProduct;
  degrees: number | null;
  sector: string | null;
  speedKmh: number | null;
  isCalm: boolean;
}

export interface WindDirectionConsensus {
  variable: 'wind_direction_10m';
  entries: WindDirectionModelEntry[];
  availableCount: number;
  allCalm: boolean;
  note: string;
}

export interface HourlyProbability {
  value: number | null;
  source: 'auto';
  status: 'ok' | 'unavailable';
}

export interface HourlyConsensus {
  validAtUtc: string;
  localDateKey: string;
  precipLocalDateKey: string;
  intervalStartUtc: string;
  intervalEndUtc: string;
  localTimeLabel: string;
  intervalLabel: string;
  isFirstOngoingWindow: boolean;
  scalars: Record<Exclude<ModelVariableKey, 'wind_direction_10m' | 'precipitation'>, ScalarConsensus>;
  precipitation: PrecipitationDetail;
  windDirection: WindDirectionConsensus;
  precipitationProbability: HourlyProbability;
}

export interface DailyTempExtreme {
  median: number | null;
  min: number | null;
  max: number | null;
  count: number;
  participants: ModelProduct[];
  isPartial: boolean;
  coverageLabel: string;
}

export interface DailyPrecipitationSummary {
  totalMedianMm: number | null;
  totalMinMm: number | null;
  totalMaxMm: number | null;
  comparableModelsCount: number;
  participants: ModelProduct[];
  excludedModels: ModelProduct[];
  windowStartUtc: string | null;
  windowEndUtc: string | null;
  windowStartLocalLabel: string | null;
  windowEndLocalLabel: string | null;
  expectedHours: number;
  coveredHours: number;
  isPartial: boolean;
  note: string | null;
}

export interface DailyMaxProbability {
  value: number | null;
  validAtUtc: string | null;
  intervalLabel: string | null;
  label: string;
}

export interface DailySummary {
  dateKey: string;
  label: string;
  weekdayShort: string;
  dayMonthLabel: string;
  isToday: boolean;
  isPartial: boolean;
  instantHoursUtc: string[];
  precipHoursUtc: string[];
  instantHoursCount: number;
  precipHoursCount: number;
  expectedCivilHours: number;
  tempMin: DailyTempExtreme;
  tempMax: DailyTempExtreme;
  precipitation: DailyPrecipitationSummary;
  maxProbability: DailyMaxProbability;
}

export interface ExportAttribution {
  name: string;
  url: string;
  license: string;
  licenseUrl: string | null;
  note: string;
}

export interface ExportProductRecord {
  product: Product;
  role: 'comparison' | 'probability_only';
  status: SeriesStatus;
  requested: Coordinates;
  returned: ReturnedLocation | null;
  fetchedAtUtc: string | null;
  attemptedAtUtc: string;
  issuedAtUtc: string | null;
  httpStatus: number | null;
  units: Record<string, string>;
  hourCount: number;
  issues: string[];
  normalizedHours: SeriesHour[];
  rawResponse: RawOpenMeteoPayload | null;
}

export interface ExportPayload {
  schemaVersion: string;
  appVersion: string;
  exportedAtUtc: string;
  algorithm: {
    name: string;
    description: string;
    calibrated: false;
    autoIncludedInConsensus: false;
    windDirectionMethod: 'per_model_no_angular_median';
  };
  point: {
    id: PointId;
    name: string;
    latitude: number;
    longitude: number;
    cadastralRef: string;
    altCadastralRefs: readonly string[];
  };
  timezone: string;
  fromCache: boolean;
  freshness: DataFreshness;
  cycle: {
    cycleId: string;
    referenceAtUtc: string;
    fetchedAtUtc: string | null;
    attemptedAtUtc: string;
    windowStartUtc: string;
    windowEndUtc: string;
    expectedHours: number;
  };
  attributions: ExportAttribution[];
  products: Record<Product, ExportProductRecord>;
  automaticProbability: Array<{
    validAtUtc: string;
    intervalStartUtc: string;
    precipitation_probability: number | null;
  }>;
  consensusByHour: Array<{
    validAtUtc: string;
    localDateKey: string;
    precipLocalDateKey: string;
    intervalLabel: string;
    precipitationProbability: number | null;
    precipitation: {
      median: number | null;
      min: number | null;
      max: number | null;
      count: number;
      participants: ModelProduct[];
      wetModelsCount: number;
      wetModels: ModelProduct[];
      valuesByModel: Record<ModelProduct, number | null>;
    };
    variables: Record<
      Exclude<ModelVariableKey, 'wind_direction_10m' | 'precipitation'>,
      {
        median: number | null;
        min: number | null;
        max: number | null;
        count: number;
        participants: ModelProduct[];
        coverage: ConsensusCoverage;
        valuesByModel: Record<ModelProduct, number | null>;
      }
    >;
    windDirection: WindDirectionModelEntry[];
  }>;
  dailySummaries: DailySummary[];
  notes: string[];
}
