# Changelog — Buri Tempo

Todas as entregas seguem o roteiro oficial de 10 etapas (sem serviços pagos, sem `pickle`, sem envio real de Web Push e com preservação de dados públicos/auditáveis).

## Não lançado — Avisos automáticos, operação contínua e diário de chuva
- **Avisos automáticos:** cada coleta avalia as regras e mostra os avisos novos em uma notificação do Windows (`operations.py`). O envio fica registrado em `alert_deliveries` (canal `windows`).
- **Silêncio noturno:** um aviso retido à noite é entregue quando o silêncio termina, mesmo que a hora prevista seja a mesma (antes era descartado como repetido).
- **Backup diário:** feito após a primeira coleta do dia em `data/backups/diario`, com os 7 mais recentes mantidos. `backup --daily` passa a evitar de fato duas cópias no mesmo dia.
- **API local:** a tarefa tenta iniciá-la a cada 5 minutos, roda sem janela e também na bateria. Duas instâncias não dividem mais a mesma porta.
- **Diário de chuva:** nova aba para anotar a leitura das 7h e comparar com o total de 24 h previsto por cada modelo antes do período. O melhor modelo só é apontado a partir de 20 dias comparados (`rain_diary.py`, `/api/v1/rain-diary`, sem migração).
- **Gravação:** variáveis da previsão eram salvas em colunas trocadas (de `pressure_msl` a `cape`, e a probabilidade de chuva). O ciclo de 21/12/2026, único gravado antes da correção, foi reconstruído a partir dos payloads originais.
- **Precisão e IA:** previsões emitidas depois do período observado e totais diários não entram mais nos pares; `leadHours` passa a valer para `prospective_live`; variável desconhecida é recusada.
- **Avisos:** apenas horários futuros de publicações com até 6 h, com intervalo mínimo entre repetições.
- **Exportação da Precisão:** inclui todos os pares (antes parava em 500).

## `v0.10.0` — Etapa 10: Auditoria final e operação
- Módulo `src/buri_tempo/audit.py` e CLI `python -m buri_tempo audit {doctor|inventory|restore-check}`.
- Teste integrado de ponta a ponta `tests/backend/test_etapa_10_integracao.py` (corte `as-of` `09:00` Buri, Brier `0,09`, revisão `0,2 → 0,5 mm`, ausência `83,33%`, isolamento Sede/Aracaçu).
- Guia `COMANDOS_BURI_TEMPO.txt`, `CHANGELOG.md`, manuais em `docs/operacao/` e relatórios de auditoria em `docs/auditoria/`.

## `v0.9.0` — Etapa 09: Tendências climáticas
- Migração aditiva **v8** (`climate_sources`, `climate_runs`, `climate_outlooks`, `climate_bulletins`).
- Módulo `src/buri_tempo/climate.py` (tercis normalizados a 100% pelos maiores restos, regra editorial `Sem tendência predominante`, `RPS`/`RPSS`, boletim determinístico `climate_bulletin`).
- API `/api/v1/climate/*`, CLI `climate`, cliente `src/providers/localApi/climate.ts` e 9ª aba **Clima** (`ClimatePanel.tsx`).

## `v0.8.0` — Etapa 08: Central de avisos e Web Push (`dry_run`)
- Migração aditiva **v7** (`alert_rules`, `alert_events`, `alert_deliveries`, `alert_preferences`, `push_subscriptions`).
- Módulo `src/buri_tempo/alerts.py` com `ALERT_TRANSPORT="dry_run"` e `PUSH_ENABLED=false`, deduplicação, horário de silêncio (`America/Sao_Paulo`) e mascaramento de endpoints push.
- API `/api/v1/{alerts,alert-rules,alert-preferences,push/*}`, CLI `alerts`, cliente `src/providers/localApi/alerts.ts` e 8ª aba **Avisos** (`AlertsPanel.tsx`).

## `v0.7.0` — Etapa 07: Radar, satélite e nowcasting 0–120 min
- Migração aditiva **v6** (`remote_sources`, `remote_frames`, `remote_grids`, `remote_samples`, `motion_runs`, `nowcast_outputs`, `nowcast_scores`).
- Módulo `src/buri_tempo/remote.py` (sem bordas periódicas, sem conversão dBZ→mm/h automática, IR ≠ chuva no solo, projeções `persistence`/`translation`/`local_blocks` e métricas `POD`/`FAR`/`CSI`/`MAE`/`FSS`).
- API `/api/v1/remote/*`, CLI `remote`, cliente `src/providers/localApi/remote.ts` e 7ª aba **Radar e Satélite** (`RemotePanel.tsx`).

