import { useMemo, useState } from 'react';
import { BarChart3, Table2 } from 'lucide-react';
import { MODEL_PRODUCTS, PRODUCTS } from '../../config/index.ts';
import {
  formatLocalHour,
  formatNumber,
  formatPrecipitation,
  formatProbability,
  formatRange,
  formatVariableValue,
  type HourlyConsensus,
} from '../../domain/index.ts';

type ChartMetricMode = 'rain' | 'temperature';
type TimelineViewMode = 'chart' | 'table';
type TimelineHorizon = 'day' | '48h';

interface HourlyTimelineProps {
  hourlyList: HourlyConsensus[];
  selectedDateKey: string | null;
  selectedValidAtUtc: string | null;
  onSelectHour: (validAtUtc: string) => void;
}

function buildPolylineSegments(
  points: Array<{ x: number; y: number | null }>,
): string[] {
  const segments: string[] = [];
  let current: string[] = [];
  for (const pt of points) {
    if (pt.y === null || !Number.isFinite(pt.y)) {
      if (current.length >= 2) segments.push(current.join(' '));
      current = [];
      continue;
    }
    current.push(`${pt.x.toFixed(1)},${pt.y.toFixed(1)}`);
  }
  if (current.length >= 2) segments.push(current.join(' '));
  return segments;
}

function buildAreaPath(
  points: Array<{ x: number; yMin: number | null; yMax: number | null }>,
): string[] {
  const paths: string[] = [];
  let segment: Array<{ x: number; yMin: number; yMax: number }> = [];
  const flush = () => {
    if (segment.length >= 2) {
      const upper = segment.map((p) => `${p.x.toFixed(1)},${p.yMax.toFixed(1)}`).join(' L ');
      const lower = [...segment]
        .reverse()
        .map((p) => `${p.x.toFixed(1)},${p.yMin.toFixed(1)}`)
        .join(' L ');
      paths.push(`M ${upper} L ${lower} Z`);
    }
    segment = [];
  };
  for (const pt of points) {
    if (pt.yMin === null || pt.yMax === null) {
      flush();
    } else {
      segment.push({ x: pt.x, yMin: pt.yMin, yMax: pt.yMax });
    }
  }
  flush();
  return paths;
}

