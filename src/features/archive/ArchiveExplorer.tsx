import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  BarChart3,
  CheckCircle2,
  Download,
  LineChart,
  Pause,
  Play,
  RefreshCw,
  ServerOff,
  Square,
  Table2,
  UploadCloud,
} from 'lucide-react';
import { POINT_LIST, type PointId } from '../../config/index.ts';
import { formatLocalDateTime, formatNumber } from '../../domain/index.ts';
import {
  cancelArchiveJob,
  createArchiveJob,
  downloadArchiveExport,
  fetchArchiveCatalog,
  fetchArchiveCoverage,
  fetchArchiveJobs,
  fetchArchiveSeries,
  pauseArchiveJob,
  previewArchivePlan,
  resumeArchiveJob,
  type ArchiveCatalogResponse,
  type ArchiveCoverageItem,
  type ArchiveExportFormat,
  type ArchiveJob,
  type ArchiveJobStatus,
  type ArchivePlanPreviewResponse,
  type ArchiveProfileId,
  type ArchiveSeriesPoint,
  type ArchiveSeriesResponse,
  type ArchiveSourceId,
} from '../../providers/localApi/index.ts';

type ArchiveSubTab = 'import' | 'jobs' | 'coverage' | 'explore' | 'export';
type ExploreTimezone = 'America/Sao_Paulo' | 'UTC';
type ExploreViewMode = 'chart' | 'table';

interface ArchiveExplorerProps {
  pointId: PointId;
  onSelectPoint: (pointId: PointId) => void;
}

const SOURCE_LABELS: Record<ArchiveSourceId, string> = {
  reanalysis: 'Reanálise (ERA5)',
  stitched_forecast: 'Previsão costurada',
  fixed_lead_forecast: 'Antecedência fixa',
  single_run_forecast: 'Rodada única',
};

const PROFILE_LABELS: Record<ArchiveProfileId, string> = {
  piloto: 'Piloto',
  'base-climatica': 'Base climática',
  previsoes: 'Previsões',
  rodadas: 'Rodadas',
};

function jobStatusMeta(status: ArchiveJobStatus): { label: string; badgeClass: string } {
  switch (status) {
    case 'completed':
      return { label: 'Concluído', badgeClass: 'badge-ok' };
    case 'running':
      return { label: 'Executando', badgeClass: 'badge-info' };
    case 'queued':
    case 'planned':
      return { label: status === 'queued' ? 'Na fila' : 'Planejado', badgeClass: 'badge-neutral' };
    case 'paused':
      return { label: 'Pausado', badgeClass: 'badge-warn' };
    case 'waiting_quota':
      return { label: 'Aguardando cota', badgeClass: 'badge-warn' };
    case 'partial':
      return { label: 'Parcial', badgeClass: 'badge-warn' };
    case 'cancelled':
      return { label: 'Cancelado', badgeClass: 'badge-neutral' };
    case 'failed':
      return { label: 'Falhou', badgeClass: 'badge-danger' };
    default:
      return { label: status, badgeClass: 'badge-neutral' };
  }
}

function coverageBadge(statusLabel: string): { label: string; badgeClass: string } {
  switch (statusLabel) {
    case 'completo':
      return { label: 'Completo', badgeClass: 'badge-ok' };
    case 'parcial':
      return { label: 'Parcial', badgeClass: 'badge-warn' };
    case 'sem_dados':
      return { label: 'Sem dados', badgeClass: 'badge-danger' };
    default:
      return { label: 'N/A', badgeClass: 'badge-neutral' };
  }
}

function formatTs(isoUtc: string, tz: ExploreTimezone): string {
  if (tz === 'UTC') {
    const d = new Date(isoUtc);
    if (!Number.isFinite(d.getTime())) return isoUtc;
    return `${d.toISOString().slice(0, 16).replace('T', ' ')}Z`;
  }
  return formatLocalDateTime(isoUtc);
}

