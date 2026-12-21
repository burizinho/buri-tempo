import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Play,
  RefreshCw,
  RotateCcw,
  ServerOff,
  ShieldCheck,
} from 'lucide-react';
import { POINT_LIST, POINTS, type PointId } from '../../config/index.ts';
import { formatLocalDateTime, formatNumber } from '../../domain/index.ts';
import {
  activateMlModel,
  createMlExperiment,
  fetchMlModels,
  fetchMlMonitoring,
  fetchMlPredictions,
  fetchMlReadiness,
  rollbackMlDeployment,
  startMlModelShadow,
  type MlCandidateType,
  type MlDeployment,
  type MlModel,
  type MlMonitoringEvent,
  type MlPredictionItem,
  type MlReadinessItem,
  type MlVariableId,
} from '../../providers/localApi/index.ts';

type MlSubTab = 'readiness' | 'models' | 'monitoring';

interface MlPanelProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

function modelStatusMeta(status: MlModel['status']): { label: string; badgeClass: string } {
  switch (status) {
    case 'active':
      return { label: 'Ativo', badgeClass: 'badge-ok' };
    case 'shadow':
      return { label: 'Shadow', badgeClass: 'badge-info' };
    case 'candidate':
      return { label: 'Candidato', badgeClass: 'badge-neutral' };
    case 'suspended':
      return { label: 'Suspenso', badgeClass: 'badge-danger' };
    case 'rolled_back':
      return { label: 'Revertido', badgeClass: 'badge-warn' };
    default:
      return { label: status, badgeClass: 'badge-neutral' };
  }
}

