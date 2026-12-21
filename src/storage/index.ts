export {
  DB_NAME,
  DB_VERSION,
  isCycleUsable,
  saveForecastCycle,
  loadForecastCycle,
  clearStoredForecasts,
  saveLastPointId,
  loadLastPointId,
  resetStorageForTests,
} from './indexedDb.ts';
export type {
  StoredForecastRecord,
  StorageLoadResult,
  StorageSaveResult,
} from './indexedDb.ts';