export function HourlyTimeline({
  hourlyList,
  selectedDateKey,
  selectedValidAtUtc,
  onSelectHour,
}: HourlyTimelineProps) {
  const [metricMode, setMetricMode] = useState<ChartMetricMode>('rain');
  const [viewMode, setViewMode] = useState<TimelineViewMode>('chart');
  const [horizon, setHorizon] = useState<TimelineHorizon>('day');
  const [showIndividualModels, setShowIndividualModels] = useState<boolean>(true);

  const visibleHours = useMemo(() => {
    if (horizon === '48h') {
      return hourlyList.slice(0, 48);
    }
    if (!selectedDateKey) return hourlyList.slice(0, 24);
    const filtered = hourlyList.filter(
      (h) => h.localDateKey === selectedDateKey || h.precipLocalDateKey === selectedDateKey,
    );
    return filtered.length > 0 ? filtered : hourlyList.slice(0, 24);
  }, [horizon, hourlyList, selectedDateKey]);

  const selectedHour = useMemo(
    () =>
      visibleHours.find((h) => h.validAtUtc === selectedValidAtUtc) ??
      hourlyList.find((h) => h.validAtUtc === selectedValidAtUtc) ??
      visibleHours[0] ??
      null,
    [hourlyList, selectedValidAtUtc, visibleHours],
  );

  // Dimensões do SVG responsivo
  const svgW = Math.max(760, visibleHours.length * 28 + 104);
  const svgH = 260;
  const padL = 48;
  const padR = 50;
  const padT = 22;
  const padB = 42;
  const plotW = svgW - padL - padR;
  const plotH = svgH - padT - padB;
  const stepX = visibleHours.length > 0 ? plotW / visibleHours.length : plotW;

  // Escalas
  const maxRainMm = useMemo(() => {
    let m = 2;
    for (const h of visibleHours) {
      if (h.precipitation.median !== null && h.precipitation.median > m) m = h.precipitation.median;
      if (h.precipitation.max !== null && h.precipitation.max > m) m = h.precipitation.max;
    }
    return Math.ceil(m * 1.15);
  }, [visibleHours]);

  const tempBounds = useMemo(() => {
    const vals: number[] = [];
    for (const h of visibleHours) {
      const t = h.scalars.temperature_2m;
      if (t.median !== null) vals.push(t.median);
      if (t.min !== null) vals.push(t.min);
      if (t.max !== null) vals.push(t.max);
    }
    if (vals.length === 0) return { min: 10, max: 35 };
    const lo = Math.floor(Math.min(...vals) - 2);
    const hi = Math.ceil(Math.max(...vals) + 2);
    return { min: lo, max: Math.max(lo + 4, hi) };
  }, [visibleHours]);

  const yRain = (mm: number) => padT + plotH - (mm / maxRainMm) * plotH;
  const yProb = (pct: number) => padT + plotH - (pct / 100) * plotH;
  const yTemp = (c: number) =>
    padT + plotH - ((c - tempBounds.min) / (tempBounds.max - tempBounds.min)) * plotH;

  const probSegments = useMemo(
    () =>
      buildPolylineSegments(
        visibleHours.map((h, i) => ({
          x: padL + i * stepX + stepX / 2,
          y:
            h.precipitationProbability.value !== null
              ? padT + plotH - (h.precipitationProbability.value / 100) * plotH
              : null,
        })),
      ),
    [padL, padT, plotH, stepX, visibleHours],
  );

  const tempMedianSegments = useMemo(
    () =>
      buildPolylineSegments(
        visibleHours.map((h, i) => ({
          x: padL + i * stepX + stepX / 2,
          y:
            h.scalars.temperature_2m.median !== null
              ? padT +
                plotH -
                ((h.scalars.temperature_2m.median - tempBounds.min) /
                  (tempBounds.max - tempBounds.min)) *
                  plotH
              : null,
        })),
      ),
    [padL, padT, plotH, stepX, tempBounds, visibleHours],
  );

  const tempBandPaths = useMemo(
    () =>
      buildAreaPath(
        visibleHours.map((h, i) => ({
          x: padL + i * stepX + stepX / 2,
          yMin:
            h.scalars.temperature_2m.min !== null
              ? padT +
                plotH -
                ((h.scalars.temperature_2m.min - tempBounds.min) /
                  (tempBounds.max - tempBounds.min)) *
                  plotH
              : null,
          yMax:
            h.scalars.temperature_2m.max !== null
              ? padT +
                plotH -
                ((h.scalars.temperature_2m.max - tempBounds.min) /
                  (tempBounds.max - tempBounds.min)) *
                  plotH
              : null,
        })),
      ),
    [padL, padT, plotH, stepX, tempBounds, visibleHours],
  );

  const modelTempLines = useMemo(() => {
    if (!showIndividualModels) return [];
    return MODEL_PRODUCTS.map((product) => ({
      product,
      color: PRODUCTS[product].color,
      segments: buildPolylineSegments(
        visibleHours.map((h, i) => {
          const val = h.scalars.temperature_2m.valuesByModel[product];
          return {
            x: padL + i * stepX + stepX / 2,
            y:
              val !== null
                ? padT +
                  plotH -
                  ((val - tempBounds.min) / (tempBounds.max - tempBounds.min)) * plotH
                : null,
          };
        }),
      ),
    }));
  }, [padL, padT, plotH, showIndividualModels, stepX, tempBounds, visibleHours]);

  if (visibleHours.length === 0) return null;

  const labelEvery = visibleHours.length > 30 ? 3 : visibleHours.length > 18 ? 2 : 1;

  return (
    <section className="surface-card" aria-labelledby="heading-linha-do-tempo">
      <div className="section-header">
        <div className="section-title-group">
          <span className="section-eyebrow">Evolução hora a hora</span>
          <h2 id="heading-linha-do-tempo" className="section-title">
            Linha do tempo horária
          </h2>
          <p className="section-subtitle">
            {metricMode === 'rain'
              ? 'Barras mostram o volume mediano (mm) na hora anterior; a linha verde-petróleo indica a chance automática (%). Lacunas não são interpoladas.'
              : 'Linha principal mostra a mediana de temperatura (°C) com faixa de divergência min–max e curvas individuais opcionais.'}
          </p>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
          <div className="segmented" role="group" aria-label="Variável do gráfico">
            <button
              type="button"
              className="segmented-btn"
              aria-pressed={metricMode === 'rain'}
              onClick={() => setMetricMode('rain')}
            >
              Chuva e chance
            </button>
            <button
              type="button"
              className="segmented-btn"
              aria-pressed={metricMode === 'temperature'}
              onClick={() => setMetricMode('temperature')}
            >
              Temperatura
            </button>
          </div>

          <div className="segmented" role="group" aria-label="Horizonte exibido">
            <button
              type="button"
              className="segmented-btn"
              aria-pressed={horizon === 'day'}
              onClick={() => setHorizon('day')}
            >
              Dia
            </button>
            <button
              type="button"
              className="segmented-btn"
              aria-pressed={horizon === '48h'}
              onClick={() => setHorizon('48h')}
            >
              48h
            </button>
          </div>

          <div className="segmented" role="group" aria-label="Formato da linha do tempo">
            <button
              type="button"
              className="segmented-btn"
              aria-pressed={viewMode === 'chart'}
              onClick={() => setViewMode('chart')}
            >
              <BarChart3 size={14} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-2px', marginRight: 4 }} />
              Gráfico
            </button>
            <button
              type="button"
              className="segmented-btn"
              aria-pressed={viewMode === 'table'}
              onClick={() => setViewMode('table')}
            >
              <Table2 size={14} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-2px', marginRight: 4 }} />
              Tabela
            </button>
          </div>
        </div>
      </div>

      <div className="chart-toolbar">
        <div className="chart-legend" style={{ marginBottom: 0 }}>
          {metricMode === 'rain' ? (
            <>
              <span className="legend-item">
                <span className="legend-swatch" style={{ background: '#0284c7' }} />
                Volume mediano (mm)
              </span>
              <span className="legend-item">
                <span className="legend-line" style={{ background: '#0f766e' }} />
                Chance automática (%)
              </span>
              <span className="legend-item">
                <span className="legend-swatch" style={{ background: 'rgba(2, 132, 199, 0.25)', border: '1px dashed #0369a1' }} />
                Divergência máx. (mm)
              </span>
            </>
          ) : (
            <>
              <span className="legend-item">
                <span className="legend-line" style={{ background: '#0b2545', height: 3 }} />
                Mediana (°C)
              </span>
              <span className="legend-item">
                <span className="legend-swatch" style={{ background: 'rgba(13, 148, 136, 0.18)', border: '1px solid rgba(13, 148, 136, 0.45)' }} />
                Faixa min–max
              </span>
              {showIndividualModels &&
                MODEL_PRODUCTS.map((p) => (
                  <span key={p} className="legend-item">
                    <span className="legend-line" style={{ background: PRODUCTS[p].color, opacity: 0.7 }} />
                    {PRODUCTS[p].shortLabel}
                  </span>
                ))}
            </>
          )}
        </div>

        {metricMode === 'temperature' && viewMode === 'chart' && (
          <label
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '0.4rem',
              fontSize: '0.8rem',
              color: 'var(--text-secondary)',
              cursor: 'pointer',
            }}
          >
            <input
              type="checkbox"
              checked={showIndividualModels}
              onChange={(e) => setShowIndividualModels(e.target.checked)}
            />
            Mostrar curvas individuais
          </label>
        )}
      </div>

      {viewMode === 'chart' ? (
        <div className="chart-scroll">
          <svg
            className="chart-svg"
            viewBox={`0 0 ${svgW} ${svgH}`}
            role="img"
            aria-label={
              metricMode === 'rain'
                ? 'Gráfico horário de volume mediano de chuva em milímetros e probabilidade automática em porcentagem'
                : 'Gráfico horário de temperatura mediana em graus Celsius com faixa de divergência entre modelos'
            }
          >
            {/* Linhas de grade horizontais */}
            {[0, 0.25, 0.5, 0.75, 1].map((t) => {
              const y = padT + plotH * (1 - t);
              const leftLabel =
                metricMode === 'rain'
                  ? `${formatNumber(maxRainMm * t, maxRainMm <= 5 ? 1 : 0)}`
                  : `${formatNumber(tempBounds.min + (tempBounds.max - tempBounds.min) * t, 0)}°`;
              const rightLabel = metricMode === 'rain' ? `${Math.round(t * 100)}%` : '';
              return (
                <g key={t}>
                  <line
                    x1={padL}
                    x2={svgW - padR}
                    y1={y}
                    y2={y}
                    stroke="#e2e8f0"
                    strokeWidth={t === 0 ? 1.2 : 1}
                    strokeDasharray={t === 0 ? undefined : '3 4'}
                  />
                  <text
                    x={padL - 8}
                    y={y + 4}
                    textAnchor="end"
                    fontSize="11"
                    fill="#475569"
                    fontFamily="var(--font-sans)"
                  >
                    {leftLabel}
                  </text>
                  {rightLabel && (
                    <text
                      x={svgW - padR + 8}
                      y={y + 4}
                      textAnchor="start"
                      fontSize="11"
                      fill="#0f766e"
                      fontFamily="var(--font-sans)"
                    >
                      {rightLabel}
                    </text>
                  )}
                </g>
              );
            })}

            {/* Títulos das escalas */}
            <text
              x={padL - 8}
              y={padT - 8}
              textAnchor="end"
              fontSize="10"
              fontWeight="700"
              fill="#334155"
            >
              {metricMode === 'rain' ? 'mm' : '°C'}
            </text>
            {metricMode === 'rain' && (
              <text
                x={svgW - padR + 8}
                y={padT - 8}
                textAnchor="start"
                fontSize="10"
                fontWeight="700"
                fill="#0f766e"
              >
                Chance
              </text>
            )}

            {/* Realce da hora selecionada */}
            {visibleHours.map((h, i) => {
              if (h.validAtUtc !== selectedValidAtUtc) return null;
              const x = padL + i * stepX;
              return (
                <rect
                  key={`sel-${h.validAtUtc}`}
                  x={x + 1}
                  y={padT}
                  width={Math.max(4, stepX - 2)}
                  height={plotH}
                  rx={6}
                  fill="rgba(11, 37, 69, 0.08)"
                />
              );
            })}

            {/* Dados: Chuva + Chance */}
            {metricMode === 'rain' && (
              <>
                {visibleHours.map((h, i) => {
                  const cx = padL + i * stepX + stepX / 2;
                  const barW = Math.max(6, Math.min(20, stepX * 0.54));
                  const med = h.precipitation.median;
                  const maxVal = h.precipitation.max;
                  return (
                    <g key={`bar-${h.validAtUtc}`}>
                      {maxVal !== null && maxVal > 0 && (
                        <rect
                          x={cx - barW / 2}
                          y={yRain(maxVal)}
                          width={barW}
                          height={Math.max(2, padT + plotH - yRain(maxVal))}
                          rx={4}
                          fill="rgba(2, 132, 199, 0.2)"
                          stroke="rgba(3, 105, 161, 0.45)"
                          strokeDasharray="2 2"
                          strokeWidth="1"
                        />
                      )}
                      {med !== null && med > 0 && (
                        <rect
                          x={cx - barW / 2}
                          y={yRain(med)}
                          width={barW}
                          height={Math.max(3, padT + plotH - yRain(med))}
                          rx={4}
                          fill={h.validAtUtc === selectedValidAtUtc ? '#0369a1' : '#0284c7'}
                        />
                      )}
                    </g>
                  );
                })}

                {probSegments.map((pts, idx) => (
                  <polyline
                    key={`prob-seg-${idx}`}
                    fill="none"
                    stroke="#0f766e"
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    points={pts}
                  />
                ))}

                {visibleHours.map((h, i) => {
                  const p = h.precipitationProbability.value;
                  if (p === null) return null;
                  const cx = padL + i * stepX + stepX / 2;
                  const cy = yProb(p);
                  const isSel = h.validAtUtc === selectedValidAtUtc;
                  return (
                    <circle
                      key={`prob-pt-${h.validAtUtc}`}
                      cx={cx}
                      cy={cy}
                      r={isSel ? 5 : 2.8}
                      fill={isSel ? '#0f766e' : '#ffffff'}
                      stroke="#0f766e"
                      strokeWidth={isSel ? 2.5 : 1.6}
                    />
                  );
                })}
              </>
            )}

            {/* Dados: Temperatura */}
            {metricMode === 'temperature' && (
              <>
                {tempBandPaths.map((d, idx) => (
                  <path
                    key={`band-${idx}`}
                    d={d}
                    fill="rgba(13, 148, 136, 0.16)"
                    stroke="none"
                  />
                ))}
                {modelTempLines.map((line) =>
                  line.segments.map((pts, idx) => (
                    <polyline
                      key={`m-${line.product}-${idx}`}
                      fill="none"
                      stroke={line.color}
                      strokeOpacity="0.45"
                      strokeWidth="1.4"
                      strokeDasharray="4 3"
                      points={pts}
                    />
                  )),
                )}
                {tempMedianSegments.map((pts, idx) => (
                  <polyline
                    key={`tmed-${idx}`}
                    fill="none"
                    stroke="#0b2545"
                    strokeWidth="2.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    points={pts}
                  />
                ))}
                {visibleHours.map((h, i) => {
                  const t = h.scalars.temperature_2m.median;
                  if (t === null) return null;
                  const cx = padL + i * stepX + stepX / 2;
                  const cy = yTemp(t);
                  const isSel = h.validAtUtc === selectedValidAtUtc;
                  return (
                    <circle
                      key={`t-pt-${h.validAtUtc}`}
                      cx={cx}
                      cy={cy}
                      r={isSel ? 5.2 : 2.6}
                      fill={isSel ? '#0d9488' : '#0b2545'}
                      stroke="#ffffff"
                      strokeWidth="1.5"
                    />
                  );
                })}
              </>
            )}

            {/* Rótulos eixo X + áreas clicáveis/acessíveis por teclado */}
            {visibleHours.map((h, i) => {
              const cx = padL + i * stepX + stepX / 2;
              const isSel = h.validAtUtc === selectedValidAtUtc;
              const showLabel = i % labelEvery === 0 || isSel;
              return (
                <g key={`hit-${h.validAtUtc}`}>
                  {showLabel && (
                    <text
                      x={cx}
                      y={svgH - 18}
                      textAnchor="middle"
                      fontSize="11"
                      fontWeight={isSel ? '700' : '500'}
                      fill={isSel ? '#0b2545' : '#475569'}
                    >
                      {formatLocalHour(h.validAtUtc)}
                    </text>
                  )}
                  <rect
                    x={padL + i * stepX}
                    y={padT}
                    width={stepX}
                    height={plotH + 26}
                    fill="transparent"
                    style={{ cursor: 'pointer' }}
                    role="button"
                    tabIndex={0}
                    aria-label={
                      metricMode === 'rain'
                        ? `Hora ${h.localTimeLabel} (janela ${h.intervalLabel}) — volume ${formatPrecipitation(h.precipitation.median)}, chance ${formatProbability(h.precipitationProbability.value)}`
                        : `Hora ${h.localTimeLabel} — temperatura mediana ${formatVariableValue('temperature_2m', h.scalars.temperature_2m.median)}`
                    }
                    onClick={() => onSelectHour(h.validAtUtc)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onSelectHour(h.validAtUtc);
                      }
                    }}
                  />
                </g>
              );
            })}
          </svg>
        </div>
      ) : (
        <div className="table-scroll" role="region" aria-label="Tabela horária acessível">
          <table className="data-table">
            <thead>
              <tr>
                <th className="sticky-col" scope="col">Hora (Buri)</th>
                <th scope="col">Janela chuva</th>
                <th scope="col" className="num-cell">Chance (%)</th>
                <th scope="col" className="num-cell">Chuva med.</th>
                <th scope="col" className="num-cell">Diverg. chuva</th>
                <th scope="col" className="num-cell">Temp. med.</th>
                <th scope="col" className="num-cell">Diverg. temp.</th>
                <th scope="col" className="num-cell">Vento med.</th>
              </tr>
            </thead>
            <tbody>
              {visibleHours.map((h) => {
                const isSel = h.validAtUtc === selectedValidAtUtc;
                return (
                  <tr
                    key={h.validAtUtc}
                    className={isSel ? 'row-selected' : undefined}
                    onClick={() => onSelectHour(h.validAtUtc)}
                    style={{ cursor: 'pointer' }}
                  >
                    <th scope="row" className="sticky-col">
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        style={{ padding: '0 0.25rem', minHeight: 28, fontWeight: isSel ? 700 : 600 }}
                        onClick={() => onSelectHour(h.validAtUtc)}
                      >
                        {h.localTimeLabel}
                      </button>
                    </th>
                    <td>{h.intervalLabel}</td>
                    <td className="num-cell">
                      {h.precipitationProbability.value !== null
                        ? formatProbability(h.precipitationProbability.value)
                        : '—'}
                    </td>
                    <td className="num-cell">{formatPrecipitation(h.precipitation.median)}</td>
                    <td className="num-cell">
                      {formatRange('precipitation', h.precipitation.min, h.precipitation.max)}
                    </td>
                    <td className="num-cell">
                      {formatVariableValue('temperature_2m', h.scalars.temperature_2m.median)}
                    </td>
                    <td className="num-cell">
                      {formatRange(
                        'temperature_2m',
                        h.scalars.temperature_2m.min,
                        h.scalars.temperature_2m.max,
                      )}
                    </td>
                    <td className="num-cell">
                      {formatVariableValue('wind_speed_10m', h.scalars.wind_speed_10m.median)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {selectedHour && (
        <div className="chart-focus-hint tabular" aria-live="polite">
          <span>
            Hora selecionada: <strong>{selectedHour.localTimeLabel}</strong> (janela de chuva{' '}
            <strong>{selectedHour.intervalLabel}</strong>)
          </span>
          <span>
            Chance: <strong>{formatProbability(selectedHour.precipitationProbability.value)}</strong> ·
            Chuva: <strong>{formatPrecipitation(selectedHour.precipitation.median)}</strong> ·
            Temp.:{' '}
            <strong>
              {formatVariableValue('temperature_2m', selectedHour.scalars.temperature_2m.median)}
            </strong>
          </span>
        </div>
      )}
    </section>
  );
}
