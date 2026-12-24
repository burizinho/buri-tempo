# Buri Tempo — IA meteorológica local em CPU (Etapa 06)

Implementada em Python puro (biblioteca padrão, CPU, **zero `pickle`**).

## Modelos candidatos

- **Temperatura (`temperature_2m`):**
  - `ridge_residual`: regressão Ridge no resíduo (`observado - mediana`).
  - `convex_blend`: combinação linear convexa (`pesos >= 0`, `soma = 1`) com projeção simplex.
- **Probabilidade de chuva (`precipitation_probability`):**
  - `logistic_l2`: regressão logística regularizada L2 (saída estritamente em `[0, 1]`).

## Segurança e portão de ativação

- Artefatos salvos estritamente em **JSON** com verificação de hash **SHA-256 antes de cada inferência**.
- Validação cronológica em janela crescente (`3` dobras) sem vazamento temporal: só entram previsões disponíveis antes do período observado e medições com duração horária.
- **Elegibilidade:** ganho relativo **`>= 2%`** sobre a referência e **IC 95% bootstrap pareado em blocos > 0**.
- **Ativação nunca é automática:** exige `authorized: true` explícito.
- **Auto-proteção:** 3 falhas técnicas consecutivas ou corrupção SHA-256 suspendem o deployment imediatamente e ativam fallback para a referência.
- **Rollback:** 1 operação auditada em `ml_monitoring_events`.
