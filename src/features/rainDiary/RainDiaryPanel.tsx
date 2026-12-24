import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { AlertTriangle, CloudRain, RefreshCw, Save, ServerOff, Trash2 } from 'lucide-react';
import { MODEL_PRODUCTS, POINT_LIST, POINTS, PRODUCTS, type PointId } from '../../config/index.ts';
import {
  formatLocalDayMonth,
  formatNumber,
  formatPrecipitation,
  getLocalParts,
  getMiddayUtcForDateKey,
} from '../../domain/index.ts';
import {
  fetchRainDiary,
  saveRainReading,
  type RainDiaryModel,
  type RainDiaryResponse,
} from '../../providers/localApi/index.ts';

interface RainDiaryPanelProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

const READING_HOUR = 7;
const MODELS: readonly RainDiaryModel[] = [...MODEL_PRODUCTS, 'median'];
const FIELD_STYLE = {
  minHeight: 38,
  padding: '0 0.6rem',
  borderRadius: 'var(--radius-sm)',
  border: '1px solid var(--border-subtle)',
  background: 'var(--surface-solid)',
} as const;
const LABEL_STYLE = {
  display: 'flex',
  flexDirection: 'column',
  gap: 4,
  fontSize: '0.8rem',
  fontWeight: 600,
} as const;

function modelLabel(model: RainDiaryModel): string {
  return model === 'median' ? 'Mediana' : PRODUCTS[model].shortLabel;
}

function dayLabel(dateKey: string): string {
  return `${formatLocalDayMonth(getMiddayUtcForDateKey(dateKey))}/${dateKey.slice(0, 4)}`;
}

/** Último dia cujo período de 24 h (até as 7h) já terminou. */
function latestReadingDate(): string {
  return getLocalParts(Date.now() - READING_HOUR * 3_600_000).dateKey;
}

function parseMm(text: string): number | null {
  const clean = text.trim();
  return /^\d{1,3}([.,]\d{1,2})?$/.test(clean) ? Number(clean.replace(',', '.')) : null;
}

function biasLabel(bias: number): string {
  if (Math.abs(bias) < 0.05) return 'Sem tendência';
  return `${formatNumber(Math.abs(bias))} mm ${bias > 0 ? 'a mais' : 'a menos'}`;
}