/**
 * Constrói segmentos de linha SVG SEM ligar pontos através de nulos/lacunas.
 */
function buildGapAwareSegments(
  items: ArchiveSeriesPoint[],
  xFor: (idx: number) => number,
  yFor: (val: number) => number,
): string[] {
  const segments: string[] = [];
  let current: string[] = [];
  for (let i = 0; i < items.length; i++) {
    const val = items[i]?.value;
    if (val === null || val === undefined || !Number.isFinite(val)) {
      if (current.length >= 2) segments.push(current.join(' '));
      current = [];
      continue;
    }
    current.push(`${xFor(i).toFixed(1)},${yFor(val).toFixed(1)}`);
  }
  if (current.length >= 2) segments.push(current.join(' '));
  return segments;
}

export function ArchiveExplorer({ pointId, onSelectPoint }: ArchiveExplorerProps) {
  const [subTab, setSubTab] = useState<ArchiveSubTab>('import');
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);
  const [globalError, setGlobalError] = useState<string | null>(null);
  const [catalog, setCatalog] = useState<ArchiveCatalogResponse | null>(null);
  const [jobs, setJobs] = useState<ArchiveJob[]>([]);
  const [coverageItems, setCoverageItems] = useState<ArchiveCoverageItem[]>([]);

  // Subseção Importar
  const [profile, setProfile] = useState<ArchiveProfileId>('piloto');
  const [selectedPoints, setSelectedPoints] = useState<PointId[]>([pointId]);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [runInitAtUtc, setRunInitAtUtc] = useState('');
  const [preview, setPreview] = useState<ArchivePlanPreviewResponse | null>(null);
  const [importing, setImporting] = useState(false);
  const [importFeedback, setImportFeedback] = useState<string | null>(null);

  // Subseção Explorar
  const [exploreSource, setExploreSource] = useState<ArchiveSourceId>('reanalysis');
  const [exploreModel, setExploreModel] = useState('era5');
  const [exploreVariable, setExploreVariable] = useState('temperature_2m');
  const [exploreFrom, setExploreFrom] = useState('');
  const [exploreTo, setExploreTo] = useState('');
  const [exploreTz, setExploreTz] = useState<ExploreTimezone>('America/Sao_Paulo');
  const [exploreView, setExploreView] = useState<ExploreViewMode>('chart');
  const [seriesRes, setSeriesRes] = useState<ArchiveSeriesResponse | null>(null);
  const [seriesLoading, setSeriesLoading] = useState(false);
  const [seriesError, setSeriesError] = useState<string | null>(null);

  // Subseção Exportar
  const [exportFormat, setExportFormat] = useState<ArchiveExportFormat>('csv');
  const [exportJobId, setExportJobId] = useState('');
  const [exporting, setExporting] = useState(false);
  const [exportFeedback, setExportFeedback] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const loadOverview = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setGlobalError(null);
    setUnavailable(false);

    try {
      const catRes = await fetchArchiveCatalog({ signal: controller.signal });
      if (controller.signal.aborted) return;

      if (!catRes.ok) {
        if (catRes.unavailable) {
          setUnavailable(true);
        } else {
          setGlobalError(catRes.error.message);
        }
        setCatalog(null);
        setJobs([]);
        setCoverageItems([]);
        return;
      }

      setCatalog(catRes.data);

      const [jobsRes, covRes] = await Promise.all([
        fetchArchiveJobs({ limit: 25 }, { signal: controller.signal }),
        fetchArchiveCoverage({ point: pointId }, { signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;

      if (jobsRes.ok) setJobs(jobsRes.data.items);
      if (covRes.ok) setCoverageItems(covRes.data.items);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [pointId]);

  useEffect(() => {
    void loadOverview();
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [loadOverview]);

  useEffect(() => {
    setSelectedPoints([pointId]);
  }, [pointId]);

  const handleTogglePoint = (id: PointId) => {
    setPreview(null);
    setSelectedPoints((prev) => {
      if (prev.includes(id)) {
        return prev.length > 1 ? prev.filter((p) => p !== id) : prev;
      }
      return [...prev, id];
    });
  };

  const handlePreview = async () => {
    setImporting(true);
    setImportFeedback(null);
    setGlobalError(null);
    try {
      const res = await previewArchivePlan({
        profile,
        points: selectedPoints,
        startDate: startDate || undefined,
        endDate: endDate || undefined,
        runInitAtUtc: profile === 'rodadas' && runInitAtUtc ? runInitAtUtc : undefined,
      });
      if (!res.ok) {
        setGlobalError(res.error.message);
        setPreview(null);
      } else {
        setPreview(res.data);
      }
    } finally {
      setImporting(false);
    }
  };

  const handleCreateJob = async () => {
    setImporting(true);
    setImportFeedback(null);
    setGlobalError(null);
    try {
      const res = await createArchiveJob({
        profile,
        points: selectedPoints,
        startDate: startDate || undefined,
        endDate: endDate || undefined,
        runInitAtUtc: profile === 'rodadas' && runInitAtUtc ? runInitAtUtc : undefined,
        idempotencyKey: preview ? preview.planSignature : undefined,
      });
      if (!res.ok) {
        setGlobalError(res.error.message);
        return;
      }
      setImportFeedback(
        res.data.created
          ? `Importação ${res.data.job.id} criada na fila. Execute "python -m buri_tempo archive worker --until-idle" para processar.`
          : `Importação existente reutilizada (${res.data.job.id}).`,
      );
      setSubTab('jobs');
      const jobsRes = await fetchArchiveJobs({ limit: 25 });
      if (jobsRes.ok) setJobs(jobsRes.data.items);
    } finally {
      setImporting(false);
    }
  };

  const handleJobAction = async (jobId: string, action: 'pause' | 'resume' | 'cancel') => {
    setGlobalError(null);
    const res =
      action === 'pause'
        ? await pauseArchiveJob(jobId)
        : action === 'resume'
          ? await resumeArchiveJob(jobId)
          : await cancelArchiveJob(jobId);
    if (!res.ok) {
      setGlobalError(res.error.message);
      return;
    }
    setJobs((prev) => prev.map((j) => (j.id === jobId ? res.data.job : j)));
  };

  const handleLoadSeries = async () => {
    setSeriesLoading(true);
    setSeriesError(null);
    try {
      const res = await fetchArchiveSeries({
        point: pointId,
        source: exploreSource,
        model: exploreModel,
        variable: exploreVariable,
        from: exploreFrom || undefined,
        to: exploreTo || undefined,
        limit: 168,
      });
      if (!res.ok) {
        setSeriesError(res.error.message);
        setSeriesRes(null);
      } else {
        setSeriesRes(res.data);
      }
    } finally {
      setSeriesLoading(false);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    setExportFeedback(null);
    setGlobalError(null);
    try {
      const res = await downloadArchiveExport({
        format: exportFormat,
        jobId: exportJobId.trim() || undefined,
        point: exportJobId.trim() ? undefined : pointId,
        source: exportJobId.trim() ? undefined : exploreSource,
        model: exportJobId.trim() ? undefined : exploreModel,
        variable: exportJobId.trim() ? undefined : exploreVariable,
        from: exportJobId.trim() ? undefined : exploreFrom || undefined,
        to: exportJobId.trim() ? undefined : exploreTo || undefined,
      });
      if (!res.ok) {
        setGlobalError(res.error.message);
      } else {
        setExportFeedback(`Arquivo ${res.data.filename} baixado com sucesso.`);
      }
    } finally {
      setExporting(false);
    }
  };

  // Gráfico SVG sem interpolar lacunas
  const chartModel = useMemo(() => {
    const items = seriesRes?.items ?? [];
    const values = items
      .map((i) => i.value)
      .filter((v): v is number => v !== null && Number.isFinite(v));
    if (items.length === 0 || values.length === 0) return null;

    const svgW = Math.max(720, items.length * 10 + 96);
    const svgH = 230;
    const padL = 52;
    const padR = 24;
    const padT = 20;
    const padB = 38;
    const plotW = svgW - padL - padR;
    const plotH = svgH - padT - padB;
    const minVal = Math.min(...values);
    const maxVal = Math.max(...values);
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
      padB,
      plotH,
      lo,
      hi,
      items,
      xFor,
      yFor,
      segments: buildGapAwareSegments(items, xFor, yFor),
    };
  }, [seriesRes]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <section className="surface-card" aria-labelledby="heading-arquivo-meteorologico">
        <div className="section-header">
          <div className="section-title-group">
            <span className="section-eyebrow">Etapa 03 · Séries retrospectivas e reanálise</span>
            <h1 id="heading-arquivo-meteorologico" className="section-title">
              <Archive
                size={20}
                aria-hidden="true"
                style={{ display: 'inline', verticalAlign: '-3px', marginRight: 7 }}
              />
              Arquivo meteorológico
            </h1>
            <p className="section-subtitle">
              Importação em chunks, acompanhamento de jobs, cobertura e exploração de séries
              retrospectivas — separadas do histórico publicado (<code>prospective_live</code>).
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <div className="segmented" role="group" aria-label="Ponto do arquivo">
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
              onClick={() => void loadOverview()}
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

        {/* Fallback gracioso quando a API local estiver desligada */}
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
              <span>API local indisponível — arquivo meteorológico requer backend local</span>
            </div>
            <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
              A previsão principal continua operando normalmente no navegador. Para importar e
              explorar séries históricas, inicie o servidor local:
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
              aria-label="Subseções do arquivo meteorológico"
              style={{ marginBottom: 'var(--space-4)' }}
            >
              {(
                [
                  { id: 'import', label: 'Importar' },
                  { id: 'jobs', label: `Acompanhar (${jobs.length})` },
                  { id: 'coverage', label: 'Cobertura' },
                  { id: 'explore', label: 'Explorar' },
                  { id: 'export', label: 'Exportar' },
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

            {importFeedback && (
              <div className="status-banner status-banner-ok" role="status" style={{ marginBottom: '1rem' }}>
                <div className="status-banner-content">
                  <CheckCircle2 size={18} aria-hidden="true" />
                  <span>{importFeedback}</span>
                </div>
              </div>
            )}

            {/* 1. IMPORTAR */}
            {subTab === 'import' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                    gap: 'var(--space-3)',
                  }}
                >
                  <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: '0.84rem', fontWeight: 600 }}>
                    Perfil de importação
                    <select
                      value={profile}
                      onChange={(e) => {
                        setProfile(e.target.value as ArchiveProfileId);
                        setPreview(null);
                      }}
                      style={{
                        minHeight: 40,
                        padding: '0 0.7rem',
                        borderRadius: 'var(--radius-sm)',
                        border: '1px solid var(--border-subtle)',
                        background: 'var(--surface-solid)',
                      }}
                    >
                      {(catalog?.profiles ?? Object.keys(PROFILE_LABELS).map((id) => ({ id: id as ArchiveProfileId, label: PROFILE_LABELS[id as ArchiveProfileId], description: '', nominalRequests: 0 }))).map(
                        (p) => (
                          <option key={p.id} value={p.id}>
                            {p.label}
                          </option>
                        ),
                      )}
                    </select>
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: '0.84rem', fontWeight: 600 }}>
                    Data inicial (opcional)
                    <input
                      type="date"
                      value={startDate}
                      onChange={(e) => {
                        setStartDate(e.target.value);
                        setPreview(null);
                      }}
                      style={{
                        minHeight: 40,
                        padding: '0 0.7rem',
                        borderRadius: 'var(--radius-sm)',
                        border: '1px solid var(--border-subtle)',
                        background: 'var(--surface-solid)',
                      }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: '0.84rem', fontWeight: 600 }}>
                    Data final (opcional)
                    <input
                      type="date"
                      value={endDate}
                      onChange={(e) => {
                        setEndDate(e.target.value);
                        setPreview(null);
                      }}
                      style={{
                        minHeight: 40,
                        padding: '0 0.7rem',
                        borderRadius: 'var(--radius-sm)',
                        border: '1px solid var(--border-subtle)',
                        background: 'var(--surface-solid)',
                      }}
                    />
                  </label>

                  {profile === 'rodadas' && (
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: '0.84rem', fontWeight: 600 }}>
                      Rodada UTC (AAAA-MM-DDTHH:MM)
                      <input
                        type="text"
                        placeholder="2026-06-01T00:00"
                        value={runInitAtUtc}
                        onChange={(e) => {
                          setRunInitAtUtc(e.target.value);
                          setPreview(null);
                        }}
                        style={{
                          minHeight: 40,
                          padding: '0 0.7rem',
                          borderRadius: 'var(--radius-sm)',
                          border: '1px solid var(--border-subtle)',
                          background: 'var(--surface-solid)',
                        }}
                      />
                    </label>
                  )}
                </div>

                <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '1rem' }}>
                  <span style={{ fontSize: '0.84rem', fontWeight: 600, color: 'var(--text-secondary)' }}>
                    Pontos:
                  </span>
                  {POINT_LIST.map((p) => (
                    <label key={p.id} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: '0.86rem', cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        checked={selectedPoints.includes(p.id)}
                        onChange={() => handleTogglePoint(p.id)}
                      />
                      {p.name}
                    </label>
                  ))}
                </div>

                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem' }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => void handlePreview()}
                    disabled={importing}
                  >
                    Prévia do plano
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void handleCreateJob()}
                    disabled={importing}
                  >
                    <UploadCloud size={15} aria-hidden="true" />
                    Criar importação
                  </button>
                </div>

                {preview && (
                  <div
                    style={{
                      padding: '1rem 1.15rem',
                      borderRadius: 'var(--radius-lg)',
                      border: '1px solid var(--border-subtle)',
                      background: 'var(--surface-subtle)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '0.65rem',
                    }}
                  >
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.65rem' }} className="tabular">
                      <span className="badge badge-info">Chunks: {preview.totalChunks}</span>
                      <span className="badge badge-neutral">Pendentes: {preview.pendingChunks}</span>
                      <span className="badge badge-ok">Reutilizados: {preview.reusedChunks}</span>
                      <span className="badge badge-neutral">
                        Requisições estimadas: {preview.estimatedRequests}
                      </span>
                      <span className="badge badge-neutral">
                        Cota livre (arquivo): {preview.budget.availableForArchive}
                      </span>
                    </div>
                    {preview.warnings.length > 0 && (
                      <ul style={{ margin: 0, paddingLeft: '1.2rem', fontSize: '0.82rem', color: 'var(--status-warn-text)' }}>
                        {preview.warnings.map((w, i) => (
                          <li key={i}>{w}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* 2. ACOMPANHAR */}
            {subTab === 'jobs' && (
              <div>
                {jobs.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhuma importação registrada ainda. Crie um plano na aba <strong>Importar</strong>.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Jobs de importação histórica">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">ID / Perfil</th>
                          <th scope="col">Status</th>
                          <th scope="col">Progresso</th>
                          <th scope="col" className="num-cell">Válidos / Nulos / Inv.</th>
                          <th scope="col">Criado em</th>
                          <th scope="col">Ações</th>
                        </tr>
                      </thead>
                      <tbody>
                        {jobs.map((job) => {
                          const meta = jobStatusMeta(job.status);
                          const pct =
                            job.progress.totalChunks > 0
                              ? Math.round((job.progress.completedChunks / job.progress.totalChunks) * 100)
                              : 0;
                          const canPause = job.status === 'running' || job.status === 'queued';
                          const canResume = job.status === 'paused' || job.status === 'waiting_quota';
                          const canCancel =
                            job.status !== 'completed' &&
                            job.status !== 'cancelled' &&
                            job.status !== 'failed';
                          return (
                            <tr key={job.id}>
                              <th scope="row" className="sticky-col">
                                <div style={{ fontWeight: 700, fontSize: '0.82rem' }}>{job.id}</div>
                                <div style={{ fontSize: '0.74rem', color: 'var(--text-subtle)', fontWeight: 400 }}>
                                  {PROFILE_LABELS[job.profile] ?? job.profile}
                                </div>
                              </th>
                              <td>
                                <span className={`badge ${meta.badgeClass}`}>{meta.label}</span>
                              </td>
                              <td style={{ minWidth: 140 }}>
                                <div className="tabular" style={{ fontSize: '0.78rem' }}>
                                  {job.progress.completedChunks}/{job.progress.totalChunks} chunks ({pct}%)
                                </div>
                                <div className="spread-track" aria-hidden="true">
                                  <div
                                    className="spread-range"
                                    style={{ left: 0, width: `${pct}%`, background: 'var(--teal-600)' }}
                                  />
                                </div>
                              </td>
                              <td className="num-cell tabular">
                                {job.progress.validValues} / {job.progress.nullValues} /{' '}
                                {job.progress.invalidValues}
                              </td>
                              <td className="tabular" style={{ fontSize: '0.78rem' }}>
                                {formatLocalDateTime(job.createdAtUtc)}
                              </td>
                              <td>
                                <div style={{ display: 'inline-flex', gap: '0.35rem' }}>
                                  {canPause && (
                                    <button
                                      type="button"
                                      className="btn btn-sm"
                                      onClick={() => void handleJobAction(job.id, 'pause')}
                                      aria-label={`Pausar job ${job.id}`}
                                    >
                                      <Pause size={13} aria-hidden="true" />
                                    </button>
                                  )}
                                  {canResume && (
                                    <button
                                      type="button"
                                      className="btn btn-sm"
                                      onClick={() => void handleJobAction(job.id, 'resume')}
                                      aria-label={`Retomar job ${job.id}`}
                                    >
                                      <Play size={13} aria-hidden="true" />
                                    </button>
                                  )}
                                  {canCancel && (
                                    <button
                                      type="button"
                                      className="btn btn-sm"
                                      onClick={() => void handleJobAction(job.id, 'cancel')}
                                      aria-label={`Cancelar job ${job.id}`}
                                    >
                                      <Square size={13} aria-hidden="true" />
                                    </button>
                                  )}
                                </div>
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

            {/* 3. COBERTURA */}
            {subTab === 'coverage' && (
              <div>
                {coverageItems.length === 0 ? (
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    Nenhuma série importada para calcular cobertura neste ponto ainda.
                  </p>
                ) : (
                  <div className="table-scroll" role="region" aria-label="Cobertura por série histórica">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">Origem / Modelo</th>
                          <th scope="col">Variável</th>
                          <th scope="col">Status</th>
                          <th scope="col" className="num-cell">Válidos / Esperados</th>
                          <th scope="col" className="num-cell">Cobertura</th>
                          <th scope="col" className="num-cell">Lacunas</th>
                        </tr>
                      </thead>
                      <tbody>
                        {coverageItems.map((cov) => {
                          const meta = coverageBadge(cov.statusLabel);
                          return (
                            <tr key={cov.seriesId}>
                              <th scope="row" className="sticky-col">
                                <div>{SOURCE_LABELS[cov.source] ?? cov.source}</div>
                                <div style={{ fontSize: '0.73rem', color: 'var(--text-subtle)', fontWeight: 400 }}>
                                  {cov.model}
                                  {cov.nominalLeadHours !== null ? ` · +${cov.nominalLeadHours}h` : ''}
                                  {cov.sameCellWarning ? ' · mesma célula' : ''}
                                </div>
                              </th>
                              <td>{cov.variable}</td>
                              <td>
                                <span className={`badge ${meta.badgeClass}`}>{meta.label}</span>
                              </td>
                              <td className="num-cell tabular">
                                {cov.validUniqueHours} / {cov.expectedHours}
                              </td>
                              <td className="num-cell tabular" style={{ fontWeight: 700 }}>
                                {cov.coveragePct !== null ? `${formatNumber(cov.coveragePct, 2)}%` : '—'}
                              </td>
                              <td className="num-cell tabular">{cov.gaps.length}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* 4. EXPLORAR */}
            {subTab === 'explore' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
                    gap: 'var(--space-3)',
                    alignItems: 'end',
                  }}
                >
                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Origem
                    <select
                      value={exploreSource}
                      onChange={(e) => setExploreSource(e.target.value as ArchiveSourceId)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    >
                      {(Object.keys(SOURCE_LABELS) as ArchiveSourceId[]).map((s) => (
                        <option key={s} value={s}>
                          {SOURCE_LABELS[s]}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Modelo
                    <input
                      type="text"
                      value={exploreModel}
                      onChange={(e) => setExploreModel(e.target.value)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Variável
                    <input
                      type="text"
                      value={exploreVariable}
                      onChange={(e) => setExploreVariable(e.target.value)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Início
                    <input
                      type="date"
                      value={exploreFrom}
                      onChange={(e) => setExploreFrom(e.target.value)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Fim
                    <input
                      type="date"
                      value={exploreTo}
                      onChange={(e) => setExploreTo(e.target.value)}
                      style={{ minHeight: 38, padding: '0 0.6rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)', background: 'var(--surface-solid)' }}
                    />
                  </label>

                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ minHeight: 38 }}
                    onClick={() => void handleLoadSeries()}
                    disabled={seriesLoading}
                  >
                    <LineChart size={15} aria-hidden="true" />
                    {seriesLoading ? 'Carregando...' : 'Consultar série'}
                  </button>
                </div>

                <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '0.5rem' }}>
                  <div className="segmented" role="group" aria-label="Fuso horário da série">
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={exploreTz === 'America/Sao_Paulo'}
                      onClick={() => setExploreTz('America/Sao_Paulo')}
                    >
                      Buri (SP)
                    </button>
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={exploreTz === 'UTC'}
                      onClick={() => setExploreTz('UTC')}
                    >
                      UTC
                    </button>
                  </div>

                  <div className="segmented" role="group" aria-label="Visualização da série">
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={exploreView === 'chart'}
                      onClick={() => setExploreView('chart')}
                    >
                      <BarChart3 size={14} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-2px', marginRight: 4 }} />
                      Gráfico
                    </button>
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={exploreView === 'table'}
                      onClick={() => setExploreView('table')}
                    >
                      <Table2 size={14} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-2px', marginRight: 4 }} />
                      Tabela
                    </button>
                  </div>
                </div>

                {seriesError && (
                  <div className="status-banner status-banner-warn" role="status">
                    <div className="status-banner-content">
                      <AlertTriangle size={16} aria-hidden="true" />
                      <span>{seriesError}</span>
                    </div>
                  </div>
                )}

                {seriesRes && exploreView === 'chart' && chartModel && (
                  <div className="chart-scroll">
                    <svg
                      className="chart-svg"
                      viewBox={`0 0 ${chartModel.svgW} ${chartModel.svgH}`}
                      role="img"
                      aria-label={`Série histórica de ${seriesRes.series.variable} (${seriesRes.series.model}) sem interpolação de lacunas`}
                    >
                      {[0, 0.5, 1].map((t) => {
                        const y = chartModel.padT + chartModel.plotH * (1 - t);
                        const val = chartModel.lo + (chartModel.hi - chartModel.lo) * t;
                        return (
                          <g key={t}>
                            <line
                              x1={chartModel.padL}
                              x2={chartModel.svgW - chartModel.padR}
                              y1={y}
                              y2={y}
                              stroke="#e2e8f0"
                              strokeDasharray={t === 0 ? undefined : '3 4'}
                            />
                            <text
                              x={chartModel.padL - 8}
                              y={y + 4}
                              textAnchor="end"
                              fontSize="11"
                              fill="#475569"
                            >
                              {formatNumber(val, 1)}
                            </text>
                          </g>
                        );
                      })}
                      {chartModel.segments.map((pts, i) => (
                        <polyline
                          key={i}
                          fill="none"
                          stroke="#0b2545"
                          strokeWidth="2.2"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          points={pts}
                        />
                      ))}
                      {chartModel.items.map((pt, i) => {
                        if (pt.value === null || !Number.isFinite(pt.value)) return null;
                        return (
                          <circle
                            key={pt.validAtUtc}
                            cx={chartModel.xFor(i)}
                            cy={chartModel.yFor(pt.value)}
                            r={2.1}
                            fill="#0d9488"
                          />
                        );
                      })}
                    </svg>
                    <div className="chart-focus-hint tabular">
                      <span>
                        <strong>{seriesRes.series.variable}</strong> ({seriesRes.series.model}) ·{' '}
                        {seriesRes.series.unit} · {seriesRes.items.length} pontos exibidos
                      </span>
                      <span>Lacunas não são ligadas por linha.</span>
                    </div>
                  </div>
                )}

                {seriesRes && exploreView === 'table' && (
                  <div className="table-scroll" role="region" aria-label="Tabela da série histórica">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th className="sticky-col" scope="col">
                            Instante ({exploreTz === 'UTC' ? 'UTC' : 'Buri'})
                          </th>
                          <th scope="col" className="num-cell">
                            Valor ({seriesRes.series.unit})
                          </th>
                          <th scope="col">Qualidade</th>
                          <th scope="col" className="num-cell">Revisão</th>
                        </tr>
                      </thead>
                      <tbody>
                        {seriesRes.items.map((pt) => (
                          <tr key={pt.validAtUtc}>
                            <th scope="row" className="sticky-col tabular">
                              {formatTs(pt.validAtUtc, exploreTz)}
                            </th>
                            <td className="num-cell tabular">
                              {pt.value !== null ? formatNumber(pt.value, 2) : '—'}
                            </td>
                            <td>{pt.quality}</td>
                            <td className="num-cell tabular">{pt.revision}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* 5. EXPORTAR */}
            {subTab === 'export' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                  Exporte séries retrospectivas em formato longo CSV (UTF-8, protegido contra
                  formula injection) ou JSON versionado.
                </p>

                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 'var(--space-3)', alignItems: 'end' }}>
                  <div className="segmented" role="group" aria-label="Formato de exportação">
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={exportFormat === 'csv'}
                      onClick={() => setExportFormat('csv')}
                    >
                      CSV longo (UTF-8)
                    </button>
                    <button
                      type="button"
                      className="segmented-btn"
                      aria-pressed={exportFormat === 'json'}
                      onClick={() => setExportFormat('json')}
                    >
                      JSON versionado
                    </button>
                  </div>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: '0.8rem', fontWeight: 600 }}>
                    Filtrar por Job ID (opcional)
                    <input
                      type="text"
                      placeholder="Ex.: job_..."
                      value={exportJobId}
                      onChange={(e) => setExportJobId(e.target.value)}
                      style={{
                        minHeight: 38,
                        padding: '0 0.7rem',
                        borderRadius: 'var(--radius-sm)',
                        border: '1px solid var(--border-subtle)',
                        background: 'var(--surface-solid)',
                      }}
                    />
                  </label>

                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void handleExport()}
                    disabled={exporting}
                  >
                    <Download size={15} aria-hidden="true" />
                    {exporting ? 'Gerando...' : 'Baixar exportação'}
                  </button>
                </div>

                {exportFeedback && (
                  <div className="status-banner status-banner-ok" role="status">
                    <div className="status-banner-content">
                      <CheckCircle2 size={16} aria-hidden="true" />
                      <span>{exportFeedback}</span>
                    </div>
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
