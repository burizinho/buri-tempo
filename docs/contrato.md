# Contrato de Dados — Buri Tempo (Etapa 01)

Este documento descreve o contrato de entrada (Open-Meteo Forecast API), as estruturas internas normalizadas e o formato de exportação JSON UTF-8 do **Buri Tempo**.

## 1. Pontos de previsão

| `pointId` | Nome exibido | Latitude | Longitude | Ref. cadastral SP Águas |
|---|---|---:|---:|---|
| `buri-sede` | Buri • Sede | `-23.80000` | `-48.58333` | `E5-051` (alt. `E5-005`) |
| `aracacu` | Aracaçu | `-23.71667` | `-48.48333` | `E5-074` (alt. `E5-022`) |

As coordenadas retornadas pela API (`returned.lat`, `returned.lon`, `returned.elevationM`) são armazenadas separadamente das solicitadas (`requested`). Modelos globais representam células de grade; os dois pontos podem compartilhar a mesma célula.

## 2. Chamadas à API externa

- Endpoint: `GET https://api.open-meteo.com/v1/forecast`
- Parâmetros fixos: `timezone=GMT`, `timeformat=unixtime`, `forecast_days=8`, `temperature_unit=celsius`, `wind_speed_unit=kmh`, `precipitation_unit=mm`.
- Um único parâmetro `hourly` por chamada, com variáveis separadas por vírgula.
- Produtos de comparação (`models` explícito): `ecmwf_ifs`, `gfs_global`, `icon_global`, `gem_global`.
- Produto automático (`auto`, sem parâmetro `models`): exclusivamente `precipitation_probability`.

## 3. Significado temporal e validação

- Instantes exportados sempre em ISO 8601 UTC com sufixo `Z`.
- Exibição ao usuário em `America/Sao_Paulo` via `Intl.DateTimeFormat('pt-BR', { hourCycle: 'h23' })`.
- `precipitation` (mm), `precipitation_probability` (%), `wind_gusts_10m` (km/h) e `shortwave_radiation` (W/m²) referem-se à **hora anterior** encerrada em `validAtUtc`.
- Assim, o registro de `2026-12-22T03:00:00.000Z` (`00h` de 22/12 em Buri) corresponde ao intervalo `23h–00h` do dia **21/12**.
- `null` representa ausência real de dado; nunca é convertido em `0`.
- Valores não finitos, percentuais fora de `0–100`, negativos em chuva/vento/rajadas/radiação/CAPE/pressão e vetores desalinhados são isolados por variável sem deslocar índices.

## 4. Algoritmo de consenso (`median-uncalibrated`)

- Para cada variável escalar no mesmo instante UTC, calcula-se a **mediana** dos valores finitos dos 4 modelos individuais (`ecmwf_ifs`, `gfs_global`, `icon_global`, `gem_global`), excluindo o produto `auto`.
- Com quantidade par de valores, usa-se a média dos dois centrais (antes do arredondamento).
- `min` e `max` expressam divergência entre modelos (não margem de erro nem intervalo de confiança).
- Com apenas 1 modelo disponível (`coverage: 'single'`), não há faixa `min–max`.
- **Direção do vento (`wind_direction_10m`)**: nunca se calcula mediana aritmética de ângulos; cada modelo é exibido separadamente. Vento < 2,0 km/h é tratado como calmo.

## 5. Exemplo sintético de exportação JSON

> **Aviso:** o exemplo abaixo é **sintético** (fictício), criado apenas para documentar o esquema e demonstrar a reprodução manual da mediana.

```json
{
  "schemaVersion": "1.0.0",
  "appVersion": "0.1.0",
  "exportedAtUtc": "2026-12-21T15:25:00.000Z",
  "algorithm": {
    "name": "median-uncalibrated",
    "calibrated": false,
    "autoIncludedInConsensus": false,
    "windDirectionMethod": "per_model_no_angular_median"
  },
  "point": {
    "id": "buri-sede",
    "name": "Buri • Sede",
    "latitude": -23.8,
    "longitude": -48.58333,
    "cadastralRef": "E5-051",
    "altCadastralRefs": ["E5-005"]
  },
  "timezone": "America/Sao_Paulo",
  "fromCache": false,
  "freshness": "fresh",
  "consensusByHour": [
    {
      "validAtUtc": "2026-12-21T16:00:00.000Z",
      "localDateKey": "2026-12-21",
      "precipLocalDateKey": "2026-12-21",
      "intervalLabel": "12h–13h",
      "precipitationProbability": 31,
      "precipitation": {
        "median": 0,
        "min": 0,
        "max": 1.7,
        "count": 4,
        "participants": ["ecmwf_ifs", "gfs_global", "icon_global", "gem_global"],
        "wetModelsCount": 1,
        "wetModels": ["gem_global"],
        "valuesByModel": {
          "ecmwf_ifs": 0,
          "gfs_global": 0,
          "icon_global": 0,
          "gem_global": 1.7
        }
      },
      "variables": {
        "temperature_2m": {
          "median": 30.5,
          "min": 28,
          "max": 33,
          "count": 4,
          "participants": ["ecmwf_ifs", "gfs_global", "icon_global", "gem_global"],
          "coverage": "full",
          "valuesByModel": {
            "ecmwf_ifs": 28,
            "gfs_global": 30,
            "icon_global": 31,
            "gem_global": 33
          }
        }
      }
    }
  ]
}
```

### Como reproduzir a mediana a partir do JSON exportado

1. Selecione os valores em `valuesByModel` apenas para os 4 modelos (`ecmwf_ifs`, `gfs_global`, `icon_global`, `gem_global`).
2. Descarte valores `null`.
3. Ordene os valores restantes em ordem crescente.
   - Temperatura do exemplo: `[28, 30, 31, 33]` → quantidade par (4) → `(30 + 31) / 2 = 30.5 °C`.
   - Precipitação do exemplo: `[0, 0, 0, 1.7]` → quantidade par (4) → `(0 + 0) / 2 = 0 mm` (com `wetModelsCount: 1`).
4. Note que `precipitationProbability` (`31%`) vem do produto automático e **nunca** entra na mediana de volume nem é estimada pela fração de modelos com chuva.
