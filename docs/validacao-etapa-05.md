# Buri Tempo — Validação da Etapa 05

## Escopo implementado

- Migração aditiva **v4** (`src/buri_tempo/migrations.py`): `verification_runs`, `verification_pairs`, `verification_metrics`.
- Motor (`src/buri_tempo/verification.py`): `MAE`, `RMSE`, viés (`prev - obs`), `P90`, contingência `H/F/M/C`, `POD`/`FAR`/`CSI`, `Brier` na escala `0–1`, corte `as-of`, guarda `amostra_insuficiente`, exportação CSV sanitizada e JSON.
- API `/api/v1/verification/*` em `src/buri_tempo/api.py`.
- CLI `python -m buri_tempo verify {run|runs|metrics|pairs|ranking|export}` em `src/buri_tempo/cli.py`.
- Testes: `tests/backend/test_etapa_05.py`.
- Documentação: `docs/metodologia-verificacao.md`, `docs/contrato-etapa-06.md`, `docs/validacao-etapa-05.md`.

## Comando de validação

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests/backend -v
```
