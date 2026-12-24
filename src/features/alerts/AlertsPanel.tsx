import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  Play,
  RefreshCw,
  Save,
  ServerOff,
  ShieldAlert,
} from 'lucide-react';
import { POINT_LIST, POINTS, type PointId } from '../../config/index.ts';
import { formatLocalDateTime } from '../../domain/index.ts';
import {
  evaluateAlerts,
  fetchAlertPreferences,
  fetchAlertRules,
  fetchAlerts,
  fetchPushStatus,
  fetchPushSubscriptions,
  saveAlertPreferences,
  type AlertEventItem,
  type AlertPreferences,
  type AlertRuleItem,
  type AlertSeverity,
  type PushStatusResponse,
  type PushSubscriptionItem,
} from '../../providers/localApi/index.ts';

type AlertsSubTab = 'central' | 'rules' | 'push';

interface AlertsPanelProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

function severityMeta(s: AlertSeverity): { label: string; badgeClass: string } {
  switch (s) {
    case 'critico':
      return { label: 'Crítico', badgeClass: 'badge-danger' };
    case 'alerta':
      return { label: 'Alerta', badgeClass: 'badge-danger' };
    case 'aviso':
      return { label: 'Aviso', badgeClass: 'badge-warn' };
    case 'info':
    default:
      return { label: 'Info', badgeClass: 'badge-info' };
  }
}