## `v0.6.0` — Etapa 06: IA meteorológica local em CPU
- Migração aditiva **v5** (`ml_experiments`, `ml_models`, `ml_evaluations`, `ml_deployments`, `ml_predictions`, `ml_monitoring_events`).
- Solvers em Python puro (Ridge residual, blend convexo, regressão logística L2), artefatos JSON com SHA-256 (zero `pickle`), bootstrap pareado em blocos (IC 95%), portão de ganho ≥ 2%, ativação somente autorizada e suspensão automática após 3 falhas consecutivas.
- API `/api/v1/ml/*`, CLI `ml`, cliente `src/providers/localApi/ml.ts` e 6ª aba **IA Local** (`MlPanel.tsx`).

## `v0.5.0` — Etapa 05: Avaliação da precisão das previsões
- Migração aditiva **v4** (`verification_runs`, `verification_pairs`, `verification_metrics`).
- Métricas `MAE`, `RMSE`, viés (`previsto - observado`), `P90`, `Brier` (escala explícita `0–1`, corrigido caso `1%`), contingência `H/F/M/C`, `POD`/`FAR`/`CSI` e guarda honesta `amostra_insuficiente`.
- API `/api/v1/verification/*`, CLI `verify`, cliente `src/providers/localApi/verification.ts` e 5ª aba **Precisão** (`VerificationPanel.tsx`).

## `v0.4.0` — Etapa 04: Estações meteorológicas e pluviômetros
- Migração aditiva **v3** (fontes oficiais + seed SP Águas `E5-051`, `E5-005`, `E5-074`, `E5-022` mantidas separadas).
- Importação segura (anti path traversal, executáveis, macros, zip-bomb, HTML disfarçado), Haversine WGS84, revisões imutáveis e matriz de compatibilidade temporal/física.
- API `/api/v1/{stations*,station-imports*,observations*}`, CLI `stations`, cliente `src/providers/localApi/stations.ts` e 4ª aba **Estações** (`StationsPanel.tsx`).

## `v0.3.0` — Etapa 03: Arquivo meteorológico histórico
- Migração aditiva **v2** (fila de chunks com lease, chaves canônicas não-nulas, reutilização de `payloads` gzip/SHA-256).
- Perfis `piloto`, `base-climatica`, `previsoes`, `rodadas` com reserva de cota para o coletor ao vivo.
- API `/api/v1/archive/*`, CLI `archive`, cliente `src/providers/localApi/archive.ts` e 3ª aba **Arquivo meteorológico** (`ArchiveExplorer.tsx`).

## `v0.2.0` — Etapa 02: Backend local SQLite WAL e coletor Open-Meteo
- Backend Python stdlib (`src/buri_tempo/`) com banco SQLite WAL, `payloads` SHA-256/gzip, publicações imutáveis (`prospective_live`), revisões, lease com relógio injetável e backup/restore consistentes.
- API local `/api/v1/*` estritamente leitura nos `GET`s (com `is_relative_to` para arquivos estáticos) e proxy `/api` no Vite.
- Cliente `src/providers/localApi/` com fallback gracioso e 2ª aba **Histórico e coletor** (`HistoryAndCollector.tsx`).

## `v0.1.0` — Etapa 01: PWA e comparação de previsões
- Scaffold React 18 + TypeScript estrito + Vite 6 + `vite-plugin-pwa` (Workbox sem cache genérico da API) + Vitest.
- Pontos `buri-sede` (`E5-051`) e `aracacu` (`E5-074`); 4 modelos independentes (`ecmwf_ifs`, `gfs_global`, `icon_global`, `gem_global`) + `auto` exclusivamente para probabilidade.
- Domínio (`America/Sao_Paulo`, 168 h, mediana escalar, divergência `min–max`, vento por modelo sem mediana angular, chuva/rajada/radiação da hora anterior, `null` ≠ `0`, exportação JSON UTF-8).
- IndexedDB versionado por ponto, ícones locais PWA, acessibilidade AA e 20 testes unitários aprovados.
