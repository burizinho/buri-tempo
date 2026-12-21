# Buri Tempo — Metodologia de verificação (Etapa 05)

## Princípios

1. **Separação estrita:** cada avaliação fixa um único ponto (`buri-sede` ou `aracacu`), uma estação observadora e uma origem (`prospective_live`, `fixed_lead_forecast`, `single_run_forecast` ou `stitched_forecast`). **Reanálise nunca é tratada como previsão nem como medição local.**
2. **Corte `as-of` rigoroso:** para `prospective_live`, apenas publicações finalizadas com `available_at_utc <= cutoff_utc` entram no pareamento.
3. **Qualidade observacional:** apenas registros com `quality = 'valid'` são pareados. Leituras `suspect`, `invalid`, `missing` ou `pending_interpretation` ficam fora do cálculo.
4. **Guarda de amostra:** abaixo de `minSampleSize` (padrão `20`), o status é `amostra_insuficiente` e nenhum ranking ou vencedor é declarado.

## Fórmulas

- **Viés (`bias`):** `média(previsto - observado)` (positivo = superestimou; negativo = subestimou).
- **MAE:** `média(|previsto - observado|)`.
- **RMSE:** `raiz(média((previsto - observado)²))`.
- **P90:** percentil 90 linear de `|previsto - observado|`.
- **Contingência de chuva (limiar padrão `>= 0,1 mm`):**
  - `H` (acerto): previsto ≥ limiar e observado ≥ limiar
  - `F` (falso alarme): previsto ≥ limiar e observado < limiar
  - `M` (omissão): previsto < limiar e observado ≥ limiar
  - `C` (rejeição correta): previsto < limiar e observado < limiar
  - `POD = H / (H + M)` · `FAR = F / (H + F)` · `CSI = H / (H + F + M)`
- **Brier (`precipitation_probability`):** escala **`0–1`**, convertendo `% / 100` antes de calcular `média((p - o)²)`.
