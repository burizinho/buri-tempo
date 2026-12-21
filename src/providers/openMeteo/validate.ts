import { POINTS, PRODUCTS, VARIABLES } from '../../config/index.ts';
import type {
  PointId,
  Product,
  WeatherVariableKey,
} from '../../config/index.ts';
import type {
  ForecastSeries,
  RawOpenMeteoPayload,
  ReturnedLocation,
  SeriesHour,
} from '../../domain/types.ts';

function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function isObjectRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function sanitizeErrorMessage(raw: unknown): string {
  const text =
    raw instanceof Error
      ? raw.message
      : typeof raw === 'string'
        ? raw
        : 'Erro inesperado ao consultar o provedor.';
  return text.replace(/[\r\n]+/g, ' ').trim().slice(0, 240);
}

function validateValue(
  variable: WeatherVariableKey,
  rawVal: unknown,
): { value: number | null; issue: string | null } {
  if (rawVal === null || rawVal === undefined) {
    return { value: null, issue: null };
  }
  if (!isFiniteNumber(rawVal)) {
    return { value: null, issue: `${variable}: valor não finito ignorado.` };
  }
  const cfg = VARIABLES[variable];
  if (cfg.isPercentage && (rawVal < 0 || rawVal > 100)) {
    return {
      value: null,
      issue: `${variable}: percentual fora de 0–100 (${rawVal}).`,
    };
  }
  if (cfg.isNonNegative && rawVal < 0) {
    return {
      value: null,
      issue: `${variable}: valor negativo inválido (${rawVal}).`,
    };
  }
  if (cfg.isAngular && (rawVal < 0 || rawVal > 360)) {
    return {
      value: null,
      issue: `${variable}: ângulo fora de 0–360° (${rawVal}).`,
    };
  }
  return { value: rawVal, issue: null };
}

function unitsMatch(expected: string, received: string | undefined): boolean {
  if (!received) return true; // ausência é tratada com aviso, não descarta imediatamente
  const norm = (s: string) => s.trim().toLowerCase().replace(/\s+/g, '');
  return norm(expected) === norm(received);
}

export function createFailedSeries(
  pointId: PointId,
  product: Product,
  attemptedAtUtc: string,
  issue: string,
  httpStatus: number | null = null,
  retryAfterMs: number | null = null,
): ForecastSeries {
  const point = POINTS[pointId];
  return {
    pointId,
    product,
    requested: { lat: point.latitude, lon: point.longitude },
    returned: null,
    fetchedAtUtc: null,
    attemptedAtUtc,
    issuedAtUtc: null,
    status: 'failed',
    httpStatus,
    retryAfterMs,
    units: {},
    hours: [],
    issues: [sanitizeErrorMessage(issue)],
    rawResponse: null,
  };
}

/**
 * Valida e adapta o payload JSON do Open-Meteo para uma `ForecastSeries`.
 * Isola séries desalinhadas e variáveis inválidas sem deslocar índices
 * e sem converter `null` em `0`.
 */
