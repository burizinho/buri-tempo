import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Gauge,
  Play,
  RefreshCw,
  ServerOff,
} from 'lucide-react';
import { POINT_LIST, POINTS, type PointId } from '../../config/index.ts';
import { formatLocalDateTime, formatNumber } from '../../domain/index.ts';
import {
  createVerificationRun,
  downloadVerificationExport,
  fetchVerificationMetrics,
  fetchVerificationPairs,
  fetchVerificationRanking,
  fetchVerificationRuns,
  type VerificationContingency,
  type VerificationExportFormat,
  type VerificationMetricsResponse,
  type VerificationPairsResponse,
  type VerificationRankingResponse,
  type VerificationRun,
  type VerificationSourceId,
  type VerificationStatus,
} from '../../providers/localApi/index.ts';

type VerifySubTab = 'runs' | 'metrics' | 'pairs' | 'export';

interface VerificationPanelProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

const SOURCE_LABELS: Record<VerificationSourceId, string> = {
  prospective_live: 'Histórico publicado (ao vivo)',
  fixed_lead_forecast: 'Antecedência fixa',
  single_run_forecast: 'Rodada única',
  stitched_forecast: 'Previsão costurada',
};

function statusBadge(status: VerificationStatus): { label: string; badgeClass: string } {
  if (status === 'ok') {
    return { label: 'Amostra suficiente', badgeClass: 'badge-ok' };
  }
  return { label: 'Amostra insuficiente', badgeClass: 'badge-warn' };
}

function contingencyLabel(c: VerificationContingency | null): string {
  switch (c) {
    case 'H':
      return 'H (Acerto)';
    case 'F':
      return 'F (Falso alarme)';
    case 'M':
      return 'M (Omissão)';
    case 'C':
      return 'C (Rej. correta)';
    default:
      return '—';
  }
}