export function AlertsPanel({ pointId, onSelectPoint }: AlertsPanelProps) {
  const [subTab, setSubTab] = useState<AlertsSubTab>('central');
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [events, setEvents] = useState<AlertEventItem[]>([]);
  const [rules, setRules] = useState<AlertRuleItem[]>([]);
  const [prefs, setPrefs] = useState<AlertPreferences | null>(null);
  const [pushStatus, setPushStatus] = useState<PushStatusResponse | null>(null);
  const [subs, setSubs] = useState<PushSubscriptionItem[]>([]);

  const [quietStart, setQuietStart] = useState('22:00');
  const [quietEnd, setQuietEnd] = useState('07:00');
  const [minSeverity, setMinSeverity] = useState<AlertSeverity>('aviso');
  const [prefsEnabled, setPrefsEnabled] = useState(true);
  const [busy, setBusy] = useState(false);

  const abortRef = useRef<AbortController | null>(null);

  const loadAll = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setErrorMsg(null);
    setUnavailable(false);

    try {
      const evRes = await fetchAlerts({ point: pointId, limit: 50 }, { signal: controller.signal });
      if (controller.signal.aborted) return;

      if (!evRes.ok) {
        if (evRes.unavailable) {
          setUnavailable(true);
        } else {
          setErrorMsg(evRes.error.message);
        }
        setEvents([]);
        return;
      }

      setEvents(evRes.data.items);

      const [rRes, pRes, psRes, subRes] = await Promise.all([
        fetchAlertRules({ signal: controller.signal }),
        fetchAlertPreferences({ signal: controller.signal }),
        fetchPushStatus({ signal: controller.signal }),
        fetchPushSubscriptions({ signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;

      if (rRes.ok) setRules(rRes.data.items);
      if (pRes.ok) {
        setPrefs(pRes.data);
        setQuietStart(pRes.data.quietStartLocal);
        setQuietEnd(pRes.data.quietEndLocal);
        setMinSeverity(pRes.data.minSeverity);
        setPrefsEnabled(pRes.data.enabled);
      }
      if (psRes.ok) setPushStatus(psRes.data);
      if (subRes.ok) setSubs(subRes.data.items);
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

  const handleEvaluate = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await evaluateAlerts({ pointId, dryRun: true });
      if (!res.ok) {
        setErrorMsg(res.error.message);
        return;
      }
      if (res.data.stalePointIds?.includes(pointId)) {
        setErrorMsg('Previsão local com mais de 6 horas: avisos não avaliados. Execute o coletor e tente de novo.');
        return;
      }
      setStatusMsg(
        `Avaliação dry_run concluída: ${res.data.createdCount} novo(s), ${res.data.deduplicatedCount} deduplicado(s), ${res.data.suppressedQuietCount} em horário de silêncio.`,
      );
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const handleSavePrefs = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await saveAlertPreferences({
        quietStartLocal: quietStart,
        quietEndLocal: quietEnd,
        minSeverity,
        enabled: prefsEnabled,
      });
      if (!res.ok) {
        setErrorMsg(res.error.message);
        return;
      }
      setPrefs(res.data);
      setStatusMsg('Preferências de avisos salvas com sucesso.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <section className="surface-card" aria-labelledby="heading-avisos">
        <div className="section-header">
          <div className="section-title-group">
            <span className="section-eyebrow">Etapa 08 · Central local de notificações</span>
            <h1 id="heading-avisos" className="section-title">
              <Bell size={20} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }} />
              Avisos
            </h1>
            <p className="section-subtitle">
              Regras determinísticas em modo seguro (<code>dry_run</code>, sem envio de Web Push real).
              Este app não substitui os avisos oficiais do INMET.
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <div className="segmented" role="group" aria-label="Ponto dos avisos">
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
              <span>API local indisponível — central de avisos requer backend local</span>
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

        {statusMsg && !unavailable && (
          <div className="status-banner status-banner-ok" role="status" style={{ marginBottom: '1rem' }}>
            <div className="status-banner-content">
              <CheckCircle2 size={18} aria-hidden="true" />
              <span>{statusMsg}</span>
            </div>
          </div>
        )}

        {!unavailable && (
          <>
            <div className="chip-row" role="tablist" aria-label="Subseções de avisos">
              {(
                [
                  { id: 'central', label: `Central (${events.length})` },
                  { id: 'rules', label: 'Regras e Preferências' },
                  { id: 'push', label: 'Push' },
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

            {subTab === 'central' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
                  <span style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                    Eventos para <strong>{POINTS[pointId].name}</strong>
                  </span>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => void handleEvaluate()}
                    disabled={busy}
                  >
                    <Play size={14} aria-hidden="true" />
                    {busy ? 'Avaliando...' : 'Avaliar (dry_run)'}
                  </button>
                </div>

                {events.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhum evento de aviso registrado ainda. Clique em <strong>Avaliar (dry_run)</strong>.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Eventos de avisos">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Severidade</th>
                          <th scope="col">Título / Mensagem</th>
                          <th scope="col">Transporte</th>
                          <th scope="col">Validade</th>
                        </tr>
                      </thead>
                      <tbody>
                        {events.map((ev) => {
                          const sm = severityMeta(ev.severity);
                          return (
                            <tr key={ev.id}>
                              <th scope="row" className="sticky-col">
                                <span className={`badge ${sm.badgeClass}`}>{sm.label}</span>
                              </th>
                              <td>
                                <div style={{ fontWeight: 700 }}>{ev.title}</div>
                                <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{ev.message}</div>
                              </td>
                              <td>
                                <span className="badge badge-neutral">
                                  {ev.quietHoursSuppressed ? 'silenciado' : ev.transport}
                                </span>
                              </td>
                              <td className="tabular" style={{ fontSize: '0.78rem' }}>
                                {formatLocalDateTime(ev.validAtUtc)}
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

            {subTab === 'rules' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div
                  style={{
                    padding: '1rem',
                    borderRadius: 'var(--radius-lg)',
                    border: '1px solid var(--border-subtle)',
                    background: 'var(--surface-subtle)',
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
                    gap: '0.75rem',
                    alignItems: 'end',
                  }}
                >
                  <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', fontWeight: 600 }}>
                    Início do silêncio (Buri)
                    <input
                      type="time"
                      value={quietStart}
                      onChange={(e) => setQuietStart(e.target.value)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', fontWeight: 600 }}>
                    Fim do silêncio (Buri)
                    <input
                      type="time"
                      value={quietEnd}
                      onChange={(e) => setQuietEnd(e.target.value)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', fontWeight: 600 }}>
                    Severidade mínima
                    <select
                      value={minSeverity}
                      onChange={(e) => setMinSeverity(e.target.value as AlertSeverity)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    >
                      <option value="info">Info</option>
                      <option value="aviso">Aviso</option>
                      <option value="alerta">Alerta</option>
                      <option value="critico">Crítico</option>
                    </select>
                  </label>

                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: '0.84rem', minHeight: 38 }}>
                    <input
                      type="checkbox"
                      checked={prefsEnabled}
                      onChange={(e) => setPrefsEnabled(e.target.checked)}
                    />
                    Ativar regras
                  </label>

                  <button type="button" className="btn btn-primary" style={{ minHeight: 38 }} onClick={() => void handleSavePrefs()} disabled={busy}>
                    <Save size={14} aria-hidden="true" />
                    Salvar
                  </button>
                </div>

                {prefs && (
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-subtle)' }}>
                    Fuso aplicado: {prefs.timezone} · última atualização: {formatLocalDateTime(prefs.updatedAtUtc)}
                  </div>
                )}

                <div className="table-scroll" role="region" aria-label="Regras de aviso cadastradas">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th className="sticky-col" scope="col">Regra</th>
                        <th scope="col">Condição</th>
                        <th scope="col">Severidade</th>
                        <th scope="col" className="num-cell">Cooldown</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rules.map((r) => (
                        <tr key={r.id}>
                          <th scope="row" className="sticky-col">{r.name}</th>
                          <td className="tabular">{r.variable} {r.operator} {r.threshold}</td>
                          <td><span className={`badge ${severityMeta(r.severity).badgeClass}`}>{severityMeta(r.severity).label}</span></td>
                          <td className="num-cell tabular">{r.cooldownMinutes} min</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {subTab === 'push' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div className="status-banner status-banner-warn" role="status">
                  <div className="status-banner-content" style={{ flexWrap: 'wrap', alignItems: 'center' }}>
                    <ShieldAlert size={18} aria-hidden="true" />
                    <span className="badge badge-warn">dry_run</span>
                    <span className="badge badge-neutral">PUSH_ENABLED=false</span>
                    <span>
                      {pushStatus?.note ?? 'Web Push real está desabilitado por segurança. Envio para celular exige HTTPS estável e configuração explícita de chaves VAPID.'}
                    </span>
                  </div>
                </div>

                {subs.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhuma inscrição Web Push cadastrada (endpoints são sempre exibidos mascarados).
                  </p>
                ) : (
                  <div className="table-scroll">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th scope="col">Rótulo</th>
                          <th scope="col">Endpoint mascarado</th>
                          <th scope="col">Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {subs.map((s) => (
                          <tr key={s.id}>
                            <td>{s.label || s.id}</td>
                            <td style={{ fontFamily: 'var(--font-mono)', fontSize: '0.78rem' }}>{s.endpointMasked}</td>
                            <td><span className="badge badge-neutral">{s.status}</span></td>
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
