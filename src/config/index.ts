export const APP_VERSION = '0.1.0';
export const SCHEMA_VERSION = '1.0.0';
export const TIMEZONE_LOCAL = 'America/Sao_Paulo';
export const LOCALE_BR = 'pt-BR';

export const OPEN_METEO_ENDPOINT = 'https://api.open-meteo.com/v1/forecast';
export const OPEN_METEO_DOCS_URL = 'https://open-meteo.com/en/docs';
export const OPEN_METEO_TERMS_URL = 'https://open-meteo.com/en/terms';
export const OPEN_METEO_UPDATES_URL = 'https://open-meteo.com/en/docs/model-updates';
export const OPEN_METEO_HOME_URL = 'https://open-meteo.com/';
export const CC_BY_4_URL = 'https://creativecommons.org/licenses/by/4.0/';
export const INMET_ALERTS_URL = 'https://alertas2.inmet.gov.br/';
export const INMET_HISTORICAL_URL = 'https://portal.inmet.gov.br/dadoshistoricos/';
export const SP_AGUAS_URL = 'https://ph.spaguas.sp.gov.br/Pluviometricos';
export const CEMADEN_URL = 'https://mapainterativo.cemaden.gov.br/';

export type PointId = 'buri-sede' | 'aracacu';

export type ModelProduct =
  | 'ecmwf_ifs'
  | 'gfs_global'
  | 'icon_global'
  | 'gem_global';

export type Product = ModelProduct | 'auto';

export type WeatherVariableKey =
  | 'temperature_2m'
  | 'relative_humidity_2m'
  | 'dew_point_2m'
  | 'apparent_temperature'
  | 'precipitation'
  | 'precipitation_probability'
  | 'pressure_msl'
  | 'cloud_cover'
  | 'wind_speed_10m'
  | 'wind_direction_10m'
  | 'wind_gusts_10m'
  | 'shortwave_radiation'
  | 'cape';

export type ModelVariableKey = Exclude<WeatherVariableKey, 'precipitation_probability'>;

export type TemporalMeaning =
  | 'instant'
  | 'previous_hour_sum'
  | 'previous_hour_event'
  | 'previous_hour_max'
  | 'previous_hour_mean';

export interface PointConfig {
  readonly id: PointId;
  readonly name: string;
  readonly shortName: string;
  readonly latitude: number;
  readonly longitude: number;
  readonly cadastralRef: string;
  readonly altCadastralRefs: readonly string[];
  readonly note: string;
}

export interface ProductConfig {
  readonly id: Product;
  readonly label: string;
  readonly shortLabel: string;
  readonly provider: string;
  readonly role: 'comparison' | 'probability_only';
  readonly apiModelParam: ModelProduct | null;
  readonly variables: readonly WeatherVariableKey[];
  readonly attribution: string;
  readonly color: string;
}

export interface VariableConfig {
  readonly key: WeatherVariableKey;
  readonly label: string;
  readonly shortLabel: string;
  readonly unit: string;
  readonly apiUnit: string;
  readonly temporalMeaning: TemporalMeaning;
  readonly temporalLabel: string;
  readonly decimals: number;
  readonly allowNegative: boolean;
  readonly isPercentage: boolean;
  readonly isNonNegative: boolean;
  readonly isAngular: boolean;
  readonly isModelVariable: boolean;
  readonly description: string;
}

export const POINTS: Record<PointId, PointConfig> = {
  'buri-sede': {
    id: 'buri-sede',
    name: 'Buri • Sede',
    shortName: 'Buri Sede',
    latitude: -23.8,
    longitude: -48.58333,
    cadastralRef: 'E5-051',
    altCadastralRefs: ['E5-005'],
    note: 'Ponto de referência na área urbana de Buri/SP (posto cadastral SP Águas E5-051). A previsão representa a célula de grade do modelo, não medições do posto.',
  },
  aracacu: {
    id: 'aracacu',
    name: 'Aracaçu',
    shortName: 'Aracaçu',
    latitude: -23.71667,
    longitude: -48.48333,
    cadastralRef: 'E5-074',
    altCadastralRefs: ['E5-022'],
    note: 'Ponto de referência no distrito de Aracaçu, Buri/SP (posto cadastral SP Águas E5-074). A previsão representa a célula de grade do modelo, não medições do posto.',
  },
};

