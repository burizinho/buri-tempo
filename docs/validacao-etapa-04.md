# Buri Tempo — Validação da Etapa 04

## Escopo implementado

- Migração aditiva **v3** (`src/buri_tempo/migrations.py`): `station_sources`, `stations`, `station_versions`, `station_sensors`, `station_links`, `point_station_links`, `station_imports`, `observations`, `observation_revisions`, `observation_flags`, `observation_coverage`.
- Seed oficial: 4 fontes (`sp-aguas`, `inmet`, `cemaden`, `ana-hidroweb`) e 4 estações candidatas SP Águas **separadas** (`E5-051`, `E5-005`, `E5-074`, `E5-022`).
- Motor (`src/buri_tempo/stations.py`): Haversine WGS84, importação segura (CSV/ZIP, encoding Latin-1/BOM/UTF-8, anti-traversal/zip-bomb/HTML-falso), conversões físicas, qualidade sem penalizar zeros de chuva, revisões imutáveis e matriz de compatibilidade.
- API `/api/v1/stations*`, `/api/v1/station-imports*`, `/api/v1/observations*` em `src/buri_tempo/api.py`.
- CLI `python -m buri_tempo stations {sources|list|preview|import|status|observations|coverage|compatibility}` em `src/buri_tempo/cli.py`.
- Testes: `tests/backend/test_etapa_04.py`.
- Documentação: `docs/estacoes-fontes.md`, `docs/estacoes-importacao.md`, `docs/estacoes-qualidade.md`, `docs/contrato-etapa-05.md`, `docs/validacao-etapa-04.md`.

## Comando de validação

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests/backend -v
```
