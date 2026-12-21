import { DEFAULT_POINT_ID, SCHEMA_VERSION } from '../config/index.ts';
import type { PointId } from '../config/index.ts';
import type { ForecastCycle } from '../domain/types.ts';

export const DB_NAME = 'buri-tempo-db';
export const DB_VERSION = 1;
const STORE_FORECASTS = 'forecasts';
const STORE_PREFERENCES = 'preferences';

export interface StoredForecastRecord {
  pointId: PointId;
  schemaVersion: string;
  savedAtUtc: string;
  cycle: ForecastCycle;
}

export interface StorageLoadResult {
  record: StoredForecastRecord | null;
  storageAvailable: boolean;
  issue: string | null;
}

export interface StorageSaveResult {
  saved: boolean;
  storageAvailable: boolean;
  issue: string | null;
}

// Fallback em memória caso IndexedDB não esteja disponível ou falhe
const memoryForecasts = new Map<PointId, StoredForecastRecord>();
const memoryPreferences = new Map<string, unknown>();

let dbPromise: Promise<IDBDatabase> | null = null;

function isIndexedDbSupported(): boolean {
  return typeof indexedDB !== 'undefined' && indexedDB !== null;
}

function openDatabase(): Promise<IDBDatabase> {
  if (!isIndexedDbSupported()) {
    return Promise.reject(new Error('IndexedDB não suportado neste navegador.'));
  }
  if (dbPromise) return dbPromise;

  dbPromise = new Promise<IDBDatabase>((resolve, reject) => {
    try {
      const request = indexedDB.open(DB_NAME, DB_VERSION);

      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(STORE_FORECASTS)) {
          db.createObjectStore(STORE_FORECASTS, { keyPath: 'pointId' });
        }
        if (!db.objectStoreNames.contains(STORE_PREFERENCES)) {
          db.createObjectStore(STORE_PREFERENCES, { keyPath: 'key' });
        }
      };

      request.onsuccess = () => {
        const db = request.result;
        db.onversionchange = () => {
          db.close();
          dbPromise = null;
        };
        resolve(db);
      };

      request.onerror = () => {
        dbPromise = null;
        reject(request.error ?? new Error('Falha ao abrir IndexedDB.'));
      };
    } catch (err) {
      dbPromise = null;
      reject(err);
    }
  });

  return dbPromise;
}

/**
 * Permite resetar a conexão (útil em testes unitários com fake-indexeddb).
 */
export function resetStorageForTests(): void {
  if (dbPromise) {
    void dbPromise.then((db) => db.close()).catch(() => undefined);
    dbPromise = null;
  }
  memoryForecasts.clear();
  memoryPreferences.clear();
}

export function isCycleUsable(cycle: ForecastCycle): boolean {
  return Object.values(cycle.seriesByProduct).some(
    (s) => s.status !== 'failed' && s.hours.length > 0,
  );
}

/**
 * Salva a última previsão utilizável por ponto.
 * Nunca substitui uma consulta útil por um ciclo de falha total.
 */
export async function saveForecastCycle(
  cycle: ForecastCycle,
  savedAtUtc: string = new Date().toISOString(),
): Promise<StorageSaveResult> {
  if (!isCycleUsable(cycle)) {
    return {
      saved: false,
      storageAvailable: isIndexedDbSupported(),
      issue: 'Ciclo sem séries utilizáveis não substitui o cache anterior.',
    };
  }

  const record: StoredForecastRecord = {
    pointId: cycle.pointId,
    schemaVersion: SCHEMA_VERSION,
    savedAtUtc,
    cycle: {
      ...cycle,
      fromCache: false,
    },
  };

  memoryForecasts.set(cycle.pointId, record);

  try {
    const db = await openDatabase();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_FORECASTS, 'readwrite');
      const store = tx.objectStore(STORE_FORECASTS);
      store.put(record);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error ?? new Error('Falha ao gravar previsão.'));
      tx.onabort = () => reject(tx.error ?? new Error('Transação de gravação abortada.'));
    });
    return { saved: true, storageAvailable: true, issue: null };
  } catch (err) {
    return {
      saved: false,
      storageAvailable: false,
      issue:
        err instanceof Error
          ? `Armazenamento local indisponível (${err.message}). Dados mantidos apenas em memória.`
          : 'Armazenamento local indisponível. Dados mantidos apenas em memória.',
    };
  }
}