export const POINT_LIST: readonly PointConfig[] = [POINTS['buri-sede'], POINTS.aracacu];
export const DEFAULT_POINT_ID: PointId = 'buri-sede';

export const MODEL_VARIABLES: readonly ModelVariableKey[] = [
  'temperature_2m',
  'relative_humidity_2m',
  'dew_point_2m',
  'apparent_temperature',
  'precipitation',
  'pressure_msl',
  'cloud_cover',
  'wind_speed_10m',
  'wind_direction_10m',
  'wind_gusts_10m',
  'shortwave_radiation',
  'cape',
];

export const MODEL_PRODUCTS: readonly ModelProduct[] = [
  'ecmwf_ifs',
  'gfs_global',
  'icon_global',
  'gem_global',
];

export const ALL_PRODUCTS: readonly Product[] = [
  ...MODEL_PRODUCTS,
  'auto',
];

export const PRODUCTS: Record<Product, ProductConfig> = {
  ecmwf_ifs: {
    id: 'ecmwf_ifs',
    label: 'ECMWF IFS',
    shortLabel: 'ECMWF',
    provider: 'ECMWF (via Open-Meteo)',
    role: 'comparison',
    apiModelParam: 'ecmwf_ifs',
    variables: MODEL_VARIABLES,
    attribution: 'ECMWF IFS aberto via Open-Meteo (CC BY 4.0)',
    color: '#0B2545',
  },
  gfs_global: {
    id: 'gfs_global',
    label: 'NOAA GFS',
    shortLabel: 'GFS',
    provider: 'NOAA (via Open-Meteo)',
    role: 'comparison',
    apiModelParam: 'gfs_global',
    variables: MODEL_VARIABLES,
    attribution: 'NOAA GFS domínio público via Open-Meteo',
    color: '#0D9488',
  },
  icon_global: {
    id: 'icon_global',
    label: 'DWD ICON',
    shortLabel: 'ICON',
    provider: 'DWD (via Open-Meteo)',
    role: 'comparison',
    apiModelParam: 'icon_global',
    variables: MODEL_VARIABLES,
    attribution: 'DWD ICON aberto via Open-Meteo (CC BY 4.0)',
    color: '#2563EB',
  },
  gem_global: {
    id: 'gem_global',
    label: 'ECCC GEM',
    shortLabel: 'GEM',
    provider: 'ECCC (via Open-Meteo)',
    role: 'comparison',
    apiModelParam: 'gem_global',
    variables: MODEL_VARIABLES,
    attribution: 'ECCC GEM via Open-Meteo (Open Government Licence - Canada)',
    color: '#7C3AED',
  },
  auto: {
    id: 'auto',
    label: 'Automático Open-Meteo',
    shortLabel: 'Auto',
    provider: 'Open-Meteo (best match)',
    role: 'probability_only',
    apiModelParam: null,
    variables: ['precipitation_probability'],
    attribution:
      'Open-Meteo Forecast API (produto automático usado exclusivamente para probabilidade de precipitação)',
    color: '#0F766E',
  },
};

