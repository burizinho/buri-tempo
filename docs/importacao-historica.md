# Buri Tempo — Guia de importação histórica (Etapa 03)

O importador histórico compartilha o banco SQLite WAL (`migrations` v2 aditiva), o armazenamento deduplicado `payloads` (gzip + SHA-256) e o orçamento HTTP com o coletor ao vivo da Etapa 02, **reservando margem diária (`40` requisições)** para o coletor operacional.

## Comandos (Windows PowerShell)

```powershell
$env:PYTHONPATH = "src"

# 1. Consultar catálogo, fontes e perfis
python -m buri_tempo archive catalog

# 2. Simular o perfil piloto (zero chamadas externas, zero gravações)
python -m buri_tempo archive plan --profile piloto --dry-run

# 3. Criar plano piloto em banco isolado e processar
python -m buri_tempo --db data\piloto_etapa03.db archive plan --profile piloto --save
python -m buri_tempo --db data\piloto_etapa03.db archive start --plan-id ID_DO_PLANO
python -m buri_tempo --db data\piloto_etapa03.db archive worker --until-idle

# 4. Consultar cobertura e exportar CSV seguro
python -m buri_tempo --db data\piloto_etapa03.db archive coverage --point buri-sede --source reanalysis --model era5
python -m buri_tempo --db data\piloto_etapa03.db archive export --format csv --output data\piloto.csv
```

## Simulação de cargas maiores (sem iniciar download)

```powershell
# Base climática 1991–2020 (720 blocos mensais = 30 anos × 12 meses × 2 pontos)
python -m buri_tempo archive plan --profile base-climatica --points buri-sede,aracacu --model era5 --from 1991-01-01 --to 2020-12-31 --fields temperature_2m,precipitation --dry-run

# Previsões com antecedências de 24, 48 e 72 horas
python -m buri_tempo archive plan --profile previsoes --points buri-sede,aracacu --model gfs_global --from 2026-06-01 --to 2026-06-30 --leads 24,48,72 --fields temperature_2m,precipitation --dry-run

# Rodada específica
python -m buri_tempo archive plan --profile rodadas --points buri-sede --model ecmwf_ifs --run 2026-06-01T00:00Z --dry-run
```

## Controle de jobs

```powershell
python -m buri_tempo archive status --job-id ID_DO_JOB
python -m buri_tempo archive pause --job-id ID_DO_JOB
python -m buri_tempo archive resume --job-id ID_DO_JOB
python -m buri_tempo archive cancel --job-id ID_DO_JOB
```

- **Pausar** interrompe a captura de novos blocos preservando os já concluídos.
- **Retomar** recoloca blocos pendentes/pausados por cota em fila sem repetir blocos concluídos.
- **Cancelar** encerra o trabalho preservando os blocos já gravados.
- **Cota / 429**: o worker respeita `Retry-After` e persiste a pausa em `scheduler_state`.
