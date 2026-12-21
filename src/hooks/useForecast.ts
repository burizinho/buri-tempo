import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  DEFAULT_POINT_ID,
  LIMITS,
  MODEL_PRODUCTS,
  type PointId,
} from '../config/index.ts';
import {
  computeDailySummaries,
  computeHourlyConsensusList,
  downloadExportJson,
  evaluateFreshness,
  type DailySummary,
  type DataFreshness,
  type ForecastCycle,
  type HourlyConsensus,
} from '../domain/index.ts';
import { fetchForecastCycle } from '../providers/openMeteo/index.ts';
import {
  clearStoredForecasts,
  isCycleUsable,
  loadForecastCycle,
  loadLastPointId,
  saveForecastCycle,
  saveLastPointId,
} from '../storage/index.ts';

export type LoadingPhase = 'idle' | 'loading' | 'refreshing' | 'error';

export interface UseForecastResult {
  pointId: PointId;
  selectPoint: (nextPointId: PointId) => void;
  cycle: ForecastCycle | null;
  phase: LoadingPhase;
  isOnline: boolean;
  freshness: DataFreshness;
  storageWarning: string | null;
  errorMessage: string | null;
  lastFailedAttemptUtc: string | null;
  hourlyList: HourlyConsensus[];
  dailySummaries: DailySummary[];
  selectedDateKey: string | null;
  selectDateKey: (dateKey: string) => void;
  selectedValidAtUtc: string | null;
  selectHourUtc: (validAtUtc: string) => void;
  jumpToNextHour: () => void;
  selectedHour: HourlyConsensus | null;
  selectedDay: DailySummary | null;
  availableModelsCount: number;
  autoProbabilityAvailable: boolean;
  onlyAutoAvailable: boolean;
  isPartialCycle: boolean;
  refreshNow: (isManual?: boolean) => void;
  cooldownSeconds: number;
  exportJson: () => void;
  clearLocalData: () => Promise<void>;
  liveAnnouncement: string;
  nowUtcMs: number;
}

