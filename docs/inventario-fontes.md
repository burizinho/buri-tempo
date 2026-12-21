# Inventário de Fontes — Buri Tempo (Etapa 01)

Data de registro: `2026-12-21`

Este inventário distingue claramente a fonte **ativa** nesta etapa (Open-Meteo Forecast API) das fontes **cadastrais e de referência** (ainda não integradas para leitura em tempo real).

| Fonte | URL | Entidade | Papel na Etapa 01 | Estado da verificação |
|---|---|---|---|---|
| Open-Meteo Forecast API | https://open-meteo.com/en/docs | Open-Meteo | **Ativa** — previsões horárias dos 4 modelos + probabilidade automática | Contrato implementado; validação ao vivo pendente de execução em rede |
| SP Águas (Pluviométricos) | https://ph.spaguas.sp.gov.br/Pluviometricos | SP Águas (antigo DAEE) | **Referência cadastral** — postos locais de Buri/SP | Não verificado ao vivo nesta sessão |
| INMET (Dados históricos / Avisos) | https://portal.inmet.gov.br/dadoshistoricos/ e https://alertas2.inmet.gov.br/ | INMET | **Referência externa** — avisos oficiais e estações regionais candidatas | Não verificado ao vivo nesta sessão |
| Cemaden (Mapa Interativo) | https://mapainterativo.cemaden.gov.br/ | Cemaden | **Referência externa** — monitoramento pluviométrico | Não verificado ao vivo nesta sessão |

## 1. Open-Meteo (Fonte ativa)

- **Endpoint:** `GET https://api.open-meteo.com/v1/forecast`
- **Termos:** https://open-meteo.com/en/terms (uso pessoal não comercial gratuito; atribuir Open-Meteo e provedores conforme CC BY 4.0 quando aplicável)
- **Atualização de modelos:** https://open-meteo.com/en/docs/model-updates
- **Produtos utilizados:**
  - `ecmwf_ifs` (ECMWF IFS — CC BY 4.0)
  - `gfs_global` (NOAA GFS — domínio público)
  - `icon_global` (DWD ICON — CC BY 4.0)
  - `gem_global` (ECCC GEM — Open Government Licence — Canada)
  - Produto automático (sem parâmetro `models`) — somente `precipitation_probability`
- **Variáveis solicitadas nos 4 modelos:** `temperature_2m`, `relative_humidity_2m`, `dew_point_2m`, `apparent_temperature`, `precipitation`, `pressure_msl`, `cloud_cover`, `wind_speed_10m`, `wind_direction_10m`, `wind_gusts_10m`, `shortwave_radiation`, `cape`.
- **Unidades e fuso:** `°C`, `mm`, `km/h`, `%`, `hPa`, `W/m²`, `J/kg`, `°`; requisitado em `GMT` (`unixtime`) e exibido em `America/Sao_Paulo`.
- **Horizonte:** até 168 horas futuras (`forecast_days=8`).
- **Limitações / lacunas conhecidas:**
  - A API não informa o horário exato de emissão (`issuedAtUtc: null`); `generationtime_ms` é apenas tempo de processamento.
  - Buri • Sede (`-23.80000, -48.58333`) e Aracaçu (`-23.71667, -48.48333`) podem cair na mesma célula de grade em modelos globais.
  - `pressure_msl` é pressão reduzida ao nível do mar, não pressão local medida.
  - `cape` isolado não fundamenta alerta de tempestade.

## 2. SP Águas — Postos de referência cadastral

| Código | Localidade | Situação |
|---|---|---|
| `E5-051` | Buri • Sede | Referência adotada no app (coordenadas `-23.80000, -48.58333`); operação atual e série histórica **não verificadas** |
| `E5-005` | Buri • Sede | Código secundário a conferir em etapa posterior (distinção de série vs `E5-051` **não verificada**) |
| `E5-074` | Aracaçu | Referência adotada no app (coordenadas `-23.71667, -48.48333`); operação atual e série histórica **não verificadas** |
| `E5-022` | Aracaçu | Código secundário a conferir em etapa posterior (distinção de série vs `E5-074` **não verificada**) |

> O cadastro de um posto não comprova operação atual nem disponibilidade de dados em tempo real. O **Buri Tempo (Etapa 01)** não exibe medições locais desses postos.

## 3. INMET e Cemaden

- **INMET:** o rodapé do app disponibiliza link direto para os [avisos oficiais do INMET](https://alertas2.inmet.gov.br/). A seleção de estações regionais candidatas (com análise de distância e altitude) fica prevista para etapas posteriores.
- **Cemaden:** cobertura pública no município de Buri/SP e método de obtenção programática marcados como **não verificados** nesta etapa.
