# Buri Tempo — Operação local, backup e agendamento (Etapa 02)

O backend foi implementado usando **apenas a biblioteca padrão do Python 3.11+** (`sqlite3`, `http.server`, `urllib`, `gzip`, `unittest`), sem dependências externas obrigatórias em runtime.

No Windows, o pacote opcional `tzdata` pode ser instalado caso desejado; na ausência dele, `time_utils.py` aplica fallback seguro `UTC-3` (Brasil sem horário de verão desde 2019).

## Comandos diários (Windows PowerShell)

A partir da raiz `d:\Projetos Gui\Buri Tempo`:

```powershell
$env:PYTHONPATH = "src"

# 1. Diagnóstico do ambiente, banco WAL e espaço em disco
python -m buri_tempo doctor

# 2. Aplicar migrações (idempotente, não apaga dados)
python -m buri_tempo migrate

# 3. Executar um ciclo único de coleta Open-Meteo
python -m buri_tempo collect --once

# 4. Consultar estado do coletor, orçamento e lacunas
python -m buri_tempo status

# 5. Acompanhar slots das últimas 24 horas
python -m buri_tempo slots --hours 24

# 6. Iniciar a API local somente leitura (em outro terminal)
python -m buri_tempo serve --host 127.0.0.1 --port 8000
```

### Equivalente Linux / macOS

```bash
PYTHONPATH=src python3 -m buri_tempo migrate
PYTHONPATH=src python3 -m buri_tempo collect --once
PYTHONPATH=src python3 -m buri_tempo status
PYTHONPATH=src python3 -m buri_tempo serve --host 127.0.0.1 --port 8000
```

## Backup, verificação e restauração segura

Nunca copie apenas o arquivo `.db` com o serviço gravando em modo WAL. Use os comandos oficiais (que empregam `sqlite3.Connection.backup`):

```powershell
$env:PYTHONPATH = "src"

# Criar backup consistente com manifesto SHA-256 (deduplica no mesmo dia com --daily)
python -m buri_tempo backup --dest data\backups --daily

# Verificar integridade, chaves estrangeiras, hash e contagens
python -m buri_tempo verify-backup data\backups

# Restaurar para um NOVO caminho (nunca sobrescreve banco ativo)
python -m buri_tempo restore data\backups --dest data\restored\buri_tempo.db
```

Recomenda-se manter cópia periódica do diretório `data\backups` em outra unidade física ou mídia externa.

## Agendamento automático no Windows (scripts entregues)

Os scripts em `scripts/` são idempotentes e **não** foram instalados automaticamente durante a entrega:

- Inspecionar configuração sem alterar o sistema:
  ```powershell
  .\scripts\install-windows-tasks.ps1 -DryRun
  ```
- Instalar tarefas (`BuriTempo-Coletor-Horario` de hora em hora com `StartWhenAvailable` e `IgnoreNew`, e `BuriTempo-API-Local` no logon e a cada 5 minutos, para religar a API se ela cair):
  ```powershell
  .\scripts\install-windows-tasks.ps1
  ```
- As tarefas rodam sem janela, por `scripts/tarefa.pyw`. A saída fica em `data/logs/tarefa-coletor.log` e `data/logs/api.log`. Para parar a API de propósito, desative a tarefa; encerrar só o processo faz com que ela volte em até 5 minutos.
- Consultar estado das tarefas:
  ```powershell
  .\scripts\status-windows-tasks.ps1
  ```
- Remover somente as tarefas (preservando `data/`, logs e backups):
  ```powershell
  .\scripts\uninstall-windows-tasks.ps1
  ```

## Roteiro de acompanhamento das primeiras 24 horas

1. Executar `.\scripts\install-windows-tasks.ps1` apenas quando desejar ativar a coleta automática.
2. Confirmar que `python -m buri_tempo status` mostra o primeiro ciclo `complete` (10 produtos = 2 pontos × 5 produtos).
3. Após 24 horas, executar `python -m buri_tempo slots --hours 24` para conferir quantos slots estão `complete`, `partial`, `failed` ou `missing`.
4. Verificar `data\logs\buri_tempo.log` (rotação automática em 5 MiB × 5 arquivos, sem corpos brutos nos logs).

## Limitações conhecidas para a Etapa 03

- O arquivo inicia de forma prospectiva (`origin = 'prospective_live'`) a partir da instalação.
- A coleta depende do computador ligado, conectado e com o serviço agendado ativo; quedas geram registros em `gaps` sem preenchimento retroativo.
- Em 429, o coletor respeita `Retry-After` e persiste a pausa em `scheduler_state` entre reinícios.
