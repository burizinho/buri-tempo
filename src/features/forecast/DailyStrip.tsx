import { CalendarDays, Droplets } from 'lucide-react';
import {
  formatNumber,
  formatPrecipitation,
  formatProbability,
  type DailySummary,
} from '../../domain/index.ts';

interface DailyStripProps {
  days: DailySummary[];
  selectedDateKey: string | null;
  onSelectDay: (dateKey: string) => void;
}

export function DailyStrip({ days, selectedDateKey, onSelectDay }: DailyStripProps) {
  if (days.length === 0) return null;

  const allTemps: number[] = [];
  for (const d of days) {
    if (d.tempMin.median !== null) allTemps.push(d.tempMin.median);
    if (d.tempMax.median !== null) allTemps.push(d.tempMax.median);
  }
  const globalMin = allTemps.length > 0 ? Math.min(...allTemps) : 0;
  const globalMax = allTemps.length > 0 ? Math.max(...allTemps) : 30;
  const span = Math.max(1, globalMax - globalMin);

  return (
    <section className="surface-card" aria-labelledby="heading-proximos-dias">
      <div className="section-header">
        <div className="section-title-group">
          <span className="section-eyebrow">Panorama da janela móvel</span>
          <h2 id="heading-proximos-dias" className="section-title">
            <CalendarDays
              size={19}
              aria-hidden="true"
              style={{ display: 'inline', verticalAlign: '-3px', marginRight: 6 }}
            />
            Próximos dias
          </h2>
          <p className="section-subtitle">
            Selecione um dia para focar a linha do tempo. Chuva até 00h fecha o dia anterior.
          </p>
        </div>
      </div>

      <div className="days-strip" role="group" aria-label="Resumo diário de previsão">
        {days.map((day) => {
          const isSelected = day.dateKey === selectedDateKey;
          const leftPct =
            day.tempMin.median !== null
              ? Math.max(0, Math.min(100, ((day.tempMin.median - globalMin) / span) * 100))
              : 0;
          const rightPct =
            day.tempMax.median !== null
              ? Math.max(leftPct + 8, Math.min(100, ((day.tempMax.median - globalMin) / span) * 100))
              : 100;

          const precipLabel =
            day.precipitation.totalMedianMm !== null
              ? formatPrecipitation(day.precipitation.totalMedianMm)
              : '—';

          return (
            <button
              key={day.dateKey}
              type="button"
              className="day-card"
              aria-pressed={isSelected}
              onClick={() => onSelectDay(day.dateKey)}
              aria-label={`${day.label} (${day.dayMonthLabel}): mínima ${formatNumber(day.tempMin.median, 1)} °C, máxima ${formatNumber(day.tempMax.median, 1)} °C, chuva ${precipLabel}${day.isPartial ? ', período parcial' : ''}`}
            >
              <div className="day-card-head">
                <span className="day-card-weekday">{day.isToday ? 'Hoje' : day.label === 'Amanhã' ? 'Amanhã' : day.weekdayShort}</span>
                <span className="day-card-date tabular">{day.dayMonthLabel}</span>
              </div>

              <div className="day-card-rain">
                <span className="day-card-rain-mm tabular">
                  <Droplets
                    size={12}
                    aria-hidden="true"
                    style={{ display: 'inline', verticalAlign: '-1px', marginRight: 3 }}
                  />
                  {precipLabel}
                </span>
                <span className="day-card-rain-prob tabular">
                  {day.maxProbability.value !== null
                    ? `Máx. ${formatProbability(day.maxProbability.value)} em 1h`
                    : 'Chance indisponível'}
                </span>
              </div>

              <div className="day-card-temps tabular" aria-hidden="true">
                <span className="day-temp-min">
                  {day.tempMin.median !== null ? `${formatNumber(day.tempMin.median, 0)}°` : '—'}
                </span>
                <div className="day-temp-bar">
                  {day.tempMin.median !== null && day.tempMax.median !== null && (
                    <div
                      className="day-temp-bar-fill"
                      style={{
                        left: `${leftPct}%`,
                        width: `${Math.max(10, rightPct - leftPct)}%`,
                      }}
                    />
                  )}
                </div>
                <span>
                  {day.tempMax.median !== null ? `${formatNumber(day.tempMax.median, 0)}°` : '—'}
                </span>
              </div>

              <div className="day-card-meta">
                {day.isPartial
                  ? `Parcial · ${day.precipitation.coveredHours}h comuns`
                  : `${day.precipitation.comparableModelsCount}/4 modelos`}
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
