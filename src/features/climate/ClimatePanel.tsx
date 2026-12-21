import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CalendarRange,
  FileText,
  RefreshCw,
  ServerOff,
} from 'lucide-react';
import { POINT_LIST, POINTS, type PointId } from '../../config/index.ts';
import { formatLocalDateTime, formatNumber } from '../../domain/index.ts';
import {
  fetchClimateBaseline,
  fetchClimateBulletins,
  fetchClimateOutlooks,
  fetchClimateSources,
  fetchClimateStatus,
  fetchClimateVerification,
  type ClimateBaselineResponse,
  type ClimateBulletinItem,
  type ClimateHorizon,
  type ClimateOutlookItem,
  type ClimateSourceItem,
  type ClimateStatusResponse,
  type ClimateVerificationResponse,
} from '../../providers/localApi/index.ts';

type ClimateSubTab = 'status' | 'outlooks' | 'bulletin';

interface ClimatePanelProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

const HORIZON_LABELS: Record<ClimateHorizon, string> = {
  weekly: 'Semanal',
  monthly: 'Mensal',
  seasonal: 'Trimestral',
};

export function ClimatePanel({ pointId, onSelectPoint }: ClimatePanelProps) {
  const [subTab, setSubTab] = useState<ClimateSubTab>('status');
  const [horizon, setHorizon] = useState<ClimateHorizon>('weekly');

  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [statusRes, setStatusRes] = useState<ClimateStatusResponse | null>(null);
  const [sources, setSources] = useState<ClimateSourceItem[]>([]);
  const [outlooks, setOutlooks] = useState<ClimateOutlookItem[]>([]);
  const [baseline, setBaseline] = useState<ClimateBaselineResponse | null>(null);
  const [verification, setVerification] = useState<ClimateVerificationResponse | null>(null);
  const [bulletins, setBulletins] = useState<ClimateBulletinItem[]>([]);

  const abortRef = useRef<AbortController | null>(null);

  const loadAll = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setErrorMsg(null);
    setUnavailable(false);

    try {
      const stRes = await fetchClimateStatus(pointId, { signal: controller.signal });
      if (controller.signal.aborted) return;

      if (!stRes.ok) {
        if (stRes.unavailable) {
          setUnavailable(true);
        } else {
          setErrorMsg(stRes.error.message);
        }
        setStatusRes(null);
        return;
      }

      setStatusRes(stRes.data);

      const [srcRes, outRes, baseRes, verRes, bulRes] = await Promise.all([
        fetchClimateSources({ signal: controller.signal }),
        fetchClimateOutlooks({ point: pointId, horizon }, { signal: controller.signal }),
        fetchClimateBaseline(pointId, { signal: controller.signal }),
        fetchClimateVerification(pointId, { signal: controller.signal }),
        fetchClimateBulletins(pointId, { signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;

      if (srcRes.ok) setSources(srcRes.data.items);
      if (outRes.ok) setOutlooks(outRes.data.items);
      if (baseRes.ok) setBaseline(baseRes.data);
      if (verRes.ok) setVerification(verRes.data);
      if (bulRes.ok) setBulletins(bulRes.data.items);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [horizon, pointId]);

  useEffect(() => {
    void loadAll();
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [loadAll]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <section className="surface-card" aria-labelledby="heading-clima">
        <div className="section-header">
          <div className="section-title-group">
            <span className="section-eyebrow">Etapa 09 · Tendências subsazonais e sazonais</span>
            <h1 id="heading-clima" className="section-title">
              <CalendarRange size={20} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }} />
              Clima
            </h1>
            <p className="section-subtitle">
              Anomalias e probabilidades por tercil para {POINTS[pointId].name}. Anomalia térmica não
              usa porcentagem e não se soma à média ERA5 diretamente.
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <div className="segmented" role="group" aria-label="Ponto das tendências climáticas">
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

            <button type="button" className="btn btn-sm" onClick={() => void loadAll()} disabled={loading}>
              <RefreshCw size={14} aria-hidden="true" className={loading ? 'icon-spin' : undefined} />
              Atualizar
            </button>
          </div>
        </div>

        {!loading && unavailable && (
          <div
            className="status-banner status-banner-info"
            role="status"
            style={{ padding: '1.15rem 1.25rem', flexDirection: 'column', alignItems: 'flex-start', gap: '0.65rem' }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', fontWeight: 700 }}>
              <ServerOff size={18} aria-hidden="true" />
              <span>API local indisponível — tendências climáticas requerem backend local</span>
            </div>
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

        {errorMsg && !unavailable && (
          <div className="status-banner status-banner-danger" role="alert" style={{ marginBottom: '1rem' }}>
            <div className="status-banner-content">
              <AlertTriangle size={18} aria-hidden="true" />
              <span>{errorMsg}</span>
            </div>
          </div>
        )}

        {!unavailable && (
          <>
            <div className="chip-row" role="tablist" aria-label="Subseções de clima">
              {(
                [
                  { id: 'status', label: 'Fontes e Status' },
                  { id: 'outlooks', label: 'Tendências' },
                  { id: 'bulletin', label: `Boletim (${bulletins.length})` },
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

            {subTab === 'status' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                {statusRes && (
                  <div className="status-banner status-banner-info" role="status">
                    <div className="status-banner-content" style={{ flexWrap: 'wrap', alignItems: 'center' }}>
                      <span className={`badge ${statusRes.state === 'ok' ? 'badge-ok' : 'badge-neutral'}`}>
                        {statusRes.state === 'ok' ? 'Ativo' : 'Sem dados'}
                      </span>
                      <span>{statusRes.note}</span>
                    </div>
                  </div>
                )}

                {baseline && (
                  <div style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
                    <strong>Referência climatológica:</strong> {baseline.period} ({baseline.origin}) — {baseline.note}
                  </div>
                )}

                <div className="sources-grid">
                  {sources.map((s) => (
                    <article key={s.id} className="source-card">
                      <h2 className="source-card-title">
                        <span>{s.name}</span>
                        <span className="badge badge-neutral">{s.status}</span>
                      </h2>
                      <div style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--teal-700)' }}>
                        Horizonte: {s.horizon}
                      </div>
                      <p>{s.attribution}</p>
                    </article>
                  ))}
                </div>
              </div>
            )}

            {subTab === 'outlooks' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div className="segmented" role="group" aria-label="Horizonte climático" style={{ alignSelf: 'flex-start' }}>
                  {(Object.keys(HORIZON_LABELS) as ClimateHorizon[]).map((h) => (
                    <button
                      key={h}
                      type="button"
                      className="segmented-btn"
                      aria-pressed={horizon === h}
                      onClick={() => setHorizon(h)}
                    >
                      {HORIZON_LABELS[h]}
                    </button>
                  ))}
                </div>

                {verification && (
                  <div style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }} className="tabular">
                    <strong>Verificação probabilística:</strong>{' '}
                    <span className={`badge ${verification.status === 'ok' ? 'badge-ok' : 'badge-warn'}`}>
                      {verification.status === 'ok' ? 'OK' : 'Amostra insuficiente'}
                    </span>{' '}
                    RPS: {verification.rps !== null ? formatNumber(verification.rps, 3) : '—'} ·
                    RPSS: {verification.rpss !== null ? formatNumber(verification.rpss, 3) : '—'} —{' '}
                    {verification.note}
                  </div>
                )}

                {outlooks.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhuma tendência cadastrada para o horizonte <strong>{HORIZON_LABELS[horizon]}</strong> em {POINTS[pointId].name}.
                  </p>
                ) : (
                  <div className="sources-grid">
                    {outlooks.map((o) => (
                      <article key={o.id} className="source-card">
                        <h2 className="source-card-title">
                          <span>{o.periodLabel} · {o.variable}</span>
                          <span className="badge badge-info">{o.editorialLabel}</span>
                        </h2>
                        <div className="tabular" style={{ fontSize: '0.84rem' }}>
                          Anomalia:{' '}
                          <strong>
                            {o.anomalyValue !== null ? `${formatNumber(o.anomalyValue, 2)} ${o.anomalyUnit}` : '—'}
                          </strong>
                          {o.anomalyPct !== null ? ` (${formatNumber(o.anomalyPct, 1)}%)` : ''}
                        </div>
                        <div className="tabular" style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                          Tercis: Abaixo <strong>{o.terciles.below}%</strong> · Normal{' '}
                          <strong>{o.terciles.near}%</strong> · Acima <strong>{o.terciles.above}%</strong>
                        </div>
                        <p>{o.note}</p>
                      </article>
                    ))}
                  </div>
                )}
              </div>
            )}

            {subTab === 'bulletin' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                {bulletins.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhum boletim <code>climate_bulletin</code> gerado ainda para {POINTS[pointId].name}.
                  </p>
                ) : (
                  bulletins.map((b) => (
                    <article key={b.id} className="source-card">
                      <h2 className="source-card-title">
                        <span>
                          <FileText size={15} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-2px', marginRight: 5 }} />
                          {b.title}
                        </span>
                        <span className="badge badge-neutral">climate_bulletin</span>
                      </h2>
                      <p>{b.summary}</p>
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-subtle)' }} className="tabular">
                        {formatLocalDateTime(b.createdAtUtc)}
                      </div>
                    </article>
                  ))
                )}
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
