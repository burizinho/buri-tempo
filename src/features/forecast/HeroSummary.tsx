import {
  Cloud,
  Compass,
  Droplets,
  Gauge,
  MapPin,
  RotateCcw,
  Thermometer,
  Wind,
  Zap,
} from 'lucide-react';
import {
  POINT_LIST,
  POINTS,
  PRODUCTS,
  type PointId,
} from '../../config/index.ts';
import {
  formatLocalDateTime,
  formatPrecipitation,
  formatProbability,
  formatRange,
  formatVariableValue,
  getFreshnessLabel,
  type DataFreshness,
  type HourlyConsensus,
  type ScalarConsensus,
} from '../../domain/index.ts';

interface HeroSummaryProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
  hour: HourlyConsensus;
  isFirstHour: boolean;
  onJumpToNextHour: () => void;
  freshness: DataFreshness;
  fromCache: boolean;
}

function coverageNote(consensus: ScalarConsensus, unitLabel: string): string {
  if (consensus.coverage === 'unavailable') return 'Indisponível';
  if (consensus.coverage === 'single') {
    const only = consensus.participants[0];
    return `Modelo único (${only ? PRODUCTS[only].shortLabel : '—'})`;
  }
  const rangeStr = formatRange(consensus.variable, consensus.min, consensus.max);
  if (consensus.coverage === 'partial') {
    return `Divergência (${consensus.count}/4): ${rangeStr}${unitLabel ? ` ${unitLabel}` : ''}`;
  }
  return `Divergência: ${rangeStr}`;
}

