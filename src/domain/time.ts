import { LIMITS, LOCALE_BR, TIMEZONE_LOCAL } from '../config/index.ts';
import type { DataFreshness } from './types.ts';

const MS_PER_HOUR = 3_600_000;
const MS_PER_MINUTE = 60_000;

const dtfParts = new Intl.DateTimeFormat(LOCALE_BR, {
  timeZone: TIMEZONE_LOCAL,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

const dtfWeekdayShort = new Intl.DateTimeFormat(LOCALE_BR, {
  timeZone: TIMEZONE_LOCAL,
  weekday: 'short',
});

const dtfDayMonth = new Intl.DateTimeFormat(LOCALE_BR, {
  timeZone: TIMEZONE_LOCAL,
  day: '2-digit',
  month: '2-digit',
});

const dtfFullDateTime = new Intl.DateTimeFormat(LOCALE_BR, {
  timeZone: TIMEZONE_LOCAL,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

const dtfTimeOnly = new Intl.DateTimeFormat(LOCALE_BR, {
  timeZone: TIMEZONE_LOCAL,
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

export interface LocalDateParts {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
  dateKey: string; // YYYY-MM-DD in America/Sao_Paulo
}

export function getLocalParts(dateOrIso: Date | string | number): LocalDateParts {
  const date =
    dateOrIso instanceof Date ? dateOrIso : new Date(dateOrIso);
  const parts = dtfParts.formatToParts(date);
  const map: Record<string, number> = {};
  for (const p of parts) {
    if (p.type !== 'literal') {
      map[p.type] = Number.parseInt(p.value, 10);
    }
  }
  const year = map.year ?? 0;
  const month = map.month ?? 1;
  const day = map.day ?? 1;
  const rawHour = map.hour ?? 0;
  const hour = rawHour === 24 ? 0 : rawHour;
  const minute = map.minute ?? 0;
  const dateKey = `${String(year).padStart(4, '0')}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
  return { year, month, day, hour, minute, dateKey };
}

/**
 * Retorna a próxima hora cheia estritamente futura em UTC.
 * Ex.: 15:20:00Z -> 16:00:00Z; 15:00:00Z -> 16:00:00Z.
 */
export function getNextFullHourUtc(reference: Date | string | number): Date {
  const ms =
    reference instanceof Date
      ? reference.getTime()
      : typeof reference === 'number'
        ? reference
        : new Date(reference).getTime();
  const nextHourMs = (Math.floor(ms / MS_PER_HOUR) + 1) * MS_PER_HOUR;
  return new Date(nextHourMs);
}

/**
 * Gera até `hours` instantes UTC em passos de 1 hora a partir da próxima hora cheia estritamente futura.
 */
export function buildForecastWindowUtc(
  reference: Date | string | number,
  hours: number = LIMITS.MAX_FORECAST_HOURS,
): string[] {
  const start = getNextFullHourUtc(reference).getTime();
  const result: string[] = [];
  for (let i = 0; i < hours; i++) {
    result.push(new Date(start + i * MS_PER_HOUR).toISOString());
  }
  return result;
}

/**
 * Subtrai 1 hora de um instante UTC (para identificar início de janela de chuva/rajada/radiação).
 */
export function getIntervalStartUtc(validAtUtc: string): string {
  const ms = new Date(validAtUtc).getTime();
  return new Date(ms - MS_PER_HOUR).toISOString();
}

/**
 * Chave de data local (YYYY-MM-DD em America/Sao_Paulo) para variáveis instantâneas.
 */
export function getLocalDateKey(validAtUtc: string): string {
  return getLocalParts(validAtUtc).dateKey;
}

/**
 * Chave de data local para chuva/rajada/radiação: usa o início do intervalo da hora anterior.
 * Assim, 00h00 de 22/12 (03h UTC) fecha o intervalo 23h–00h do dia 21/12!
 */
export function getPrecipLocalDateKey(validAtUtc: string): string {
  return getLocalParts(getIntervalStartUtc(validAtUtc)).dateKey;
}

export function formatLocalHour(validAtUtc: string): string {
  const { hour } = getLocalParts(validAtUtc);
  return `${String(hour).padStart(2, '0')}h`;
}

export function formatLocalTime(validAtUtc: string): string {
  return dtfTimeOnly.format(new Date(validAtUtc));
}

export function formatIntervalLabel(validAtUtc: string): string {
  const start = formatLocalHour(getIntervalStartUtc(validAtUtc));
  const end = formatLocalHour(validAtUtc);
  return `${start}–${end}`;
}

export function formatLocalDateTime(isoUtc: string | null): string {
  if (!isoUtc) return '—';
  const d = new Date(isoUtc);
  if (!Number.isFinite(d.getTime())) return '—';
  return dtfFullDateTime.format(d);
}

export function formatLocalWeekdayShort(dateOrIso: Date | string): string {
  const raw = dtfWeekdayShort.format(new Date(dateOrIso)).replace(/\.$/, '');
  return raw.charAt(0).toUpperCase() + raw.slice(1);
}

export function formatLocalDayMonth(dateOrIso: Date | string): string {
  return dtfDayMonth.format(new Date(dateOrIso));
}

export function getMiddayUtcForDateKey(dateKey: string): string {
  // 15:00Z é 12:00 BRT em qualquer cenário de fuso America/Sao_Paulo (UTC-3 / UTC-2)
  return `${dateKey}T15:00:00.000Z`;
}

export function formatDayLabel(
  dateKey: string,
  todayDateKey: string,
): { label: string; weekdayShort: string; dayMonthLabel: string; isToday: boolean } {
  const ref = getMiddayUtcForDateKey(dateKey);
  const weekdayShort = formatLocalWeekdayShort(ref);
  const dayMonthLabel = formatLocalDayMonth(ref);
  const isToday = dateKey === todayDateKey;
  if (isToday) {
    return { label: 'Hoje', weekdayShort, dayMonthLabel, isToday: true };
  }
  const tomorrowKey = getLocalParts(
    new Date(getMiddayUtcForDateKey(todayDateKey)).getTime() + 24 * MS_PER_HOUR,
  ).dateKey;
  if (dateKey === tomorrowKey) {
    return { label: 'Amanhã', weekdayShort, dayMonthLabel, isToday: false };
  }
  return { label: `${weekdayShort} ${dayMonthLabel}`, weekdayShort, dayMonthLabel, isToday: false };
}

/**
 * Calcula quantas horas civis existem para um dateKey em America/Sao_Paulo (normalmente 24;
 * pode ser 23 ou 25 se houver horário de verão no ano).
 */
export function getCivilHoursCountForDateKey(dateKey: string): number {
  const middayMs = new Date(getMiddayUtcForDateKey(dateKey)).getTime();
  let count = 0;
  for (let offset = -18; offset <= 18; offset++) {
    const candidate = new Date(middayMs + offset * MS_PER_HOUR);
    if (getLocalParts(candidate).dateKey === dateKey) {
      count++;
    }
  }
  return count;
}

/**
 * Avalia o frescor dos dados com base na última coleta bem-sucedida e no instante atual.
 */
export function evaluateFreshness(
  fetchedAtUtc: string | null,
  windowHoursUtc: readonly string[],
  nowUtc: Date | string | number = Date.now(),
): DataFreshness {
  if (!fetchedAtUtc) return 'empty';
  const nowMs =
    nowUtc instanceof Date
      ? nowUtc.getTime()
      : typeof nowUtc === 'number'
        ? nowUtc
        : new Date(nowUtc).getTime();
  const fetchedMs = new Date(fetchedAtUtc).getTime();
  if (!Number.isFinite(fetchedMs)) return 'empty';

  const hasFutureHour = windowHoursUtc.some(
    (iso) => new Date(iso).getTime() > nowMs,
  );
  if (!hasFutureHour) {
    return 'expired';
  }

  const ageMinutes = (nowMs - fetchedMs) / MS_PER_MINUTE;
  if (ageMinutes >= LIMITS.STALE_DATA_MINUTES) {
    return 'stale';
  }
  if (ageMinutes >= LIMITS.REFRESH_PENDING_MINUTES) {
    return 'pending_refresh';
  }
  return 'fresh';
}

export function getAgeLabel(
  fetchedAtUtc: string | null,
  nowUtc: Date | string | number = Date.now(),
): string {
  if (!fetchedAtUtc) return 'Sem coleta';
  const nowMs =
    nowUtc instanceof Date
      ? nowUtc.getTime()
      : typeof nowUtc === 'number'
        ? nowUtc
        : new Date(nowUtc).getTime();
  const fetchedMs = new Date(fetchedAtUtc).getTime();
  if (!Number.isFinite(fetchedMs)) return 'Sem coleta';
  const diffMin = Math.max(0, Math.floor((nowMs - fetchedMs) / MS_PER_MINUTE));
  if (diffMin < 1) return 'agora mesmo';
  if (diffMin < 60) return `há ${diffMin} min`;
  const hours = Math.floor(diffMin / 60);
  const mins = diffMin % 60;
  if (hours < 24) {
    return mins > 0 ? `há ${hours}h ${mins}min` : `há ${hours}h`;
  }
  const days = Math.floor(hours / 24);
  return days === 1 ? 'há 1 dia' : `há ${days} dias`;
}

export function formatFilenameTimestampUtc(isoUtc: string): string {
  const d = new Date(isoUtc);
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(d.getUTCDate()).padStart(2, '0');
  const hh = String(d.getUTCHours()).padStart(2, '0');
  const mi = String(d.getUTCMinutes()).padStart(2, '0');
  const ss = String(d.getUTCSeconds()).padStart(2, '0');
  return `${yyyy}${mm}${dd}T${hh}${mi}${ss}Z`;
}