export function VerificationPanel({ pointId, onSelectPoint }: VerificationPanelProps) {
  const [subTab, setSubTab] = useState<VerifySubTab>('runs');
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const [globalError, setGlobalError] = useState<string | null>(null);

  const [runs, setRuns] = useState<VerificationRun[]>([]);
  const [activeRunId, setActiveRunId] = useState<string>('');
  const [metricsRes, setMetricsRes] = useState<VerificationMetricsResponse | null>(null);
  const [rankingRes, setRankingRes] = useState<VerificationRankingResponse | null>(null);
  const [pairsRes, setPairsRes] = useState<VerificationPairsResponse | null>(null);

  // Formulário de nova execução local
  const [runSource, setRunSource] = useState<VerificationSourceId>('prospective_live');
  const [runVariable, setRunVariable] = useState<string>('precipitation');
  const [thresholdMm, setThresholdMm] = useState<string>('0.1');
  const [minSampleSize, setMinSampleSize] = useState<string>('20');
  const [creatingRun, setCreatingRun] = useState(false);
  const [runMsg, setRunMsg] = useState<string | null>(null);

  // Exportação
  const [exportFormat, setExportFormat] = useState<VerificationExportFormat>('csv');
  const [exporting, setExporting] = useState(false);
  const [exportMsg, setExportMsg] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const loadRunDetails = useCallback(async (runId: string) => {
    if (!runId) {
      setMetricsRes(null);
      setRankingRes(null);
      setPairsRes(null);
      return;
    }
    const [mRes, rRes, pRes] = await Promise.all([
      fetchVerificationMetrics({ runId }),
      fetchVerificationRanking({ runId }),
      fetchVerificationPairs({ runId, limit: 100 }),
    ]);
    if (mRes.ok) setMetricsRes(mRes.data);
    if (rRes.ok) setRankingRes(rRes.data);
    if (pRes.ok) setPairsRes(pRes.data);
  }, []);

  const loadRuns = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setGlobalError(null);
    setUnavailable(false);

    try {
      const res = await fetchVerificationRuns({ limit: 25 }, { signal: controller.signal });
      if (controller.signal.aborted) return;

      if (!res.ok) {
        if (res.unavailable) {
          setUnavailable(true);
        } else {
          setGlobalError(res.error.message);
        }
        setRuns([]);
        return;
      }

      setRuns(res.data.items);
      const nextId =
        res.data.items.find((r) => r.id === activeRunId)?.id ??
        res.data.items.find((r) => r.pointId === pointId)?.id ??
        res.data.items[0]?.id ??
        '';
      setActiveRunId(nextId);
      if (nextId) {
        await loadRunDetails(nextId);
      }
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [activeRunId, loadRunDetails, pointId]);

  useEffect(() => {
    void loadRuns();
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [loadRuns]);

  const handleSelectRun = async (runId: string) => {
    setActiveRunId(runId);
    await loadRunDetails(runId);
  };

  const handleCreateRun = async () => {
    setCreatingRun(true);
    setGlobalError(null);
    setRunMsg(null);
    try {
      const threshold = Number.parseFloat(thresholdMm);
      const minSample = Number.parseInt(minSampleSize, 10);
      const res = await createVerificationRun({
        pointId,
        source: runSource,
        variable: runVariable || 'precipitation',
        thresholdMm: Number.isFinite(threshold) ? threshold : 0.1,
        minSampleSize: Number.isFinite(minSample) && minSample > 0 ? minSample : 20,
      });
      if (!res.ok) {
        setGlobalError(res.error.message);
        return;
      }
      const created = res.data.run;
      setRunMsg(
        created.status === 'amostra_insuficiente'
          ? `Avaliação ${created.id} concluída: amostra insuficiente (${created.pairCount} pares encontrados, mínimo ${created.minSampleSize}).`
          : `Avaliação ${created.id} concluída com ${created.pairCount} pares válidos.`,
      );
      setActiveRunId(created.id);
      await loadRuns();
      await loadRunDetails(created.id);
      setSubTab('metrics');
    } finally {
      setCreatingRun(false);
    }
  };

  const handleExport = async () => {
    if (!activeRunId) return;
    setExporting(true);
    setGlobalError(null);
    setExportMsg(null);
    try {
      const res = await downloadVerificationExport({ runId: activeRunId, format: exportFormat });
      if (!res.ok) {
        setGlobalError(res.error.message);
      } else {
        setExportMsg(`Arquivo ${res.data.filename} baixado com sucesso.`);
      }
    } finally {
      setExporting(false);
    }
  };

  const activeRun = runs.find((r) => r.id === activeRunId) ?? null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <section className="surface-card" aria-labelledby="heading-precisao">
        <div className="section-header">
          <div className="section-title-group">
            <span className="section-eyebrow">Etapa 05 · Verificação objetiva</span>
            <h1 id="heading-precisao" className="section-title">
              <Gauge
                size={20}
                aria-hidden="true"
                style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }}
              />
              Avaliação da precisão
            </h1>
            <p className="section-subtitle">
              Comparação rigorosa com corte <code>as-of</code> entre previsões arquivadas e medições
              válidas. Nunca declara vencedor quando a amostra é insuficiente.
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <div className="segmented" role="group" aria-label="Ponto de verificação">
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
              onClick={() => void loadRuns()}
              disabled={loading}
            >
              <RefreshCw
                size={14}
                aria-hidden="true"
                className={loading ? 'icon-spin' : undefined}
              />
              Atualizar
            </button>
          </div>
        </div>

        {/* Fallback gracioso sem backend local */}
        {!loading && unavailable && (
          <div
            className="status-banner status-banner-info"
            role="status"
            style={{
              padding: '1.15rem 1.25rem',
              flexDirection: 'column',
              alignItems: 'flex-start',
              gap: '0.65rem',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', fontWeight: 700 }}>
              <ServerOff size={18} aria-hidden="true" />
              <span>API local indisponível — verificação de precisão requer backend local</span>
            </div>
            <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
              A previsão principal continua funcionando normalmente. Para calcular métricas com
              dados reais e medições locais, inicie o servidor:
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

        {globalError && !unavailable && (
          <div className="status-banner status-banner-danger" role="alert" style={{ marginBottom: '1rem' }}>
            <div className="status-banner-content">
              <AlertTriangle size={18} aria-hidden="true" />
              <span>{globalError}</span>
            </div>
          </div>
        )}

        {!unavailable && (
          <>
            <div
              className="chip-row"
              role="tablist"
              aria-label="Subseções de avaliação da precisão"
            >
              {(
                [
                  { id: 'runs', label: `Execuções (${runs.length})` },
                  { id: 'metrics', label: 'Métricas' },
                  { id: 'pairs', label: 'Pares' },
                  { id: 'export', label: 'Exportar' },
                ] as const
              ).map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  className="chip"
                  aria-selected={subTab === t.id}
                  onClick={() => setSubTab(t.id)}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {runMsg && (
              <div className="status-banner status-banner-info" role="status" style={{ marginBottom: '1rem' }}>
                <div className="status-banner-content">
                  <CheckCircle2 size={18} aria-hidden="true" />
                  <span>{runMsg}</span>
                </div>
              </div>
            )}

            {/* 1. EXECUÇÕES */}
            {subTab === 'runs' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div
                  style={{
                    padding: '1.05rem',
                    borderRadius: 'var(--radius-lg)',
                    border: '1px solid var(--border-subtle)',
                    background: 'var(--surface-subtle)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 'var(--space-3)',
                  }}
                >
                  <div style={{ fontSize: '0.88rem', fontWeight: 700, color: 'var(--ocean-900)' }}>
                    Nova avaliação local para {POINTS[pointId].name} (zero HTTP externo)
                  </div>
                  <div
                    style={{
                      display: 'grid',
                      gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))',
                      gap: '0.75rem',
                      alignItems: 'end',
                    }}
                  >
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                      Origem da previsão
                      <select
                        value={runSource}
                        onChange={(e) => setRunSource(e.target.value as VerificationSourceId)}
                        style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                      >
                        {(Object.keys(SOURCE_LABELS) as VerificationSourceId[]).map((s) => (
                          <option key={s} value={s}>{SOURCE_LABELS[s]}</option>
                        ))}
                      </select>
                    </label>

                    <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                      Variável
                      <input
                        type="text"
                        value={runVariable}
                        onChange={(e) => setRunVariable(e.target.value)}
                        style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                      />
                    </label>

                    <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                      Limiar de chuva (mm)
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        value={thresholdMm}
                        onChange={(e) => setThresholdMm(e.target.value)}
                        style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                      />
                    </label>

                    <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                      Mín. de pares
                      <input
                        type="number"
                        min="1"
                        value={minSampleSize}
                        onChange={(e) => setMinSampleSize(e.target.value)}
                        style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                      />
                    </label>

                    <button
                      type="button"
                      className="btn btn-primary"
                      style={{ minHeight: 38 }}
                      onClick={() => void handleCreateRun()}
                      disabled={creatingRun}
                    >
                      <Play size={14} aria-hidden="true" />
                      {creatingRun ? 'Avaliando...' : 'Executar avaliação'}
                    </button>
                  </div>
                </div>

                {runs.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhuma avaliação executada ainda. Use o formulário acima para rodar a primeira
                    conferência local.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Execuções de verificação">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">ID</th>
                          <th scope="col">Ponto / Origem</th>
                          <th scope="col">Variável</th>
                          <th scope="col">Status</th>
                          <th scope="col" className="num-cell">Pares</th>
                          <th scope="col">Criada em</th>
                        </tr>
                      </thead>
                      <tbody>
                        {runs.map((r) => {
                          const meta = statusBadge(r.status);
                          const isSel = r.id === activeRunId;
                          return (
                            <tr
                              key={r.id}
                              className={isSel ? 'row-selected' : undefined}
                              style={{ cursor: 'pointer' }}
                              onClick={() => void handleSelectRun(r.id)}
                            >
                              <th scope="row" className="sticky-col">
                                <button
                                  type="button"
                                  className="btn btn-ghost btn-sm"
                                  style={{ padding: '0 0.25rem', minHeight: 28, fontWeight: 700 }}
                                  onClick={() => void handleSelectRun(r.id)}
                                >
                                  {r.id}
                                </button>
                              </th>
                              <td>
                                {POINTS[r.pointId]?.shortName ?? r.pointId} · {SOURCE_LABELS[r.source] ?? r.source}
                              </td>
                              <td>{r.variable}</td>
                              <td>
                                <span className={`badge ${meta.badgeClass}`}>{meta.label}</span>
                              </td>
                              <td className="num-cell tabular">{r.pairCount}</td>
                              <td className="tabular" style={{ fontSize: '0.78rem' }}>
                                {formatLocalDateTime(r.createdAtUtc)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* 2. MÉTRICAS */}
            {subTab === 'metrics' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                {!activeRun || !metricsRes ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Selecione ou execute uma avaliação na aba <strong>Execuções</strong> para ver
                    as métricas.
                  </p>
                ) : (
                  <>
                    <div
                      className={`status-banner ${metricsRes.status === 'ok' ? 'status-banner-ok' : 'status-banner-warn'}`}
                      role="status"
                    >
                      <div className="status-banner-content">
                        {metricsRes.status === 'ok' ? (
                          <CheckCircle2 size={18} aria-hidden="true" />
                        ) : (
                          <AlertTriangle size={18} aria-hidden="true" />
                        )}
                        <span>
                          <strong>{statusBadge(metricsRes.status).label}</strong> —{' '}
                          {POINTS[metricsRes.pointId]?.name ?? metricsRes.pointId} · variável{' '}
                          <code>{metricsRes.variable}</code> · limiar {metricsRes.thresholdMm} mm ·
                          mínimo exigido: {metricsRes.minSampleSize} pares.
                        </span>
                      </div>
                    </div>

                    <div className="table-scroll" role="region" aria-label="Métricas de verificação por modelo">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th className="sticky-col" scope="col">Modelo</th>
                            <th scope="col" className="num-cell">N</th>
                            <th scope="col" className="num-cell">MAE</th>
                            <th scope="col" className="num-cell">RMSE</th>
                            <th scope="col" className="num-cell">Viés</th>
                            <th scope="col" className="num-cell">P90</th>
                            <th scope="col" className="num-cell">Brier (0–1)</th>
                            <th scope="col">H / F / M / C</th>
                            <th scope="col" className="num-cell">POD / FAR / CSI</th>
                          </tr>
                        </thead>
                        <tbody>
                          {metricsRes.items.map((m) => (
                            <tr key={m.model}>
                              <th scope="row" className="sticky-col">{m.model}</th>
                              <td className="num-cell tabular">{m.sampleCount}</td>
                              <td className="num-cell tabular">{m.mae !== null ? formatNumber(m.mae, 2) : '—'}</td>
                              <td className="num-cell tabular">{m.rmse !== null ? formatNumber(m.rmse, 2) : '—'}</td>
                              <td className="num-cell tabular">{m.bias !== null ? formatNumber(m.bias, 2) : '—'}</td>
                              <td className="num-cell tabular">{m.absErrorP90 !== null ? formatNumber(m.absErrorP90, 2) : '—'}</td>
                              <td className="num-cell tabular">{m.brier !== null ? formatNumber(m.brier, 3) : '—'}</td>
                              <td className="tabular" style={{ whiteSpace: 'nowrap' }}>
                                {m.hits} / {m.falseAlarms} / {m.misses} / {m.correctNegatives}
                              </td>
                              <td className="num-cell tabular" style={{ whiteSpace: 'nowrap' }}>
                                {m.pod !== null ? formatNumber(m.pod, 2) : '—'} /{' '}
                                {m.far !== null ? formatNumber(m.far, 2) : '—'} /{' '}
                                {m.csi !== null ? formatNumber(m.csi, 2) : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {rankingRes && (
                      <div
                        style={{
                          padding: '1rem 1.15rem',
                          borderRadius: 'var(--radius-lg)',
                          border: '1px solid var(--border-subtle)',
                          background: 'var(--surface-subtle)',
                        }}
                      >
                        <h3 style={{ margin: '0 0 0.45rem', fontSize: '0.94rem', color: 'var(--ocean-900)' }}>
                          Ranking de modelos
                        </h3>
                        {!rankingRes.rankingAllowed || rankingRes.items.length === 0 ? (
                          <p style={{ margin: 0, fontSize: '0.86rem', color: 'var(--text-secondary)' }}>
                            {rankingRes.note || 'Amostra insuficiente para exibir ranking ou declarar vencedor.'}
                          </p>
                        ) : (
                          <div className="table-scroll">
                            <table className="data-table">
                              <thead>
                                <tr>
                                  <th scope="col">#</th>
                                  <th scope="col">Modelo</th>
                                  <th scope="col" className="num-cell">Amostra</th>
                                  <th scope="col" className="num-cell">MAE</th>
                                  <th scope="col" className="num-cell">RMSE</th>
                                  <th scope="col" className="num-cell">CSI</th>
                                  <th scope="col" className="num-cell">Brier</th>
                                </tr>
                              </thead>
                              <tbody>
                                {rankingRes.items.map((rk) => (
                                  <tr key={rk.model}>
                                    <td className="tabular" style={{ fontWeight: 700 }}>{rk.rank}º</td>
                                    <th scope="row">{rk.model}</th>
                                    <td className="num-cell tabular">{rk.sampleCount}</td>
                                    <td className="num-cell tabular">{rk.mae !== null ? formatNumber(rk.mae, 2) : '—'}</td>
                                    <td className="num-cell tabular">{rk.rmse !== null ? formatNumber(rk.rmse, 2) : '—'}</td>
                                    <td className="num-cell tabular">{rk.csi !== null ? formatNumber(rk.csi, 2) : '—'}</td>
                                    <td className="num-cell tabular">{rk.brier !== null ? formatNumber(rk.brier, 3) : '—'}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
            )}

            {/* 3. PARES */}
            {subTab === 'pairs' && (
              <div>
                {!pairsRes || pairsRes.items.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhum par previsão ↔ observação encontrado para a execução selecionada.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Pares previsão versus observado">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Validade (Buri)</th>
                          <th scope="col">Modelo</th>
                          <th scope="col">Disponível (as-of)</th>
                          <th scope="col" className="num-cell">Previsto</th>
                          <th scope="col" className="num-cell">Observado</th>
                          <th scope="col" className="num-cell">Erro</th>
                          <th scope="col">Contingência</th>
                          <th scope="col">Qualidade obs.</th>
                        </tr>
                      </thead>
                      <tbody>
                        {pairsRes.items.map((p) => (
                          <tr key={p.id}>
                            <th scope="row" className="sticky-col tabular">
                              {formatLocalDateTime(p.validAtUtc)}
                            </th>
                            <td>{p.model}</td>
                            <td className="tabular" style={{ fontSize: '0.78rem' }}>
                              {formatLocalDateTime(p.forecastAvailableAtUtc)}
                            </td>
                            <td className="num-cell tabular">
                              {p.forecastValue !== null ? formatNumber(p.forecastValue, 2) : '—'}
                            </td>
                            <td className="num-cell tabular">{formatNumber(p.observedValue, 2)}</td>
                            <td className="num-cell tabular">
                              {p.error !== null ? formatNumber(p.error, 2) : '—'}
                            </td>
                            <td>{contingencyLabel(p.contingency)}</td>
                            <td>{p.observedQuality}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* 4. EXPORTAR */}
            {subTab === 'export' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                  Exporte a execução selecionada (<code>{activeRunId || 'nenhuma'}</code>) em CSV
                  UTF-8 sanitizado contra formula injection ou JSON versionado.
                </p>

                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'center' }}>
                  <div className="segmented" role="group" aria-label="Formato de exportação da verificação">
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={exportFormat === 'csv'}
                      onClick={() => setExportFormat('csv')}
                    >
                      CSV (UTF-8)
                    </button>
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={exportFormat === 'json'}
                      onClick={() => setExportFormat('json')}
                    >
                      JSON versionado
                    </button>
                  </div>

                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={!activeRunId || exporting}
                    onClick={() => void handleExport()}
                  >
                    <Download size={15} aria-hidden="true" />
                    {exporting ? 'Gerando...' : 'Baixar relatório'}
                  </button>
                </div>

                {exportMsg && (
                  <div className="status-banner status-banner-ok" role="status">
                    <div className="status-banner-content">
                      <CheckCircle2 size={16} aria-hidden="true" />
                      <span>{exportMsg}</span>
                    </div>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