/**
 * Carrega a última previsão salva para o ponto informado.
 * Marca o ciclo retornado com `fromCache: true`.
 */
export async function loadForecastCycle(
  pointId: PointId,
): Promise<StorageLoadResult> {
  try {
    const db = await openDatabase();
    const record = await new Promise<StoredForecastRecord | undefined>(
      (resolve, reject) => {
        const tx = db.transaction(STORE_FORECASTS, 'readonly');
        const store = tx.objectStore(STORE_FORECASTS);
        const req = store.get(pointId);
        req.onsuccess = () =>
          resolve(req.result as StoredForecastRecord | undefined);
        req.onerror = () => reject(req.error ?? new Error('Falha ao ler previsão.'));
      },
    );

    if (!record) {
      return { record: null, storageAvailable: true, issue: null };
    }

    if (record.schemaVersion !== SCHEMA_VERSION) {
      return {
        record: null,
        storageAvailable: true,
        issue: 'Versão de cache anterior incompatível; aguardando nova consulta.',
      };
    }

    return {
      record: {
        ...record,
        cycle: {
          ...record.cycle,
          fromCache: true,
          storageAvailable: true,
        },
      },
      storageAvailable: true,
      issue: null,
    };
  } catch {
    const fallback = memoryForecasts.get(pointId) ?? null;
    return {
      record: fallback
        ? {
            ...fallback,
            cycle: {
              ...fallback.cycle,
              fromCache: true,
              storageAvailable: false,
            },
          }
        : null,
      storageAvailable: false,
      issue: 'Armazenamento local indisponível; usando cache em memória da sessão.',
    };
  }
}

export async function clearStoredForecasts(): Promise<StorageSaveResult> {
  memoryForecasts.clear();
  try {
    const db = await openDatabase();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_FORECASTS, 'readwrite');
      tx.objectStore(STORE_FORECASTS).clear();
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error ?? new Error('Falha ao limpar dados locais.'));
    });
    return { saved: true, storageAvailable: true, issue: null };
  } catch (err) {
    return {
      saved: false,
      storageAvailable: false,
      issue:
        err instanceof Error
          ? err.message
          : 'Não foi possível limpar o armazenamento local.',
    };
  }
}

export async function saveLastPointId(pointId: PointId): Promise<void> {
  memoryPreferences.set('lastPointId', pointId);
  try {
    const db = await openDatabase();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_PREFERENCES, 'readwrite');
      tx.objectStore(STORE_PREFERENCES).put({ key: 'lastPointId', value: pointId });
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } catch {
    // fallback silencioso em memória
  }
}

export async function loadLastPointId(): Promise<PointId> {
  try {
    const db = await openDatabase();
    const res = await new Promise<{ key: string; value: PointId } | undefined>(
      (resolve, reject) => {
        const tx = db.transaction(STORE_PREFERENCES, 'readonly');
        const req = tx.objectStore(STORE_PREFERENCES).get('lastPointId');
        req.onsuccess = () =>
          resolve(req.result as { key: string; value: PointId } | undefined);
        req.onerror = () => reject(req.error);
      },
    );
    if (res?.value === 'buri-sede' || res?.value === 'aracacu') {
      return res.value;
    }
  } catch {
    const mem = memoryPreferences.get('lastPointId');
    if (mem === 'buri-sede' || mem === 'aracacu') return mem;
  }
  return DEFAULT_POINT_ID;
}