export function RainDiaryPanel({ pointId, onSelectPoint }: RainDiaryPanelProps) {
  const [diary, setDiary] = useState<RainDiaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [date, setDate] = useState(latestReadingDate);
  const [mm, setMm] = useState('');
  const abortRef = useRef<AbortController | null>(null);

  const load = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetchRainDiary(pointId, { signal: controller.signal });
      if (controller.signal.aborted) return;
      setUnavailable(!res.ok && res.unavailable);
      if (res.ok) setDiary(res.data);
      else setErrorMsg(res.error.message);
    } catch (err) {
      if (!controller.signal.aborted) throw err;
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [pointId]);

  useEffect(() => {
    void load();
    return () => abortRef.current?.abort();
  }, [load]);

  async function submit(readingDate: string, value: number | null, successMsg: string) {
    // Uma carga em andamento traria a lista anterior por cima do que acabou de ser salvo.
    abortRef.current?.abort();
    setLoading(false);
    setBusy(true);
    setErrorMsg(null);
    setNotice(null);
    const res = await saveRainReading({ pointId, date: readingDate, mm: value });
    setBusy(false);
    if (!res.ok) {
      setErrorMsg(res.error.message);
      return;
    }
    setDiary(res.data);
    setNotice(successMsg);
    if (value !== null) setMm('');
  }

  function handleSave(event: FormEvent) {
    event.preventDefault();
    const value = parseMm(mm);
    if (value === null || !date) {
      setNotice(null);
      setErrorMsg('Informe a data e a chuva em milímetros, por exemplo 12,5. Se não choveu, use 0.');
      return;
    }
    void submit(date, value, `Leitura salva: ${formatPrecipitation(value)} em ${dayLabel(date)}.`);
  }

  const comparison = diary?.comparison;
  const best = comparison?.items.find((i) => i.model === comparison.bestModel);

  return (
    <section className="surface-card" aria-labelledby="heading-diario">
      <div className="section-header">
        <div className="section-title-group">
          <span className="section-eyebrow">Leitura do pluviômetro</span>
          <h1 id="heading-diario" className="section-title">
            <CloudRain size={20} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }} />
            Diário de chuva
          </h1>
          <p className="section-subtitle">
            Anote às 7h a chuva das últimas 24 horas em {POINTS[pointId].name}. O app compara com o que
            cada modelo previa antes de o período começar.
          </p>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
          <div className="segmented" role="group" aria-label="Ponto do diário de chuva">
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
          <button type="button" className="btn btn-sm" onClick={() => void load()} disabled={loading || busy}>
            <RefreshCw size={14} aria-hidden="true" className={loading ? 'icon-spin' : undefined} />
            Atualizar
          </button>
        </div>
      </div>

      {unavailable ? (
        <div className="status-banner status-banner-info" role="status">
          <div className="status-banner-content">
            <ServerOff size={18} aria-hidden="true" />
            <span>
              API local indisponível — o diário requer o backend local: <code>python -m buri_tempo serve</code>
            </span>
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <form
            onSubmit={handleSave}
            noValidate
            style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'flex-end' }}
          >
            <label style={LABEL_STYLE}>
              Data da leitura (7h)
              <input
                type="date"
                value={date}
                max={latestReadingDate()}
                onChange={(e) => setDate(e.target.value)}
                style={FIELD_STYLE}
              />
            </label>
            <label style={LABEL_STYLE}>
              Chuva (mm)
              <input
                type="text"
                inputMode="decimal"
                autoComplete="off"
                placeholder="0 se não choveu"
                value={mm}
                onChange={(e) => setMm(e.target.value)}
                style={FIELD_STYLE}
              />
            </label>
            <button type="submit" className="btn btn-primary" style={{ minHeight: 38 }} disabled={busy}>
              <Save size={14} aria-hidden="true" />
              Salvar leitura
            </button>
          </form>

          {errorMsg && (
            <div className="status-banner status-banner-danger" role="alert">
              <div className="status-banner-content">
                <AlertTriangle size={18} aria-hidden="true" />
                <span>{errorMsg}</span>
              </div>
            </div>
          )}
          {notice && (
            <div className="status-banner status-banner-ok" role="status">
              <div className="status-banner-content">{notice}</div>
            </div>
          )}

          {comparison && (
            <div>
              <h2 className="section-title" style={{ fontSize: '1.05rem' }}>
                Qual modelo acerta mais
              </h2>
              {best ? (
                <p className="section-subtitle">
                  {`${modelLabel(best.model)} é o que mais acerta em ${comparison.comparedDays} dias comparados: erro médio de ${formatNumber(best.mae)} mm por dia.`}
                </p>
              ) : (
                <p className="section-subtitle">
                  {`${comparison.comparedDays} de ${comparison.minDays} dias comparados. Ainda é cedo para apontar o melhor modelo.`}
                </p>
              )}
              {comparison.items.length > 0 && (
                <div className="table-scroll" role="region" aria-label="Acerto por modelo" tabIndex={0}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th className="sticky-col" scope="col">Modelo</th>
                        <th scope="col">Erro médio</th>
                        <th scope="col">Costuma prever</th>
                        <th scope="col">Acertou se choveu</th>
                        <th scope="col">Previu e não choveu</th>
                        <th scope="col">Choveu sem prever</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comparison.items.map((i) => (
                        <tr key={i.model}>
                          <th className="sticky-col" scope="row">{modelLabel(i.model)}</th>
                          <td className="num-cell tabular">{formatNumber(i.mae)} mm</td>
                          <td className="num-cell tabular">{biasLabel(i.bias)}</td>
                          <td className="num-cell tabular">{i.rainDaysRight} de {comparison.comparedDays}</td>
                          <td className="num-cell tabular">{i.falseAlarms}</td>
                          <td className="num-cell tabular">{i.misses}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Conta como dia de chuva a partir de {formatNumber(comparison.rainDayMm, 0)} mm. Só entram
                dias em que os 4 modelos têm previsão completa.
              </p>
            </div>
          )}

          {diary && (
            <div>
              <h2 className="section-title" style={{ fontSize: '1.05rem' }}>Leituras</h2>
              {diary.items.length === 0 ? (
                <p className="section-subtitle">Nenhuma leitura anotada para este ponto.</p>
              ) : (
                <div className="table-scroll" role="region" aria-label="Leituras anotadas" tabIndex={0}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th className="sticky-col" scope="col">Dia</th>
                        <th scope="col">Medido</th>
                        {MODELS.map((m) => (
                          <th key={m} scope="col">{modelLabel(m)}</th>
                        ))}
                        <th scope="col" aria-label="Ações" />
                      </tr>
                    </thead>
                    <tbody>
                      {diary.items.map((item) => (
                        <tr key={item.date}>
                          <th className="sticky-col" scope="row">{dayLabel(item.date)}</th>
                          <td className="num-cell tabular">
                            <strong>{formatPrecipitation(item.mm)}</strong>
                          </td>
                          {MODELS.every((m) => item.forecastMm[m] === null) ? (
                            <td colSpan={MODELS.length} style={{ color: 'var(--text-secondary)' }}>
                              Sem previsão completa para esse período
                            </td>
                          ) : (
                            MODELS.map((m) => (
                              <td key={m} className="num-cell tabular">{formatPrecipitation(item.forecastMm[m])}</td>
                            ))
                          )}
                          <td>
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              aria-label={`Remover leitura de ${dayLabel(item.date)}`}
                              disabled={busy}
                              onClick={() =>
                                void submit(
                                  item.date,
                                  null,
                                  `Leitura de ${dayLabel(item.date)} removida (era ${formatPrecipitation(item.mm)}).`,
                                )
                              }
                            >
                              <Trash2 size={14} aria-hidden="true" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Para corrigir, salve de novo a mesma data. O valor anterior fica no histórico.
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
