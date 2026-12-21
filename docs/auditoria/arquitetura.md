# Auditoria de Arquitetura — Buri Tempo (Etapas 01–10)

Data da auditoria: `2026-12-21`

## 1. Visão Geral das Camadas

O **Buri Tempo** foi construído em arquitetura local, gratuita e sem dependência obrigatória de nuvem ou GPU, organizada em três camadas principais:

| Camada | Stack | Responsabilidade |
|---|---|---|
| **Frontend / PWA** | React, TypeScript estrito, Vite, `vite-plugin-pwa` (Workbox), IndexedDB, Vitest | Interface em `pt-BR`, fuso `America/Sao_Paulo`, comparação de 4 modelos + `auto`, cache offline controlado via IndexedDB (`runtimeCaching: []` no SW) e integração via proxy dev `/api` → `http://127.0.0.1:8000` |
| **Backend / CLI** | Python 3.13 (biblioteca padrão `stdlib`, zero `pickle`) | Coletor Open-Meteo, API HTTP local `ThreadingHTTPServer` em `127.0.0.1:8000`, fila histórica, importação segura de estações, motor de verificação, IA local em CPU, nowcasting, avisos `dry_run`, tendências climáticas e auditoria |
| **Persistência** | SQLite em modo **WAL** (`foreign_keys=ON`, `busy_timeout=10000`, `synchronous=NORMAL`) | Migrações aditivas e idempotentes `v1` a `v8` em `data/buri_tempo.db`, com `payloads` comprimidos em gzip e deduplicados por `SHA-256` |

> **Separação de domínios:** `prospective_live` (coleta horária operacional), `archive_*` (arquivo histórico retrospectivo), `observations` (medições de superfície), `verification_*` (avaliação de acurácia), `ml_*` (experimentos e modelos locais), `remote_*` (radar/satélite), `alert_*` (avisos `dry_run`) e `climate_*` (tendências sazonais) permanecem em tabelas estritamente isoladas.

## 2. Mapa das 9 Abas da PWA (`src/App.tsx`)

Todas as abas usam padrão WAI-ARIA `role="tablist"` / `role="tab"` / `aria-selected` (sem `aria-pressed`), com zero menus inativos de etapas futuras:

| # | Aba | Componente | Cliente (`src/providers/localApi/`) | Modo sem backend |
|---|---|---|---|---|
| 1 | **Previsão atual** | `HeroSummary`, `DailyStrip`, `HourlyTimeline`, `ModelComparison`, `SourcesAndMethod` | Open-Meteo direto / IndexedDB (`src/providers/openMeteo/`) | Totalmente operacional |
| 2 | **Histórico e coletor** | `src/features/sources/HistoryAndCollector.tsx` | `client.ts` | Fallback gracioso (`unavailable: true`) |
| 3 | **Arquivo meteorológico** | `src/features/archive/ArchiveExplorer.tsx` | `archive.ts` | Fallback gracioso (`unavailable: true`) |
| 4 | **Estações** | `src/features/stations/StationsPanel.tsx` | `stations.ts` | Fallback gracioso (`unavailable: true`) |
| 5 | **Precisão** | `src/features/verification/VerificationPanel.tsx` | `verification.ts` | Fallback gracioso (`unavailable: true`) |
| 6 | **IA Local** | `src/features/ml/MlPanel.tsx` | `ml.ts` | Fallback gracioso (`unavailable: true`) |
| 7 | **Radar e Satélite** | `src/features/remote/RemotePanel.tsx` | `remote.ts` | Fallback gracioso (`unavailable: true`) |
| 8 | **Avisos** | `src/features/alerts/AlertsPanel.tsx` | `alerts.ts` | Fallback gracioso (`unavailable: true`) |
| 9 | **Clima** | `src/features/climate/ClimatePanel.tsx` | `climate.ts` | Fallback gracioso (`unavailable: true`) |

## 3. Migrações SQLite WAL (`v1`–`v8`)

Todas as migrações em `src/buri_tempo/migrations.py` são aditivas e idempotentes:

