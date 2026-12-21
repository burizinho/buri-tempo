# Buri Tempo — Validação da Etapa 08

- Migração aditiva **v7** (`alert_rules`, `alert_events`, `alert_deliveries`, `alert_preferences`, `push_subscriptions`).
- Motor `src/buri_tempo/alerts.py`, API `/api/v1/{alerts,alert-rules,alert-preferences,push/status,push/subscriptions}`, CLI `python -m buri_tempo alerts {rules|evaluate|list|preferences|push-status}` e testes `tests/backend/test_etapa_08.py`.
