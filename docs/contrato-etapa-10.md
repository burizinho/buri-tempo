# Buri Tempo — Contrato para a Etapa 10 (Consolidação e operação)

Todas as migrações `v1..v8` são aditivas e idempotentes. O banco `data/buri_tempo.db` mantém separação entre previsão operacional (`prospective_live`), arquivo histórico (`archive_*`), estações (`observations`), verificação (`verification_*`), IA local (`ml_*`), sensoriamento remoto (`remote_*`), avisos `dry_run` (`alert_*`) e tendências climáticas (`climate_*`).