export function adaptOpenMeteoResponse(
  pointId: PointId,
  product: Product,
  rawJson: unknown,
  fetchedAtUtc: string,
  httpStatus = 200,
): ForecastSeries {
  const point = POINTS[pointId];
  const productCfg = PRODUCTS[product];
  const issues: string[] = [];

  if (!isObjectRecord(rawJson)) {
    return createFailedSeries(
      pointId,
      product,
      fetchedAtUtc,
      'Resposta JSON inválida: esperado um objeto.',
      httpStatus,
    );
  }

  const payload = rawJson as RawOpenMeteoPayload;

  if (payload.error === true) {
    const reason =
      typeof payload.reason === 'string' && payload.reason.trim().length > 0
        ? payload.reason
        : 'Erro reportado pela API Open-Meteo.';
    return createFailedSeries(
      pointId,
      product,
      fetchedAtUtc,
      reason,
      httpStatus,
    );
  }

  const returned: ReturnedLocation | null =
    isFiniteNumber(payload.latitude) && isFiniteNumber(payload.longitude)
      ? {
          lat: payload.latitude,
          lon: payload.longitude,
          elevationM: isFiniteNumber(payload.elevation) ? payload.elevation : null,
        }
      : null;

  if (!returned) {
    issues.push('Coordenadas retornadas ausentes ou inválidas.');
  }

  const hourly = payload.hourly;
  if (!isObjectRecord(hourly) || !Array.isArray(hourly.time)) {
    return createFailedSeries(
      pointId,
      product,
      fetchedAtUtc,
      'Campo obrigatório hourly.time ausente ou inválido.',
      httpStatus,
    );
  }

  const rawTimes = hourly.time as unknown[];
  const expectedLength = rawTimes.length;
  if (expectedLength === 0) {
    return createFailedSeries(
      pointId,
      product,
      fetchedAtUtc,
      'Série hourly.time retornou vazia.',
      httpStatus,
    );
  }

  const units: Record<string, string> = {};
  const rawUnits = isObjectRecord(payload.hourly_units) ? payload.hourly_units : {};
  const validVariables: WeatherVariableKey[] = [];

  for (const variable of productCfg.variables) {
    const unitRaw = rawUnits[variable];
    if (typeof unitRaw === 'string') {
      units[variable] = unitRaw;
      const expectedUnit = VARIABLES[variable].apiUnit;
      if (!unitsMatch(expectedUnit, unitRaw)) {
        issues.push(
          `${variable}: unidade inesperada (${unitRaw}, esperado ${expectedUnit}). Série isolada.`,
        );
        continue;
      }
    }

    const vec = hourly[variable];
    if (vec === undefined) {
      issues.push(`${variable}: variável ausente na resposta.`);
      continue;
    }
    if (!Array.isArray(vec)) {
      issues.push(`${variable}: formato inválido (esperado vetor). Série isolada.`);
      continue;
    }
    if (vec.length !== expectedLength) {
      issues.push(
        `${variable}: comprimento desalinhado (${vec.length} vs ${expectedLength} em time). Série isolada.`,
      );
      continue;
    }
    validVariables.push(variable);
  }

  // Validação e conversão de timestamps Unix (segundos -> ms uma única vez)
  const byTimestamp = new Map<number, SeriesHour>();
  const variableIssueSet = new Set<string>();
  let invalidTimeCount = 0;
  let duplicateIdenticalCount = 0;
  let conflictCount = 0;

  for (let i = 0; i < expectedLength; i++) {
    const unixSec = rawTimes[i];
    if (!isFiniteNumber(unixSec) || unixSec <= 0) {
      invalidTimeCount++;
      continue;
    }
    const tsMs = unixSec * 1000;
    const validAtUtc = new Date(tsMs).toISOString();

    const values: Partial<Record<WeatherVariableKey, number | null>> = {};
    for (const variable of productCfg.variables) {
      if (!validVariables.includes(variable)) {
        values[variable] = null;
        continue;
      }
      const vec = hourly[variable] as unknown[];
      const { value, issue } = validateValue(variable, vec[i]);
      values[variable] = value;
      if (issue) {
        variableIssueSet.add(issue);
      }
    }

    const existing = byTimestamp.get(tsMs);
    if (existing) {
      let hasConflict = false;
      for (const variable of productCfg.variables) {
        const prev = existing.values[variable] ?? null;
        const curr = values[variable] ?? null;
        if (prev !== curr) {
          hasConflict = true;
          existing.values[variable] = null;
        }
      }
      if (hasConflict) {
        conflictCount++;
      } else {
        duplicateIdenticalCount++;
      }
    } else {
      byTimestamp.set(tsMs, { validAtUtc, values });
    }
  }

  if (invalidTimeCount > 0) {
    issues.push(`${invalidTimeCount} instante(s) inválido(s) ignorado(s) em hourly.time.`);
  }
  if (duplicateIdenticalCount > 0) {
    issues.push(`${duplicateIdenticalCount} duplicata(s) idêntica(s) removida(s).`);
  }
  if (conflictCount > 0) {
    issues.push(
      `${conflictCount} conflito(s) de timestamp detectado(s); valores conflitantes marcados como null.`,
    );
  }
  for (const vIssue of variableIssueSet) {
    issues.push(vIssue);
  }

  const hours = Array.from(byTimestamp.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([, h]) => h);

  if (hours.length === 0) {
    return createFailedSeries(
      pointId,
      product,
      fetchedAtUtc,
      'Nenhum instante válido restou após a validação.',
      httpStatus,
    );
  }

  const anyValidData = hours.some((h) =>
    productCfg.variables.some((v) => h.values[v] !== null && h.values[v] !== undefined),
  );

  const status: ForecastSeries['status'] = !anyValidData
    ? 'failed'
    : validVariables.length < productCfg.variables.length || issues.length > 0
      ? 'partial'
      : 'ok';

  return {
    pointId,
    product,
    requested: { lat: point.latitude, lon: point.longitude },
    returned,
    fetchedAtUtc: status === 'failed' ? null : fetchedAtUtc,
    attemptedAtUtc: fetchedAtUtc,
    // generationtime_ms da API não informa o horário de emissão do modelo.
    issuedAtUtc: null,
    status,
    httpStatus,
    retryAfterMs: null,
    units,
    hours,
    issues,
    rawResponse: payload,
  };
}
