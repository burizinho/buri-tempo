# Buri Tempo — Contrato para a Etapa 05 (Avaliação e conferência)

As medições observadas vivem exclusivamente em `observations` / `observation_revisions` / `observation_flags` — **nunca** em `forecast_hours` (`prospective_live`) nem em `archive_values` (`retrospective`).

Para cruzar previsão vs observação na Etapa 05:
1. Consulte `GET /api/v1/observations/compatibility?point=buri-sede`.
2. Respeite a regra temporal: `(início, fim]` para variáveis acumuladas/máximas/médias da hora anterior; `início == fim` para instantâneas.
3. Considere apenas registros com `quality = 'valid'` (mantendo `suspect`/`invalid`/`missing`/`pending_interpretation` reportados separadamente).
4. Não misture `E5-051` com `E5-005`, nem `E5-074` com `E5-022`.
5. Use `distanceKm` para distinguir validação **local** (≤ 15 km) de **regional** (15–50 km).