export function HeroSummary({
  pointId,
  onSelectPoint,
  hour,
  isFirstHour,
  onJumpToNextHour,
  freshness,
  fromCache,
}: HeroSummaryProps) {
  const point = POINTS[pointId];
  const temp = hour.scalars.temperature_2m;
  const feels = hour.scalars.apparent_temperature;
  const humidity = hour.scalars.relative_humidity_2m;
  const dewPoint = hour.scalars.dew_point_2m;
  const pressure = hour.scalars.pressure_msl;
  const clouds = hour.scalars.cloud_cover;
  const wind = hour.scalars.wind_speed_10m;
  const gusts = hour.scalars.wind_gusts_10m;
  const cape = hour.scalars.cape;
  const precip = hour.precipitation;
  const prob = hour.precipitationProbability;
  const windDir = hour.windDirection;

  const freshnessMeta = getFreshnessLabel(freshness);

  const windDirSummary = windDir.allCalm
    ? 'Vento calmo'
    : windDir.entries
        .filter((e) => e.sector !== null && !e.isCalm)
        .slice(0, 2)
        .map((e) => `${PRODUCTS[e.product].shortLabel} ${e.sector}`)
        .join(' · ') || '—';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
      <section className="hero-card" aria-label="Resumo da hora selecionada">
        <div className="hero-top">
          <div className="hero-location-meta">
            <h1 className="hero-location-name">
              <MapPin size={19} aria-hidden="true" style={{ color: 'var(--teal-400)' }} />
              <span>{point.name}</span>
              <span className="badge badge-hero-teal">Previsão</span>
              <span
                className={`badge ${
                  freshnessMeta.tone === 'ok'
                    ? 'badge-hero'
                    : freshnessMeta.tone === 'warning' || freshnessMeta.tone === 'danger'
                      ? 'badge-hero-warn'
                      : 'badge-hero'
                }`}
              >
                {fromCache ? 'Cache · ' : ''}
                {freshnessMeta.label}
              </span>
            </h1>
            <span className="hero-time-label tabular">
              {formatLocalDateTime(hour.validAtUtc)} (horário de Buri) · Janela de chuva:{' '}
              <strong>{hour.intervalLabel}</strong>
            </span>
          </div>

          <div
            className="segmented segmented-hero"
            role="group"
            aria-label="Selecionar ponto de previsão"
          >
            {POINT_LIST.map((p) => {
              const active = p.id === pointId;
              return (
                <button
                  key={p.id}
                  type="button"
                  className="segmented-btn"
                  aria-pressed={active}
                  onClick={() => onSelectPoint(p.id)}
                >
                  {p.shortName}
                </button>
              );
            })}
          </div>
        </div>

        <div className="hero-main-grid">
          <div className="hero-temp-block">
            <div className="hero-temp-row">
              <div className="hero-temp-value tabular" aria-label={`Temperatura prevista: ${formatVariableValue('temperature_2m', temp.median)}`}>
                {temp.median !== null
                  ? formatVariableValue('temperature_2m', temp.median, false)
                  : '—'}
                <span style={{ fontSize: '0.52em', fontWeight: 600, verticalAlign: 'super', marginLeft: 2 }}>
                  °C
                </span>
              </div>
              <div className="hero-temp-details">
                <span className="hero-feels tabular">
                  Sensação térmica:{' '}
                  <strong>{formatVariableValue('apparent_temperature', feels.median)}</strong>
                </span>
                <span className="hero-range-note tabular">{coverageNote(temp, '')}</span>
                <span className="hero-range-note tabular">
                  {temp.count > 0
                    ? `Baseado em ${temp.count} de 4 modelos (mediana)`
                    : 'Sem modelos numéricos para temperatura neste horário'}
                </span>
              </div>
            </div>
          </div>

          <div className="hero-rain-panel" aria-label="Resumo de chuva na hora selecionada">
            <div className="hero-rain-headline">
              <span className="hero-rain-title">
                <Droplets size={15} aria-hidden="true" />
                Chuva ({hour.intervalLabel})
              </span>
              <span className="badge badge-hero" style={{ fontSize: '0.7rem' }}>
                {prob.status === 'ok' ? 'Chance: produto automático' : 'Chance indisponível'}
              </span>
            </div>

            <div className="hero-rain-metrics">
              <div className="hero-rain-stat">
                <span className="hero-rain-stat-value tabular">
                  {prob.value !== null ? formatProbability(prob.value) : '—'}
                </span>
                <span className="hero-rain-stat-label">
                  {prob.value !== null
                    ? 'Probabilidade (Open-Meteo auto)'
                    : 'Chance indisponível'}
                </span>
              </div>

              <div className="hero-rain-stat">
                <span className="hero-rain-stat-value tabular">
                  {precip.median !== null ? formatPrecipitation(precip.median) : '—'}
                </span>
                <span className="hero-rain-stat-label">
                  {precip.coverage === 'single'
                    ? 'Volume (modelo único)'
                    : precip.count > 0
                      ? `Mediana (${precip.count}/4 modelos)`
                      : 'Volume indisponível'}
                </span>
              </div>
            </div>

            <p className="hero-rain-note tabular">
              {precip.medianIsZeroWithWetModel ? (
                <>
                  Mediana zero, porém{' '}
                  <strong>
                    {precip.wetModelsCount} {precip.wetModelsCount === 1 ? 'modelo indica' : 'modelos indicam'} chuva
                  </strong>{' '}
                  (divergência: {formatRange('precipitation', precip.min, precip.max)}).
                </>
              ) : precip.coverage === 'full' || precip.coverage === 'partial' ? (
                <>
                  Divergência de volume entre modelos:{' '}
                  <strong>{formatRange('precipitation', precip.min, precip.max)}</strong> (não é
                  margem de erro).
                </>
              ) : precip.coverage === 'single' ? (
                <>Apenas um modelo disponível para o volume acumulado nesta hora.</>
              ) : (
                <>Nenhum modelo retornou volume de precipitação para esta janela.</>
              )}
            </p>
          </div>
        </div>

        <div className="hero-footer-row">
          <div className="hero-window-callout">
            <Compass size={15} aria-hidden="true" style={{ color: 'var(--teal-400)', flexShrink: 0 }} />
            <span>
              {hour.isFirstOngoingWindow
                ? `Janela atual já iniciada: o volume de ${hour.intervalLabel} soma a hora inteira (incluindo o que pode já ter ocorrido).`
                : `Temperaturas referem-se ao instante ${hour.localTimeLabel}; chuva, rajada e radiação à hora anterior (${hour.intervalLabel}).`}
            </span>
          </div>

          {!isFirstHour && (
            <button type="button" className="btn btn-hero" onClick={onJumpToNextHour}>
              <RotateCcw size={14} aria-hidden="true" />
              Voltar à próxima hora
            </button>
          )}
        </div>
      </section>

      <div className="metrics-grid" aria-label="Métricas atmosféricas secundárias da hora selecionada">
        <article className="metric-card">
          <span className="metric-card-label">
            <Droplets size={14} aria-hidden="true" style={{ color: 'var(--teal-600)' }} />
            Umidade
          </span>
          <span className="metric-card-value tabular">
            {formatVariableValue('relative_humidity_2m', humidity.median)}
          </span>
          <span className="metric-card-sub tabular">{coverageNote(humidity, '')}</span>
        </article>

        <article className="metric-card">
          <span className="metric-card-label">
            <Wind size={14} aria-hidden="true" style={{ color: 'var(--ocean-700)' }} />
            Vento (10 m)
          </span>
          <span className="metric-card-value tabular">
            {formatVariableValue('wind_speed_10m', wind.median)}
          </span>
          <span className="metric-card-sub tabular" title="Direção exibida por modelo, sem mediana angular">
            Dir.: {windDirSummary}
          </span>
        </article>

        <article className="metric-card">
          <span className="metric-card-label">
            <Wind size={14} aria-hidden="true" style={{ color: 'var(--ocean-600)' }} />
            Rajada máx.
          </span>
          <span className="metric-card-value tabular">
            {formatVariableValue('wind_gusts_10m', gusts.median)}
          </span>
          <span className="metric-card-sub tabular">Hora anterior ({hour.intervalLabel})</span>
        </article>

        <article className="metric-card">
          <span className="metric-card-label">
            <Cloud size={14} aria-hidden="true" style={{ color: 'var(--text-subtle)' }} />
            Nuvens
          </span>
          <span className="metric-card-value tabular">
            {formatVariableValue('cloud_cover', clouds.median)}
          </span>
          <span className="metric-card-sub tabular">{coverageNote(clouds, '')}</span>
        </article>

        <article className="metric-card">
          <span className="metric-card-label">
            <Gauge size={14} aria-hidden="true" style={{ color: 'var(--ocean-800)' }} />
            Pressão (NMM)
          </span>
          <span className="metric-card-value tabular">
            {formatVariableValue('pressure_msl', pressure.median)}
          </span>
          <span className="metric-card-sub">Reduzida ao nível do mar</span>
        </article>

        <article className="metric-card">
          <span className="metric-card-label">
            {cape.median !== null && cape.median >= 500 ? (
              <Zap size={14} aria-hidden="true" style={{ color: 'var(--color-temp)' }} />
            ) : (
              <Thermometer size={14} aria-hidden="true" style={{ color: 'var(--teal-700)' }} />
            )}
            Orvalho · CAPE
          </span>
          <span className="metric-card-value tabular">
            {formatVariableValue('dew_point_2m', dewPoint.median)}
          </span>
          <span className="metric-card-sub tabular">
            CAPE: {formatVariableValue('cape', cape.median)}
          </span>
        </article>
      </div>
    </div>
  );
}
