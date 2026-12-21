import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ExternalLink,
  Radar,
  RefreshCw,
  ServerOff,
} from 'lucide-react';
import { POINT_LIST, POINTS, type PointId } from '../../config/index.ts';
import { formatLocalDateTime, formatNumber } from '../../domain/index.ts';
import {
  fetchRemoteArrival,
  fetchRemoteNowcasts,
  fetchRemoteSources,
  fetchRemoteStatus,
  fetchRemoteTimeline,
  fetchRemoteVerification,
  type RemoteArrivalResponse,
  type RemoteNowcastMethod,
  type RemoteNowcastsResponse,
  type RemoteSourceItem,
  type RemoteState,
  type RemoteStatusResponse,
  type RemoteTimelineResponse,
  type RemoteVerificationResponse,
} from '../../providers/localApi/index.ts';

type RemoteSubTab = 'status' | 'timeline' | 'arrival' | 'verification';

interface RemotePanelProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

const RADII = [5, 10, 25, 50, 100] as const;

const METHOD_LABELS: Record<RemoteNowcastMethod, string> = {
  persistence: 'Persistência',
  translation: 'Translação regional',
  local_blocks: 'Movimento local',
};

function remoteStateMeta(state: RemoteState): { label: string; badgeClass: string } {
  switch (state) {
    case 'ok':
      return { label: 'OK', badgeClass: 'badge-ok' };
    case 'sem_sinal_acima_limiar':
      return { label: 'Sem sinal acima do limiar', badgeClass: 'badge-neutral' };
    case 'movimento_indeterminado':
      return { label: 'Movimento indeterminado', badgeClass: 'badge-warn' };
    case 'dados_antigos':
      return { label: 'Dados antigos', badgeClass: 'badge-warn' };
    case 'sem_cobertura':
    default:
      return { label: 'Sem cobertura', badgeClass: 'badge-danger' };
  }
}

