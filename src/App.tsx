import { useState } from 'react';
import {
  ATTRIBUTIONS,
  CC_BY_4_URL,
  INMET_ALERTS_URL,
  OPEN_METEO_HOME_URL,
  POINTS,
} from './config/index.ts';
import { AppHeader } from './components/AppHeader.tsx';
import {
  EmptyErrorState,
  LoadingSkeleton,
  StatusBanners,
} from './components/StateViews.tsx';
import { DailyStrip } from './features/forecast/DailyStrip.tsx';
import { HeroSummary } from './features/forecast/HeroSummary.tsx';
import { HourlyTimeline } from './features/forecast/HourlyTimeline.tsx';
import { ModelComparison } from './features/forecast/ModelComparison.tsx';
import { AlertsPanel } from './features/alerts/AlertsPanel.tsx';
import { ArchiveExplorer } from './features/archive/ArchiveExplorer.tsx';
import { ClimatePanel } from './features/climate/ClimatePanel.tsx';
import { MlPanel } from './features/ml/MlPanel.tsx';
import { RainDiaryPanel } from './features/rainDiary/RainDiaryPanel.tsx';
import { RemotePanel } from './features/remote/RemotePanel.tsx';
import { HistoryAndCollector } from './features/sources/HistoryAndCollector.tsx';
import { SourcesAndMethod } from './features/sources/SourcesAndMethod.tsx';
import { StationsPanel } from './features/stations/StationsPanel.tsx';
import { VerificationPanel } from './features/verification/VerificationPanel.tsx';
import { useForecast } from './hooks/useForecast.ts';

