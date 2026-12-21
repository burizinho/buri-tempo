import { useState } from 'react';
import { BookOpen, Download, ExternalLink, Trash2 } from 'lucide-react';
import {
  ALL_PRODUCTS,
  POINTS,
  PRODUCTS,
  REFERENCE_SOURCES,
  type PointId,
} from '../../config/index.ts';
import {
  formatLocalDateTime,
  formatNumber,
  type ForecastCycle,
} from '../../domain/index.ts';

interface SourcesAndMethodProps {
  pointId: PointId;
  cycle: ForecastCycle | null;
  onExport: () => void;
  onClearLocalData: () => Promise<void>;
}

function statusBadge(status: string) {
  switch (status) {
    case 'ok':
      return <span className="badge badge-ok">OK</span>;
    case 'partial':
      return <span className="badge badge-warn">Parcial</span>;
    case 'cached':
      return <span className="badge badge-info">Cache</span>;
    case 'failed':
      return <span className="badge badge-danger">Falhou</span>;
    default:
      return <span className="badge badge-neutral">{status}</span>;
  }
}

export function SourcesAndMethod({
  pointId,
  cycle,
  onExport,
  onClearLocalData,
}: SourcesAndMethodProps) {
  const [confirmClear, setConfirmClear] = useState(false);
  const [clearing, setClearing] = useState(false);
  const point = POINTS[pointId];

  const handleClear = async () => {
    setClearing(true);
    try {
      await onClearLocalData();
      setConfirmClear(false);
    } finally {
      setClearing(false);
    }
  };

  return (
    <section className="surface-card" aria-labelledby="heading-fontes-metodo">
      <div className="section-header">
        <div className="section-title-group">
          <span className="section-eyebrow">Transparência e rastreabilidade</span>
          <h2 id="heading-fontes-metodo" className="section-title">
            <BookOpen
              size={19}
              aria-hidden="true"
              style={{ display: 'inline', verticalAlign: '-3px', marginRight: 6 }}
            />
            Fontes e método
          </h2>
          <p className="section-subtitle">
            Ponto ativo: <strong>{point.name}</strong> (solicitado:{' '}
            <span className="tabular">
              {point.latitude.toFixed(5)}, {point.longitude.toFixed(5)}
            </span>{' '}
            · ref. cadastral {point.cadastralRef}).
          </p>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
          <button type="button" className="btn btn-sm" onClick={onExport} disabled={!cycle}>
            <Download size={14} aria-hidden="true" />
            Baixar dados JSON
          </button>

          {!confirmClear ? (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setConfirmClear(true)}
            >
              <Trash2 size={14} aria-hidden="true" />
              Limpar dados locais
            </button>
          ) : (
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
              <button
                type="button"
                className="btn btn-sm"
                style={{
                  background: 'var(--status-danger-bg)',
                  color: 'var(--status-danger-text)',
                  borderColor: 'var(--status-danger-border)',
                }}
                onClick={handleClear}
                disabled={clearing}
              >
                {clearing ? 'Limpando...' : 'Confirmar limpeza'}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setConfirmClear(false)}
                disabled={clearing}
              >
                Cancelar
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Cards das 4 fontes */}
      <div className="sources-grid">
        {REFERENCE_SOURCES.map((source) => (
          <article key={source.id} className="source-card">
            <h3 className="source-card-title">
              <span>{source.name}</span>
              <span className={`badge ${source.status === 'active' ? 'badge-ok' : 'badge-neutral'}`}>
                {source.status === 'active' ? 'Ativa' : 'Referência'}
              </span>
            </h3>
            <div style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--teal-700)' }}>
              {source.role}
            </div>
            <p>{source.summary}</p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.8rem', marginTop: '0.2rem', fontSize: '0.8rem' }}>
              <a href={source.url} target="_blank" rel="noopener noreferrer">
                Abrir fonte <ExternalLink size={12} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-1px' }} />
              </a>
              {source.termsUrl && (
                <a href={source.termsUrl} target="_blank" rel="noopener noreferrer">
                  Termos
                </a>
              )}
              {source.updatesUrl && (
                <a href={source.updatesUrl} target="_blank" rel="noopener noreferrer">
                  {source.id === 'open-meteo' ? 'Atualizações' : 'Dados históricos'}
                </a>
              )}
            </div>
          </article>
        ))}
      </div>

      {/* Explicação metodológica simples */}
      <div className="method-notes">
        <div className="method-note">
          <strong>Mediana e divergência</strong>
          Calculamos a mediana dos valores válidos dos 4 modelos independentes antes de arredondar. A
          faixa mínimo–máximo mostra divergência entre modelos — não é margem de erro, intervalo de
          confiança ou taxa de acerto.
        </div>
        <div className="method-note">
          <strong>Janela horária e meia-noite</strong>
          Temperaturas e pressão são instantâneas. Chuva, chance, rajada e radiação referem-se à
          hora anterior: o valor das 00h fecha o dia anterior (23h–00h) no horário de Buri
          (America/Sao_Paulo).
        </div>
        <div className="method-note">
          <strong>Grade e ausência de calibração</strong>
          Cada modelo representa uma célula de grade regional e pode retornar a mesma célula para
          pontos próximos. Não há calibração estatística local nem medições de postos nesta etapa.
        </div>
      </div>

      {/* Estado detalhado por produto */}
      {cycle && (
        <div style={{ marginTop: 'var(--space-5)' }}>
          <h3 style={{ margin: '0 0 0.65rem', fontSize: '0.95rem', fontWeight: 700, color: 'var(--ocean-900)' }}>
            Situação das consultas neste ciclo
          </h3>
          <div className="table-scroll" role="region" aria-label="Situação técnica das consultas por produto">
            <table className="data-table">
              <thead>
                <tr>
                  <th className="sticky-col" scope="col">Produto</th>
                  <th scope="col">Papel</th>
                  <th scope="col">Status</th>
                  <th scope="col">Coletado em</th>
                  <th scope="col">Emissão</th>
                  <th scope="col">Grade retornada</th>
                  <th scope="col" className="num-cell">Horas</th>
                </tr>
              </thead>
              <tbody>
                {ALL_PRODUCTS.map((p) => {
                  const s = cycle.seriesByProduct[p];
                  const cfg = PRODUCTS[p];
                  return (
                    <tr key={p}>
                      <th scope="row" className="sticky-col">
                        <span
                          className="model-dot"
                          style={{ background: cfg.color }}
                          aria-hidden="true"
                        />
                        {cfg.label}
                      </th>
                      <td>
                        {cfg.role === 'comparison' ? 'Comparação' : 'Só probabilidade'}
                      </td>
                      <td>{statusBadge(s.status)}</td>
                      <td className="tabular">{formatLocalDateTime(s.fetchedAtUtc)}</td>
                      <td>{s.issuedAtUtc ? formatLocalDateTime(s.issuedAtUtc) : 'Desconhecida'}</td>
                      <td className="tabular">
                        {s.returned
                          ? `${s.returned.lat.toFixed(4)}, ${s.returned.lon.toFixed(4)}${s.returned.elevationM !== null ? ` (${formatNumber(s.returned.elevationM, 0)} m)` : ''}`
                          : '—'}
                      </td>
                      <td className="num-cell">{s.hours.length}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
