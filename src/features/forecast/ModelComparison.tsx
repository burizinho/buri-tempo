import { useState } from 'react';
import { GitCompareArrows } from 'lucide-react';
import {
  MODEL_PRODUCTS,
  MODEL_VARIABLES,
  PRODUCTS,
  VARIABLES,
  type ModelVariableKey,
} from '../../config/index.ts';
import {
  formatProbability,
  formatRange,
  formatVariableValue,
  type HourlyConsensus,
  type ScalarConsensus,
} from '../../domain/index.ts';

interface ModelComparisonProps {
  hour: HourlyConsensus;
}

const FOCUS_VARIABLES: ModelVariableKey[] = [
  'precipitation',
  'temperature_2m',
  'wind_speed_10m',
  'relative_humidity_2m',
  'pressure_msl',
  'cloud_cover',
  'shortwave_radiation',
  'cape',
];

function getScalarForVariable(
  hour: HourlyConsensus,
  variable: Exclude<ModelVariableKey, 'wind_direction_10m'>,
): ScalarConsensus {
  if (variable === 'precipitation') return hour.precipitation;
  return hour.scalars[variable];
}

function renderCoverageBadge(consensus: ScalarConsensus) {
  if (consensus.coverage === 'unavailable') {
    return <span className="badge badge-neutral">Indisponível</span>;
  }
  if (consensus.coverage === 'single') {
    return <span className="badge badge-warn">Modelo único</span>;
  }
  if (consensus.coverage === 'partial') {
    return <span className="badge badge-info tabular">{consensus.count}/4 modelos</span>;
  }
  return <span className="badge badge-ok tabular">4/4 modelos</span>;
}

function SpreadBar({
  consensus,
  showMedianLabel = false,
}: {
  consensus: ScalarConsensus;
  showMedianLabel?: boolean;
}) {
  if (
    consensus.coverage === 'unavailable' ||
    consensus.coverage === 'single' ||
    consensus.min === null ||
    consensus.max === null ||
    consensus.median === null
  ) {
    return null;
  }
  const lo = consensus.min;
  const hi = consensus.max;
  const med = consensus.median;
  const span = hi - lo;
  const medPct = span <= 0 ? 50 : Math.max(4, Math.min(96, ((med - lo) / span) * 100));
  const clampedLabelPct = Math.max(12, Math.min(88, medPct));
  return (
    <div style={{ position: 'relative' }}>
      <div className="spread-track" aria-hidden="true">
        {span > 0 && <div className="spread-range" style={{ left: '0%', width: '100%' }} />}
        <div className="spread-median-marker" style={{ left: `${medPct}%` }} />
      </div>
      {showMedianLabel && (
        <div
          style={{
            position: 'relative',
            height: 15,
            marginTop: 4,
            fontSize: '0.68rem',
            fontWeight: 600,
            color: 'var(--ocean-900)',
          }}
          aria-hidden="true"
        >
          <span
            style={{
              position: 'absolute',
              left: `${clampedLabelPct}%`,
              transform: 'translateX(-50%)',
              whiteSpace: 'nowrap',
            }}
          >
            Mediana
          </span>
        </div>
      )}
    </div>
  );
}

