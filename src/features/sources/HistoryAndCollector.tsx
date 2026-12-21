import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  GitCompareArrows,
  History,
  RefreshCw,
  ServerOff,
} from 'lucide-react';
import { POINT_LIST, POINTS, type PointId } from '../../config/index.ts';
import {
  formatLocalDateTime,
  formatLocalHour,
  formatNumber,
  formatPrecipitation,
  formatProbability,
} from '../../domain/index.ts';
import {
  fetchLocalCollectorStatus,
  fetchLocalHealth,
  fetchLocalHistory,
  fetchLocalPublication,
  type LocalApiHealth,
  type LocalCollectorState,
  type LocalCollectorStatusResponse,
  type LocalHistoryItem,
  type LocalPublicationDetail,
  type LocalPublicationHour,
} from '../../providers/localApi/index.ts';

interface HistoryAndCollectorProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

function collectorStateMeta(state: LocalCollectorState): { label: string; badgeClass: string } {
  switch (state) {
    case 'healthy':
      return { label: 'Saudável', badgeClass: 'badge-ok' };
    case 'delayed':
      return { label: 'Atrasado', badgeClass: 'badge-warn' };
    case 'paused_quota':
      return { label: 'Pausado por cota', badgeClass: 'badge-warn' };
    case 'failing':
      return { label: 'Com falhas', badgeClass: 'badge-danger' };
    case 'empty':
    default:
      return { label: 'Sem ciclos ainda', badgeClass: 'badge-neutral' };
  }
}

