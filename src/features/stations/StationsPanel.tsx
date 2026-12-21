import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent } from 'react';
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ExternalLink,
  GitCompareArrows,
  LineChart,
  RadioTower,
  RefreshCw,
  ServerOff,
  Table2,
  UploadCloud,
} from 'lucide-react';
import { POINT_LIST, POINTS, type PointId } from '../../config/index.ts';
import { formatLocalDateTime, formatNumber } from '../../domain/index.ts';
import {
  commitStationImport,
  fetchObservationsCompatibility,
  fetchObservationsSeries,
  fetchStationImports,
  fetchStations,
  fetchStationSources,
  previewStationImport,
  type ObservationCompatibilityItem,
  type ObservationQuality,
  type ObservationSeriesPoint,
  type ObservationsSeriesResponse,
  type StationCapabilityStatus,
  type StationImportBatch,
  type StationImportPreviewResponse,
  type StationItem,
  type StationSourceId,
  type StationSourceItem,
} from '../../providers/localApi/index.ts';

type StationSubTab = 'list' | 'observations' | 'import' | 'compatibility';
type ObsViewMode = 'chart' | 'table';

interface StationsPanelProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

function capabilityBadge(status: StationCapabilityStatus): { label: string; badgeClass: string } {
  switch (status) {
    case 'validada_com_dados_reais':
      return { label: 'Validada', badgeClass: 'badge-ok' };
    case 'implementada_com_amostra':
      return { label: 'Amostra', badgeClass: 'badge-info' };
    case 'somente_catalogo':
      return { label: 'Só catálogo', badgeClass: 'badge-neutral' };
    case 'requer_acao_externa':
      return { label: 'Ação externa', badgeClass: 'badge-warn' };
    case 'indisponivel':
      return { label: 'Indisponível', badgeClass: 'badge-danger' };
    case 'nao_suportada':
    default:
      return { label: 'Não suportada', badgeClass: 'badge-neutral' };
  }
}

function qualityBadge(quality: ObservationQuality): { label: string; badgeClass: string } {
  switch (quality) {
    case 'valid':
      return { label: 'Válido', badgeClass: 'badge-ok' };
    case 'suspect':
      return { label: 'Suspeito', badgeClass: 'badge-warn' };
    case 'invalid':
      return { label: 'Inválido', badgeClass: 'badge-danger' };
    case 'missing':
      return { label: 'Ausente', badgeClass: 'badge-neutral' };
    case 'pending_interpretation':
    default:
      return { label: 'Pendente', badgeClass: 'badge-info' };
  }
}

function classificationLabel(cls: string): string {
  switch (cls) {
    case 'local':
      return 'Local';
    case 'regional':
      return 'Regional';
    case 'remota':
      return 'Remota';
    default:
      return cls;
  }
}

/**
 * Segmentos SVG SEM ligar pontos através de nulos/lacunas ou leituras inválidas.
 */
function buildObsSegments(
  items: ObservationSeriesPoint[],
  xFor: (idx: number) => number,
  yFor: (val: number) => number,
): string[] {
  const segments: string[] = [];
  let current: string[] = [];
  for (let i = 0; i < items.length; i++) {
    const pt = items[i];
    const usable =
      pt &&
      pt.value !== null &&
      Number.isFinite(pt.value) &&
      (pt.quality === 'valid' || pt.quality === 'suspect');
    if (!usable || pt.value === null) {
      if (current.length >= 2) segments.push(current.join(' '));
      current = [];
      continue;
    }
    current.push(`${xFor(i).toFixed(1)},${yFor(pt.value).toFixed(1)}`);
  }
  if (current.length >= 2) segments.push(current.join(' '));
  return segments;
}