export const VARIABLES: Record<WeatherVariableKey, VariableConfig> = {
  temperature_2m: {
    key: 'temperature_2m',
    label: 'Temperatura',
    shortLabel: 'Temp.',
    unit: '°C',
    apiUnit: '°C',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 1,
    allowNegative: true,
    isPercentage: false,
    isNonNegative: false,
    isAngular: false,
    isModelVariable: true,
    description: 'Temperatura do ar a 2 m do solo no instante indicado.',
  },
  relative_humidity_2m: {
    key: 'relative_humidity_2m',
    label: 'Umidade relativa',
    shortLabel: 'Umidade',
    unit: '%',
    apiUnit: '%',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 0,
    allowNegative: false,
    isPercentage: true,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: true,
    description: 'Umidade relativa do ar a 2 m no instante indicado.',
  },
  dew_point_2m: {
    key: 'dew_point_2m',
    label: 'Ponto de orvalho',
    shortLabel: 'Orvalho',
    unit: '°C',
    apiUnit: '°C',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 1,
    allowNegative: true,
    isPercentage: false,
    isNonNegative: false,
    isAngular: false,
    isModelVariable: true,
    description: 'Temperatura de condensação do vapor d’água a 2 m.',
  },
  apparent_temperature: {
    key: 'apparent_temperature',
    label: 'Sensação térmica',
    shortLabel: 'Sensação',
    unit: '°C',
    apiUnit: '°C',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 1,
    allowNegative: true,
    isPercentage: false,
    isNonNegative: false,
    isAngular: false,
    isModelVariable: true,
    description: 'Sensação térmica estimada a partir de temperatura, umidade e vento.',
  },
  precipitation: {
    key: 'precipitation',
    label: 'Precipitação',
    shortLabel: 'Chuva',
    unit: 'mm',
    apiUnit: 'mm',
    temporalMeaning: 'previous_hour_sum',
    temporalLabel: 'Soma da hora anterior',
    decimals: 1,
    allowNegative: false,
    isPercentage: false,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: true,
    description: 'Volume acumulado na hora encerrada no instante exibido.',
  },
  precipitation_probability: {
    key: 'precipitation_probability',
    label: 'Chance de precipitação',
    shortLabel: 'Chance',
    unit: '%',
    apiUnit: '%',
    temporalMeaning: 'previous_hour_event',
    temporalLabel: 'Evento na hora anterior',
    decimals: 0,
    allowNegative: false,
    isPercentage: true,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: false,
    description:
      'Probabilidade horária fornecida exclusivamente pelo produto automático Open-Meteo para a hora anterior.',
  },
  pressure_msl: {
    key: 'pressure_msl',
    label: 'Pressão (nível do mar)',
    shortLabel: 'Pressão',
    unit: 'hPa',
    apiUnit: 'hPa',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 1,
    allowNegative: false,
    isPercentage: false,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: true,
    description:
      'Pressão atmosférica reduzida ao nível do mar (não equivale à pressão barométrica medida no local).',
  },
  cloud_cover: {
    key: 'cloud_cover',
    label: 'Cobertura de nuvens',
    shortLabel: 'Nuvens',
    unit: '%',
    apiUnit: '%',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 0,
    allowNegative: false,
    isPercentage: true,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: true,
    description: 'Fração total do céu coberta por nuvens no instante indicado.',
  },
  wind_speed_10m: {
    key: 'wind_speed_10m',
    label: 'Vento (10 m)',
    shortLabel: 'Vento',
    unit: 'km/h',
    apiUnit: 'km/h',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 1,
    allowNegative: false,
    isPercentage: false,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: true,
    description: 'Velocidade média do vento a 10 m de altura.',
  },
  wind_direction_10m: {
    key: 'wind_direction_10m',
    label: 'Direção do vento (10 m)',
    shortLabel: 'Dir. vento',
    unit: '°',
    apiUnit: '°',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 0,
    allowNegative: false,
    isPercentage: false,
    isNonNegative: true,
    isAngular: true,
    isModelVariable: true,
    description:
      'Direção de origem do vento (0° = N, 90° = L, 180° = S, 270° = O). Exibida por modelo, sem mediana aritmética.',
  },
  wind_gusts_10m: {
    key: 'wind_gusts_10m',
    label: 'Rajada máxima (10 m)',
    shortLabel: 'Rajadas',
    unit: 'km/h',
    apiUnit: 'km/h',
    temporalMeaning: 'previous_hour_max',
    temporalLabel: 'Máxima da hora anterior',
    decimals: 1,
    allowNegative: false,
    isPercentage: false,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: true,
    description: 'Maior rajada de vento a 10 m registrada na hora anterior.',
  },
  shortwave_radiation: {
    key: 'shortwave_radiation',
    label: 'Radiação solar',
    shortLabel: 'Radiação',
    unit: 'W/m²',
    apiUnit: 'W/m²',
    temporalMeaning: 'previous_hour_mean',
    temporalLabel: 'Média da hora anterior',
    decimals: 0,
    allowNegative: false,
    isPercentage: false,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: true,
    description: 'Irradiância solar de ondas curtas média da hora anterior.',
  },
  cape: {
    key: 'cape',
    label: 'CAPE',
    shortLabel: 'CAPE',
    unit: 'J/kg',
    apiUnit: 'J/kg',
    temporalMeaning: 'instant',
    temporalLabel: 'Instante',
    decimals: 0,
    allowNegative: false,
    isPercentage: false,
    isNonNegative: true,
    isAngular: false,
    isModelVariable: true,
    description:
      'Energia potencial convectiva disponível. Isoladamente não fundamenta alerta de tempestade.',
  },
};

