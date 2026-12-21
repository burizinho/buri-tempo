# Buri Tempo — Etapa 01 (PWA)

Aplicação web instalável (PWA) em português brasileiro para comparação de previsões meteorológicas públicas em **Buri • Sede** (`-23.80000, -48.58333`, ref. `E5-051`) e **Aracaçu** (`-23.71667, -48.48333`, ref. `E5-074`), no fuso `America/Sao_Paulo`.

> **Escopo:** apenas dados públicos gratuitos da [Open-Meteo Forecast API](https://open-meteo.com/en/docs) para uso pessoal não comercial. Sem chave paga, sem cadastro, sem rastreamento e sem GPS.

## Funcionalidades da Etapa 01

- Comparação horária (até 168 horas futuras) entre 4 modelos independentes: **ECMWF IFS**, **NOAA GFS**, **DWD ICON** e **ECCC GEM**.
- Probabilidade horária de precipitação exibida separadamente a partir do **produto automático Open-Meteo** (nunca contada como quinto modelo).
- Consenso por **mediana escalar sem calibração** e faixa **min–max** representando divergência entre modelos.
- Direção do vento exibida separadamente por modelo (nunca mediana angular), com detecção de vento calmo.
- Janela local correta (`America/Sao_Paulo`): chuva, rajadas e radiação referem-se à **hora anterior** (00h fecha o dia anterior).
- Persistência local em **IndexedDB** separada por ponto, com diferenciação de idade (`Salvo neste dispositivo`, `Atualização pendente`, `Dados antigos`, `Previsão vencida`).
- **Exportação JSON UTF-8** com `schemaVersion`, metadados, dados brutos/normalizados e `null` preservado.
- PWA instalável via `vite-plugin-pwa` (Workbox), sem interceptar a API meteorológica por cache genérico.

## Requisitos

- Node.js LTS (testado com `v22.19.0`) e npm (`10.9.3`).

## Instalação e comandos

### Windows PowerShell

```powershell
npm ci
npm run dev
npm run typecheck
npm run lint
npm run test
npm run build
npm run preview
```

### Linux / macOS

```bash
npm ci
npm run dev
npm run typecheck
npm run lint
npm run test
npm run build
npm run preview
```

## Estrutura do projeto

- `src/config` — pontos, modelos, variáveis, unidades, limites e atribuições.
- `src/providers/openMeteo` — montagem de URL, fetch com timeout/retry/`AbortSignal`, validação e adaptação.
- `src/providers/localApi` — cliente tipado opcional para a API local da Etapa 02 (`/api/v1`), com fallback gracioso para o modo autônomo (Open-Meteo direto / IndexedDB).
- `src/domain` — tipos TS, cálculo de tempo/fuso, mediana, divergência, resumos diários, formatação pt-BR e exportação JSON.
- `src/storage` — persistência versionada em IndexedDB com fallback em memória.
- `src/styles`, `src/components`, `src/features/forecast`, `src/features/sources`, `src/hooks` — interface responsiva e acessível.
- `public` — favicon e ícones locais da PWA (`192×192`, `512×512`, `maskable`, `apple-touch-icon`).
- `tests/domain` e `tests/fixtures` — testes unitários Vitest e fixtures sintéticas.
- `docs/contrato.md` e `docs/inventario-fontes.md` — contrato de dados e inventário de fontes.

## Executando com o backend local (Etapa 02)

O frontend funciona de forma autônoma (Etapa 01). Para habilitar **Histórico publicado** e **Status do coletor**, inicie o backend Python em paralelo:

### Windows PowerShell

```powershell
# Terminal 1 — Backend local (http://127.0.0.1:8000)
python -m buri_tempo collect
python -m buri_tempo serve

# Terminal 2 — Frontend (proxy /api -> http://127.0.0.1:8000)
npm run dev
```

### Linux / macOS

```bash
# Terminal 1 — Backend local (http://127.0.0.1:8000)
python -m buri_tempo collect
python -m buri_tempo serve

# Terminal 2 — Frontend (proxy /api -> http://127.0.0.1:8000)
npm run dev
```

Se a API local estiver desligada, a interface continua exibindo normalmente a previsão atual via Open-Meteo e o cache local em IndexedDB.

## Arquivo meteorológico histórico (Etapa 03)

A aba **Arquivo meteorológico** consome os endpoints `/api/v1/archive/*` para planejar, acompanhar e exportar séries históricas (`reanalysis`, `stitched_forecast`, `fixed_lead_forecast` e `single_run_forecast`), separadas do histórico prospectivo (`prospective_live`).

```powershell
# Inspecionar catálogo e planejar importação piloto (dry-run)
$env:PYTHONPATH = "src"
python -m buri_tempo archive catalog
python -m buri_tempo archive plan --profile piloto --dry-run

# Salvar plano, executar fila local e exportar CSV/JSON
python -m buri_tempo archive plan --profile piloto --save
python -m buri_tempo archive worker --until-idle
python -m buri_tempo archive coverage
python -m buri_tempo archive export --format csv --output arquivo-piloto.csv
```

Consulte `docs/fontes-historicas.md`, `docs/importacao-historica.md`, `docs/contrato-historico.md` e `docs/validacao-etapa-03.md` para detalhes completos.

## Estações meteorológicas e pluviômetros (Etapa 04)

A aba **Estações** consome `/api/v1/stations*`, `/api/v1/station-imports*` e `/api/v1/observations*` para gerenciar o catálogo oficial (incluindo as referências candidatas SP Águas `E5-051`, `E5-005`, `E5-074` e `E5-022` mantidas separadas), importar séries locais com prévia/auditoria e verificar compatibilidade temporal/física com previsões arquivadas.

```powershell
$env:PYTHONPATH = "src"
python -m buri_tempo stations sources
python -m buri_tempo stations list --point buri-sede --radius-km 50
python -m buri_tempo stations preview --file ./exemplo.csv --source sp-aguas --station E5-051
python -m buri_tempo stations compatibility --point buri-sede
```

Consulte `docs/estacoes-fontes.md`, `docs/estacoes-importacao.md`, `docs/estacoes-qualidade.md`, `docs/contrato-etapa-05.md` e `docs/validacao-etapa-04.md`.

## Avaliação da precisão das previsões (Etapa 05)

A aba **Precisão** consome `/api/v1/verification/*` para calcular métricas (`MAE`, `RMSE`, viés, `P90`, `Brier` 0–1, tabela de contingência `H/F/M/C`, `POD`, `FAR`, `CSI`) usando corte temporal `as-of` rigoroso e guarda honesta `amostra_insuficiente`.

```powershell
$env:PYTHONPATH = "src"
python -m buri_tempo verify run --point buri-sede --source prospective_live --variable precipitation --threshold-mm 0.1
python -m buri_tempo verify runs
python -m buri_tempo verify metrics --run-id <RUN_ID>
python -m buri_tempo verify ranking --run-id <RUN_ID>
python -m buri_tempo verify export --run-id <RUN_ID> --format csv --output verificacao.csv
```

Consulte `docs/metodologia-verificacao.md`, `docs/contrato-etapa-06.md` e `docs/validacao-etapa-05.md`.

## IA meteorológica local em CPU (Etapa 06)

A aba **IA Local** consome `/api/v1/ml/*` para avaliar prontidão de dados reais, treinar candidatos leves em CPU (sem `pickle`, artefatos JSON com verificação SHA-256), acompanhar execuções em modo *shadow*, exigir autorização explícita para ativação (ganho >= 2% e IC 95% bootstrap > 0) e reverter em 1 operação auditada.

```powershell
$env:PYTHONPATH = "src"
python -m buri_tempo ml readiness --point buri-sede
python -m buri_tempo ml train --point buri-sede --variable temperature_2m
python -m buri_tempo ml models
python -m buri_tempo ml monitoring
```

Consulte `docs/ia-local.md`, `docs/contrato-etapa-07.md` e `docs/validacao-etapa-06.md`.

## Radar, satélite e nowcasting 0–120 min (Etapa 07)

A aba **Radar e Satélite** consome `/api/v1/remote/*` em modo experimental paralelo (`ipmet-unesp`, `inpe-cptec`, `noaa-goes19`), com estados distintos (`sem_cobertura`, `dados_antigos`, `sem_sinal_acima_limiar`, `movimento_indeterminado`, `ok`), projeções `persistence`/`translation`/`local_blocks` e verificação `CSI`/`POD`/`FAR`/`MAE`/`FSS`.

Consulte `docs/fontes-sensoriamento.md`, `docs/nowcasting.md`, `docs/contrato-etapa-08.md` e `docs/validacao-etapa-07.md`.

## Central de avisos e Web Push (Etapa 08)

A aba **Avisos** consome `/api/v1/alerts*`, `/api/v1/alert-rules`, `/api/v1/alert-preferences` e `/api/v1/push/*` em modo seguro `dry_run` (`PUSH_ENABLED=false` por padrão; sem envio real e com endpoints mascarados). Consulte `docs/avisos-e-push.md`, `docs/contrato-etapa-09.md` e `docs/validacao-etapa-08.md`.

## Instalação da PWA

1. Gere e sirva a build de produção (`npm run build && npm run preview`) em `localhost` ou HTTPS.
2. **Android (Chrome/Edge):** toque no menu do navegador e selecione **Instalar app** / **Adicionar à tela inicial**.
3. **iOS (Safari):** toque em **Compartilhar** e selecione **Adicionar à Tela de Início**.
4. O modo offline requer pelo menos uma carga inicial bem-sucedida para salvar a última previsão e o app shell.

## Limitações conhecidas

- A API Open-Meteo não informa o horário de emissão de cada rodada (`issuedAtUtc: null`).
- Buri • Sede e Aracaçu podem compartilhar a mesma célula de grade nos modelos globais.
- O aplicativo não recebe medições em tempo real de estações locais (SP Águas, INMET ou Cemaden) e não emite alertas oficiais. Consulte os [avisos oficiais do INMET](https://alertas2.inmet.gov.br/).
- Não há calibração estatística, pesos aprendidos ou banco histórico nesta etapa.

## Termos e atribuições

- Previsões via [Open-Meteo](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) quando aplicável; uso não comercial gratuito).
- Modelos: ECMWF IFS (CC BY 4.0), NOAA GFS (domínio público), DWD ICON (CC BY 4.0), ECCC GEM (Open Government Licence — Canada).