type ActiveSectionTab = 'forecast' | 'rainDiary' | 'history' | 'archive' | 'stations' | 'verification' | 'ml' | 'remote' | 'alerts' | 'climate';

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveSectionTab>('forecast');
  const {
    pointId,
    selectPoint,
    cycle,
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
  } = useForecast();

  const isFirstHour =
    selectedHour !== null && hourlyList.length > 0 && selectedHour.validAtUtc === hourlyList[0]?.validAtUtc;

  return (
    <>
      <a href="#conteudo-principal" className="skip-link">
        Pular para o conteúdo principal
      </a>

      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {liveAnnouncement}
      </div>

      <div className="app-shell">
        <AppHeader
          isOnline={isOnline}
          freshness={freshness}
          fetchedAtUtc={cycle?.fetchedAtUtc ?? null}
          lastFailedAttemptUtc={lastFailedAttemptUtc}
          nowUtcMs={nowUtcMs}
          availableModelsCount={availableModelsCount}
          isRefreshing={phase === 'refreshing'}
          cooldownSeconds={cooldownSeconds}
          canExport={cycle !== null}
          onRefresh={() => refreshNow(true)}
          onExport={exportJson}
        />

        <nav aria-label="Seções disponíveis" style={{ display: 'flex', justifyContent: 'flex-start', overflowX: 'auto' }}>
          <div className="segmented" role="tablist" aria-label="Alternar entre seções do aplicativo">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'forecast'}
              className="segmented-btn"
              onClick={() => setActiveTab('forecast')}
            >
              Previsão atual
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'rainDiary'}
              className="segmented-btn"
              onClick={() => setActiveTab('rainDiary')}
            >
              Diário de chuva
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'history'}
              className="segmented-btn"
              onClick={() => setActiveTab('history')}
            >
              Histórico e coletor
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'archive'}
              className="segmented-btn"
              onClick={() => setActiveTab('archive')}
            >
              Arquivo meteorológico
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'stations'}
              className="segmented-btn"
              onClick={() => setActiveTab('stations')}
            >
              Estações
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'verification'}
              className="segmented-btn"
              onClick={() => setActiveTab('verification')}
            >
              Precisão
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'ml'}
              className="segmented-btn"
              onClick={() => setActiveTab('ml')}
            >
              IA Local
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'remote'}
              className="segmented-btn"
              onClick={() => setActiveTab('remote')}
            >
              Radar e Satélite
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'alerts'}
              className="segmented-btn"
              onClick={() => setActiveTab('alerts')}
            >
              Avisos
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'climate'}
              className="segmented-btn"
              onClick={() => setActiveTab('climate')}
            >
              Clima
            </button>
          </div>
        </nav>

        <main id="conteudo-principal" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
          {activeTab === 'rainDiary' ? (
            <RainDiaryPanel key={pointId} pointId={pointId} onSelectPoint={selectPoint} />
          ) : activeTab === 'climate' ? (
            <ClimatePanel pointId={pointId} onSelectPoint={selectPoint} />
          ) : activeTab === 'alerts' ? (
            <AlertsPanel pointId={pointId} onSelectPoint={selectPoint} />
          ) : activeTab === 'remote' ? (
            <RemotePanel pointId={pointId} onSelectPoint={selectPoint} />
          ) : activeTab === 'ml' ? (
            <MlPanel pointId={pointId} onSelectPoint={selectPoint} />
          ) : activeTab === 'verification' ? (
            <VerificationPanel pointId={pointId} onSelectPoint={selectPoint} />
          ) : activeTab === 'stations' ? (
            <StationsPanel pointId={pointId} onSelectPoint={selectPoint} />
          ) : activeTab === 'archive' ? (
            <ArchiveExplorer pointId={pointId} onSelectPoint={selectPoint} />
          ) : activeTab === 'history' ? (
            <HistoryAndCollector pointId={pointId} onSelectPoint={selectPoint} />
          ) : (
            <>
              <StatusBanners
                isOnline={isOnline}
                freshness={freshness}
                fetchedAtUtc={cycle?.fetchedAtUtc ?? null}
                nowUtcMs={nowUtcMs}
                errorMessage={errorMessage}
                storageWarning={storageWarning}
                isPartialCycle={isPartialCycle}
                onlyAutoAvailable={onlyAutoAvailable}
                availableModelsCount={availableModelsCount}
                autoProbabilityAvailable={autoProbabilityAvailable}
                onRetry={() => refreshNow(true)}
                cooldownSeconds={cooldownSeconds}
              />

              {phase === 'loading' && !cycle && <LoadingSkeleton />}

              {!cycle && phase !== 'loading' && (
                <EmptyErrorState
                  message={errorMessage ?? 'Nenhuma previsão disponível para este ponto no momento.'}
                  isOnline={isOnline}
                  onRetry={() => refreshNow(true)}
                  cooldownSeconds={cooldownSeconds}
                />
              )}

              {cycle && selectedHour && (
                <>
                  <HeroSummary
                    pointId={pointId}
                    onSelectPoint={selectPoint}
                    hour={selectedHour}
                    isFirstHour={isFirstHour}
                    onJumpToNextHour={jumpToNextHour}
                    freshness={freshness}
                    fromCache={cycle.fromCache}
                  />

                  <DailyStrip
                    days={dailySummaries}
                    selectedDateKey={selectedDateKey}
                    onSelectDay={selectDateKey}
                  />

                  <HourlyTimeline
                    hourlyList={hourlyList}
                    selectedDateKey={selectedDateKey}
                    selectedValidAtUtc={selectedValidAtUtc}
                    onSelectHour={selectHourUtc}
                  />

                  <ModelComparison hour={selectedHour} />
                </>
              )}

              <SourcesAndMethod
                pointId={pointId}
                cycle={cycle}
                onExport={exportJson}
                onClearLocalData={clearLocalData}
              />
            </>
          )}
        </main>

        <footer className="app-footer">
          <div>
            <strong>Buri Tempo</strong> — Comparação de previsões meteorológicas públicas para{' '}
            {POINTS['buri-sede'].name} e {POINTS.aracacu.name} (uso pessoal não comercial).
            Transformações aplicadas: alinhamento por instante UTC, exibição em{' '}
            <code>America/Sao_Paulo</code>, mediana escalar dos 4 modelos e faixa de divergência
            mín–máx (sem calibração local).
          </div>
          <div className="footer-links">
            <a href={OPEN_METEO_HOME_URL} target="_blank" rel="noopener noreferrer">
              Dados via Open-Meteo
            </a>
            <a href={CC_BY_4_URL} target="_blank" rel="noopener noreferrer">
              Licença CC BY 4.0
            </a>
            <a href={INMET_ALERTS_URL} target="_blank" rel="noopener noreferrer">
              Avisos oficiais do INMET
            </a>
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-subtle)' }}>
            Créditos dos modelos:{' '}
            {ATTRIBUTIONS.map((a) => `${a.name} (${a.license})`).join(' · ')}. Este aplicativo não
            recebe medições locais em tempo real nesta etapa.
          </div>
        </footer>
      </div>
    </>
  );
}

export default App;
