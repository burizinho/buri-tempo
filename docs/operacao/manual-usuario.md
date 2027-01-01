# Manual do Usuário — Buri Tempo

O **Buri Tempo** compara previsões meteorológicas públicas gratuitas para **Buri • Sede** (`E5-051`) e **Aracaçu** (`E5-074`), sempre no horário local de Buri (`America/Sao_Paulo`).

## Como ler a previsão principal (aba `Previsão atual`)

- **Seletor de local:** alterne entre `Buri Sede` e `Aracaçu` no topo do cartão principal. O aplicativo lembra sua última escolha no dispositivo e **não** usa GPS.
- **Chuva e probabilidade:**
  - A **porcentagem de chance** vem exclusivamente do produto automático Open-Meteo.
  - O **volume (mm)** é a **mediana** dos 4 modelos independentes (`ECMWF IFS`, `NOAA GFS`, `DWD ICON` e `ECCC GEM`).
  - A faixa **mínimo–máximo** mostra **divergência entre modelos** — não é margem de erro nem intervalo de confiança.
  - Valores de chuva, rajadas e radiação referem-se à **hora anterior** encerrada no horário exibido (ex.: `00h` fecha o intervalo `23h–00h` do dia anterior).
  - Quando a mediana é `0,0 mm` mas algum modelo indica chuva, o cartão avisa quantos modelos preveem precipitação e a faixa.
- **Vento:** a direção é mostrada **por modelo**, sem média angular. Vento abaixo de `2,0 km/h` aparece como calmo.
- **Idade dos dados:** o app diferencia `Salvo neste dispositivo` (< 60 min), `Atualização pendente` (60 min–6 h), `Dados antigos` (> 6 h) e `Previsão vencida` (sem horários futuros).
- **Exportação:** clique em **JSON** no cabeçalho para baixar os dados brutos, normalizados e o consenso da consulta atual em UTF-8.

## Abas adicionais (quando o backend local está ativo)

Se o backend Python (`python -m buri_tempo serve`) não estiver em execução, a aba **Previsão atual** continua funcionando normalmente (modo autônomo) e as demais abas exibem um aviso explicando como iniciar o servidor local.

1. **Histórico e coletor:** acompanha o status do coletor local, cotas e publicações `prospective_live`.
2. **Arquivo meteorológico:** planeja e consulta séries históricas (`piloto`, `base-climatica`, `previsoes`, `rodadas`) sem misturar com o histórico prospectivo.
3. **Estações:** gerencia o catálogo de postos (mantendo `E5-051`, `E5-005`, `E5-074` e `E5-022` separados), importa arquivos CSV com prévia segura e mostra a matriz de compatibilidade.
4. **Precisão:** calcula `MAE`, `RMSE`, viés (`previsto - observado`), `P90`, `Brier` (0–1) e `H/F/M/C` com corte `as-of` rigoroso. Não declara vencedor quando a amostra é insuficiente.
5. **IA Local:** avalia prontidão, treina modelos leves em CPU (JSON + SHA-256) e exige autorização explícita para ativação.
6. **Radar e Satélite:** consulta fontes experimentais (`IPMet`, `INPE/CPTEC`, `GOES-19`) diferenciando `sem cobertura`, `dados antigos`, `sem sinal` e `movimento indeterminado`.
7. **Avisos:** central local de avisos. Após cada coleta, os avisos novos aparecem como notificação do Windows, exceto no horário de silêncio. Nenhum push é enviado para fora do computador.
8. **Clima:** tendências semanais/mensais/trimestrais, tercis e boletim determinístico (`climate_bulletin`).
9. **Diário de chuva:** anote às 7h a chuva das últimas 24 horas (use `0` se não choveu). A comparação usa a última previsão de até 24 h antes do início do período e só aponta o modelo que mais acerta após 20 dias comparados. Salvar de novo a mesma data corrige a leitura.

## Avisos oficiais

Este aplicativo **não substitui** alertas oficiais. Em caso de tempo severo, consulte sempre os [avisos oficiais do INMET](https://alertas2.inmet.gov.br/).
