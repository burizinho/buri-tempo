import { LIMITS, LOCALE_BR, VARIABLES } from '../config/index.ts';
import type { WeatherVariableKey } from '../config/index.ts';
import type { DataFreshness } from './types.ts';

const COMPASS_SECTORS = [
  'N',
  'NNE',
  'NE',
  'ENE',
  'L',
  'ESE',
  'SE',
  'SSE',
  'S',
  'SSO',
  'SO',
  'OSO',
  'O',
  'ONO',
  'NO',
  'NNO',
] as const;

const numberFormatCache = new Map<number, Intl.NumberFormat>();

function getNumberFormatter(decimals: number): Intl.NumberFormat {
  let fmt = numberFormatCache.get(decimals);
  if (!fmt) {
    fmt = new Intl.NumberFormat(LOCALE_BR, {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
    numberFormatCache.set(decimals, fmt);
  }
  return fmt;
}

export function degreesToCompassSector(degrees: number | null): string | null {
  if (degrees === null || !Number.isFinite(degrees)) return null;
  const normalized = ((degrees % 360) + 360) % 360;
  const index = Math.round(normalized / 22.5) % 16;
  return COMPASS_SECTORS[index] ?? 'N';
}

export function formatNumber(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—';
  }
  return getNumberFormatter(decimals).format(value);
}

export function formatPrecipitation(value: number | null | undefined, includeUnit = true): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—';
  }
  if (value > 0 && value < LIMITS.RAIN_TRACE_THRESHOLD_MM) {
    return includeUnit ? '< 0,1 mm' : '< 0,1';
  }
  const formatted = formatNumber(value, 1);
  return includeUnit ? `${formatted} mm` : formatted;
}

export function formatProbability(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return 'Chance indisponível';
  }
  return `${getNumberFormatter(0).format(Math.round(value))}%`;
}

export function formatVariableValue(
  variable: WeatherVariableKey,
  value: number | null | undefined,
  includeUnit = true,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—';
  }
  if (variable === 'precipitation') {
    return formatPrecipitation(value, includeUnit);
  }
  if (variable === 'precipitation_probability') {
    return includeUnit
      ? `${getNumberFormatter(0).format(Math.round(value))}%`
      : getNumberFormatter(0).format(Math.round(value));
  }
  const cfg = VARIABLES[variable];
  if (variable === 'wind_direction_10m') {
    const deg = getNumberFormatter(0).format(Math.round(value));
    const sector = degreesToCompassSector(value);
    if (!includeUnit) return deg;
    return sector ? `${deg}° (${sector})` : `${deg}°`;
  }
  const formatted = formatNumber(value, cfg.decimals);
  return includeUnit ? `${formatted} ${cfg.unit}` : formatted;
}

export function formatRange(
  variable: WeatherVariableKey,
  min: number | null,
  max: number | null,
): string {
  if (min === null || max === null || !Number.isFinite(min) || !Number.isFinite(max)) {
    return '—';
  }
  const minStr = formatVariableValue(variable, min, false);
  const maxStr = formatVariableValue(variable, max, false);
  const unit = VARIABLES[variable].unit;
  if (minStr === maxStr) {
    return `${minStr} ${unit}`;
  }
  return `${minStr}–${maxStr} ${unit}`;
}

export function getFreshnessLabel(freshness: DataFreshness): {
  label: string;
  description: string;
  tone: 'ok' | 'warning' | 'danger' | 'neutral';
} {
  switch (freshness) {
    case 'fresh':
      return {
        label: 'Salvo neste dispositivo',
        description: 'Previsão atualizada há menos de 60 minutos.',
        tone: 'ok',
      };
    case 'pending_refresh':
      return {
        label: 'Atualização pendente',
        description: 'Dados com mais de 60 minutos; recomenda-se atualizar.',
        tone: 'warning',
      };
    case 'stale':
      return {
        label: 'Dados antigos',
        description: 'Última coleta com mais de 6 horas.',
        tone: 'danger',
      };
    case 'expired':
      return {
        label: 'Previsão vencida',
        description: 'Não restam horários futuros nesta consulta. Atualize para obter nova previsão.',
        tone: 'danger',
      };
    case 'empty':
    default:
      return {
        label: 'Sem dados locais',
        description: 'Nenhuma previsão salva para este ponto.',
        tone: 'neutral',
      };
  }
}
