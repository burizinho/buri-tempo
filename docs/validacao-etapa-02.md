# Buri Tempo — Validação da Etapa 02

## Escopo implementado

- Pacote backend puro em stdlib Python 3.11+ (`src/buri_tempo/`): `config.py`, `time_utils.py`, `domain.py`, `migrations.py`, `storage.py`, `provider.py`, `collector.py`, `api.py`, `cli.py`.
- Configuração e metadados: `pyproject.toml`, `.env.example`, `.gitignore`.
- Scripts Windows PowerShell (não instalados automaticamente): `scripts/install-windows-tasks.ps1`, `scripts/status-windows-tasks.ps1`, `scripts/uninstall-windows-tasks.ps1`.
- Testes automatizados: `tests/backend/test_etapa_02.py`.
- Documentação: `docs/banco.md`, `docs/api.md`, `docs/operacao.md`, `docs/validacao-etapa-02.md`.

## Cobertura dos cenários E02-01 a E02-28

| ID | Cobertura em `tests/backend/test_etapa_02.py` / observação |
|---|---|
| E02-01 | `test_e02_01_idempotent_migrations` |
| E02-02 | `test_e02_02_ten_requests_two_points_five_products` |
| E02-03 | `test_e02_03_rerun_completed_slot_no_http` |
| E02-04 | `test_e02_04_lease_contention` |
| E02-05 | `test_e02_05_resume_only_missing_products` |
| E02-06 | `test_e02_06_expired_lease_fences_old_owner` |
| E02-07 | `test_e02_07_payload_deduplication` |
| E02-08 | `test_e02_08_09_revisions_and_as_of_cutoff` |
| E02-09 | `test_e02_08_09_revisions_and_as_of_cutoff` |
| E02-10 | `test_e02_10_issued_at_always_null` |
| E02-11 | `test_e02_11_gaps_recorded_without_backfill` |
| E02-12 | `test_e02_12_http_errors_and_quota_pause` |
| E02-13 | `test_e02_13_14_partial_and_total_failure_preserves_last` |
| E02-14 | `test_e02_13_14_partial_and_total_failure_preserves_last` |
| E02-15 | `test_e02_15_validation_field_isolation` |
| E02-16 | `test_e02_16_midnight_local_date_key` |
| E02-17 | `test_e02_17_atomic_rollback_no_orphans` |
| E02-18 | `test_e02_18_as_of_before_archive` |
| E02-19 | `test_e02_19_20_pagination_and_export` |
| E02-20 | `test_e02_19_20_pagination_and_export` |
| E02-21 | Garantia arquitetural: todas as rotas `GET` da API são somente leitura; frontend em modo local não chama Open-Meteo. |
| E02-22 | Fallback implementado no cliente frontend (`src/providers/localApi`). |
| E02-23 | `test_e02_23_backup_verify_restore` |
| E02-24 | `test_e02_24_disk_full_preserves_history` |
| E02-25 | `test_e02_25_api_reads_collected_data_readonly` |
| E02-26 | Script `scripts/install-windows-tasks.ps1` usa `-Force` (idempotente) e `-DryRun`; `uninstall-windows-tasks.ps1` não apaga banco nem backups. |
| E02-27 | Revisão visual da UI a 390 e 1440 px sob responsabilidade de `@ui-designer` / `@reviewer`. |
| E02-28 | `test_e02_28_24_hour_simulation` |

## Verificações pendentes neste ambiente

Nesta sessão, o prompt de permissão para execução de comandos no terminal (`run_command`) expirou após 60 s sem resposta do usuário. Portanto, **não foram executados nesta sessão** (nenhum resultado foi simulado ou inventado):

1. Suíte de testes Python:
   ```powershell
   $env:PYTHONPATH = "src"
   python -m unittest discover -s tests/backend -v
   ```
2. Diagnóstico local e migração:
   ```powershell
   $env:PYTHONPATH = "src"
   python -m buri_tempo doctor
   ```
3. Coleta real controlada na API Open-Meteo em diretório `data/` local:
   ```powershell
   $env:PYTHONPATH = "src"
   python -m buri_tempo collect --once
   python -m buri_tempo status
   ```
4. Backup, verificação e restauração isolada:
   ```powershell
   $env:PYTHONPATH = "src"
   python -m buri_tempo backup --dest data\backups --daily
   python -m buri_tempo verify-backup data\backups
   python -m buri_tempo restore data\backups --dest data\restored\buri_tempo.db
   ```
5. Inspeção do agendamento Windows (sem instalar):
   ```powershell
   .\scripts\install-windows-tasks.ps1 -DryRun
   ```
6. Estabilidade real de 24 horas contínuas (depende de ativar as tarefas e manter o computador ligado e conectado).
