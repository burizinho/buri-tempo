# Buri Tempo — Validação da Etapa 06

## Escopo implementado

- Migração aditiva **v5** (`src/buri_tempo/migrations.py`): `ml_experiments`, `ml_models`, `ml_evaluations`, `ml_deployments`, `ml_predictions`, `ml_monitoring_events`.
- Motor (`src/buri_tempo/ml.py`): Ridge residual, blend convexo simplex, logística L2, bootstrap pareado em blocos, artefato JSON com SHA-256, portão 2% + IC 95%, autorização explícita, 3 falhas → suspensão + fallback, rollback auditado.
- API `/api/v1/ml/*` em `src/buri_tempo/api.py`.
- CLI `python -m buri_tempo ml {readiness|train|models|shadow|activate|rollback|monitoring}` em `src/buri_tempo/cli.py`.
- Testes: `tests/backend/test_etapa_06.py`.
- Documentação: `docs/ia-local.md`, `docs/contrato-etapa-07.md`, `docs/validacao-etapa-06.md`.

## Comando de validação

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests/backend -v
```
