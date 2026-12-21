# Buri Tempo — Validação da Etapa 03

## Escopo implementado

- Migração aditiva v2 (`src/buri_tempo/migrations.py`): `archive_capabilities`, `import_jobs`, `import_chunks`, `archive_series`, `archive_values`, `archive_coverage` (chaves lógicas únicas não-nulas, zero impacto em `prospective_live`).
- Motor histórico (`src/buri_tempo/archive.py`): catálogo dos 4 serviços Open-Meteo, 4 perfis (`piloto`, `base-climatica`, `previsoes`, `rodadas`), `preview_plan` offline, `create_job` idempotente, `ArchiveWorker` com lease atômico/cota compartilhada/retry/429/preservação de revisões/detecção de mesma célula, cobertura, resumos diários/mensais e exportação CSV sanitizada / JSON.
- API `/api/v1/archive/*` em `src/buri_tempo/api.py` (GET somente leitura, POST com validação de `Origin`, `422` e `409`).
- CLI `python -m buri_tempo archive ...` em `src/buri_tempo/cli.py`.
- Testes: `tests/backend/test_etapa_03.py` (cobrindo `E03-01`..`E03-28`, incluindo smoke HTTP real de `catalog`, `plans/preview` e `jobs`).
- Documentação: `docs/fontes-historicas.md`, `docs/importacao-historica.md`, `docs/contrato-historico.md`, `docs/validacao-etapa-03.md`.

## Comando de validação

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests/backend -v
```
