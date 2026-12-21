# Buri Tempo — Banco de dados (Etapa 02)

O armazenamento oficial da Etapa 02 utiliza **SQLite 3 em modo WAL** (`journal_mode = WAL`, `foreign_keys = ON`, `busy_timeout = 10000`, `synchronous = NORMAL`), com esquema compatível com futura migração para PostgreSQL.

Migrações são versionadas e idempotentes via `schema_migrations` (`src/buri_tempo/migrations.py`), sem reset destrutivo na inicialização.

## Diagrama entidade-relacionamento

```mermaid
erDiagram
    points ||--o{ attempts : "has"
    points ||--o{ snapshots : "has"
    points ||--o{ publications : "has"
    cycles ||--o{ attempts : "executes"
    cycles ||--o{ snapshots : "collects"
    cycles ||--o{ publications : "publishes"
    payloads ||--o{ snapshots : "deduplicates"
    snapshots ||--o{ forecast_hours : "stores"
    attempts ||--o| snapshots : "accepted_by"
    publications ||--o| publications : "supersedes"
```

## Entidades e restrições essenciais

| Tabela | Responsabilidade e restrições |
|---|---|
| `schema_migrations` | Versão das migrações aplicadas (`version` PK). |
| `points` | Pontos cadastrados (`buri-sede`, `aracacu`), coordenadas solicitadas, fuso (`America/Sao_Paulo`) e versão da configuração. |
| `cycles` | Slot UTC planejado, origem (`prospective_live`), `trigger_type`, início/fim reais, contadores de HTTP/bytes/produtos. Índice único `uq_cycles_scheduled_slot` por `(slot_utc, origin)` para ciclos agendados. |
| `attempts` | Registro de **todas** as tentativas (inclusive falhas/429/timeout), HTTP, duração, tipo de erro, `retry_after_seconds`, `next_retry_at_utc` e `sanitized_url`. |
| `payloads` | Corpo original bruto compactado em `gzip` (BLOB), identificado pelo `sha256` dos bytes originais. Respostas idênticas entre ciclos compartilham o mesmo BLOB. |
| `snapshots` | Uma resposta aceita por `(cycle_id, point_id, product)`. Guarda coordenadas retornadas, altitude, unidades, `fetched_at_utc`, `issued_at_utc` (sempre `NULL` sem comprovação) e `payload_sha256`. |
| `forecast_hours` | Estrutura larga com 13 colunas numéricas anuláveis + `field_quality_json` e `temporal_relation`. Chave única `(snapshot_id, valid_at_utc)`. |
| `publications` | Registro imutável por ponto/ciclo, com `available_at_utc` efetivo após persistência, `status` (`complete` / `partial` / `auto_only`), `snapshot_ids_json`, `algorithm_version`, janela operacional e resumo. |
| `scheduler_state` | Linha única (`id = 1`) com trava atômica (`owner_id`, `lease_expires_at_utc`, `heartbeat_at_utc`), pausa por cota persistente (`quota_paused_until_utc`) e última execução. |
| `gaps` | Intervalos UTC sem coleta (`UNIQUE(start_utc, end_utc)`), motivo e instante de detecção. |
| `budget_events` | Contagem persistente de requisições HTTP por data e mês UTC para teto de orçamento. |

## Índices principais

- `idx_publications_point_available` on `publications(point_id, available_at_utc DESC)`
- `idx_snapshots_point_product_fetched` on `snapshots(point_id, product, fetched_at_utc DESC)`
- `idx_forecast_hours_valid_snapshot` on `forecast_hours(valid_at_utc, snapshot_id)`
- `idx_attempts_cycle_status` on `attempts(cycle_id, status)`
- `idx_budget_events_date` / `idx_budget_events_month`

## Regras de integridade histórica

- **Emissão desconhecida:** `issued_at_utc` nunca é inferido de `generationtime_ms` ou horário agendado.
- **Disponibilidade real:** `available_at_utc` é gravado somente após validação e commit dos snapshots/horários.
- **Atomicidade por produto:** `payload` + `snapshot` + `forecast_hours` são gravados em uma única transação (`BEGIN IMMEDIATE ... COMMIT`). Qualquer erro executa `ROLLBACK`.
- **Origem prospectiva:** esta etapa grava exclusivamente `origin = 'prospective_live'`, reservando séries reconstruídas/históricas para a Etapa 03.
- **Sem perda automática:** não há rotina de expiração ou exclusão de histórico.

## Projeção de volume (estimativa)

Uma coleta completa de 8 dias gera até 192 horários por produto × 10 combinações = **1.920 linhas/ciclo** (~46.080 linhas/dia em `forecast_hours`).

- **30 dias:** ~1.382.400 linhas em `forecast_hours` + até 7.200 snapshots (payloads compactados e deduplicados).
- **365 dias:** ~16.819.200 linhas em `forecast_hours`.

*(Estimativa teórica baseada em 192 h × 10 combinações/ciclo × 24 ciclos/dia; medir tamanho real em disco com `python -m buri_tempo doctor` após os primeiros dias de operação.)*