export function RemotePanel({ pointId, onSelectPoint }: RemotePanelProps) {
  const [subTab, setSubTab] = useState<RemoteSubTab>('status');
  const [radiusKm, setRadiusKm] = useState<number>(25);
  const [method, setMethod] = useState<RemoteNowcastMethod>('translation');

  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [sources, setSources] = useState<RemoteSourceItem[]>([]);
  const [statusRes, setStatusRes] = useState<RemoteStatusResponse | null>(null);
  const [timelineRes, setTimelineRes] = useState<RemoteTimelineResponse | null>(null);
  const [nowcastsRes, setNowcastsRes] = useState<RemoteNowcastsResponse | null>(null);
  const [arrivalRes, setArrivalRes] = useState<RemoteArrivalResponse | null>(null);
  const [verifications, setVerifications] = useState<RemoteVerificationResponse[]>([]);

  const abortRef = useRef<AbortController | null>(null);

  const loadAll = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setErrorMsg(null);
    setUnavailable(false);

    try {
      const stRes = await fetchRemoteStatus(pointId, { signal: controller.signal });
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

      const [srcRes, tlRes, ncRes, arrRes, vPers, vTrans, vLocal] = await Promise.all([
        fetchRemoteSources({ signal: controller.signal }),
        fetchRemoteTimeline({ point: pointId, radiusKm, limit: 12 }, { signal: controller.signal }),
        fetchRemoteNowcasts({ point: pointId, method }, { signal: controller.signal }),
        fetchRemoteArrival({ point: pointId, radiusKm }, { signal: controller.signal }),
        fetchRemoteVerification({ point: pointId, method: 'persistence' }, { signal: controller.signal }),
        fetchRemoteVerification({ point: pointId, method: 'translation' }, { signal: controller.signal }),
        fetchRemoteVerification({ point: pointId, method: 'local_blocks' }, { signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;

      if (srcRes.ok) setSources(srcRes.data.items);
      if (tlRes.ok) setTimelineRes(tlRes.data);
      if (ncRes.ok) setNowcastsRes(ncRes.data);
      if (arrRes.ok) setArrivalRes(arrRes.data);
      setVerifications(
        [vPers, vTrans, vLocal].filter((r): r is { ok: true; data: RemoteVerificationResponse; status: number } => r.ok).map((r) => r.data),
      );
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [method, pointId, radiusKm]);

  useEffect(() => {
    void loadAll();
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [loadAll]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <section className="surface-card" aria-labelledby="heading-radar-satelite">
        <div className="section-header">
          <div className="section-title-group">
            <span className="section-eyebrow">Etapa 07 · Modo experimental paralelo (0–120 min)</span>
            <h1 id="heading-radar-satelite" className="section-title">
              <Radar
                size={20}
                aria-hidden="true"
                style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }}
              />
              Radar e Satélite
            </h1>
            <p className="section-subtitle">
              Nowcasting experimental de curtíssimo prazo. <strong>IR (topo de nuvem) ≠ chuva no solo</strong>{' '}
              e <strong>dBZ não é convertido automaticamente em mm/h</strong>.
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <div className="segmented" role="group" aria-label="Ponto do radar">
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
              <RefreshCw size={14} aria-hidden="true" className={loading ? 'icon-spin' : undefined} />
              Atualizar
            </button>
          </div>
        </div>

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
              <span>API local indisponível — radar e satélite requerem backend local</span>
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
            <div className="chip-row" role="tablist" aria-label="Subseções de radar e satélite">
              {(
                [
                  { id: 'status', label: 'Fontes e Status' },
                  { id: 'timeline', label: 'Linha do tempo' },
                  { id: 'arrival', label: 'Chegada (0–120 min)' },
                  { id: 'verification', label: 'Verificação' },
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

            {/* 1. FONTES E STATUS */}
            {subTab === 'status' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                {statusRes && (
                  <div className="status-banner status-banner-info" role="status">
                    <div className="status-banner-content" style={{ flexWrap: 'wrap', alignItems: 'center' }}>
                      <span className={`badge ${remoteStateMeta(statusRes.state).badgeClass}`}>
                        {remoteStateMeta(statusRes.state).label}
                      </span>
                      <span>
                        <strong>{POINTS[pointId].name}</strong> — {statusRes.note}
                        {statusRes.lastFrameAtUtc
                          ? ` (último quadro: ${formatLocalDateTime(statusRes.lastFrameAtUtc)})`
                          : ''}
                      </span>
                    </div>
                  </div>
                )}

                <div className="sources-grid">
                  {sources.map((src) => (
                    <article key={src.id} className="source-card">
                      <h2 className="source-card-title">
                        <span>{src.name}</span>
                        <span className="badge badge-neutral">{src.status}</span>
                      </h2>
                      <div style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--teal-700)' }}>
                        {src.productType}
                      </div>
                      <p>{src.attribution}</p>
                      <a href={src.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: '0.8rem' }}>
                        Abrir fonte <ExternalLink size={11} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-1px' }} />
                      </a>
                    </article>
                  ))}
                </div>
              </div>
            )}

            {/* 2. LINHA DO TEMPO (-2h a +2h) */}
            {subTab === 'timeline' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '0.5rem' }}>
                  <span style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                    Passado observado separado dos horizontes projetados (sem interpolar lacunas).
                  </span>
                  <div className="segmented" role="group" aria-label="Raio ao redor do ponto">
                    {RADII.map((r) => (
                      <button
                        key={r}
                        type="button"
                        className="segmented-btn"
                        aria-pressed={radiusKm === r}
                        onClick={() => setRadiusKm(r)}
                      >
                        {r} km
                      </button>
                    ))}
                  </div>
                </div>

                {!timelineRes || timelineRes.items.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    {timelineRes ? remoteStateMeta(timelineRes.state).label : 'Sem quadros recentes'} — nenhum quadro recente para exibir na linha do tempo.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Linha do tempo de radar e satélite">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Observado (Buri)</th>
                          <th scope="col">Fonte</th>
                          <th scope="col" className="num-cell">Máximo</th>
                          <th scope="col" className="num-cell">Fração acima limiar</th>
                        </tr>
                      </thead>
                      <tbody>
                        {timelineRes.items.map((item) => (
                          <tr key={item.frameId}>
                            <th scope="row" className="sticky-col tabular">{formatLocalDateTime(item.observedAtUtc)}</th>
                            <td>{item.sourceId}</td>
                            <td className="num-cell tabular">
                              {item.valueMax !== null ? `${formatNumber(item.valueMax, 1)} ${item.unit}` : '—'}
                            </td>
                            <td className="num-cell tabular">
                              {item.fractionAboveThreshold !== null
                                ? `${formatNumber(item.fractionAboveThreshold * 100, 0)}%`
                                : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* 3. CHEGADA (0–120 min) */}
            {subTab === 'arrival' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem', justifyContent: 'space-between' }}>
                  <div className="segmented" role="group" aria-label="Método de projeção">
                    {(Object.keys(METHOD_LABELS) as RemoteNowcastMethod[]).map((m) => (
                      <button
                        key={m}
                        type="button"
                        className="segmented-btn"
                        aria-pressed={method === m}
                        onClick={() => setMethod(m)}
                      >
                        {METHOD_LABELS[m]}
                      </button>
                    ))}
                  </div>
                  <div className="segmented" role="group" aria-label="Raio de chegada">
                    {RADII.map((r) => (
                      <button
                        key={r}
                        type="button"
                        className="segmented-btn"
                        aria-pressed={radiusKm === r}
                        onClick={() => setRadiusKm(r)}
                      >
                        {r} km
                      </button>
                    ))}
                  </div>
                </div>

                {arrivalRes && (
                  <div className="status-banner status-banner-info" role="status">
                    <div className="status-banner-content" style={{ flexWrap: 'wrap', alignItems: 'center' }}>
                      <span className={`badge ${remoteStateMeta(arrivalRes.state).badgeClass}`}>
                        {remoteStateMeta(arrivalRes.state).label}
                      </span>
                      <span>
                        {arrivalRes.estimatedArrivalMinutes !== null
                          ? `Chegada estimada em ~${arrivalRes.estimatedArrivalMinutes} min (${radiusKm} km)`
                          : arrivalRes.note}
                        {arrivalRes.directionToDeg !== null && arrivalRes.speedKmH !== null
                          ? ` · Deslocando-se para ${Math.round(arrivalRes.directionToDeg)}° a ${formatNumber(arrivalRes.speedKmH, 1)} km/h`
                          : ''}
                      </span>
                    </div>
                  </div>
                )}

                {nowcastsRes && nowcastsRes.horizons.length > 0 && (
                  <div className="table-scroll" role="region" aria-label="Horizontes projetados de 15 a 120 minutos">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Horizonte</th>
                          <th scope="col">Validade (Buri)</th>
                          <th scope="col">Status</th>
                          <th scope="col" className="num-cell">Máximo</th>
                          <th scope="col">Observação</th>
                        </tr>
                      </thead>
                      <tbody>
                        {nowcastsRes.horizons.map((h) => (
                          <tr key={h.leadMinutes}>
                            <th scope="row" className="sticky-col tabular">+{h.leadMinutes} min</th>
                            <td className="tabular">{formatLocalDateTime(h.validAtUtc)}</td>
                            <td>
                              <span className={`badge ${remoteStateMeta(h.state).badgeClass}`}>
                                {remoteStateMeta(h.state).label}
                              </span>
                            </td>
                            <td className="num-cell tabular">
                              {h.valueMax !== null ? `${formatNumber(h.valueMax, 1)} ${h.unit}` : '—'}
                            </td>
                            <td style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{h.note}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* 4. VERIFICAÇÃO */}
            {subTab === 'verification' && (
              <div className="table-scroll" role="region" aria-label="Comparação de verificação de nowcasting">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th className="sticky-col" scope="col">Método</th>
                      <th scope="col">Status</th>
                      <th scope="col" className="num-cell">N</th>
                      <th scope="col" className="num-cell">CSI</th>
                      <th scope="col" className="num-cell">POD</th>
                      <th scope="col" className="num-cell">FAR</th>
                      <th scope="col" className="num-cell">MAE</th>
                      <th scope="col" className="num-cell">FSS</th>
                    </tr>
                  </thead>
                  <tbody>
                    {verifications.map((v) => (
                      <tr key={v.method}>
                        <th scope="row" className="sticky-col">{METHOD_LABELS[v.method] ?? v.method}</th>
                        <td>
                          <span className={`badge ${remoteStateMeta(v.state).badgeClass}`}>
                            {remoteStateMeta(v.state).label}
                          </span>
                        </td>
                        <td className="num-cell tabular">{v.sampleCount}</td>
                        <td className="num-cell tabular">{v.csi !== null ? formatNumber(v.csi, 2) : '—'}</td>
                        <td className="num-cell tabular">{v.pod !== null ? formatNumber(v.pod, 2) : '—'}</td>
                        <td className="num-cell tabular">{v.far !== null ? formatNumber(v.far, 2) : '—'}</td>
                        <td className="num-cell tabular">{v.mae !== null ? formatNumber(v.mae, 2) : '—'}</td>
                        <td className="num-cell tabular">{v.fss !== null ? formatNumber(v.fss, 2) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