export const LIMITS = {
  FORECAST_DAYS: 8,
  MAX_FORECAST_HOURS: 168,
  REFRESH_PENDING_MINUTES: 60,
  STALE_DATA_MINUTES: 360, // 6 horas
  MANUAL_REFRESH_COOLDOWN_MS: 30_000,
  REQUEST_TIMEOUT_MS: 25_000,
  MAX_TRANSIENT_RETRIES: 1,
  CALM_WIND_THRESHOLD_KMH: 2.0,
  RAIN_TRACE_THRESHOLD_MM: 0.1,
  RETRY_BASE_DELAY_MS: 400,
  RETRY_JITTER_MS: 600,
} as const;

export const API_UNIT_PARAMS = {
  timezone: 'GMT',
  timeformat: 'unixtime',
  forecast_days: String(LIMITS.FORECAST_DAYS),
  temperature_unit: 'celsius',
  wind_speed_unit: 'kmh',
  precipitation_unit: 'mm',
} as const;

export const ATTRIBUTIONS = [
  {
    name: 'Open-Meteo Forecast API',
    url: OPEN_METEO_HOME_URL,
    license: 'CC BY 4.0 (uso não comercial gratuito)',
    licenseUrl: CC_BY_4_URL,
    note: 'Fonte de acesso às séries horárias dos quatro modelos e ao produto automático de probabilidade.',
  },
  {
    name: 'ECMWF IFS',
    url: OPEN_METEO_DOCS_URL,
    license: 'CC BY 4.0',
    licenseUrl: CC_BY_4_URL,
    note: 'Modelo europeu de previsão numérica.',
  },
  {
    name: 'NOAA GFS',
    url: OPEN_METEO_DOCS_URL,
    license: 'Domínio público (EUA)',
    licenseUrl: null,
    note: 'Modelo global norte-americano.',
  },
  {
    name: 'DWD ICON',
    url: OPEN_METEO_DOCS_URL,
    license: 'CC BY 4.0',
    licenseUrl: CC_BY_4_URL,
    note: 'Modelo global alemão.',
  },
  {
    name: 'ECCC GEM',
    url: OPEN_METEO_DOCS_URL,
    license: 'Open Government Licence — Canada',
    licenseUrl: null,
    note: 'Modelo global canadense.',
  },
] as const;

export const REFERENCE_SOURCES = [
  {
    id: 'open-meteo',
    name: 'Open-Meteo',
    role: 'Previsões numéricas (ativa nesta etapa)',
    url: OPEN_METEO_DOCS_URL,
    termsUrl: OPEN_METEO_TERMS_URL,
    updatesUrl: OPEN_METEO_UPDATES_URL,
    status: 'active' as const,
    summary:
      'Fornece os 4 modelos independentes (ECMWF IFS, NOAA GFS, DWD ICON e ECCC GEM) e o produto automático de probabilidade de chuva.',
  },
  {
    id: 'sp-aguas',
    name: 'SP Águas (Pluviometria)',
    role: 'Referência cadastral de postos locais (sem leitura em tempo real nesta etapa)',
    url: SP_AGUAS_URL,
    termsUrl: null,
    updatesUrl: null,
    status: 'reference' as const,
    summary:
      'Postos cadastrais E5-051 / E5-005 (Buri • Sede) e E5-074 / E5-022 (Aracaçu). Utilizados apenas como referência geográfica.',
  },
  {
    id: 'inmet',
    name: 'INMET',
    role: 'Avisos oficiais e dados históricos regionais',
    url: INMET_ALERTS_URL,
    termsUrl: null,
    updatesUrl: INMET_HISTORICAL_URL,
    status: 'reference' as const,
    summary:
      'Consulte os avisos meteorológicos oficiais vigentes do INMET. Este aplicativo não emite alertas oficiais.',
  },
  {
    id: 'cemaden',
    name: 'Cemaden',
    role: 'Mapa interativo de monitoramento (referência externa)',
    url: CEMADEN_URL,
    termsUrl: null,
    updatesUrl: null,
    status: 'reference' as const,
    summary:
      'Plataforma federal de referência para monitoramento pluviométrico. Sem integração direta nesta etapa.',
  },
] as const;