export function MlPanel({ pointId, onSelectPoint }: MlPanelProps) {
  const [subTab, setSubTab] = useState<MlSubTab>('readiness');
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const [globalError, setGlobalError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const [readiness, setReadiness] = useState<MlReadinessItem[]>([]);
  const [models, setModels] = useState<MlModel[]>([]);
  const [deployments, setDeployments] = useState<MlDeployment[]>([]);
  const [events, setEvents] = useState<MlMonitoringEvent[]>([]);
  const [predictions, setPredictions] = useState<MlPredictionItem[]>([]);

  // Novo experimento
  const [expVariable, setExpVariable] = useState<MlVariableId>('temperature_2m');
  const [expCandidate, setExpCandidate] = useState<MlCandidateType>('auto');
  const [expBusy, setExpBusy] = useState(false);

  // Confirmação explícita de ativação (nunca ativa automaticamente)
  const [confirmActivateId, setConfirmActivateId] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const loadAll = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setGlobalError(null);
    setUnavailable(false);

    try {
      const rRes = await fetchMlReadiness({ point: pointId }, { signal: controller.signal });
      if (controller.signal.aborted) return;

      if (!rRes.ok) {
        if (rRes.unavailable) {
          setUnavailable(true);
        } else {
          setGlobalError(rRes.error.message);
        }
        setReadiness([]);
        setModels([]);
        setDeployments([]);
        setEvents([]);
        setPredictions([]);
        return;
      }

      setReadiness(rRes.data.items);

      const [mRes, monRes, pRes] = await Promise.all([
        fetchMlModels({ point: pointId }, { signal: controller.signal }),
        fetchMlMonitoring({ limit: 40 }, { signal: controller.signal }),
        fetchMlPredictions({ limit: 40 }, { signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;

      if (mRes.ok) setModels(mRes.data.items);
      if (monRes.ok) {
        setDeployments(monRes.data.deployments);
        setEvents(monRes.data.events);
      }
      if (pRes.ok) setPredictions(pRes.data.items);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [pointId]);

  useEffect(() => {
    void loadAll();
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [loadAll]);

  const handleRunExperiment = async () => {
    setExpBusy(true);
    setGlobalError(null);
    setActionMsg(null);
    try {
      const res = await createMlExperiment({
        pointId,
        variable: expVariable,
        candidateType: expCandidate,
      });
      if (!res.ok) {
        setGlobalError(res.error.message);
        return;
      }
      setActionMsg(
        res.data.experiment.status === 'amostra_insuficiente'
          ? `Experimento ${res.data.experiment.id} concluído: amostra insuficiente (${res.data.experiment.pairCount} pares).`
          : `Experimento ${res.data.experiment.id} concluído com sucesso.`,
      );
      await loadAll();
      setSubTab('models');
    } finally {
      setExpBusy(false);
    }
  };

  const handleShadow = async (modelId: string) => {
    setGlobalError(null);
    setActionMsg(null);
    const res = await startMlModelShadow(modelId);
    if (!res.ok) {
      setGlobalError(res.error.message);
      return;
    }
    setActionMsg(`Modelo ${modelId} colocado em modo shadow.`);
    await loadAll();
  };

  const handleActivate = async (modelId: string) => {
    setGlobalError(null);
    setActionMsg(null);
    const res = await activateMlModel(modelId, {
      authorized: true,
      note: 'Ativação explícita via interface Buri Tempo',
    });
    if (!res.ok) {
      setGlobalError(res.error.message);
      return;
    }
    setConfirmActivateId(null);
    setActionMsg(`Modelo ${modelId} ativado com autorização explícita.`);
    await loadAll();
  };

  const handleRollback = async (deploymentId: string) => {
    setGlobalError(null);
    setActionMsg(null);
    const res = await rollbackMlDeployment(deploymentId, {
      reason: 'Reversão manual solicitada na interface',
    });
    if (!res.ok) {
      setGlobalError(res.error.message);
      return;
    }
    setActionMsg(`Deployment ${deploymentId} revertido para a referência.`);
    await loadAll();
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <section className="surface-card" aria-labelledby="heading-ia-local">
        <div className="section-header">
          <div className="section-title-group">
            <span className="section-eyebrow">Etapa 06 · Calibração local auditável</span>
            <h1 id="heading-ia-local" className="section-title">
              <Cpu
                size={20}
                aria-hidden="true"
                style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }}
              />
              IA Local (CPU)
            </h1>
            <p className="section-subtitle">
              Artefatos JSON verificados por SHA-256 (zero <code>pickle</code>). Promoção exige
              ganho relativo ≥ 2%, bootstrap IC 95% positivo e autorização explícita.
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <div className="segmented" role="group" aria-label="Ponto da IA local">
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
              onClick={() => void loadAll()}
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
              <span>API local indisponível — IA local requer backend Python ativo</span>
            </div>
            <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
              A previsão principal continua funcionando normalmente. Para verificar prontidão,
              experimentos e monitoramento local, inicie o backend:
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

        {actionMsg && !unavailable && (
          <div className="status-banner status-banner-ok" role="status" style={{ marginBottom: '1rem' }}>
            <div className="status-banner-content">
              <CheckCircle2 size={18} aria-hidden="true" />
              <span>{actionMsg}</span>
            </div>
          </div>
        )}

        {!unavailable && (
          <>
            <div
              className="chip-row"
              role="tablist"
              aria-label="Subseções da IA local"
            >
              {(
                [
                  { id: 'readiness', label: 'Prontidão' },
                  { id: 'models', label: `Experimentos e Modelos (${models.length})` },
                  { id: 'monitoring', label: `Monitoramento (${deployments.length})` },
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

            {/* 1. PRONTIDÃO */}
            {subTab === 'readiness' && (
              <div className="sources-grid">
                {readiness.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhuma avaliação de prontidão retornada para {POINTS[pointId].name}.
                  </p>
                ) : (
                  readiness.map((item) => {
                    const ready = item.status === 'pronto';
                    const pct =
                      item.minRequiredPairs > 0
                        ? Math.min(100, Math.round((item.eligiblePairs / item.minRequiredPairs) * 100))
                        : 0;
                    return (
                      <article key={`${item.pointId}-${item.variable}`} className="source-card">
                        <h2 className="source-card-title">
                          <span>{item.variable === 'temperature_2m' ? 'Temperatura (2 m)' : 'Probabilidade de chuva'}</span>
                          <span className={`badge ${ready ? 'badge-ok' : 'badge-warn'}`}>
                            {ready ? 'Pronto' : 'Amostra insuficiente'}
                          </span>
                        </h2>
                        <div className="tabular" style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
                          Pares elegíveis: <strong>{item.eligiblePairs}</strong> / mínimo{' '}
                          <strong>{item.minRequiredPairs}</strong> ({pct}%)
                        </div>
                        <div className="spread-track" aria-hidden="true">
                          <div
                            className="spread-range"
                            style={{ left: 0, width: `${pct}%`, background: ready ? 'var(--teal-600)' : '#d97706' }}
                          />
                        </div>
                        <p>{item.note}</p>
                      </article>
                    );
                  })
                )}
              </div>
            )}

            {/* 2. EXPERIMENTOS E MODELOS */}
            {subTab === 'models' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div
                  style={{
                    padding: '1.05rem',
                    borderRadius: 'var(--radius-lg)',
                    border: '1px solid var(--border-subtle)',
                    background: 'var(--surface-subtle)',
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: '0.75rem',
                    alignItems: 'end',
                  }}
                >
                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Variável
                    <select
                      value={expVariable}
                      onChange={(e) => {
                        const nextVar = e.target.value as MlVariableId;
                        setExpVariable(nextVar);
                        if (
                          (nextVar === 'temperature_2m' && expCandidate === 'logistic_l2') ||
                          (nextVar === 'precipitation_probability' &&
                            (expCandidate === 'ridge_residual' || expCandidate === 'convex_blend'))
                        ) {
                          setExpCandidate('auto');
                        }
                      }}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    >
                      <option value="temperature_2m">Temperatura (2 m)</option>
                      <option value="precipitation_probability">Probabilidade de chuva</option>
                    </select>
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Candidato
                    <select
                      value={expCandidate}
                      onChange={(e) => setExpCandidate(e.target.value as MlCandidateType)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    >
                      <option value="auto">Automático (melhor da família)</option>
                      {expVariable === 'temperature_2m' ? (
                        <>
                          <option value="ridge_residual">Ridge no resíduo</option>
                          <option value="convex_blend">Combinação convexa</option>
                        </>
                      ) : (
                        <option value="logistic_l2">Regressão logística L2</option>
                      )}
                    </select>
                  </label>

                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ minHeight: 38 }}
                    onClick={() => void handleRunExperiment()}
                    disabled={expBusy}
                  >
                    <Play size={14} aria-hidden="true" />
                    {expBusy ? 'Executando...' : 'Iniciar experimento'}
                  </button>
                </div>

                {models.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhum modelo treinado para {POINTS[pointId].name} ainda.
                  </p>
                ) : (
                  <div className="sources-grid">
                    {models.map((m) => {
                      const st = modelStatusMeta(m.status);
                      const activeDep = deployments.find((d) => d.modelId === m.id && d.status === 'running');
                      return (
                        <article key={m.id} className="source-card">
                          <h2 className="source-card-title">
                            <span>{m.modelType}</span>
                            <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                              <span className={`badge ${m.eligibleForActivation ? 'badge-ok' : 'badge-warn'}`}>
                                {m.eligibleForActivation ? 'Elegível' : 'Inelegível'}
                              </span>
                              <span className={`badge ${st.badgeClass}`}>{st.label}</span>
                            </div>
                          </h2>
                          <div className="tabular" style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                            {m.variable} · {m.metricName} ({m.sampleCount} pares)
                          </div>
                          <div className="tabular" style={{ fontSize: '0.82rem' }}>
                            Ganho relativo:{' '}
                            <strong>
                              {m.relativeGainPct !== null ? `${formatNumber(m.relativeGainPct, 2)}%` : '—'}
                            </strong>{' '}
                            · IC 95% bootstrap:{' '}
                            <strong>
                              {m.bootstrapCi95Low !== null && m.bootstrapCi95High !== null
                                ? `[${formatNumber(m.bootstrapCi95Low, 2)}, ${formatNumber(m.bootstrapCi95High, 2)}]`
                                : '—'}
                            </strong>
                          </div>
                          <div style={{ fontSize: '0.73rem', color: 'var(--text-subtle)', fontFamily: 'var(--font-mono)' }}>
                            SHA-256: {m.artifactSha256.slice(0, 16)}…
                          </div>
                          <p>{m.reason}</p>

                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', marginTop: 4 }}>
                            {m.status !== 'shadow' && m.status !== 'active' && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => void handleShadow(m.id)}
                              >
                                Ativar Shadow
                              </button>
                            )}

                            {m.eligibleForActivation && m.status !== 'active' && confirmActivateId !== m.id && (
                              <button
                                type="button"
                                className="btn btn-teal btn-sm"
                                onClick={() => setConfirmActivateId(m.id)}
                              >
                                <ShieldCheck size={14} aria-hidden="true" />
                                Ativar (autorizado)
                              </button>
                            )}

                            {confirmActivateId === m.id && (
                              <div style={{ display: 'inline-flex', gap: '0.35rem', alignItems: 'center' }}>
                                <button
                                  type="button"
                                  className="btn btn-primary btn-sm"
                                  onClick={() => void handleActivate(m.id)}
                                >
                                  Confirmar ativação
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-ghost btn-sm"
                                  onClick={() => setConfirmActivateId(null)}
                                >
                                  Cancelar
                                </button>
                              </div>
                            )}

                            {activeDep && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => void handleRollback(activeDep.id)}
                              >
                                <RotateCcw size={14} aria-hidden="true" />
                                Reverter
                              </button>
                            )}
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* 3. MONITORAMENTO */}
            {subTab === 'monitoring' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                {deployments.length > 0 && (
                  <div className="table-scroll" role="region" aria-label="Deployments ativos e shadow">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Deployment / Modelo</th>
                          <th scope="col">Modo</th>
                          <th scope="col">Status</th>
                          <th scope="col" className="num-cell">Falhas consec.</th>
                          <th scope="col">Ação</th>
                        </tr>
                      </thead>
                      <tbody>
                        {deployments.map((d) => (
                          <tr key={d.id}>
                            <th scope="row" className="sticky-col">
                              <div style={{ fontWeight: 700, fontSize: '0.82rem' }}>{d.id}</div>
                              <div style={{ fontSize: '0.73rem', color: 'var(--text-subtle)', fontWeight: 400 }}>
                                {d.modelId} · {d.variable}
                              </div>
                            </th>
                            <td>{d.mode}</td>
                            <td><span className="badge badge-neutral">{d.status}</span></td>
                            <td className="num-cell tabular">{d.consecutiveFailures}</td>
                            <td>
                              {d.status === 'running' && (
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  onClick={() => void handleRollback(d.id)}
                                >
                                  <RotateCcw size={13} aria-hidden="true" />
                                  Reverter
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {predictions.length > 0 && (
                  <div className="table-scroll" role="region" aria-label="Previsões shadow recentes">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Validade (Buri)</th>
                          <th scope="col">Modo</th>
                          <th scope="col" className="num-cell">Ref.</th>
                          <th scope="col" className="num-cell">Predito</th>
                          <th scope="col">Fallback</th>
                        </tr>
                      </thead>
                      <tbody>
                        {predictions.slice(0, 20).map((p) => (
                          <tr key={p.id}>
                            <th scope="row" className="sticky-col tabular">
                              {formatLocalDateTime(p.validAtUtc)}
                            </th>
                            <td>{p.mode}</td>
                            <td className="num-cell tabular">{formatNumber(p.referenceValue, 2)}</td>
                            <td className="num-cell tabular">
                              {p.predictedValue !== null ? formatNumber(p.predictedValue, 2) : '—'}
                            </td>
                            <td>{p.fallbackUsed ? 'Sim' : 'Não'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {events.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhum evento de monitoramento auditado registrado ainda.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Trilha de eventos auditados">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Data</th>
                          <th scope="col">Tipo</th>
                          <th scope="col">Severidade</th>
                          <th scope="col">Mensagem</th>
                        </tr>
                      </thead>
                      <tbody>
                        {events.map((ev) => (
                          <tr key={ev.id}>
                            <th scope="row" className="sticky-col tabular" style={{ fontSize: '0.78rem' }}>
                              {formatLocalDateTime(ev.createdAtUtc)}
                            </th>
                            <td>{ev.eventType}</td>
                            <td>
                              <span
                                className={`badge ${
                                  ev.severity === 'error'
                                    ? 'badge-danger'
                                    : ev.severity === 'warning'
                                      ? 'badge-warn'
                                      : 'badge-info'
                                }`}
                              >
                                {ev.severity}
                              </span>
                            </td>
                            <td style={{ fontSize: '0.82rem' }}>{ev.message}</td>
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
      </section>
    </div>
  );
}
