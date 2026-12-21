# Buri Tempo — Fontes de estações e pluviômetros (Etapa 04)

Data da verificação cadastral: **21/12/2026**.

## Fontes oficiais semeadas

| Fonte | ID | Capacidades (status honesto) |
|---|---|---|
| SP Águas (ex-DAEE) | `sp-aguas` | Catálogo: `implementada_com_amostra` · Importação: `implementada_com_amostra` · Download histórico: `requer_acao_externa` · Coleta ao vivo: `somente_catalogo` |
| INMET | `inmet` | Catálogo: `somente_catalogo` · Importação: `implementada_com_amostra` · Download histórico: `requer_acao_externa` · Coleta ao vivo: `indisponivel` |
| Cemaden | `cemaden` | Catálogo: `somente_catalogo` · Importação: `implementada_com_amostra` · Download histórico: `requer_acao_externa` · Coleta ao vivo: `indisponivel` |
| ANA HidroWeb | `ana-hidroweb` | Catálogo: `somente_catalogo` · Importação: `implementada_com_amostra` · Download histórico: `requer_acao_externa` · Coleta ao vivo: `nao_suportada` |

## Estações candidatas SP Águas (nunca fundidas ou somadas)

- `E5-051` — Buri (Sede)
- `E5-005` — Buri (EFS — histórica, marcada como `possibleDuplicateOf: E5-051`, mantida **estritamente separada**)
- `E5-074` — Aracaçu
- `E5-022` — Aracaçu (EFS — histórica, marcada como `possibleDuplicateOf: E5-074`, mantida **estritamente separada**)

Classificação geográfica por Haversine (WGS84, `R = 6371,0088 km`):
- **local:** ≤ 15 km
- **regional:** > 15 km e ≤ 50 km
- **remota:** > 50 km
