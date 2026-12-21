# Buri Tempo — Guia de importação segura de estações (Etapa 04)

```powershell
$env:PYTHONPATH = "src"

# Listar fontes e capacidades honestas
python -m buri_tempo stations sources

# Listar estações num raio de 50 km de Buri Sede
python -m buri_tempo stations list --point buri-sede --radius-km 50

# Prévia segura de CSV/ZIP sem gravar no banco
python -m buri_tempo stations preview --file amostra.csv --variable precipitation

# Importação (use --dry-run para simular)
python -m buri_tempo stations import --file amostra.csv --source sp-aguas --station sp-aguas-e5-051 --variable precipitation

# Consultar lotes, medições, cobertura e compatibilidade para Etapa 05
python -m buri_tempo stations status
python -m buri_tempo stations observations --station sp-aguas-e5-051 --variable precipitation
python -m buri_tempo stations coverage --station sp-aguas-e5-051
python -m buri_tempo stations compatibility --point buri-sede
```

## Proteções de segurança aplicadas

- Bloqueio de *path traversal* (`..`), *symlinks* e extensões executáveis ou com macros.
- Bloqueio de *zip-bomb* (limite de 50 MiB descomprimidos e razão máxima 50:1).
- Bloqueio de HTML disfarçado de `.zip` (páginas de login/erro).
- Detecção automática de encoding (`utf-8-sig`, `utf-8`, `cp1252`, `latin-1`), separador e vírgula/ponto decimal.
