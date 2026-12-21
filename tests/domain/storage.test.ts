import 'fake-indexeddb/auto';
import { beforeEach, describe, expect, it } from 'vitest';
import { buildForecastWindowUtc, evaluateFreshness } from '../../src/domain/time.ts';
import {
  clearStoredForecasts,
  loadForecastCycle,
  loadLastPointId,
  resetStorageForTests,
  saveForecastCycle,
  saveLastPointId,
} from '../../src/storage/index.ts';
import { makeCycle, makeFailedCycle } from '../fixtures/openMeteoFixtures.ts';

describe('Armazenamento local e frescor (T13, T14)', () => {
  beforeEach(async () => {
    resetStorageForTests();
    await clearStoredForecasts();
  });

  it('T13: isola caches por ponto e nunca sobrescreve previsão útil por falha total', async () => {
    const sedeCycle = makeCycle('buri-sede', '2026-12-21T15:00:00.000Z');
    const aracacuCycle = makeCycle('aracacu', '2026-12-21T15:10:00.000Z');

    const saveSede = await saveForecastCycle(sedeCycle, '2026-12-21T15:00:00.000Z');
    expect(saveSede.saved).toBe(true);
    await saveForecastCycle(aracacuCycle, '2026-12-21T15:10:00.000Z');

    // Tentativa de salvar falha total para a sede não deve apagar o cache válido
    const failed = makeFailedCycle('buri-sede', '2026-12-21T16:00:00.000Z');
    const saveFailed = await saveForecastCycle(failed, '2026-12-21T16:00:00.000Z');
    expect(saveFailed.saved).toBe(false);

    const loadedSede = await loadForecastCycle('buri-sede');
    const loadedAracacu = await loadForecastCycle('aracacu');

    expect(loadedSede.record?.cycle.cycleId).toBe(sedeCycle.cycleId);
    expect(loadedSede.record?.cycle.fromCache).toBe(true);
    expect(loadedAracacu.record?.cycle.cycleId).toBe(aracacuCycle.cycleId);
    expect(loadedAracacu.record?.cycle.pointId).toBe('aracacu');

    await saveLastPointId('aracacu');
    expect(await loadLastPointId()).toBe('aracacu');
  });

  it('T14: diferencia fresh, pending_refresh (>60 min), stale (>6 h) e expired (sem hora futura)', () => {
    const fetched = '2026-12-21T12:00:00.000Z';
    const window168 = buildForecastWindowUtc(fetched, 168);

    expect(evaluateFreshness(fetched, window168, '2026-12-21T12:30:00.000Z')).toBe('fresh');
    expect(evaluateFreshness(fetched, window168, '2026-12-21T13:05:00.000Z')).toBe('pending_refresh');
    expect(evaluateFreshness(fetched, window168, '2026-12-21T19:00:00.000Z')).toBe('stale'); // 7 h
    expect(evaluateFreshness(fetched, window168, '2026-12-29T12:00:00.000Z')).toBe('expired');
    expect(evaluateFreshness(null, window168, '2026-12-21T12:30:00.000Z')).toBe('empty');
  });
});
