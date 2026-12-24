# Buri Tempo — API local `/api/v1` (Etapa 02)

Endereço padrão: `http://127.0.0.1:8000` (apenas loopback local).

**Garantia fundamental:** todas as rotas `GET` são **somente leitura** e nunca disparam downloads externos no Open-Meteo. Métodos de escrita (`POST`, `PUT`, `PATCH`, `DELETE`) retornam `405 METHOD_NOT_ALLOWED`.

## CORS e segurança

- Origens autorizadas por padrão: `http://127.0.0.1:5173`, `http://localhost:5173`, `http://127.0.0.1:8000`, `http://localhost:8000` (configurável via `BURI_CORS_ORIGINS`).
- Respostas de erro nunca incluem stack trace ou caminhos locais:
  ```json
  { "error": { "code": "BEFORE_ARCHIVE_START", "message": "Nenhuma publicação disponível até o instante informado." } }
  ```

## Endpoints

| Método & Rota | Descrição |
|---|---|
| `GET /api/v1/health` | Estado do processo, banco (`walMode`, `migrationVersion`, `sizeBytes`) e resumo do coletor. |
| `GET /api/v1/points` | Lista dos dois pontos configurados (`buri-sede`, `aracacu`). |
| `GET /api/v1/forecast/latest?point=buri-sede` | Última publicação utilizável (`prospective_live`), frescor e situação da última tentativa. Alias: `/api/v1/forecast`. `404 NO_PUBLICATION` se vazio. |
| `GET /api/v1/forecast/as-of?point=buri-sede&at=2026-12-21T12:00:00Z` | Última publicação disponível até `at` (UTC). Nunca substitui por publicação futura. `404 BEFORE_ARCHIVE_START` se anterior ao arquivo. |
| `GET /api/v1/history?point=buri-sede&limit=24&cursor=...` | Publicações paginadas (mais recente → mais antiga), `limit` entre 1 e 100, cursor opaco estável. |
| `GET /api/v1/publications/{id}` | Publicação imutável completa com snapshots, consenso horário, chance automática isolada, vento por modelo (sem mediana angular) e atribuições. `404 PUBLICATION_NOT_FOUND`. |
| `GET /api/v1/publications/{id}/export` | Mesmo JSON acrescido de `products[...].rawResponse` (descomprimido do BLOB gzip) e `normalizedHours`. |
| `GET /api/v1/revisions?point=buri-sede&product=gfs_global&valid_at=2026-12-21T19:00:00Z` | Evolução temporal de um produto para o mesmo instante de validade (`isLeadAhead` indica se disponível antes/no início do intervalo de chuva). |
| `GET /api/v1/collector/status` | Estado geral (`healthy`, `delayed`, `paused_quota`, `failing`, `empty`), último ciclo, próximo slot devido, orçamento HTTP, cobertura por ponto, lacunas e erros recentes. Alias: `/api/v1/collector`. |
| `GET /api/v1/rain-diary?point=buri-sede` | Leituras do diário de chuva (24 h até as 7h locais), total previsto por modelo no mesmo período e comparação. Modelo sem as 24 horas vem `null`. |
| `POST /api/v1/rain-diary` | Salva ou corrige uma leitura: `{"pointId", "date": "AAAA-MM-DD", "mm"}`. `mm: null` remove a leitura e mantém o histórico. `422 INVALID_RAIN_READING` se inválida. |

## Códigos HTTP principais

- `200 OK` — consulta atendida com sucesso.
- `400 Bad Request` — parâmetro inválido (`point`, `product`, data sem fuso, `limit` fora de 1..100, cursor corrompido).
- `403 Forbidden` — origem CORS não autorizada ou tentativa de traversal estático.
- `404 Not Found` — rota inexistente, arquivo ainda vazio (`NO_PUBLICATION`), corte anterior ao arquivo (`BEFORE_ARCHIVE_START`) ou publicação inexistente (`PUBLICATION_NOT_FOUND`).
- `405 Method Not Allowed` — método diferente de `GET`/`HEAD`/`OPTIONS`.