export function useForecast(): UseForecastResult {
  const [pointId, setPointId] = useState<PointId>(() => DEFAULT_POINT_ID);
  const [cycleByPoint, setCycleByPoint] = useState<Partial<Record<PointId, ForecastCycle>>>({});
  const [phase, setPhase] = useState<LoadingPhase>('loading');
  const [isOnline, setIsOnline] = useState<boolean>(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true,
  );
  const [storageWarning, setStorageWarning] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [lastFailedAttemptUtc, setLastFailedAttemptUtc] = useState<string | null>(null);
  const [selectedValidAtUtc, setSelectedValidAtUtc] = useState<string | null>(null);
  const [selectedDateKey, setSelectedDateKey] = useState<string | null>(null);
  const [cooldownUntilMs, setCooldownUntilMs] = useState<number>(0);
  const [nowUtcMs, setNowUtcMs] = useState<number>(() => Date.now());
  const [liveAnnouncement, setLiveAnnouncement] = useState<string>('');

  const abortRef = useRef<AbortController | null>(null);
  const requestSeqRef = useRef<number>(0);
  const activePointRef = useRef<PointId>(pointId);
  const inFlightPointRef = useRef<PointId | null>(null);
  const initializedRef = useRef<boolean>(false);

  activePointRef.current = pointId;

  const currentCycle = cycleByPoint[pointId] ?? null;

  // Cooldown countdown ticker
  const [cooldownSeconds, setCooldownSeconds] = useState<number>(0);
  useEffect(() => {
    const update = () => {
      const rem = Math.max(0, Math.ceil((cooldownUntilMs - Date.now()) / 1000));
      setCooldownSeconds(rem);
    };
    update();
    if (cooldownUntilMs <= Date.now()) return;
    const id = window.setInterval(update, 500);
    return () => window.clearInterval(id);
  }, [cooldownUntilMs]);

  // Network online/offline listeners
  useEffect(() => {
    const handleOnline = () => {
      setIsOnline(true);
      setLiveAnnouncement('Conexão com a internet restabelecida.');
    };
    const handleOffline = () => {
      setIsOnline(false);
      setLiveAnnouncement('Sem conexão com a internet. Exibindo dados salvos neste dispositivo, se disponíveis.');
    };
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  // Reavaliar frescor e janela quando vira o minuto / hora
  useEffect(() => {
    const id = window.setInterval(() => {
      setNowUtcMs(Date.now());
    }, 60_000);
    return () => window.clearInterval(id);
  }, []);

  const performFetch = useCallback(
    async (targetPoint: PointId, hasExistingUsable: boolean, isManual: boolean) => {
      // Evita duplicação concorrente para o mesmo ponto
      if (inFlightPointRef.current === targetPoint && abortRef.current) {
        return;
      }
      if (isManual) {
        const now = Date.now();
        if (now < cooldownUntilMs) {
          return;
        }
        setCooldownUntilMs(now + LIMITS.MANUAL_REFRESH_COOLDOWN_MS);
      }

      if (abortRef.current) {
        abortRef.current.abort();
      }
      const controller = new AbortController();
      abortRef.current = controller;
      inFlightPointRef.current = targetPoint;
      const seq = ++requestSeqRef.current;

      setPhase(hasExistingUsable ? 'refreshing' : 'loading');
      setErrorMessage(null);

      try {
        const fetched = await fetchForecastCycle(targetPoint, {
          signal: controller.signal,
        });

        // Descarta resposta tardia ou obsoleta (T12)
        if (
          controller.signal.aborted ||
          seq !== requestSeqRef.current ||
          activePointRef.current !== targetPoint
        ) {
          return;
        }

        const usable = isCycleUsable(fetched);
        if (!usable) {
          setLastFailedAttemptUtc(fetched.attemptedAtUtc);
          const firstIssue = fetched.issues[0] ?? 'Não foi possível obter previsões no momento.';
          setErrorMessage(firstIssue);
          setPhase(hasExistingUsable ? 'idle' : 'error');
          setLiveAnnouncement(`Falha ao atualizar previsão: ${firstIssue}`);
          return;
        }

        const saveResult = await saveForecastCycle(fetched);
        if (!saveResult.saved) {
          setStorageWarning(
            saveResult.issue ??
              'Armazenamento local indisponível. A consulta será mantida apenas em memória.',
          );
        } else {
          setStorageWarning(null);
        }

        setCycleByPoint((prev) => ({
          ...prev,
          [targetPoint]: {
            ...fetched,
            fromCache: false,
            storageAvailable: saveResult.saved,
          },
        }));
        setLastFailedAttemptUtc(null);
        setErrorMessage(null);
        setNowUtcMs(Date.now());
        setPhase('idle');
        setLiveAnnouncement('Previsão atualizada com sucesso.');
      } catch (err) {
        if (
          controller.signal.aborted ||
          seq !== requestSeqRef.current ||
          activePointRef.current !== targetPoint
        ) {
          return;
        }
        const msg =
          err instanceof Error && err.message
            ? err.message
            : 'Erro de conexão ao consultar a previsão.';
        setLastFailedAttemptUtc(new Date().toISOString());
        setErrorMessage(msg);
        setPhase(hasExistingUsable ? 'idle' : 'error');
        setLiveAnnouncement(`Falha ao atualizar: ${msg}`);
      } finally {
        if (inFlightPointRef.current === targetPoint) {
          inFlightPointRef.current = null;
        }
      }
    },
    [cooldownUntilMs],
  );

  // Carrega cache primeiro e decide se precisa consultar a API
  const loadPoint = useCallback(
    async (targetPoint: PointId) => {
      const cached = await loadForecastCycle(targetPoint);
      if (activePointRef.current !== targetPoint) return;

      if (!cached.storageAvailable && cached.issue) {
        setStorageWarning(cached.issue);
      }

      const cachedCycle = cached.record?.cycle ?? null;
      const hasCached = cachedCycle !== null && isCycleUsable(cachedCycle);

      if (hasCached && cachedCycle) {
        setCycleByPoint((prev) => ({
          ...prev,
          [targetPoint]: {
            ...cachedCycle,
            fromCache: true,
          },
        }));
        setPhase('idle');
        const freshness = evaluateFreshness(
          cachedCycle.fetchedAtUtc,
          cachedCycle.windowHoursUtc,
          Date.now(),
        );
        if (freshness === 'fresh') {
          return;
        }
      }

      if (typeof navigator !== 'undefined' && !navigator.onLine) {
        setPhase(hasCached ? 'idle' : 'error');
        if (!hasCached) {
          setErrorMessage('Sem conexão com a internet e sem previsão salva para este ponto.');
        }
        return;
      }

      await performFetch(targetPoint, hasCached, false);
    },
    [performFetch],
  );

  // Inicialização única (protegida contra duplo disparo em StrictMode)
  useEffect(() => {
    if (initializedRef.current) return;
    initializedRef.current = true;
    void (async () => {
      const savedPoint = await loadLastPointId();
      const initial = savedPoint ?? DEFAULT_POINT_ID;
      setPointId(initial);
      activePointRef.current = initial;
      await loadPoint(initial);
    })();
  }, [loadPoint]);

  // Atualização automática a cada hora enquanto visível
  useEffect(() => {
    const id = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      if (typeof navigator !== 'undefined' && !navigator.onLine) return;
      const cycle = cycleByPoint[activePointRef.current] ?? null;
      const freshness = cycle
        ? evaluateFreshness(cycle.fetchedAtUtc, cycle.windowHoursUtc, Date.now())
        : 'empty';
      if (freshness !== 'fresh') {
        void performFetch(activePointRef.current, Boolean(cycle && isCycleUsable(cycle)), false);
      }
    }, 5 * 60_000);
    return () => window.clearInterval(id);
  }, [cycleByPoint, performFetch]);

  // Rechecar idade ao retomar foco ou conexão
  useEffect(() => {
    const checkRefresh = () => {
      if (document.visibilityState !== 'visible') return;
      if (typeof navigator !== 'undefined' && !navigator.onLine) return;
      const cycle = cycleByPoint[activePointRef.current] ?? null;
      if (!cycle) return;
      const freshness = evaluateFreshness(cycle.fetchedAtUtc, cycle.windowHoursUtc, Date.now());
      if (freshness === 'pending_refresh' || freshness === 'stale' || freshness === 'expired') {
        void performFetch(activePointRef.current, isCycleUsable(cycle), false);
      }
    };
    window.addEventListener('focus', checkRefresh);
    window.addEventListener('online', checkRefresh);
    document.addEventListener('visibilitychange', checkRefresh);
    return () => {
      window.removeEventListener('focus', checkRefresh);
      window.removeEventListener('online', checkRefresh);
      document.removeEventListener('visibilitychange', checkRefresh);
    };
  }, [cycleByPoint, performFetch]);

  const selectPoint = useCallback(
    (nextPointId: PointId) => {
      if (nextPointId === activePointRef.current) return;
      if (abortRef.current) {
        abortRef.current.abort();
        abortRef.current = null;
      }
      inFlightPointRef.current = null;
      activePointRef.current = nextPointId;
      saveLastPointId(nextPointId);
      setPointId(nextPointId);
      setErrorMessage(null);
      setLastFailedAttemptUtc(null);

      const existing = cycleByPoint[nextPointId] ?? null;
      if (existing && isCycleUsable(existing)) {
        const freshness = evaluateFreshness(existing.fetchedAtUtc, existing.windowHoursUtc, Date.now());
        setPhase('idle');
        if (freshness !== 'fresh' && navigator.onLine) {
          void performFetch(nextPointId, true, false);
        }
        return;
      }
      void loadPoint(nextPointId);
    },
    [cycleByPoint, loadPoint, performFetch],
  );

  const freshness = useMemo<DataFreshness>(() => {
    if (!currentCycle) return 'empty';
    return evaluateFreshness(currentCycle.fetchedAtUtc, currentCycle.windowHoursUtc, nowUtcMs);
  }, [currentCycle, nowUtcMs]);

  const hourlyList = useMemo<HourlyConsensus[]>(() => {
    if (!currentCycle) return [];
    return computeHourlyConsensusList(currentCycle, nowUtcMs);
  }, [currentCycle, nowUtcMs]);

  const dailySummaries = useMemo<DailySummary[]>(() => {
    if (hourlyList.length === 0) return [];
    return computeDailySummaries(hourlyList, nowUtcMs);
  }, [hourlyList, nowUtcMs]);

  // Preserva seleção válida ao atualizar ou trocar de ponto
  useEffect(() => {
    if (hourlyList.length === 0) {
      setSelectedValidAtUtc(null);
      setSelectedDateKey(null);
      return;
    }
    const validExists =
      selectedValidAtUtc !== null && hourlyList.some((h) => h.validAtUtc === selectedValidAtUtc);
    if (!validExists) {
      const first = hourlyList[0];
      if (first) {
        setSelectedValidAtUtc(first.validAtUtc);
        setSelectedDateKey(first.localDateKey);
      }
      return;
    }
    const matching = hourlyList.find((h) => h.validAtUtc === selectedValidAtUtc);
    if (matching && selectedDateKey !== matching.localDateKey) {
      setSelectedDateKey(matching.localDateKey);
    }
  }, [hourlyList, selectedDateKey, selectedValidAtUtc]);

  const selectedHour = useMemo<HourlyConsensus | null>(() => {
    if (hourlyList.length === 0) return null;
    if (selectedValidAtUtc) {
      const found = hourlyList.find((h) => h.validAtUtc === selectedValidAtUtc);
      if (found) return found;
    }
    return hourlyList[0] ?? null;
  }, [hourlyList, selectedValidAtUtc]);

  const selectedDay = useMemo<DailySummary | null>(() => {
    if (dailySummaries.length === 0) return null;
    if (selectedDateKey) {
      const found = dailySummaries.find((d) => d.dateKey === selectedDateKey);
      if (found) return found;
    }
    return dailySummaries[0] ?? null;
  }, [dailySummaries, selectedDateKey]);

  const selectDateKey = useCallback(
    (dateKey: string) => {
      setSelectedDateKey(dateKey);
      const day = dailySummaries.find((d) => d.dateKey === dateKey);
      if (!day) return;
      // Prioriza a primeira hora instantânea desse dia
      const targetIso = day.instantHoursUtc[0] ?? day.precipHoursUtc[0];
      if (targetIso) {
        setSelectedValidAtUtc(targetIso);
      }
    },
    [dailySummaries],
  );

  const selectHourUtc = useCallback(
    (validAtUtc: string) => {
      setSelectedValidAtUtc(validAtUtc);
      const h = hourlyList.find((item) => item.validAtUtc === validAtUtc);
      if (h) {
        setSelectedDateKey(h.localDateKey);
      }
    },
    [hourlyList],
  );

  const jumpToNextHour = useCallback(() => {
    const first = hourlyList[0];
    if (!first) return;
    setSelectedValidAtUtc(first.validAtUtc);
    setSelectedDateKey(first.localDateKey);
    setLiveAnnouncement(`Voltando para a próxima hora prevista: ${first.localTimeLabel}.`);
  }, [hourlyList]);

  const availableModelsCount = useMemo(() => {
    if (!currentCycle) return 0;
    return MODEL_PRODUCTS.filter((p) => {
      const s = currentCycle.seriesByProduct[p];
      return s && (s.status === 'ok' || s.status === 'partial' || s.status === 'cached') && s.hours.length > 0;
    }).length;
  }, [currentCycle]);

  const autoProbabilityAvailable = useMemo(() => {
    if (!currentCycle) return false;
    const autoSeries = currentCycle.seriesByProduct.auto;
    return (
      Boolean(autoSeries) &&
      (autoSeries.status === 'ok' || autoSeries.status === 'partial' || autoSeries.status === 'cached') &&
      autoSeries.hours.length > 0
    );
  }, [currentCycle]);

  const onlyAutoAvailable = availableModelsCount === 0 && autoProbabilityAvailable;
  const isPartialCycle =
    availableModelsCount > 0 && (availableModelsCount < MODEL_PRODUCTS.length || !autoProbabilityAvailable);

  const refreshNow = useCallback(
    (isManual = true) => {
      void performFetch(pointId, Boolean(currentCycle && isCycleUsable(currentCycle)), isManual);
    },
    [currentCycle, performFetch, pointId],
  );

  const exportJson = useCallback(() => {
    if (!currentCycle) return;
    downloadExportJson(currentCycle, hourlyList, dailySummaries);
    setLiveAnnouncement('Arquivo JSON da previsão preparado para download.');
  }, [currentCycle, dailySummaries, hourlyList]);

  const clearLocalData = useCallback(async () => {
    await clearStoredForecasts();
    setCycleByPoint({});
    setSelectedDateKey(null);
    setSelectedValidAtUtc(null);
    setPhase('idle');
    setErrorMessage(null);
    setLiveAnnouncement('Dados meteorológicos salvos localmente foram removidos.');
    if (navigator.onLine) {
      void performFetch(pointId, false, false);
    }
  }, [performFetch, pointId]);

  return {
    pointId,
    selectPoint,
    cycle: currentCycle,
    phase,
    isOnline,
    freshness,
    storageWarning,
    errorMessage,
    lastFailedAttemptUtc,
    hourlyList,
    dailySummaries,
    selectedDateKey,
    selectDateKey,
    selectedValidAtUtc,
    selectHourUtc,
    jumpToNextHour,
    selectedHour,
    selectedDay,
    availableModelsCount,
    autoProbabilityAvailable,
    onlyAutoAvailable,
    isPartialCycle,
    refreshNow,
    cooldownSeconds,
    exportJson,
    clearLocalData,
    liveAnnouncement,
    nowUtcMs,
  };
}
