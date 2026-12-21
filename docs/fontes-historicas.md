# Buri Tempo — Fontes meteorológicas históricas (Etapa 03)

Data de referência da verificação documental: **21/12/2026**. Uso pessoal não comercial e gratuito via Open-Meteo (CC BY 4.0).

## Catálogo de origens

| Origem interna | Endpoint GET | Modelos suportados | Restrições e interpretação |
|---|---|---|---|
| `prospective_live` | Banco local (Etapa 02) | 4 modelos + `auto` | Única fonte para reproduzir o que o Buri Tempo efetivamente publicou (`as-of`). |
| `reanalysis` | `https://archive-api.open-meteo.com/v1/archive` | `era5`, `era5_land` | Estimativa retrospectiva em grade (não é medição de estação). Pode incorporar informações posteriores ao período estimado. |
| `stitched_forecast` | `https://historical-forecast-api.open-meteo.com/v1/forecast` | `ecmwf_ifs`, `gfs_global`, `icon_global`, `gem_global` | Série contínua montada com trechos de rodadas. Sem antecedência única presumida. |
| `fixed_lead_forecast` | `https://previous-runs-api.open-meteo.com/v1/forecast` | `ecmwf_ifs`, `gfs_global`, `icon_global`, `gem_global` | Usa sufixos `_previous_dayN` normalizados como `nominal_lead_hours = 24 * N`. |
| `single_run_forecast` | `https://single-runs-api.open-meteo.com/v1/forecast` | `ecmwf_ifs`, `gfs_global`, `icon_global`, `gem_global` | Rodada identificada por `run=AAAA-MM-DDTHH:MM` (UTC). Preserva o horizonte real retornado (ex.: 168 h com 167 chuvas válidas). |

## Coincidência de célula de grade

Pontos próximos (`buri-sede`: `-23.80000, -48.58333` e `aracacu`: `-23.71667, -48.48333`) podem cair na mesma célula de modelos globais. Quando isso ocorre, `archive_series.same_cell_warning` é marcado como `1` e exposto na API/UI para que os resultados não sejam contados como evidências independentes.

## Nota de preparação para a Etapa 04 (estações)

Futuras medições de estações (SP Águas, INMET, Cemaden) **não devem** ser fundidas com `archive_series` ou `prospective_live`. A relação futura deve cruzar:
- coordenadas solicitadas vs célula retornada vs localização real da estação;
- variável e unidade normalizada;
- janela temporal (`interval_start_utc` / `interval_end_utc`, com chuva encerrada às `00:00` local pertencendo ao dia civil anterior).
