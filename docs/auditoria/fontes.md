# Inventário Consolidado de Fontes Públicas — Buri Tempo

Data da auditoria: `2026-12-21`

Este inventário consolida todas as fontes públicas gratuitas referenciadas ou integradas ao longo das Etapas 01–09, diferenciando **integração ativa verificada** de **referência cadastral / adaptador pendente de validação externa**.

| Fonte | Papel no Buri Tempo | Etapas | Status real atual | Observações / restrições |
|---|---|---|---|---|
| **Open-Meteo Forecast API** (`api.open-meteo.com/v1/forecast`) | Previsão horária operacional: `ecmwf_ifs`, `gfs_global`, `icon_global`, `gem_global` + produto `auto` (`precipitation_probability`) | 01, 02, 05, 06, 08 | **Validada com coleta real** (10/10 produtos em ~5s na Etapa 02) | Uso pessoal não comercial gratuito. `issuedAtUtc` é sempre `null`. `Buri Sede` e `Aracaçu` podem cair na mesma célula em modelos globais. |
| **Open-Meteo Archive / Historical Forecast / Previous Runs / Single Runs** | Séries históricas retrospectivas (`reanalysis`, `stitched_forecast`, `fixed_lead_forecast`, `single_run_forecast`) | 03 | **Implementada (dry-run do piloto validado com 8 chunks)** | Matriz real de suporte por variável/modelo/antecedência exige conferência ao vivo em cargas maiores; respeita reserva de cota do coletor ao vivo. |
| **SP Águas** (antigo DAEE) — `E5-051`, `E5-005`, `E5-074`, `E5-022` | Referência cadastral e postos pluviométricos candidatos em Buri e Aracaçu | 01, 04 | **Somente catálogo (nunca fundidas)** | Operação atual e API pública automatizada **não confirmadas**; coordenadas dos pares coincidem na precisão publicada e os postos permanecem separados. |
| **INMET** (`portal.inmet.gov.br/dadoshistoricos/`, `alertas2.inmet.gov.br`) | Dados históricos anuais (CSV/ZIP) e referência externa de avisos oficiais | 01, 04, 08 | **Link externo / importação manual** | Link de avisos oficiais no rodapé da PWA; coleta automática CAP 1.2 depende de confirmação de formato/licença. |
| **Cemaden** (`mapainterativo.cemaden.gov.br`) | Monitoramento pluviométrico | 01, 04 | **Somente catálogo / referência** | Cobertura pública e método programático em Buri/SP **não confirmados** nesta auditoria. |
| **ANA HidroWeb** | Estações pluviométricas/hidrológicas | 04 | **Somente catálogo / importação manual** | API oficial exige credencial/autorização externa válida. |
| **IPMet / UNESP** (Bauru / Pres. Prudente) | Radar meteorológico regional | 07 | **Catalogada (API numérica não confirmada)** | Proibida extração de `dBZ` a partir de imagens coloridas; zero conversão automática `dBZ → mm/h`. |
| **INPE / CPTEC** | Imagens de satélite e contexto regional | 07, 09 | **Catalogada** | Depende de confirmação de acesso programático contínuo e licença. |
| **NOAA GOES-19** (`ABI-L2-RRQPEF`, `ABI-L2-CMIPF` C13) | Estimativa de chuva por satélite e imagem infravermelha | 07 | **Catalogada (arquivos de referência ~1,34 MB e ~23,7 MB)** | Imagem IR (K→°C) **nunca** é tratada como chuva no solo. Tráfego de C13 pode saturar rapidamente caches pequenos. |
| **ECMWF EC46 / SEAS5 & ERA5 (1991–2020)** | Tendências climáticas semanais, mensais e trimestrais + referência climatológica | 09 | **Schema e motor prontos (`sem_dados` real no banco)** | Depende de carga real da API sazonal (Open-Meteo Seasonal) e/ou CDS; anomalias térmicas nunca usam `%` e nunca são somadas à média ERA5. |

## Pontos de Referência Adotados

| `PointId` | Nome | Latitude | Longitude | Referência cadastral SP Águas |
|---|---|---|---|---|
| `buri-sede` | Buri • Sede | `-23.80000` | `-48.58333` | `E5-051` (secundário: `E5-005`) |
| `aracacu` | Aracaçu | `-23.71667` | `-48.48333` | `E5-074` (secundário: `E5-022`) |

Os dois pontos são sempre consultados, armazenados, avaliados e modelados separadamente.
