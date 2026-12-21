import { Download, RefreshCw, Wifi, WifiOff } from 'lucide-react';
import {
  formatLocalDateTime,
  getAgeLabel,
  getFreshnessLabel,
  type DataFreshness,
} from '../domain/index.ts';

interface AppHeaderProps {
  isOnline: boolean;
  freshness: DataFreshness;
  fetchedAtUtc: string | null;
  lastFailedAttemptUtc: string | null;
  nowUtcMs: number;
  availableModelsCount: number;
  isRefreshing: boolean;
  cooldownSeconds: number;
  canExport: boolean;
  onRefresh: () => void;
  onExport: () => void;
}

export function AppHeader({
  isOnline,
  freshness,
  fetchedAtUtc,
  lastFailedAttemptUtc,
  nowUtcMs,
  availableModelsCount,
  isRefreshing,
  cooldownSeconds,
  canExport,
  onRefresh,
  onExport,
}: AppHeaderProps) {
  const freshnessMeta = getFreshnessLabel(freshness);
  const badgeClass =
    freshnessMeta.tone === 'ok'
      ? 'badge-ok'
      : freshnessMeta.tone === 'warning'
        ? 'badge-warn'
        : freshnessMeta.tone === 'danger'
          ? 'badge-danger'
          : 'badge-neutral';

  const refreshDisabled = isRefreshing || cooldownSeconds > 0;

  return (
    <header className="app-header">
      <div className="header-brand-row">
        <a href="#conteudo-principal" className="brand-mark" aria-label="Buri Tempo — início">
          <span className="brand-icon-wrap" aria-hidden="true">
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
            >
              <path
                d="M7 15.5H16.5C18.433 15.5 20 13.933 20 12C20 10.21 18.656 8.733 16.922 8.525C16.341 6.217 14.253 4.5 11.75 4.5C8.85 4.5 6.5 6.85 6.5 9.75C6.5 9.88 6.505 10.009 6.514 10.136C4.828 10.422 3.5 11.889 3.5 13.667C3.5 14.68 4.32 15.5 5.333 15.5H7Z"
                fill="currentColor"
                fillOpacity="0.92"
              />
              <path
                d="M9 18.5L8 20.5M12.5 18.5L11.5 20.5M16 18.5L15 20.5"
                stroke="#5EEAD4"
                strokeWidth="1.9"
                strokeLinecap="round"
              />
            </svg>
          </span>
          <span className="brand-text">
            <span className="brand-name">Buri Tempo</span>
            <span className="brand-tagline">Previsão comparada · Buri/SP</span>
          </span>
        </a>
      </div>

      <div className="header-controls">
        {fetchedAtUtc && (
          <span
            className="header-updated-inline tabular"
            title={
              lastFailedAttemptUtc
                ? `Última tentativa com falha: ${formatLocalDateTime(lastFailedAttemptUtc)}`
                : `Coletado em ${formatLocalDateTime(fetchedAtUtc)} (horário de Buri)`
            }
          >
            {getAgeLabel(fetchedAtUtc, nowUtcMs)}
          </span>
        )}

        <span
          className={`badge ${isOnline ? 'badge-neutral' : 'badge-warn'}`}
          title={isOnline ? 'Conectado à internet' : 'Sem conexão com a internet'}
        >
          {isOnline ? <Wifi size={13} aria-hidden="true" /> : <WifiOff size={13} aria-hidden="true" />}
          {isOnline ? 'Online' : 'Offline'}
        </span>

        <span className={`badge ${badgeClass}`} title={freshnessMeta.description}>
          {freshnessMeta.label}
        </span>

        <span className="badge badge-info tabular" title="Modelos numéricos disponíveis neste ciclo">
          {availableModelsCount}/4 modelos
        </span>

        <button
          type="button"
          className="btn btn-primary btn-sm"
          onClick={onRefresh}
          disabled={refreshDisabled}
          aria-label="Atualizar previsão agora"
        >
          <RefreshCw
            size={14}
            aria-hidden="true"
            className={isRefreshing ? 'icon-spin' : undefined}
          />
          {isRefreshing
            ? 'Atualizando...'
            : cooldownSeconds > 0
              ? `Aguarde ${cooldownSeconds}s`
              : 'Atualizar'}
        </button>

        <button
          type="button"
          className="btn btn-sm"
          onClick={onExport}
          disabled={!canExport}
          aria-label="Baixar dados JSON da consulta atual"
        >
          <Download size={14} aria-hidden="true" />
          JSON
        </button>
      </div>

      {(fetchedAtUtc || lastFailedAttemptUtc) && (
        <div className="header-meta-strip">
          {fetchedAtUtc && (
            <span className="tabular">
              Última coleta: <strong>{formatLocalDateTime(fetchedAtUtc)}</strong> (
              {getAgeLabel(fetchedAtUtc, nowUtcMs)}, horário de Buri)
            </span>
          )}
          {lastFailedAttemptUtc && (
            <span className="tabular" style={{ color: 'var(--status-danger-text)' }}>
              · Última tentativa com falha: {formatLocalDateTime(lastFailedAttemptUtc)}
            </span>
          )}
        </div>
      )}
    </header>
  );
}
