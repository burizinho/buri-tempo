# Buri Tempo — Contrato de dados e API `/api/v1/archive` (Etapa 03)

Todas as rotas `GET` são **somente leitura**. Rotas `POST` validam `Origin` local explícito (`403` se não autorizado), retornam `422` para filtros/planos inválidos e `409` para transições de estado conflitantes.

## Endpoints

| Método & Rota | Descrição |
|---|---|
| `GET /api/v1/archive/catalog` | Fontes, perfis, matriz de capacidades verificadas e atribuições. |
| `POST /api/v1/archive/plans/preview` | Simula plano particionado em blocos, custo estimado, margem reservada ao coletor e blocos reutilizáveis (zero HTTP, zero escrita). |
| `POST /api/v1/archive/jobs` | Cria job de importação com `Idempotency-Key` (`202 Accepted` + `{ job, created }`). |
| `GET /api/v1/archive/jobs?limit=25` | Lista jobs com progresso e orçamento. |
| `GET /api/v1/archive/jobs/{id}` | Detalhe do job incluindo todos os `chunks`. |
| `POST /api/v1/archive/jobs/{id}/pause` | Pausa o job preservando blocos confirmados. |
| `POST /api/v1/archive/jobs/{id}/resume` | Retoma job pausado/aguardando cota/parcial/falho. |
| `POST /api/v1/archive/jobs/{id}/cancel` | Cancela o job preservando blocos já gravados. |
| `GET /api/v1/archive/coverage` | Cobertura percentual (`100 * válidos únicos / esperados`), contagens e lacunas internas por série. |
| `GET /api/v1/archive/series` | Valores paginados (`limit` até 1000) com `validAtUtc`, `intervalStartUtc`, `intervalEndUtc`, `quality`, `revision`, `payloadSha256` e `isRetrospective: true`. |
| `GET /api/v1/archive/summary` | Resumos diários/mensais (`America/Sao_Paulo` ou `UTC`). Bloqueia média aritmética para direção angular do vento. |
| `GET /api/v1/archive/export?format=csv\|json` | CSV longo UTF-8 (sanitizado contra formula injection, preservando vazio vs zero) ou JSON versionado. |

## Regras de identidade e revisões

- `archive_series.logical_key`: `source|model|point_id|variable|nominal_lead_hours|run_init_at_utc` (nunca contém `NULL`).
- `archive_values.identity_key`: `logical_key|valid_at_utc`, com `UNIQUE(identity_key, revision)`.
- Uma resposta incompleta (`null`) **nunca** apaga um valor válido anterior.
- Correções da fonte criam nova revisão preservando a anterior.