export function ModelComparison({ hour }: ModelComparisonProps) {
  const [focusVar, setFocusVar] = useState<Exclude<ModelVariableKey, 'wind_direction_10m'>>('precipitation');

  const activeConsensus = getScalarForVariable(hour, focusVar);
  const activeMeta = VARIABLES[focusVar];

  return (
    <section className="surface-card" aria-labelledby="heading-comparacao-modelos">
      <div className="section-header">
        <div className="section-title-group">
          <span className="section-eyebrow">Consenso e divergência</span>
          <h2 id="heading-comparacao-modelos" className="section-title">
            <GitCompareArrows
              size={19}
              aria-hidden="true"
              style={{ display: 'inline', verticalAlign: '-3px', marginRight: 6 }}
            />
            Comparação entre os 4 modelos
          </h2>
          <p className="section-subtitle">
            Hora selecionada: <strong>{hour.localTimeLabel}</strong> (intervalo{' '}
            <strong>{hour.intervalLabel}</strong>). A faixa mínimo–máximo indica{' '}
            <strong>divergência entre modelos</strong>, não margem de erro ou intervalo de confiança.
          </p>
        </div>
      </div>

      {/* Probabilidade automática claramente separada dos 4 modelos */}
      <div className="auto-prob-box" role="region" aria-label="Probabilidade automática separada">
        <div>
          <strong>Probabilidade de precipitação ({hour.intervalLabel}): </strong>
          <span className="tabular" style={{ fontWeight: 700, color: 'var(--teal-700)' }}>
            {formatProbability(hour.precipitationProbability.value)}
          </span>
          <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 2 }}>
            Origem exclusiva: <strong>Automático Open-Meteo</strong> (não é contado como 5º modelo
            nem incluído na mediana).
          </div>
        </div>
        <span className={`badge ${hour.precipitationProbability.status === 'ok' ? 'badge-ok' : 'badge-neutral'}`}>
          {hour.precipitationProbability.status === 'ok' ? 'Disponível' : 'Indisponível'}
        </span>
      </div>

      {/* Seletor rápido de variável + destaque de divergência */}
      <div className="chip-row" role="group" aria-label="Destacar variável na comparação">
        {FOCUS_VARIABLES.map((v) => {
          const isAct = v === focusVar;
          return (
            <button
              key={v}
              type="button"
              className="chip"
              aria-pressed={isAct}
              onClick={() => setFocusVar(v as Exclude<ModelVariableKey, 'wind_direction_10m'>)}
            >
              {VARIABLES[v].shortLabel}
            </button>
          );
        })}
      </div>

      <div
        style={{
          marginBottom: 'var(--space-4)',
          padding: '1rem 1.15rem',
          borderRadius: 'var(--radius-lg)',
          border: '1px solid var(--border-subtle)',
          background: 'var(--surface-subtle)',
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: '1rem',
          alignItems: 'center',
        }}
      >
        <div>
          <div style={{ fontSize: '0.76rem', fontWeight: 700, color: 'var(--teal-700)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            {activeMeta.label} · {activeMeta.temporalLabel}
          </div>
          <div className="tabular" style={{ fontSize: '1.65rem', fontWeight: 800, color: 'var(--ocean-900)', lineHeight: 1.2 }}>
            {formatVariableValue(focusVar, activeConsensus.median)}
          </div>
          <div style={{ marginTop: 4 }}>{renderCoverageBadge(activeConsensus)}</div>
        </div>

        <div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: 4 }}>
            {activeConsensus.coverage === 'single'
              ? 'Apenas um modelo disponível — sem faixa de divergência.'
              : activeConsensus.coverage === 'unavailable'
                ? 'Sem leituras válidas neste horário.'
                : (
                  <>
                    Divergência min–max:{' '}
                    <strong className="tabular">
                      {formatRange(focusVar, activeConsensus.min, activeConsensus.max)}
                    </strong>
                  </>
                )}
          </div>
          <SpreadBar consensus={activeConsensus} showMedianLabel />
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              fontSize: '0.72rem',
              color: 'var(--text-subtle)',
              marginTop: 2,
            }}
            className="tabular"
          >
            <span>Mín: {formatVariableValue(focusVar, activeConsensus.min)}</span>
            <span>Máx: {formatVariableValue(focusVar, activeConsensus.max)}</span>
          </div>
        </div>
      </div>

      {/* Tabela completa com todas as 12 variáveis dos 4 modelos */}
      <div className="table-scroll" role="region" aria-label="Tabela comparativa dos quatro modelos">
        <table className="data-table">
          <thead>
            <tr>
              <th className="sticky-col" scope="col">Variável</th>
              <th scope="col" className="num-cell">Mediana</th>
              <th scope="col" className="spread-cell">Divergência (mín–máx)</th>
              <th scope="col">Cobertura</th>
              {MODEL_PRODUCTS.map((p) => (
                <th key={p} scope="col" className="num-cell">
                  <span
                    className="model-dot"
                    style={{ background: PRODUCTS[p].color }}
                    aria-hidden="true"
                  />
                  {PRODUCTS[p].shortLabel}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {MODEL_VARIABLES.map((varKey) => {
              const meta = VARIABLES[varKey];

              if (varKey === 'wind_direction_10m') {
                return (
                  <tr key={varKey}>
                    <th scope="row" className="sticky-col">
                      <div>{meta.label}</div>
                      <div style={{ fontSize: '0.72rem', color: 'var(--text-subtle)', fontWeight: 400 }}>
                        {meta.temporalLabel} · sem mediana angular
                      </div>
                    </th>
                    <td className="num-cell" style={{ color: 'var(--text-subtle)' }}>
                      Por modelo
                    </td>
                    <td className="spread-cell" style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                      {hour.windDirection.note}
                    </td>
                    <td>
                      <span className="badge badge-neutral tabular">
                        {hour.windDirection.availableCount}/4
                      </span>
                    </td>
                    {MODEL_PRODUCTS.map((p) => {
                      const entry = hour.windDirection.entries.find((e) => e.product === p);
                      return (
                        <td key={p} className="num-cell">
                          {entry && entry.degrees !== null
                            ? entry.isCalm
                              ? 'Calmo'
                              : `${Math.round(entry.degrees)}° (${entry.sector ?? '—'})`
                            : '—'}
                        </td>
                      );
                    })}
                  </tr>
                );
              }

              const consensus = getScalarForVariable(hour, varKey);
              const isHighlighted = varKey === focusVar;

              return (
                <tr
                  key={varKey}
                  className={isHighlighted ? 'row-selected' : undefined}
                >
                  <th scope="row" className="sticky-col">
                    <div>{meta.label}</div>
                    <div style={{ fontSize: '0.72rem', color: 'var(--text-subtle)', fontWeight: 400 }}>
                      {meta.temporalLabel}
                    </div>
                  </th>
                  <td className="num-cell" style={{ fontWeight: 700, color: 'var(--ocean-900)' }}>
                    {formatVariableValue(varKey, consensus.median)}
                  </td>
                  <td className="spread-cell">
                    {consensus.coverage === 'single' ? (
                      <span style={{ fontSize: '0.78rem', color: 'var(--text-subtle)' }}>
                        Modelo único
                      </span>
                    ) : consensus.coverage === 'unavailable' ? (
                      <span style={{ fontSize: '0.78rem', color: 'var(--text-subtle)' }}>—</span>
                    ) : (
                      <>
                        <div className="tabular" style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                          {formatRange(varKey, consensus.min, consensus.max)}
                        </div>
                        <SpreadBar consensus={consensus} />
                      </>
                    )}
                  </td>
                  <td>{renderCoverageBadge(consensus)}</td>
                  {MODEL_PRODUCTS.map((p) => (
                    <td key={p} className="num-cell">
                      {formatVariableValue(varKey, consensus.valuesByModel[p])}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
