# Buri Tempo — Validação da Etapa 09

- Migração aditiva **v8** (`climate_sources`, `climate_runs`, `climate_outlooks`, `climate_bulletins`).
- Motor `src/buri_tempo/climate.py`: tercis (maiores restos = 100%), regra editorial, anomalia `%` bloqueada para temperatura e denom `0`, `RPS`/`RPSS`, boletim determinístico `climate_bulletin`.
- Rotas `GET /api/v1/climate/{sources,status,outlooks,baseline,verification,bulletins}`, CLI `python -m buri_tempo climate ...` e testes `tests/backend/test_etapa_09.py`.
