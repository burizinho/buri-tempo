# Buri Tempo — Regras de qualidade de medições (Etapa 04)

Classes de qualidade: `valid`, `suspect`, `invalid`, `missing`, `pending_interpretation`.

- **Zeros de chuva** são **sempre `valid`** — nunca aplicar regra de sensor travado a precipitação zero.
- **Chuva negativa** é sempre `invalid`.
- **Previsão nunca descarta medição** observada.
- **Totais diários** recebem `daily_total_not_hourly` (`pending_interpretation`) e **nunca** são divididos em horas.
- **Contadores monotônicos** que recuam recebem `counter_reset` (`suspect`).
- **Conversões físicas:** `m/s × 3,6 → km/h`; `kJ/m² → W/m²` somente com duração do intervalo conhecida; pressão local é sinalizada (`local_pressure_not_msl`) e nunca equiparada à pressão ao nível do mar (NMM).
- **Revisões imutáveis:** correções criam nova linha em `observation_revisions`, preservando o valor anterior.