| Versão | Etapa | Entidades principais |
|---|---|---|
| **v1** | 02 | `points`, `cycles`, `attempts`, `payloads`, `snapshots`, `forecast_hours`, `publications`, `scheduler_state`, `gaps`, `budget_events` |
| **v2** | 03 | `archive_capabilities`, `import_jobs`, `import_chunks`, `archive_series`, `archive_values`, `archive_coverage` |
| **v3** | 04 | `station_sources`, `stations`, `station_versions`, `station_sensors`, `station_links`, `point_station_links`, `station_imports`, `observations`, `observation_revisions`, `observation_flags`, `observation_coverage` |
| **v4** | 05 | `verification_runs`, `verification_pairs`, `verification_metrics` |
| **v5** | 06 | `ml_experiments`, `ml_models`, `ml_evaluations`, `ml_deployments`, `ml_predictions`, `ml_monitoring_events` |
| **v6** | 07 | `remote_sources`, `remote_frames`, `remote_grids`, `remote_samples`, `motion_runs`, `nowcast_outputs`, `nowcast_scores` |
| **v7** | 08 | `alert_rules`, `alert_events`, `alert_deliveries`, `alert_preferences`, `push_subscriptions` |
| **v8** | 09 | `climate_sources`, `climate_runs`, `climate_outlooks`, `climate_bulletins` |

## 4. Endpoints da API Local (`/api/v1`)

Princípio invariante: **nenhuma rota `GET` dispara chamadas externas**. Rotas `POST` validam `Origin` local explícito, retornando `403` para origem não autorizada, `422` para parâmetros inválidos e `409` para conflitos de estado.

- **Etapa 02 (Coleta e histórico):** `GET /health`, `/points`, `/forecast/latest` (`/forecast`), `/forecast/as-of`, `/history`, `/publications/{id}`, `/publications/{id}/export`, `/revisions`, `/collector/status` (`/collector`).
- **Etapa 03 (Arquivo histórico):** `GET /archive/{catalog,jobs,jobs/{id},coverage,series,summary,export}`, `POST /archive/{plans/preview,jobs,jobs/{id}/pause,jobs/{id}/resume,jobs/{id}/cancel}`.
- **Etapa 04 (Estações):** `GET /stations/sources`, `/stations`, `/stations/{id}`, `/station-imports`, `/station-imports/{id}`, `/observations/{latest,series,coverage,compatibility}`, `POST /station-imports/preview`, `/station-imports`.
- **Etapa 05 (Verificação):** `POST /verification/runs`, `GET /verification/{runs,runs/{id},metrics,pairs,ranking,export}`.
- **Etapa 06 (IA Local):** `GET /ml/{readiness,experiments,experiments/{id},models,models/{id},predictions,monitoring}`, `POST /ml/{experiments,models/{id}/shadow,models/{id}/activate,deployments/{id}/rollback}`.
- **Etapa 07 (Radar e satélite):** `GET /remote/{sources,status,frames,sample,timeline,nowcasts,arrival,verification}`.
- **Etapa 08 (Avisos e Push `dry_run`):** `GET /alerts`, `/alert-rules`, `/alert-preferences`, `/push/status`, `/push/subscriptions`; `POST /alerts/evaluate`, `/alert-preferences`, `/push/subscriptions`.
- **Etapa 09 (Clima):** `GET /climate/{sources,status,outlooks,baseline,verification,bulletins}`.

## 5. Princípios de Segurança e Privacidade

- **Local por padrão:** API ligada em `127.0.0.1:8000` com CORS restrito a origens locais explicitamente listadas.
- **Erros sanitizados:** respostas de erro seguem `{ "error": { "code", "message" } }` sem vazar stack traces ou caminhos do sistema.
- **Web Push seguro:** `ALERT_TRANSPORT="dry_run"` e `PUSH_ENABLED=false` fixos por padrão (`src/buri_tempo/alerts.py`), sem chaves privadas no repositório e com endpoints mascarados por `SHA-256` (`mask_endpoint`).
- **IA segura:** zero `pickle`; artefatos exclusivamente em JSON com verificação `SHA-256` antes de cada inferência, ativação bloqueada sem `authorized: true` e suspensão automática após 3 falhas técnicas consecutivas.
- **Arquivos/CSV seguros:** sanitização contra formula injection em exportações CSV e proteção contra path traversal (`Path.is_relative_to`), symlinks, macros, executáveis, zip-bomb e HTML disfarçado de `.zip` na importação de estações.