export function StationsPanel({ pointId, onSelectPoint }: StationsPanelProps) {
  const [subTab, setSubTab] = useState<StationSubTab>('list');
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const [globalError, setGlobalError] = useState<string | null>(null);

  const [radiusKm, setRadiusKm] = useState<number>(50);
  const [stations, setStations] = useState<StationItem[]>([]);
  const [sources, setSources] = useState<StationSourceItem[]>([]);
  const [importsList, setImportsList] = useState<StationImportBatch[]>([]);
  const [compatibilityItems, setCompatibilityItems] = useState<ObservationCompatibilityItem[]>([]);

  // Subseção Medições
  const [selectedStationId, setSelectedStationId] = useState<string>('');
  const [obsVariable, setObsVariable] = useState<string>('precipitation');
  const [obsView, setObsView] = useState<ObsViewMode>('chart');
  const [obsSeries, setObsSeries] = useState<ObservationsSeriesResponse | null>(null);
  const [obsLoading, setObsLoading] = useState(false);
  const [obsError, setObsError] = useState<string | null>(null);

  // Subseção Importação e fontes
  const [importSourceId, setImportSourceId] = useState<StationSourceId>('sp-aguas');
  const [importStationId, setImportStationId] = useState<string>('');
  const [importFilename, setImportFilename] = useState<string>('amostra.csv');
  const [importText, setImportText] = useState<string>('');
  const [preview, setPreview] = useState<StationImportPreviewResponse | null>(null);
  const [importBusy, setImportBusy] = useState(false);
  const [importMsg, setImportMsg] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const loadAll = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setGlobalError(null);
    setUnavailable(false);

    try {
      const stationsRes = await fetchStations(
        { point: pointId, radiusKm, includeInactive: true },
        { signal: controller.signal },
      );
      if (controller.signal.aborted) return;

      if (!stationsRes.ok) {
        if (stationsRes.unavailable) {
          setUnavailable(true);
        } else {
          setGlobalError(stationsRes.error.message);
        }
        setStations([]);
        setSources([]);
        setImportsList([]);
        setCompatibilityItems([]);
        return;
      }

      setStations(stationsRes.data.items);
      if (stationsRes.data.items.length > 0) {
        setSelectedStationId((prev) =>
          stationsRes.data.items.some((s) => s.id === prev)
            ? prev
            : (stationsRes.data.items[0]?.id ?? ''),
        );
        setImportStationId((prev) =>
          stationsRes.data.items.some((s) => s.id === prev)
            ? prev
            : (stationsRes.data.items[0]?.id ?? ''),
        );
      }

      const [sourcesRes, importsRes, compatRes] = await Promise.all([
        fetchStationSources({ signal: controller.signal }),
        fetchStationImports({ limit: 20 }, { signal: controller.signal }),
        fetchObservationsCompatibility({ point: pointId }, { signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;

      if (sourcesRes.ok) setSources(sourcesRes.data.items);
      if (importsRes.ok) setImportsList(importsRes.data.items);
      if (compatRes.ok) setCompatibilityItems(compatRes.data.items);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [pointId, radiusKm]);

  useEffect(() => {
    void loadAll();
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [loadAll]);

  const handleLoadObservations = async () => {
    if (!selectedStationId) return;
    setObsLoading(true);
    setObsError(null);
    try {
      const res = await fetchObservationsSeries({
        stationId: selectedStationId,
        variable: obsVariable,
        limit: 168,
      });
      if (!res.ok) {
        setObsError(res.error.message);
        setObsSeries(null);
      } else {
        setObsSeries(res.data);
      }
    } finally {
      setObsLoading(false);
    }
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setImportFilename(file.name);
    setPreview(null);
    setImportMsg(null);
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setImportText(reader.result);
      }
    };
    reader.readAsText(file, 'utf-8');
  };

  const handlePreviewImport = async () => {
    if (!importText.trim()) {
      setGlobalError('Cole o conteúdo CSV ou selecione um arquivo de texto antes de visualizar a prévia.');
      return;
    }
    setImportBusy(true);
    setGlobalError(null);
    setImportMsg(null);
    try {
      const res = await previewStationImport({
        sourceId: importSourceId,
        stationId: importStationId || undefined,
        filename: importFilename || 'amostra.csv',
        contentText: importText,
      });
      if (!res.ok) {
        setGlobalError(res.error.message);
        setPreview(null);
      } else {
        setPreview(res.data);
      }
    } finally {
      setImportBusy(false);
    }
  };

  const handleCommitImport = async () => {
    if (!preview || !preview.ok) return;
    setImportBusy(true);
    setGlobalError(null);
    setImportMsg(null);
    try {
      const res = await commitStationImport({
        sourceId: importSourceId,
        stationId: importStationId || undefined,
        filename: importFilename || 'amostra.csv',
        contentText: importText,
        idempotencyKey: preview.sha256,
      });
      if (!res.ok) {
        setGlobalError(res.error.message);
      } else {
        setImportMsg(
          res.data.created
            ? `Lote ${res.data.importBatch.id} importado: ${res.data.summary.validRows} válidos, ${res.data.summary.suspectRows} suspeitos, ${res.data.summary.invalidRows} inválidos.`
            : `Lote já importado anteriormente (${res.data.importBatch.id}).`,
        );
        const importsRes = await fetchStationImports({ limit: 20 });
        if (importsRes.ok) setImportsList(importsRes.data.items);
      }
    } finally {
      setImportBusy(false);
    }
  };

  const obsChart = useMemo(() => {
    const items = obsSeries?.items ?? [];
    const vals = items
      .filter((p) => p.value !== null && Number.isFinite(p.value) && (p.quality === 'valid' || p.quality === 'suspect'))
      .map((p) => p.value as number);
    if (items.length === 0 || vals.length === 0) return null;

    const svgW = Math.max(700, items.length * 14 + 96);
    const svgH = 220;
    const padL = 52;
    const padR = 24;
    const padT = 20;
    const padB = 36;
    const plotW = svgW - padL - padR;
    const plotH = svgH - padT - padB;
    const minVal = Math.min(...vals);
    const maxVal = Math.max(...vals);
    const span = Math.max(1, maxVal - minVal);
    const lo = minVal - span * 0.08;
    const hi = maxVal + span * 0.08;

    const xFor = (idx: number) =>
      items.length <= 1 ? padL + plotW / 2 : padL + (idx / (items.length - 1)) * plotW;
    const yFor = (val: number) => padT + plotH - ((val - lo) / (hi - lo)) * plotH;

    return {
      svgW,
      svgH,
      padL,
      padR,
      padT,
      plotH,
      lo,
      hi,
      items,
      xFor,
      yFor,
      segments: buildObsSegments(items, xFor, yFor),
    };
  }, [obsSeries]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <section className="surface-card" aria-labelledby="heading-estacoes">
        <div className="section-header">
          <div className="section-title-group">
            <span className="section-eyebrow">Etapa 04 · Observações de superfície</span>
            <h1 id="heading-estacoes" className="section-title">
              <RadioTower
                size={20}
                aria-hidden="true"
                style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }}
              />
              Estações e pluviômetros
            </h1>
            <p className="section-subtitle">
              Catálogo local e regional, medições importadas com controle de qualidade e matriz de
              compatibilidade com previsões arquivadas. Postos nunca são fundidos automaticamente.
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <div className="segmented" role="group" aria-label="Ponto de referência">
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
              <span>API local indisponível — catálogo de estações requer backend local</span>
            </div>
            <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
              A previsão principal continua operando normalmente. Para consultar estações, importar
              medições e verificar compatibilidade, inicie o backend local:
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

        {!unavailable && (
          <>
            <div
              className="chip-row"
              role="tablist"
              aria-label="Subseções de estações e pluviômetros"
            >
              {(
                [
                  { id: 'list', label: `Estações (${stations.length})` },
                  { id: 'observations', label: 'Medições' },
                  { id: 'import', label: 'Importação e fontes' },
                  { id: 'compatibility', label: 'Conferência' },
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

            {/* 1. ESTAÇÕES */}
            {subTab === 'list' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: '0.5rem' }}>
                  <span style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                    Distância Haversine a partir de <strong>{POINTS[pointId].name}</strong>
                  </span>
                  <div className="segmented" role="group" aria-label="Raio de busca">
                    {[50, 100].map((r) => (
                      <button
                        key={r}
                        type="button"
                        className="segmented-btn"
                        aria-pressed={radiusKm === r}
                        onClick={() => setRadiusKm(r)}
                      >
                        Até {r} km
                      </button>
                    ))}
                  </div>
                </div>

                {stations.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhuma estação cadastrada no raio selecionado.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Lista de estações meteorológicas e pluviômetros">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Estação / Código</th>
                          <th scope="col">Fonte</th>
                          <th scope="col">Classificação</th>
                          <th scope="col" className="num-cell">Distância</th>
                          <th scope="col">Adaptador</th>
                          <th scope="col">Última leitura</th>
                        </tr>
                      </thead>
                      <tbody>
                        {stations.map((st) => {
                          const adMeta = capabilityBadge(st.adapterStatus);
                          return (
                            <tr key={st.id}>
                              <th scope="row" className="sticky-col">
                                <div style={{ fontWeight: 700 }}>{st.externalCode} — {st.name}</div>
                                <div style={{ fontSize: '0.73rem', color: 'var(--text-subtle)', fontWeight: 400 }}>
                                  {st.municipality}/{st.state} · {st.stationType}
                                  {st.possibleDuplicateOf ? ` · possível par de ${st.possibleDuplicateOf}` : ''}
                                </div>
                              </th>
                              <td>{st.sourceId}</td>
                              <td>
                                <span className={`badge ${st.classification === 'local' ? 'badge-ok' : 'badge-neutral'}`}>
                                  {classificationLabel(st.classification)}
                                </span>
                              </td>
                              <td className="num-cell tabular">
                                {st.distanceKm !== null ? `${formatNumber(st.distanceKm, 1)} km` : '—'}
                              </td>
                              <td>
                                <span className={`badge ${adMeta.badgeClass}`}>{adMeta.label}</span>
                              </td>
                              <td className="tabular" style={{ fontSize: '0.8rem' }}>
                                {st.latestObservation ? (
                                  <span>
                                    <strong>
                                      {st.latestObservation.value !== null
                                        ? `${formatNumber(st.latestObservation.value, 1)} ${st.latestObservation.unit}`
                                        : '—'}
                                    </strong>{' '}
                                    ({formatLocalDateTime(st.latestObservation.observedAtUtc)})
                                  </span>
                                ) : (
                                  <span style={{ color: 'var(--text-subtle)' }}>Sem leituras</span>
                                )}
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

            {/* 2. MEDIÇÕES */}
            {subTab === 'observations' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
                    gap: 'var(--space-3)',
                    alignItems: 'end',
                  }}
                >
                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Estação
                    <select
                      value={selectedStationId}
                      onChange={(e) => setSelectedStationId(e.target.value)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    >
                      {stations.map((st) => (
                        <option key={st.id} value={st.id}>
                          {st.externalCode} — {st.name}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Variável
                    <input
                      type="text"
                      value={obsVariable}
                      onChange={(e) => setObsVariable(e.target.value)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    />
                  </label>

                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ minHeight: 38 }}
                    onClick={() => void handleLoadObservations()}
                    disabled={obsLoading || !selectedStationId}
                  >
                    <LineChart size={15} aria-hidden="true" />
                    {obsLoading ? 'Consultando...' : 'Carregar medições'}
                  </button>
                </div>

                <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                  <div className="segmented" role="group" aria-label="Formato das medições">
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={obsView === 'chart'}
                      onClick={() => setObsView('chart')}
                    >
                      <BarChart3 size={14} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-2px', marginRight: 4 }} />
                      Gráfico
                    </button>
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={obsView === 'table'}
                      onClick={() => setObsView('table')}
                    >
                      <Table2 size={14} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-2px', marginRight: 4 }} />
                      Tabela
                    </button>
                  </div>
                </div>

                {obsError && (
                  <div className="status-banner status-banner-warn" role="status">
                    <div className="status-banner-content">
                      <AlertTriangle size={16} aria-hidden="true" />
                      <span>{obsError}</span>
                    </div>
                  </div>
                )}

                {obsSeries && obsView === 'chart' && obsChart && (
                  <div className="chart-scroll">
                    <svg
                      className="chart-svg"
                      viewBox={`0 0 ${obsChart.svgW} ${obsChart.svgH}`}
                      role="img"
                      aria-label={`Medições de ${obsSeries.variable} (${obsSeries.unit}) sem interpolação de lacunas`}
                    >
                      {[0, 0.5, 1].map((t) => {
                        const y = obsChart.padT + obsChart.plotH * (1 - t);
                        const val = obsChart.lo + (obsChart.hi - obsChart.lo) * t;
                        return (
                          <g key={t}>
                            <line
                              x1={obsChart.padL}
                              x2={obsChart.svgW - obsChart.padR}
                              y1={y}
                              y2={y}
                              stroke="#e2e8f0"
                              strokeDasharray={t === 0 ? undefined : '3 4'}
                            />
                            <text x={obsChart.padL - 8} y={y + 4} textAnchor="end" fontSize="11" fill="#475569">
                              {formatNumber(val, 1)}
                            </text>
                          </g>
                        );
                      })}
                      {obsChart.segments.map((pts, i) => (
                        <polyline
                          key={i}
                          fill="none"
                          stroke="#0f766e"
                          strokeWidth="2.2"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          points={pts}
                        />
                      ))}
                      {obsChart.items.map((pt, i) => {
                        if (pt.value === null || !Number.isFinite(pt.value)) return null;
                        if (pt.quality !== 'valid' && pt.quality !== 'suspect') return null;
                        return (
                          <circle
                            key={pt.id}
                            cx={obsChart.xFor(i)}
                            cy={obsChart.yFor(pt.value)}
                            r={2.8}
                            fill={pt.quality === 'suspect' ? '#d97706' : '#0b2545'}
                          />
                        );
                      })}
                    </svg>
                    <div className="chart-focus-hint tabular">
                      <span>
                        <strong>{obsSeries.variable}</strong> ({obsSeries.unit}) · {obsSeries.items.length} leituras
                      </span>
                      <span>Lacunas e leituras inválidas não são ligadas.</span>
                    </div>
                  </div>
                )}

                {obsSeries && obsView === 'table' && (
                  <div className="table-scroll" role="region" aria-label="Tabela de medições com qualidade">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Observado em (Buri)</th>
                          <th scope="col" className="num-cell">Valor ({obsSeries.unit})</th>
                          <th scope="col">Qualidade</th>
                          <th scope="col">Flags</th>
                          <th scope="col" className="num-cell">Rev.</th>
                        </tr>
                      </thead>
                      <tbody>
                        {obsSeries.items.map((pt) => {
                          const qMeta = qualityBadge(pt.quality);
                          return (
                            <tr key={pt.id}>
                              <th scope="row" className="sticky-col tabular">
                                {formatLocalDateTime(pt.observedAtUtc)}
                              </th>
                              <td className="num-cell tabular">
                                {pt.value !== null ? formatNumber(pt.value, 2) : '—'}
                              </td>
                              <td>
                                <span className={`badge ${qMeta.badgeClass}`}>{qMeta.label}</span>
                              </td>
                              <td style={{ fontSize: '0.76rem', color: 'var(--text-subtle)' }}>
                                {pt.flags.length > 0 ? pt.flags.join(', ') : '—'}
                              </td>
                              <td className="num-cell tabular">{pt.revision}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* 3. IMPORTAÇÃO E FONTES */}
            {subTab === 'import' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
                {/* Fontes oficiais e capacidades honestas */}
                <div className="sources-grid">
                  {sources.map((src) => (
                    <article key={src.id} className="source-card">
                      <h3 className="source-card-title">
                        <span>{src.name}</span>
                        <a href={src.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: '0.78rem', fontWeight: 500 }}>
                          Portal <ExternalLink size={11} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-1px' }} />
                        </a>
                      </h3>
                      <p>{src.statusNote}</p>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem', marginTop: 4 }}>
                        <span className={`badge ${capabilityBadge(src.capabilities.catalog).badgeClass}`}>
                          Catálogo: {capabilityBadge(src.capabilities.catalog).label}
                        </span>
                        <span className={`badge ${capabilityBadge(src.capabilities.fileImport).badgeClass}`}>
                          Arquivo: {capabilityBadge(src.capabilities.fileImport).label}
                        </span>
                        <span className={`badge ${capabilityBadge(src.capabilities.livePoll).badgeClass}`}>
                          Tempo real: {capabilityBadge(src.capabilities.livePoll).label}
                        </span>
                      </div>
                    </article>
                  ))}
                </div>

                {/* Formulário de prévia + importação segura */}
                <div
                  style={{
                    padding: '1.1rem',
                    borderRadius: 'var(--radius-lg)',
                    border: '1px solid var(--border-subtle)',
                    background: 'var(--surface-subtle)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 'var(--space-3)',
                  }}
                >
                  <h3 style={{ margin: 0, fontSize: '0.96rem', color: 'var(--ocean-900)' }}>
                    Importar arquivo CSV de estação (com prévia obrigatória)
                  </h3>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '0.75rem' }}>
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', fontWeight: 600 }}>
                      Fonte
                      <select
                        value={importSourceId}
                        onChange={(e) => {
                          setImportSourceId(e.target.value as StationSourceId);
                          setPreview(null);
                        }}
                        style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                      >
                        {sources.map((s) => (
                          <option key={s.id} value={s.id}>{s.name}</option>
                        ))}
                      </select>
                    </label>

                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', fontWeight: 600 }}>
                      Estação destino
                      <select
                        value={importStationId}
                        onChange={(e) => {
                          setImportStationId(e.target.value);
                          setPreview(null);
                        }}
                        style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                      >
                        {stations.map((st) => (
                          <option key={st.id} value={st.id}>{st.externalCode} — {st.name}</option>
                        ))}
                      </select>
                    </label>

                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', fontWeight: 600 }}>
                      Carregar arquivo (.csv / .txt)
                      <input type="file" accept=".csv,.txt" onChange={handleFileChange} style={{ fontSize: '0.8rem', paddingTop: 6 }} />
                    </label>
                  </div>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', fontWeight: 600 }}>
                    Ou cole o conteúdo CSV abaixo
                    <textarea
                      rows={5}
                      value={importText}
                      onChange={(e) => {
                        setImportText(e.target.value);
                        setPreview(null);
                      }}
                      placeholder="data;hora;precipitacao_mm&#10;2026-12-21;12:00;1,4"
                      style={{
                        width: '100%',
                        padding: '0.65rem',
                        borderRadius: 'var(--radius-sm)',
                        border: '1px solid var(--border-subtle)',
                        background: 'var(--surface-solid)',
                        fontFamily: 'var(--font-mono)',
                        fontSize: '0.8rem',
                      }}
                    />
                  </label>

                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem' }}>
                    <button type="button" className="btn" onClick={() => void handlePreviewImport()} disabled={importBusy}>
                      Gerar prévia
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => void handleCommitImport()}
                      disabled={importBusy || !preview?.ok}
                    >
                      <UploadCloud size={15} aria-hidden="true" />
                      Confirmar importação
                    </button>
                  </div>

                  {importMsg && (
                    <div className="status-banner status-banner-ok" role="status">
                      <div className="status-banner-content">
                        <CheckCircle2 size={16} aria-hidden="true" />
                        <span>{importMsg}</span>
                      </div>
                    </div>
                  )}

                  {preview && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem' }} className="tabular">
                        <span className="badge badge-info">Encoding: {preview.detectedEncoding}</span>
                        <span className="badge badge-neutral">Separador: {preview.detectedDelimiter}</span>
                        <span className="badge badge-neutral">Decimal: {preview.detectedDecimal}</span>
                        <span className="badge badge-neutral">Linhas: {preview.totalRows}</span>
                      </div>
                      {preview.previewRows.length > 0 && (
                        <div className="table-scroll">
                          <table className="data-table">
                            <thead>
                              <tr>
                                <th scope="col">#</th>
                                <th scope="col">Instante UTC</th>
                                <th scope="col">Variável</th>
                                <th scope="col" className="num-cell">Valor</th>
                                <th scope="col">Qualidade</th>
                              </tr>
                            </thead>
                            <tbody>
                              {preview.previewRows.slice(0, 6).map((r) => {
                                const q = qualityBadge(r.normalized.quality);
                                return (
                                  <tr key={r.rowNumber}>
                                    <td className="tabular">{r.rowNumber}</td>
                                    <td className="tabular">{r.normalized.observedAtUtc ?? '—'}</td>
                                    <td>{r.normalized.variable ?? '—'}</td>
                                    <td className="num-cell tabular">
                                      {r.normalized.value !== null
                                        ? `${formatNumber(r.normalized.value, 2)} ${r.normalized.unit ?? ''}`
                                        : '—'}
                                    </td>
                                    <td>
                                      <span className={`badge ${q.badgeClass}`}>{q.label}</span>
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
                </div>

                {/* Lista de lotes importados */}
                {importsList.length > 0 && (
                  <div>
                    <h3 style={{ margin: '0 0 0.5rem', fontSize: '0.92rem', color: 'var(--ocean-900)' }}>
                      Lotes importados recentes
                    </h3>
                    <div className="table-scroll">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th scope="col">Arquivo</th>
                            <th scope="col">Status</th>
                            <th scope="col" className="num-cell">Válidos / Susp. / Inv.</th>
                            <th scope="col">Data</th>
                          </tr>
                        </thead>
                        <tbody>
                          {importsList.map((b) => (
                            <tr key={b.id}>
                              <td>{b.filename ?? b.id}</td>
                              <td><span className="badge badge-neutral">{b.status}</span></td>
                              <td className="num-cell tabular">
                                {b.validRows} / {b.suspectRows} / {b.invalidRows}
                              </td>
                              <td className="tabular" style={{ fontSize: '0.78rem' }}>
                                {formatLocalDateTime(b.createdAtUtc)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* 4. CONFERÊNCIA */}
            {subTab === 'compatibility' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                  <GitCompareArrows size={16} aria-hidden="true" style={{ color: 'var(--teal-700)' }} />
                  <span>
                    Matriz de compatibilidade temporal e física entre estações e previsões arquivadas
                    para <strong>{POINTS[pointId].name}</strong> (base para a Etapa 05).
                  </span>
                </div>

                {compatibilityItems.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhuma combinação estação ↔ variável disponível para conferência ainda.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Matriz de compatibilidade estação e previsão">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Estação</th>
                          <th scope="col">Obs. → Previsão</th>
                          <th scope="col">Compatível</th>
                          <th scope="col">Regra temporal / conversão</th>
                          <th scope="col" className="num-cell">Distância</th>
                        </tr>
                      </thead>
                      <tbody>
                        {compatibilityItems.map((c, idx) => (
                          <tr key={`${c.stationId}-${c.variable}-${idx}`}>
                            <th scope="row" className="sticky-col">
                              {c.externalCode} ({c.sourceId})
                            </th>
                            <td>
                              {c.variable} → <strong>{c.forecastVariable}</strong>
                            </td>
                            <td>
                              <span className={`badge ${c.compatible ? 'badge-ok' : 'badge-warn'}`}>
                                {c.compatible ? 'Sim' : 'Restrito'}
                              </span>
                            </td>
                            <td style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                              {c.temporalRule}
                              {c.conversionNote ? ` · ${c.conversionNote}` : ''}
                            </td>
                            <td className="num-cell tabular">
                              {c.distanceKm !== null ? `${formatNumber(c.distanceKm, 1)} km` : '—'}
                            </td>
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
