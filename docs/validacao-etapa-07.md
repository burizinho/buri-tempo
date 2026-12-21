# Buri Tempo — Validação da Etapa 07

- Migração aditiva **v6** (`remote_sources`, `remote_frames`, `remote_grids`, `remote_samples`, `motion_runs`, `nowcast_outputs`, `nowcast_scores`).
- Motor `src/buri_tempo/remote.py`, rotas `/api/v1/remote/*`, CLI `python -m buri_tempo remote {sources|status|frames|nowcast|arrival|verify}` e testes `tests/backend/test_etapa_07.py`.
- Comando: `$env:PYTHONPATH = "src"; python -m unittest discover -s tests/backend -v`.
