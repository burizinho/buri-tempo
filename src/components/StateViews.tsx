import { AlertTriangle, CloudOff, Info, RefreshCw, WifiOff } from 'lucide-react';
import { formatLocalDateTime, getAgeLabel, type DataFreshness } from '../domain/index.ts';

interface StatusBannersProps {
  isOnline: boolean;
  freshness: DataFreshness;
  fetchedAtUtc: string | null;
  nowUtcMs: number;
  errorMessage: string | null;
  storageWarning: string | null;
  isPartialCycle: boolean;
  onlyAutoAvailable: boolean;
  availableModelsCount: number;
  autoProbabilityAvailable: boolean;
  onRetry: () => void;
  cooldownSeconds: number;
}

export function StatusBanners({
  isOnline,
  freshness,
  fetchedAtUtc,
  nowUtcMs,
  errorMessage,
  storageWarning,
  isPartialCycle,
  onlyAutoAvailable,
  availableModelsCount,
  autoProbabilityAvailable,
  onRetry,
  cooldownSeconds,
}: StatusBannersProps) {
  const retryDisabled = cooldownSeconds > 0;

  return (
    <>
      {!isOnline && (
        <div className="status-banner status-banner-warn" role="status">
          <div className="status-banner-content">
            <WifiOff size={18} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Sem conexão com a internet.</strong>{' '}
              {fetchedAtUtc
                ? `Exibindo a última previsão salva neste dispositivo (coletada em ${formatLocalDateTime(fetchedAtUtc)}, ${getAgeLabel(fetchedAtUtc, nowUtcMs)}).`
                : 'Nenhuma previsão salva localmente para exibir.'}
            </div>
          </div>
        </div>
      )}

      {storageWarning && (
        <div className="status-banner status-banner-info" role="status">
          <div className="status-banner-content">
            <Info size={18} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
            <span>{storageWarning}</span>
          </div>
        </div>
      )}

      {freshness === 'expired' && (
        <div className="status-banner status-banner-danger" role="alert">
          <div className="status-banner-content">
            <AlertTriangle size={18} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Previsão vencida.</strong> Não restam horários futuros nesta consulta (última
              coleta em {formatLocalDateTime(fetchedAtUtc)}). Atualize para obter uma nova previsão.
            </div>
          </div>
          <button
            type="button"
            className="btn btn-sm"
            onClick={onRetry}
            disabled={retryDisabled}
          >
            <RefreshCw size={14} aria-hidden="true" />
            {retryDisabled ? `Aguarde ${cooldownSeconds}s` : 'Atualizar agora'}
          </button>
        </div>
      )}

      {freshness === 'stale' && (
        <div className="status-banner status-banner-danger" role="status">
          <div className="status-banner-content">
            <AlertTriangle size={18} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Dados antigos</strong> ({getAgeLabel(fetchedAtUtc, nowUtcMs)}). A última
              coleta tem mais de 6 horas ({formatLocalDateTime(fetchedAtUtc)}).
            </div>
          </div>
          <button
            type="button"
            className="btn btn-sm"
            onClick={onRetry}
            disabled={retryDisabled}
          >
            <RefreshCw size={14} aria-hidden="true" />
            {retryDisabled ? `Aguarde ${cooldownSeconds}s` : 'Tentar atualizar'}
          </button>
        </div>
      )}

      {onlyAutoAvailable && (
        <div className="status-banner status-banner-warn" role="status">
          <div className="status-banner-content">
            <Info size={18} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Apenas probabilidade automática disponível.</strong> Os quatro modelos
              individuais falharam neste ciclo. Exibimos somente a chance de chuva do produto
              automático Open-Meteo, sem fabricar temperaturas ou volumes.
            </div>
          </div>
        </div>
      )}

      {isPartialCycle && !onlyAutoAvailable && (
        <div className="status-banner status-banner-info" role="status">
          <div className="status-banner-content">
            <Info size={18} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Cobertura parcial neste ciclo:</strong> {availableModelsCount} de 4 modelos
              disponíveis
              {!autoProbabilityAvailable ? ' e probabilidade automática indisponível' : ''}. O
              consenso utiliza exclusivamente os modelos válidos deste ciclo.
            </div>
          </div>
        </div>
      )}

      {errorMessage && fetchedAtUtc && (
        <div className="status-banner status-banner-warn" role="alert">
          <div className="status-banner-content">
            <AlertTriangle size={18} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Falha na atualização em segundo plano:</strong> {errorMessage} Os dados válidos
              salvos anteriormente foram preservados.
            </div>
          </div>
          <button
            type="button"
            className="btn btn-sm"
            onClick={onRetry}
            disabled={retryDisabled}
          >
            <RefreshCw size={14} aria-hidden="true" />
            {retryDisabled ? `Aguarde ${cooldownSeconds}s` : 'Tentar novamente'}
          </button>
        </div>
      )}
    </>
  );
}

export function LoadingSkeleton() {
  return (
    <div aria-busy="true" aria-label="Carregando previsão meteorológica" style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="skeleton skeleton-hero" />
      <div className="metrics-grid">
        {Array.from({ length: 6 }).map((_, idx) => (
          <div key={idx} className="skeleton" style={{ height: 86, borderRadius: 20 }} />
        ))}
      </div>
      <div className="skeleton" style={{ height: 180, borderRadius: 24 }} />
      <div className="skeleton" style={{ height: 320, borderRadius: 24 }} />
    </div>
  );
}

interface EmptyErrorStateProps {
  message: string;
  isOnline: boolean;
  onRetry: () => void;
  cooldownSeconds: number;
}

export function EmptyErrorState({
  message,
  isOnline,
  onRetry,
  cooldownSeconds,
}: EmptyErrorStateProps) {
  return (
    <section
      className="surface-card"
      role="alert"
      style={{
        textAlign: 'center',
        padding: '3rem 1.5rem',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: '0.9rem',
      }}
    >
      <div
        style={{
          width: 56,
          height: 56,
          borderRadius: 18,
          background: 'var(--status-danger-bg)',
          color: 'var(--status-danger-text)',
          display: 'grid',
          placeItems: 'center',
        }}
      >
        <CloudOff size={28} aria-hidden="true" />
      </div>
      <h2 className="section-title" style={{ margin: 0 }}>
        Não foi possível carregar a previsão
      </h2>
      <p style={{ margin: 0, maxWidth: 460, color: 'var(--text-muted)', fontSize: '0.92rem' }}>
        {!isOnline
          ? 'Você está sem conexão com a internet e ainda não há previsão salva neste dispositivo para este ponto.'
          : message}
      </p>
      <button
        type="button"
        className="btn btn-primary"
        onClick={onRetry}
        disabled={cooldownSeconds > 0}
      >
        <RefreshCw size={15} aria-hidden="true" />
        {cooldownSeconds > 0 ? `Aguarde ${cooldownSeconds}s` : 'Tentar novamente'}
      </button>
    </section>
  );
}
