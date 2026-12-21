# Buri Tempo — Contrato para a Etapa 06

As execuções, pares e métricas de verificação residem em `verification_runs`, `verification_pairs` e `verification_metrics` (migração v4).

Para qualquer futura etapa de calibração ou ponderação:
- Respeitar `status = 'ok'` (nunca calibrar ou ranquear modelos com `amostra_insuficiente`).
- Usar exclusivamente pares gerados com corte `as-of` (`available_at_utc <= cutoff_utc`) e medições `quality = 'valid'`.
- Manter separação entre `buri-sede` (`E5-051`) e `aracacu` (`E5-074`).
