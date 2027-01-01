# Backup e Restauração — Buri Tempo

O banco principal fica em `data/buri_tempo.db` (SQLite em modo **WAL**). **Nunca** copie o arquivo `.db` com o backend escrevendo sem usar a API de backup consistente do SQLite.

## Backup diário automático

A primeira coleta do dia (UTC) grava um backup em `data/backups/diario` e mantém os 7 mais recentes. Os backups feitos à mão em `data/backups` nunca são apagados. Se faltar espaço em disco, o backup é pulado e o motivo aparece no evento `after_collect` do log.

## Criar backup consistente

```powershell
$env:PYTHONPATH = "src"
python -m buri_tempo backup
```

O comando usa `sqlite3.Connection.backup(...)`, grava uma cópia consistente e gera um manifesto JSON com hash **SHA-256** e metadados.

## Verificar integridade de um backup

```powershell
$env:PYTHONPATH = "src"
python -m buri_tempo verify-backup --manifest <CAMINHO_DO_MANIFESTO>
```

Confere o hash SHA-256 do arquivo de backup e executa `PRAGMA integrity_check`.

## Restaurar em uma nova pasta (seguro)

Por segurança, o comando `restore` **não sobrescreve** o banco ativo — ele restaura em um novo destino para você conferir antes de trocar:

```powershell
$env:PYTHONPATH = "src"
python -m buri_tempo restore --manifest <CAMINHO_DO_MANIFESTO> --dest .\data_restaurado
```

Depois de validar a restauração:
1. Desative as tarefas `BuriTempo-Coletor-Horario` e `BuriTempo-API-Local` no Agendador e pare o processo `python -m buri_tempo serve`.
2. Guarde o `data/` atual como cópia de segurança (ex.: `data_anterior`).
3. Mova `data_restaurado` para `data`.
4. Rode `python -m buri_tempo audit doctor` antes de reativar o servidor.

## Teste automatizado de backup/restauração (Etapa 10)

Para validar o ciclo completo sem tocar em `data/buri_tempo.db`:

```powershell
$env:PYTHONPATH = "src"
python -m buri_tempo audit restore-check
```