function publicationStatusMeta(status: string): { label: string; badgeClass: string } {
  switch (status) {
    case 'complete':
      return { label: 'Completa', badgeClass: 'badge-ok' };
    case 'partial':
      return { label: 'Parcial', badgeClass: 'badge-warn' };
    case 'auto_only':
      return { label: 'Só auto', badgeClass: 'badge-info' };
    default:
      return { label: status, badgeClass: 'badge-neutral' };
  }
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${formatNumber(bytes / 1024, 1)} KB`;
  return `${formatNumber(bytes / (1024 * 1024), 2)} MB`;
}

function extractHourScalar(hour: LocalPublicationHour, key: 'temperature_2m' | 'precipitation'): number | null {
  if (key === 'precipitation') {
    const p = hour.precipitation;
    if (p && typeof p === 'object' && 'median' in p && typeof p.median === 'number') {
      return p.median;
    }
    return null;
  }
  const s = hour.scalars;
  if (s && typeof s === 'object' && key in s) {
    const entry = s[key];
    if (entry && typeof entry === 'object' && 'median' in entry && typeof entry.median === 'number') {
      return entry.median;
    }
  }
  return null;
}

export function HistoryAndCollector({ pointId, onSelectPoint }: HistoryAndCollectorProps) {
  const [loading, setLoading] = useState(true);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [health, setHealth] = useState<LocalApiHealth | null>(null);
  const [collector, setCollector] = useState<LocalCollectorStatusResponse | null>(null);
  const [historyItems, setHistoryItems] = useState<LocalHistoryItem[]>([]);
  const [totalCount, setTotalCount] = useState(0);

  // Comparação entre duas publicações
  const [selectedPubIds, setSelectedPubIds] = useState<string[]>([]);
  const [comparing, setComparing] = useState(false);
  const [comparedPubs, setComparedPubs] = useState<[LocalPublicationDetail, LocalPublicationDetail] | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const loadAll = useCallback(async (targetPoint: PointId) => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setErrorMsg(null);
    setBackendUnavailable(false);

    try {
      const healthRes = await fetchLocalHealth({ signal: controller.signal });
      if (controller.signal.aborted) return;

      if (!healthRes.ok) {
        setHealth(null);
        setCollector(null);
        setHistoryItems([]);
        if (healthRes.unavailable) {
          setBackendUnavailable(true);
        } else {
          setErrorMsg(healthRes.error.message);
        }
        return;
      }

      setHealth(healthRes.data);

      const [collectorRes, historyRes] = await Promise.all([
        fetchLocalCollectorStatus({ signal: controller.signal }),
        fetchLocalHistory(targetPoint, { limit: 20 }, { signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;

      if (collectorRes.ok) {
        setCollector(collectorRes.data);
      } else {
        setCollector(null);
      }

      if (historyRes.ok) {
        setHistoryItems(historyRes.data.items);
        setTotalCount(historyRes.data.totalCount);
      } else {
        setHistoryItems([]);
        setTotalCount(0);
      }
    } catch (err) {
      if (controller.signal.aborted) return;
      setBackendUnavailable(true);
      if (err instanceof Error && err.name !== 'AbortError') {
        setErrorMsg(err.message);
      }
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    setSelectedPubIds([]);
    setComparedPubs(null);
    setCompareError(null);
    void loadAll(pointId);
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [loadAll, pointId]);

  const togglePubSelection = (id: string) => {
    setCompareError(null);
    setComparedPubs(null);
    setSelectedPubIds((prev) => {
      if (prev.includes(id)) return prev.filter((item) => item !== id);
      if (prev.length >= 2) return [prev[1]!, id];
      return [...prev, id];
    });
  };

  const runComparison = async () => {
    if (selectedPubIds.length !== 2) return;
    const [idA, idB] = selectedPubIds;
    if (!idA || !idB) return;

    setComparing(true);
    setCompareError(null);
    try {
      const [resA, resB] = await Promise.all([
        fetchLocalPublication(idA),
        fetchLocalPublication(idB),
      ]);
      if (!resA.ok || !resB.ok) {
        setCompareError('Não foi possível carregar uma das publicações selecionadas.');
        return;
      }
      // Mais antiga primeiro (A = anterior, B = mais recente)
      const ordered: [LocalPublicationDetail, LocalPublicationDetail] =
        new Date(resA.data.availableAtUtc).getTime() <= new Date(resB.data.availableAtUtc).getTime()
          ? [resA.data, resB.data]
          : [resB.data, resA.data];
      setComparedPubs(ordered);
    } finally {
      setComparing(false);
    }
  };

  const comparisonRows = useMemo(() => {
    if (!comparedPubs) return [];
    const [pubOld, pubNew] = comparedPubs;
    const mapOld = new Map(pubOld.hours.map((h) => [h.validAtUtc, h]));
    const rows: Array<{
      validAtUtc: string;
      tempOld: number | null;
      tempNew: number | null;
      rainOld: number | null;
      rainNew: number | null;
      probOld: number | null;
      probNew: number | null;
    }> = [];
    for (const hNew of pubNew.hours) {
      const hOld = mapOld.get(hNew.validAtUtc);
      if (!hOld) continue;
      rows.push({
        validAtUtc: hNew.validAtUtc,
        tempOld: extractHourScalar(hOld, 'temperature_2m'),
        tempNew: extractHourScalar(hNew, 'temperature_2m'),
        rainOld: extractHourScalar(hOld, 'precipitation'),
        rainNew: extractHourScalar(hNew, 'precipitation'),
        probOld: hOld.precipitationProbability?.value ?? null,
        probNew: hNew.precipitationProbability?.value ?? null,
      });
    }
    return rows.slice(0, 24);
  }, [comparedPubs]);

  const dailyPct =
    collector && collector.budget.dailyLimit > 0
      ? Math.min(100, (collector.budget.dailyUsed / collector.budget.dailyLimit) * 100)
      : 0;
  const monthlyPct =
    collector && collector.budget.monthlyLimit > 0
      ? Math.min(100, (collector.budget.monthlyUsed / collector.budget.monthlyLimit) * 100)
      : 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      {/* Barra superior da seção */}
      <section className="surface-card" aria-labelledby="heading-historico-coletor">
        <div className="section-header">
          <div className="section-title-group">
            <span className="section-eyebrow">Etapa 02 · Banco local e auditoria</span>
            <h1 id="heading-historico-coletor" className="section-title">
              <History
                size={20}
                aria-hidden="true"
                style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }}
              />
              Histórico publicado e coletor local
            </h1>
            <p className="section-subtitle">
              Acompanhamento de publicações prospectivas imutáveis (<code>prospective_live</code>) e
              saúde do coletor SQLite. Consultas GET nunca disparam coleta externa.
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <div className="segmented" role="group" aria-label="Ponto do histórico">
              {POINT_LIST.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className="segmented-btn"
                  aria-pressed={p.id === pointId}
                  onClick={() => onSelectPoint(p.id)}
                >
                  {p.shortName}
                </button>
              ))}
            </div>

            <button
              type="button"
              className="btn btn-sm"
              onClick={() => void loadAll(pointId)}
              disabled={loading}
            >
              <RefreshCw
                size={14}
                aria-hidden="true"
                className={loading ? 'icon-spin' : undefined}
              />
              Verificar conexão
            </button>
          </div>
        </div>

        {/* Estado carregando */}
        {loading && !health && !backendUnavailable && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '0.75rem' }}>
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="skeleton" style={{ height: 92, borderRadius: 16 }} />
            ))}
          </div>
        )}

        {/* Fallback gracioso: modo autônomo Etapa 01 */}
        {!loading && backendUnavailable && (
          <div
            className="status-banner status-banner-info"
            role="status"
            style={{ padding: '1.15rem 1.25rem', flexDirection: 'column', alignItems: 'flex-start', gap: '0.65rem' }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', fontWeight: 700 }}>
              <ServerOff size={18} aria-hidden="true" />
              <span>API local indisponível — operando em modo autônomo (Etapa 01)</span>
            </div>
            <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
              A previsão principal continua funcionando normalmente via consulta direta ao Open-Meteo
              com cache em IndexedDB. Para ativar o histórico persistente e o acompanhamento do
              coletor, inicie o backend local:
            </p>
            <code
              style={{
                padding: '0.45rem 0.75rem',
                borderRadius: 'var(--radius-xs)',
                background: 'var(--ocean-900)',
                color: '#f8fafc',
                fontFamily: 'var(--font-mono)',
                fontSize: '0.82rem',
              }}
            >
              python -m buri_tempo serve
            </code>
          </div>
        )}

        {!loading && errorMsg && !backendUnavailable && (
          <div className="status-banner status-banner-danger" role="alert">
            <div className="status-banner-content">
              <AlertTriangle size={18} aria-hidden="true" />
              <span>{errorMsg}</span>
            </div>
          </div>
        )}

        {/* Dashboard de saúde quando o backend está ativo */}
        {health && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
            <div className="metrics-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))' }}>
              <article className="metric-card">
                <span className="metric-card-label">
                  <Activity size={14} aria-hidden="true" style={{ color: 'var(--teal-700)' }} />
                  Estado do coletor
                </span>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                  <span className={`badge ${collectorStateMeta(health.collector.state).badgeClass}`}>
                    {collectorStateMeta(health.collector.state).label}
                  </span>
                </div>
                <span className="metric-card-sub tabular">
                  Último sucesso: {formatLocalDateTime(health.collector.lastSuccessAtUtc)}
                </span>
              </article>

              <article className="metric-card">
                <span className="metric-card-label">
                  <Database size={14} aria-hidden="true" style={{ color: 'var(--ocean-700)' }} />
                  Banco SQLite
                </span>
                <span className="metric-card-value tabular">
                  {formatBytes(health.db.sizeBytes)}
                </span>
                <span className="metric-card-sub">
                  {health.db.walMode ? 'Modo WAL ativo' : 'Modo padrão'} · migração v{health.db.migrationVersion}
                </span>
              </article>

              <article className="metric-card">
                <span className="metric-card-label">
                  <CheckCircle2 size={14} aria-hidden="true" style={{ color: 'var(--status-ok-text)' }} />
                  Último ciclo
                </span>
                <span className="metric-card-value tabular">
                  {collector?.lastCycle
                    ? `${collector.lastCycle.succeededProducts}/${collector.lastCycle.succeededProducts + collector.lastCycle.failedProducts}`
                    : '—'}
                </span>
                <span className="metric-card-sub tabular">
                  {collector?.lastCycle
                    ? `${collector.lastCycle.httpRequests} reqs · ${collector.lastCycle.durationMs ?? 0} ms`
                    : 'Nenhum ciclo registrado'}
                </span>
              </article>

              <article className="metric-card">
                <span className="metric-card-label">
                  Cota diária · mensal
                </span>
                <span className="metric-card-value tabular">
                  {collector ? `${collector.budget.dailyUsed}/${collector.budget.dailyLimit}` : '—'}
                </span>
                {collector && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    <div className="spread-track" aria-hidden="true" style={{ marginTop: 0 }}>
                      <div
                        className="spread-range"
                        style={{
                          left: 0,
                          width: `${dailyPct}%`,
                          background: dailyPct > 80 ? 'var(--color-temp)' : 'var(--teal-600)',
                        }}
                      />
                    </div>
                    <span className="metric-card-sub tabular">
                      Mês: {collector.budget.monthlyUsed}/{collector.budget.monthlyLimit} ({Math.round(monthlyPct)}%)
                    </span>
                  </div>
                )}
              </article>
            </div>

            {collector?.quotaPausedUntilUtc && (
              <div className="status-banner status-banner-warn" role="status">
                <div className="status-banner-content">
                  <AlertTriangle size={18} aria-hidden="true" />
                  <span>
                    <strong>Coletor pausado por cota</strong> até{' '}
                    {formatLocalDateTime(collector.quotaPausedUntilUtc)}
                    {collector.quotaPauseReason ? ` — ${collector.quotaPauseReason}` : ''}.
                  </span>
                </div>
              </div>
            )}

            {collector && collector.recentErrors.length > 0 && (
              <div className="status-banner status-banner-warn" role="status">
                <div className="status-banner-content" style={{ flexDirection: 'column', gap: 4 }}>
                  <strong>Falhas recentes registradas ({collector.recentErrors.length}):</strong>
                  <span style={{ fontSize: '0.82rem' }} className="tabular">
                    {collector.recentErrors[0]?.atUtc
                      ? `${formatLocalDateTime(collector.recentErrors[0].atUtc)} — `
                      : ''}
                    {collector.recentErrors[0]?.product ?? 'geral'}:{' '}
                    {collector.recentErrors[0]?.message}
                  </span>
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Tabela de publicações prospectivas */}
      {health && (
        <section className="surface-card" aria-labelledby="heading-publicacoes">
          <div className="section-header">
            <div className="section-title-group">
              <span className="section-eyebrow">Séries salvas · {POINTS[pointId].name}</span>
              <h2 id="heading-publicacoes" className="section-title">
                Publicações prospectivas ({totalCount})
              </h2>
              <p className="section-subtitle">
                Selecione duas publicações para comparar lado a lado a evolução de chuva e
                temperatura entre rodadas.
              </p>
            </div>

            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={selectedPubIds.length !== 2 || comparing}
              onClick={() => void runComparison()}
            >
              <GitCompareArrows size={14} aria-hidden="true" />
              {comparing
                ? 'Comparando...'
                : `Comparar selecionadas (${selectedPubIds.length}/2)`}
            </button>
          </div>

          {compareError && (
            <div className="status-banner status-banner-danger" role="alert" style={{ marginBottom: '1rem' }}>
              <div className="status-banner-content">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{compareError}</span>
              </div>
            </div>
          )}

          {historyItems.length === 0 ? (
            <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
              Ainda não há publicações gravadas para <strong>{POINTS[pointId].name}</strong>. Execute{' '}
              <code>python -m buri_tempo collect</code> para registrar o primeiro ciclo.
            </p>
          ) : (
            <div className="table-scroll" role="region" aria-label="Histórico de publicações prospectivas">
              <table className="data-table">
                <thead>
                  <tr>
                    <th className="sticky-col" scope="col">Sel.</th>
                    <th scope="col">Disponível em (Buri)</th>
                    <th scope="col">Status</th>
                    <th scope="col" className="num-cell">Modelos</th>
                    <th scope="col">Prob. auto</th>
                    <th scope="col">Janela</th>
                    <th scope="col">Algoritmo</th>
                  </tr>
                </thead>
                <tbody>
                  {historyItems.map((item) => {
                    const checked = selectedPubIds.includes(item.id);
                    const meta = publicationStatusMeta(item.status);
                    return (
                      <tr key={item.id} className={checked ? 'row-selected' : undefined}>
                        <td className="sticky-col">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => togglePubSelection(item.id)}
                            aria-label={`Selecionar publicação de ${formatLocalDateTime(item.availableAtUtc)}`}
                          />
                        </td>
                        <th scope="row" className="tabular" style={{ fontWeight: 600 }}>
                          {formatLocalDateTime(item.availableAtUtc)}
                        </th>
                        <td>
                          <span className={`badge ${meta.badgeClass}`}>{meta.label}</span>
                        </td>
                        <td className="num-cell tabular">
                          {item.modelsReceived}/{item.modelsExpected}
                        </td>
                        <td>{item.autoReceived ? 'Disponível' : 'Ausente'}</td>
                        <td className="tabular" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                          {formatLocalDateTime(item.windowStartUtc)} → {formatLocalDateTime(item.windowEndUtc)}
                        </td>
                        <td style={{ fontSize: '0.78rem', color: 'var(--text-subtle)' }}>
                          {item.algorithmVersion}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {comparedPubs && comparisonRows.length > 0 && (
            <div style={{ marginTop: 'var(--space-5)' }}>
              <h3 style={{ margin: '0 0 0.65rem', fontSize: '0.95rem', fontWeight: 700, color: 'var(--ocean-900)' }}>
                Comparação de revisões:{' '}
                <span className="tabular">{formatLocalDateTime(comparedPubs[0].availableAtUtc)}</span>{' '}
                vs{' '}
                <span className="tabular">{formatLocalDateTime(comparedPubs[1].availableAtUtc)}</span>
              </h3>
              <div className="table-scroll" role="region" aria-label="Comparação entre duas publicações">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th className="sticky-col" scope="col">Hora (Buri)</th>
                      <th scope="col" className="num-cell">Temp. anterior</th>
                      <th scope="col" className="num-cell">Temp. nova</th>
                      <th scope="col" className="num-cell">Chuva anterior</th>
                      <th scope="col" className="num-cell">Chuva nova</th>
                      <th scope="col" className="num-cell">Chance ant. → nova</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisonRows.map((row) => (
                      <tr key={row.validAtUtc}>
                        <th scope="row" className="sticky-col tabular">
                          {formatLocalHour(row.validAtUtc)}
                        </th>
                        <td className="num-cell tabular">
                          {row.tempOld !== null ? `${formatNumber(row.tempOld, 1)} °C` : '—'}
                        </td>
                        <td className="num-cell tabular" style={{ fontWeight: 600 }}>
                          {row.tempNew !== null ? `${formatNumber(row.tempNew, 1)} °C` : '—'}
                        </td>
                        <td className="num-cell tabular">{formatPrecipitation(row.rainOld)}</td>
                        <td className="num-cell tabular" style={{ fontWeight: 600 }}>
                          {formatPrecipitation(row.rainNew)}
                        </td>
                        <td className="num-cell tabular">
                          {row.probOld !== null ? formatProbability(row.probOld) : '—'} →{' '}
                          <strong>{row.probNew !== null ? formatProbability(row.probNew) : '—'}</strong>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
