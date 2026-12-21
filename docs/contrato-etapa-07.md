# Buri Tempo — Contrato para a Etapa 07

Os modelos treinados, deployments e eventos de monitoramento residem em `ml_experiments`, `ml_models`, `ml_evaluations`, `ml_deployments`, `ml_predictions` e `ml_monitoring_events` (migração v5).

- Apenas modelos com `status = 'active'` e `artifact_sha256` íntegro podem influenciar saídas operacionais.
- Nunca remover o fallback determinístico para a mediana dos 4 modelos / `auto`.
