import type { PointId, Product } from '../../config/index.ts';

export type LocalCollectorState =
  | 'healthy'
  | 'delayed'
  | 'paused_quota'
  | 'failing'
  | 'empty';

export type LocalPublicationStatus = 'complete' | 'partial' | 'auto_only';

export interface LocalApiErrorPayload {
  code: string;
  message: string;
}

export interface LocalApiHealth {
  ok: boolean;
  service: string;
  version: string;
  schemaVersion: string;
  db: {
    ok: boolean;
    engine: string;
    walMode: boolean;
    migrationVersion: number;
    sizeBytes: number;
  };
  collector: {
    state: LocalCollectorState;
    lastSlotUtc: string | null;
    lastSuccessAtUtc: string | null;
    quotaPausedUntilUtc: string | null;
  };
}

export interface LocalPointItem {
  id: PointId;
  name: string;
  shortName: string;
  latitude: number;
  longitude: number;
  timezone: string;
  cadastralRef: string;
  altCadastralRefs: string[];
  configVersion: string;
}

export interface LocalPointsResponse {
  items: LocalPointItem[];
}

export interface LocalAttemptSummary {
  cycleId: string;
  slotUtc: string;
  status: string;
  startedAtUtc: string;
  finishedAtUtc: string | null;
  errorSummary: string | null;
}

export interface LocalPublicationHour {
  validAtUtc: string;
  intervalStartUtc: string;
  intervalEndUtc: string;
  temporalRelation?: string;
  precipitationProbability?: {
    value: number | null;
    source: 'auto';
    status: string;
  } | null;
  scalars?: Record<string, unknown>;
  precipitation?: Record<string, unknown>;
  windDirection?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface LocalPublicationSummary {
  id: string;
  cycleId: string;
  pointId: PointId;
  origin: 'prospective_live' | string;
  status: LocalPublicationStatus;
  availableAtUtc: string;
  windowStartUtc: string;
  windowEndUtc: string;
  algorithmVersion: string;
  modelsReceived: number;
  modelsExpected: number;
  autoReceived: boolean;
  snapshotIds: string[];
  summary: Record<string, unknown>;
  hours: LocalPublicationHour[];
}

export interface LocalLatestForecastResponse {
  pointId: PointId;
  origin: 'prospective_live' | string;
  publication: LocalPublicationSummary;
  latestAttempt: LocalAttemptSummary | null;
  freshness: string;
}

export interface LocalHistoryItem {
  id: string;
  cycleId: string;
  slotUtc: string;
  origin: 'prospective_live' | string;
  status: LocalPublicationStatus;
  availableAtUtc: string;
  windowStartUtc: string;
  windowEndUtc: string;
  modelsReceived: number;
  modelsExpected: number;
  autoReceived: boolean;
  algorithmVersion: string;
  hasPartialWarning: boolean;
}

export interface LocalHistoryResponse {
  pointId: PointId;
  items: LocalHistoryItem[];
  nextCursor: string | null;
  totalCount: number;
}

export interface LocalPublicationSnapshot {
  id?: string;
  product: Product;
  status: string;
  fetchedAtUtc: string | null;
  issuedAtUtc: string | null;
  returned: {
    lat: number;
    lon: number;
    elevationM: number | null;
  } | null;
  units: Record<string, string>;
  payloadSha256: string | null;
  issues: string[];
}

export interface LocalPublicationDetail extends LocalPublicationSummary {
  snapshots: LocalPublicationSnapshot[];
  attributions: Array<Record<string, unknown>>;
}

export interface LocalRevisionItem {
  publicationId: string;
  cycleId: string;
  slotUtc: string;
  snapshotId: string;
  availableAtUtc: string;
  fetchedAtUtc: string | null;
  issuedAtUtc: string | null;
  temporalRelation: string;
  isLeadAhead: boolean;
  values: Record<string, number | null>;
  fieldQuality: Record<string, string>;
  payloadSha256: string | null;
}

export interface LocalRevisionsResponse {
  pointId: PointId;
  product: Product;
  validAtUtc: string;
  items: LocalRevisionItem[];
}

export interface LocalCollectorCycle {
  id: string;
  slotUtc: string;
  origin: string;
  status: string;
  startedAtUtc: string;
  finishedAtUtc: string | null;
  durationMs: number | null;
  httpRequests: number;
  succeededProducts: number;
  failedProducts: number;
  bytesRaw: number;
  bytesCompressed: number;
}

export interface LocalCollectorPointStatus {
  lastSuccessAtUtc: string | null;
  lastPublicationId: string | null;
  modelsReceived: number;
  autoReceived: boolean;
  ageSeconds: number | null;
}

export interface LocalCollectorGap {
  id: string;
  startUtc: string;
  endUtc: string;
  reason: string;
  status: string;
  detectedAtUtc: string;
}

export interface LocalCollectorError {
  atUtc: string;
  cycleId: string | null;
  pointId: PointId | null;
  product: Product | null;
  httpStatus: number | null;
  errorType: string;
  message: string;
}

export interface LocalCollectorStatusResponse {
  state: LocalCollectorState;
  lastCycle: LocalCollectorCycle | null;
  nextDueSlotUtc: string | null;
  quotaPausedUntilUtc: string | null;
  quotaPauseReason: string | null;
  budget: {
    dailyUsed: number;
    dailyLimit: number;
    monthlyUsed: number;
    monthlyLimit: number;
  };
  byPoint: Record<PointId, LocalCollectorPointStatus>;
  gaps: LocalCollectorGap[];
  recentErrors: LocalCollectorError[];
}

export type LocalApiResult<T> =
  | {
      ok: true;
      data: T;
      status: number;
    }
  | {
      ok: false;
      error: LocalApiErrorPayload;
      /** true quando a API local não respondeu (rede/timeout/proxy indisponível) */
      unavailable: boolean;
      status: number | null;
    };

export interface LocalApiRequestOptions {
  baseUrl?: string;
  signal?: AbortSignal;
  timeoutMs?: number;
  fetchFn?: (input: string | URL | Request, init?: RequestInit) => Promise<Response>;
}
