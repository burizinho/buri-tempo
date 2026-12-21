# Buri Tempo — Etapa 09 de 10
## Tendências climáticas semanais, mensais e trimestrais

**Instrução ao Codex** — Implemente no repositório aberto a área Tendências climáticas. Entregue coleta real, arquivo de edições, cálculos reproduzíveis, validação retrospectiva, API, CLI, painel responsivo, boletim e testes. Faça uma carga piloto isolada para os dois pontos, execute a aplicação, inspecione o resultado e corrija as falhas. Não encerre com uma proposta, tela estática ou dados fictícios.

## 1. Resultado esperado

O usuário deve conseguir responder, para Buri • Sede e Aracaçu:

- As próximas semanas tendem a ser mais quentes, frias, úmidas ou secas que o habitual para a época?
- Qual é a diferença prevista de temperatura e de precipitação em relação à referência declarada?
- Quais meses e trimestres têm informação utilizável? Há sinal predominante ou grande dispersão?
- Quanto já choveu no período observado e como isso se compara aos mesmos dias de anos anteriores?
- Como a previsão mudou entre duas edições? Há evidência de que o produto supera a climatologia na região?

Preserve a distinção entre previsão do tempo, tendência de um período e cenário climático de décadas. Não anuncie o dia exato de chuva a meses de distância. Um mês com chuva abaixo da média pode incluir temporais. Uma tendência de déficit de precipitação, por si só, não é diagnóstico de seca agrícola, hidrológica ou emergência.

**Escopo inicial** — semanas de 1 a 6 quando disponíveis, mês corrente e meses seguintes efetivamente publicados, trimestres móveis completos e histórico de referência. A meta de interface é alcançar cerca de seis meses, sem preencher artificialmente o horizonte. Não extrapole o último valor. Não avance para a etapa 10 de auditoria geral.

## 2. Integração com as etapas anteriores

1. Leia AGENTS.md, README, estado do Git, migrations, documentação e testes. Procure docs/contrato-etapa-09.md, docs/contrato-historico.md, docs/estacoes-qualidade.md, docs/metodologia-verificacao.md e docs/alertas-regras.md. Confira o código real e preserve alterações do usuário.
2. Execute a suíte existente antes das mudanças. Faça backup verificável antes de migrar e teste a migração em cópia isolada. Não apague edições, observações, resultados ou configurações anteriores.
3. Reutilize Python, FastAPI, banco instalado, migrations aditivas, fila persistente, controle de cotas, CLI, PWA, service worker e biblioteca de gráficos. Mantenha o projeto executável localmente em CPU sem GPU, conta paga ou assinatura comercial. Use apenas dados públicos gratuitos para o uso pretendido.
4. Use a etapa 02 para coleta e rastreabilidade, a 03 para ERA5 e séries arquivadas, a 04 para medições elegíveis, a 05 para verificação e a 08 para boletins internos. Não altere pesos, modelos ativos da etapa 06, projeções de duas horas da etapa 07 ou regras de alerta imediato.
5. Se faltar uma integração, implemente a menor interface compatível. Se faltarem dados, exponha o diagnóstico. Não substitua estação por reanálise, não estenda a previsão de sete dias repetindo valores nem faça uma mistura implícita de sistemas.
6. Não publique o projeto externamente, não crie contas, não aceite licenças em nome do usuário, não instale tarefas permanentes nem envie notificações reais nesta entrega.

## 3. Fontes públicas e contrato de acesso

| Fonte | Função | Tratamento |
|---|---|---|
| [Open-Meteo Seasonal Forecast API](https://open-meteo.com/en/docs/seasonal-forecast-api) | Anomalias semanais e mensais e, quando úteis, trajetórias dos membros | Fonte inicial obrigatória. Conferir [termos](https://open-meteo.com/en/terms), cotas, atribuição e uso não comercial |
| [Open-Meteo Historical Weather](https://open-meteo.com/en/docs/historical-weather-api) | Referência de grade ERA5 | Reutilizar arquivo da etapa 03 antes de nova consulta |
| [Copernicus Climate Data Store](https://cds.climate.copernicus.eu/datasets/seasonal-monthly-single-levels) | Investigar previsões sazonais arquivadas e retrospectivas do mesmo sistema | Implementar acesso autorizado quando disponível e importação local de arquivo documentado. Não depender de credenciais para a aba básica |
| [INMET](https://portal.inmet.gov.br/) e [CPTEC/INPE](https://clima.cptec.inpe.br/) | Prognósticos regionais, boletins e contexto climático | Exibir emissor, abrangência, validade e link. Não extrair números de Buri de mapas sem contrato quantitativo |
| [CPTEC — ENOS](https://clima.cptec.inpe.br/enos) | Contexto sobre El Niño, La Niña e neutralidade | Separar situação observada de previsão e evitar conclusões determinísticas locais |

Revise as fontes durante a implementação. Documente endpoint, formato, frequência, cobertura por produto, versão do sistema, período climatológico, termos, data de consulta e limitações. Não use um modelo climático de projeções de longo prazo como substituto de previsão sazonal inicializada.

### 3.1 Pontos e sondagens reais

| Ponto | ID | Latitude | Longitude |
|---|---|---:|---:|
| Buri • Sede | buri-sede | -23.80000 | -48.58333 |
| Aracaçu | aracacu | -23.71667 | -48.48333 |

Comece pelas consultas reproduzíveis abaixo. Use cliente HTTP com parâmetros estruturados. A primeira e a segunda pedem anomalias. A terceira verifica o formato diário por membro, não a probabilidade de um trimestre.

```text
https://seasonal-api.open-meteo.com/v1/seasonal?latitude=-23.8&longitude=-48.58333&weekly=temperature_2m_anomaly,precipitation_anomaly&monthly=temperature_2m_anomaly,precipitation_anomaly
https://seasonal-api.open-meteo.com/v1/seasonal?latitude=-23.71667&longitude=-48.48333&weekly=temperature_2m_anomaly,precipitation_anomaly&monthly=temperature_2m_anomaly,precipitation_anomaly
https://seasonal-api.open-meteo.com/v1/seasonal?latitude=-23.8&longitude=-48.58333&daily=temperature_2m_mean,precipitation_sum&forecast_days=14
```

Sondagem realizada em 21/12/2026 na preparação deste documento. Estes valores são exemplos de contrato e não resultados dos testes do código a desenvolver.

| Consulta | Célula retornada | Semanas com valores | Meses com valores |
|---|---|---:|---:|
| Sede | -23.747074, -48.750000 | 6 de 27 datas | 6 de 6 datas |
| Aracaçu | -23.747074, -48.375000 | 6 de 27 datas | 6 de 6 datas |

Na amostra, as duas anomalias tinham seis valores semanais e seis mensais por ponto. As unidades eram K e mm. O eixo mensal da sede começou em dezembro de 2026 e terminou em maio de 2027. Isso inclui o mês em andamento. A tentativa de usar precipitation_sum no parâmetro weekly retornou HTTP 400. Não deduza suporte semanal pelo suporte diário. Reconfira o contrato atual e registre alterações sem forçar os números desta amostra.

### 3.2 Sistema e horizonte

- A documentação consultada descreve previsões semanais do ECMWF EC46 e mensais do SEAS5. A combinação padrão de previsão diária pode mudar de sistema ao longo do horizonte. Identifique a origem de cada bloco e não trate o produto combinado como uma rodada homogênea.
- A documentação distingue a quantidade de membros usada nos agregados nativos da quantidade de trajetórias individualmente distribuídas. Nunca derive a contagem da grade semanal contando colunas de outro produto. Leia metadados, enumere membros e assinale o que não puder confirmar.
- Registre cada célula devolvida, altitude, resolução declarada e distância ao ponto. As duas localidades podem receber células diferentes apesar da proximidade. Não interpretar a diferença como prova de microclima. Se a célula for a mesma, não apresentar duas evidências independentes.
- O resumo semanal ou mensal pode conter somente anomalias. Não deduzir probabilidades de tercis, quantis ou acumulados absolutos de um único valor médio.
- Verifique a convenção de início e fim das datas agregadas. Conserve o rótulo original. Não converta uma data civil sem horário para meia-noite UTC e depois para o dia anterior em Buri.

## 4. Coleta, banco e versões

Separe o módulo em catálogo, adaptadores, normalização, produtos por membro, climatologia, verificação, boletins, API e CLI. Use o agendador existente. Não faça consultas externas por abertura de tela, gráfico, ponto ou aba.

1. Implemente inspeção e simulação de custo antes de cargas em massa. Reaproveite o orçamento de requisições das etapas 02 e 03 com margem para a coleta horária. Priorize a atualização operacional. Não baixe trinta anos nem todos os membros globais automaticamente.
2. Agende a verificação semanal conforme a cadência do EC46, que pode ser diária, e a mensal conforme a publicação do SEAS5. Consulte a documentação vigente. Não confunda a duração do período previsto com a frequência das atualizações. Quando o mesmo endpoint devolver produtos de cadências diferentes, versione blocos independentes.
3. Implemente timeout, pausa persistente em 429, Retry-After e tentativas limitadas para falhas transitórias. Um 400 exige conferir parâmetros. Preserve o último conjunto válido e sua idade. Falha mensal não deve apagar a previsão semanal válida ou vice-versa.
4. Grave corpo original compactado, hash, origem, versão, parâmetros sanitizados, horário de coleta, inicialização quando conhecida, emissão quando conhecida e primeira disponibilidade local. Não invente datas de emissão a partir do calendário nominal. Não use generationtime_ms como horário da rodada.
5. Normalize por produto, sistema, versão, variável, edição, membro ou estatística, unidade, janela alvo e ponto. Distinga tempo de referência, validade e antecedência. Proteja séries de atualização parcial e mantenha o vínculo com o arquivo bruto.
6. Uma nova consulta idêntica atualiza o registro de verificação sem criar boletim repetido. Se a fonte confirmar nova edição com valores idênticos, preserve sua identidade. Correção de edição anterior cria revisão. Nenhuma revisão pode modificar retroativamente o que foi mostrado.
7. Resolva o horizonte por variável e janela usando somente valores finitos válidos. Preserve lacunas internas, zeros, anomalias negativas e campos ausentes. Não interrompa no primeiro null se houver períodos posteriores válidos. Um HTTP 200 sem dados utilizáveis não é sucesso científico.
8. Separe “última consulta”, “última edição” e “período válido”. Considere a cadência de cada produto ao sinalizar atraso. Edição antiga pode permanecer visível como arquivo, jamais como atualização nova.

### Estruturas mínimas sugeridas

| Estrutura | Conteúdo |
|---|---|
| climate_products | Provedor, sistema, versão, frequência, grade, unidade e climatologia de referência |
| climate_editions | Identidade, revisão, inicialização, disponibilidade, hash, diagnóstico e bloco original |
| climate_values | Ponto, célula, alvo, janela, membro, estatística, variável, valor e qualidade |
| climate_baselines | Origem, período, instrumento ou grade, contagens, distribuição, quantis e regra de completude |
| climate_outlooks | Produto derivado, entradas congeladas, fórmula, faixa e condições de exibição |
| climate_verification | Protocolo, edições, previsões retrospectivas, referência, métricas e evidência |
| climate_bulletins | Edição, ponto, texto estruturado, validade, versão e vínculo com a central |

Crie índices por local, sistema, edição, validade e variável. Garanta idempotência com chave canônica inclusive quando houver campos nulos. Faça gravações curtas e recuperação de jobs interrompidos. Inclua os novos registros no backup, diagnóstico e restauração isolada.

## 5. Climatologia e cálculos

### 5.1 Três referências independentes

1. **Climatologia do modelo** — base histórica do próprio sistema usada nas anomalias distribuídas. Preserve o período informado pelo fornecedor. Caso o período exato seja desconhecido, declare isso. Não rotule automaticamente como 1991–2020.
2. **Referência de grade do projeto** — use ERA5 de 1991–2020 quando disponível na etapa 03. Identifique como estimativa de grade, não como normal oficial de um posto.
3. **Referência instrumental** — calcule somente com medições elegíveis da etapa 04, separando sensores, mudanças de local e séries regionais. Não una postos com coordenadas coincidentes para alongar artificialmente o histórico.

Exiba o nome da referência em cada cartão e exportação. Não some uma anomalia do EC46 ou SEAS5 à média observada local ou ERA5 para fabricar previsão absoluta. Só permita reconstrução quando o valor de base for da mesma climatologia, variável, janela, unidade e sistema, com regra comprovada. Se apenas a anomalia nativa existir, ela já é um produto exibível.

### 5.2 Agregação e qualidade

- Para cada ano, calcule totais completos de precipitação e médias de temperatura com pesos pela duração válida. Depois construa a distribuição entre anos para o mesmo mês ou trimestre. Não trate todas as horas como anos independentes.
- Padrão conservador do projeto: exigir 24 dos 30 anos completos para exibir a referência 1991–2020 como suficientemente coberta. Mostrar N, anos ausentes e metodologia. Com menos dados, permitir resumo exploratório com rótulo de cobertura parcial. O limiar é uma escolha configurável do projeto, não uma norma oficial.
- Calcule média, mediana, percentis 10, 33⅓, 66⅔ e 90, com método de quantil versionado. Use anomalia absoluta = valor − média de referência. Percentual de desvio da chuva = 100 × (valor − média) / média somente se a média for positiva e estável. Para referência zero, retorne null e mostre a diferença em mm. Nunca use porcentagem para anomalia térmica.
- Uma diferença de +1,5 K equivale a +1,5 °C de anomalia. Não subtraia 273,15 de uma diferença. Para temperatura absoluta em kelvin, converta corretamente. Uma anomalia negativa de chuva é válida, um acumulado absoluto negativo exige revisão.
- Para produtos de precipitação em taxa, confirme se a unidade é mm/dia, m/s ou outra, além da janela. Converta para volume apenas com semântica e duração documentadas. Um campo em mm já acumulado não deve ser multiplicado pelo número de dias.
- Defina a semana pelas datas do produto. Não suponha semana civil, semana iniciada no dia da consulta ou seis janelas sempre completas. Separe período em curso de períodos integralmente futuros.
- Para mês corrente, compare o observado até o último intervalo fechado com os mesmos dias históricos, sem usar o mês inteiro como denominador de progresso. Não some o observado a uma previsão mensal que já inclui os dias passados. Uma combinação só pode usar intervalos comprovadamente disjuntos e deve ter rótulo próprio.
- Trimestres móveis usam três meses civis completos e consecutivos, inclusive dezembro–janeiro–fevereiro. Some os acumulados e calcule temperatura ponderada pela duração. Não agregue médias mensais com pesos iguais quando os períodos tiverem comprimentos distintos. Trate fevereiro bissexto, meses sem dados, viradas de ano e regras históricas do fuso.
- Nunca some três anomalias de produtos ou edições diferentes. Uma anomalia trimestral derivada de anomalias mensais de totais exige referência compatível em todos os meses. Sem evidência de compatibilidade, exiba os meses separadamente.

## 6. Conjuntos de previsões, tercis e períodos secos

### 6.1 Produtos condicionados aos dados existentes

Implemente três níveis independentes. O painel básico deve funcionar mesmo quando os arquivos necessários aos demais níveis não estiverem disponíveis.

| Nível | Dados mínimos | Saída permitida |
|---|---|---|
| A | Anomalia nativa válida | Desvio do período em relação à climatologia do modelo |
| B | Trajetórias completas e identificadas de membros | Distribuição do conjunto, mediana, P10–P90 e frequência bruta de eventos |
| C | Probabilidades publicadas com definição verificável ou conjunto com reforecasts compatíveis | Tercis identificados por origem, com validação e calibração declaradas separadamente |

- Leia as chaves de membros da resposta e identifique controle, média e membros perturbados conforme documentação. Não conte a série sem sufixo duas vezes. Não inclua média do conjunto como membro. Não trate o número de membros de uma rodada como número de anos de teste.
- Agregue primeiro cada trajetória ao período desejado e depois calcule os quantis entre membros. Para trimestre, exija três meses da mesma inicialização e identidade de membro consistente. Não some percentis mensais nem calcule probabilidade trimestral pela média das três probabilidades mensais.
- Não conecte o membro 01 do EC46 ao membro 01 do SEAS5. Selecione explicitamente um único sistema ou restrinja o período à parte documentada. Se a continuidade não puder ser estabelecida, suspenda o produto derivado.
- Para frequências brutas use membros válidos completos divididos pelo total de membros válidos. Registre também o total esperado e exclusões. Padrão inicial: exigir 80% dos membros esperados e pelo menos 20 membros completos para divulgar frequências derivadas. Se o total esperado for desconhecido, mostrar contagem e limitar a análise a diagnóstico.
- Intervalo P10–P90 descreve a dispersão das simulações. Não lhe atribua cobertura observacional garantida. Não chamar frequência bruta de previsão calibrada.

### 6.2 Tercis

Calcule os limites de um terço e dois terços da distribuição histórica do sistema para o mesmo calendário, horizonte e variável. Para verificar o resultado observado, use os limites históricos próprios da referência de verificação. Sem retrospectivas compatíveis, não classifique diretamente membros brutos de um modelo enviesado segundo os limites de uma estação.

- Categorias: abaixo se x < q1, dentro se q1 ≤ x ≤ q2, acima se x > q2. Trate empates explicitamente. Com q1 = q2, concentração em zero ou distribuição degenerada, sinalize a limitação e não force três classes equiprováveis.
- Para precipitação, exibir “abaixo da faixa habitual”, “na faixa habitual” e “acima da faixa habitual”. Para temperatura, usar “mais frio”, “na faixa habitual” e “mais quente”, sempre informando a referência.
- As três probabilidades devem somar 1 antes do arredondamento, dentro da tolerância numérica. Para exibir inteiros somando 100%, distribuir o resíduo pelo método dos maiores restos. Preservar valores originais no JSON.
- Não destacar a categoria de maior percentual como certeza. Como regra editorial inicial, se a maior probabilidade for inferior a 45% ou a diferença para a segunda for inferior a 10 pontos percentuais, escrever “Sem tendência predominante”. Documente que é uma convenção de apresentação, não prova estatística de habilidade.
- Não inferir probabilidades a partir de cores de boletins, valores de anomalia isolados ou texto regional. Distinguir produto oficial, cálculo bruto do Buri Tempo e resultado calibrado fora da amostra.

### 6.3 Sequências secas e contexto regional

Defina dia seco inicialmente como precipitação < 1 mm em dia completo, com limiar configurável e documentado. Calcule a maior sequência consecutiva e a frequência de pelo menos sete dias secos somente quando existirem trajetórias diárias consistentes. Dados faltantes não são dias secos. Uma sequência iniciada antes da janela ou ainda em andamento deve ser marcada como truncada.

Apresente separadamente sequência observada, estimativa do conjunto e anomalia mensal. Não reconstrua dias secos a partir de total mensal. Não emita alerta automático de estiagem.

Para ENOS, mostre apenas fase, período, fonte e natureza observada ou prevista do índice quando confirmados. Não aplique multiplicadores arbitrários à chuva de Buri. Se um prognóstico regional divergir do modelo, mostre os dois com área, data e referência, sem fabricar consenso.

## 7. Verificação retrospectiva

Reutilize a etapa 05, adaptando a unidade amostral a meses, estações e anos de inicialização. Não use o número de horas, membros ou municípios como substituto de anos independentes.

1. Separe edições arquivadas prospectivamente, reforecasts do mesmo sistema, análises históricas e boletins emitidos. Reforecast é uma simulação retrospectiva. Não declare que o Buri Tempo publicou esses valores no passado.
2. Antes de calcular, congele variável, sistema, versão, local, célula ou posto, calendário, antecedência, referência e cobertura. Use medições locais compatíveis quando disponíveis. Avaliação contra ERA5 é diagnóstico de grade. Uma estação regional mantém seu rótulo regional.
3. Compare as mesmas datas e períodos entre candidatos e climatologia. Calcule MAE, viés e RMSE para temperatura e chuva em unidades físicas. Para comparar anomalias, alinhe as referências e as janelas documentadas.
4. Para tercis, calcule Brier por categoria e Ranked Probability Score normalizado. Na ordem abaixo, dentro e acima, forme F1 = p1 e F2 = p1+p2. Converta a classe observada em indicadores cumulativos O1 e O2. RPS = ((F1−O1)² + (F2−O2)²)/2. Calcule RPSS = 1 − média(RPS do modelo)/média(RPS da climatologia). Denominador zero resulta em null. Admitir habilidade negativa.
5. A climatologia de comparação deve ser construída sem usar o resultado avaliado. Estime limites, frequências e correções dentro de cada partição de treino. Prefira janelas históricas crescentes com teste em anos posteriores. Uma análise excluindo o ano avaliado mas usando anos futuros deve ser rotulada como diagnóstico retrospectivo.
6. Para janelas trimestrais sobrepostas, agrupe episódios por ano ou estação de início, retire sobreposição entre treino e teste e reamostre blocos de anos. Não trate três meses compartilhados por vários prognósticos como observações independentes. Registre incerteza e sensibilidade.
7. Comece com pelo menos 20 anos distintos e ao menos cinco ocorrências observadas por categoria para considerar uma conclusão sobre tercis. São condições mínimas configuráveis, não garantia de significância. Exija evidência pareada estável e intervalo de ganho favorável antes de destacar superioridade. Se houver poucos anos ou não houver arquivo do sistema, exiba “Precisão sazonal ainda não demonstrada”.
8. Não ajuste a calibração da etapa 06 nem treine novos modelos em produção. Se uma correção sazonal experimental for implementada, mantenha-a separada, versionada e sujeita a teste independente. Não publique percentual de acerto sem amostra, alvo e período explícitos.

## 8. PWA e boletins

Crie a aba **Tendências climáticas**, distinta da previsão de sete dias. Use português brasileiro e linguagem acessível. A primeira tela deve informar o período, qual referência está sendo usada, o que mudou em relação à edição anterior e quais conclusões são possíveis.

- **Semanas** — cartões com datas completas, desvio térmico e de precipitação, indicação de semana em andamento, fonte, edição e lacunas. Não mostrar datas vazias como previsão de 0 mm.
- **Meses e trimestres** — gráfico divergente em torno de zero para anomalias, barras separadas para totais disponíveis e barras de 100% para tercis válidos. Mostrar números e legenda, sem depender só de cores. Oferecer tabela acessível.
- **Histórico** — consultar referências por mês, ano e estação. Permitir comparar o mês corrente com o mesmo trecho histórico. Exibir completude, período de referência, distribuição e tamanho da amostra.
- **Sequências secas** — último intervalo observado completo e cenários diários quando suportados. Explicar por que pode faltar previsão da duração de uma estiagem.
- **Mudanças de edição** — comparar apenas janelas idênticas, mesma unidade, sistema e referência. Informar variação em °C, mm ou pontos percentuais. Destacar mudanças de sistema sem calcular diferenças incompatíveis.
- **Qualidade e método** — mostrar células geográficas, resolução, número de membros, base histórica, verificação, idade das fontes e motivos de indisponibilidade. Incluir ajuda para “anomalia”, “tercil”, “membro” e “referência”.
- **Exportações** — JSON versionado, CSV UTF-8 e boletim HTML imprimível, com local, datas, fonte, referências, incertezas e link para metodologia. Preservar números negativos e neutralizar fórmulas em campos textuais de CSV.
- **Offline** — reabrir a última edição com aviso de arquivo e data. Não alterar o momento da coleta ao ler o cache. Testar teclado, toque, zoom de 200%, movimento reduzido e larguras de 390, 768 e 1440 px.

### Boletim na central da etapa 08

Implemente categoria independente climate_bulletin. Use texto determinístico e rastreável, sem LLM. Exemplo sintético: “Para fevereiro, o modelo indica temperatura média 0,8 °C acima de sua referência. A tendência vale para o mês e não determina o tempo de um dia específico.”

Um boletim por edição relevante, ponto e janela. Não repetir por consulta, reconstrução ou troca de aba. Atualizar revisões preservando histórico. Não classificar como urgência, disparar regra de chuva iminente ou aproveitar permissão de outra categoria. Manter push externo desligado por padrão e durante todo o piloto. Se a central estiver indisponível, preservar a consulta climática.

## 9. API e comandos de execução

Crie rotas locais sob /api/v1/climate. Reutilize paginação, autenticação, validação e limitações do projeto. GET deve ler dados locais sem iniciar downloads. Não aceitar URLs ou caminhos arbitrários.

| Método e rota | Resultado |
|---|---|
| GET /sources | Produto, versão, acesso, cobertura e última consulta |
| GET /outlook | Períodos por ponto, frequência, edição, variável e estado |
| GET /editions | Histórico paginado e disponibilidade por bloco |
| GET /compare | Alterações entre edições compatíveis |
| GET /baseline | Distribuição, referência, percentis, completude e anos usados |
| GET /dry-spells | Sequências observadas e cenários válidos, separados |
| GET /verification | Protocolo, amostra, resultados e impedimentos |
| GET /bulletins e GET /export | Boletins e exportações rastreáveis |
| POST /jobs/preview e POST /jobs | Estimar e iniciar coleta idempotente autorizada |

Entregue CLI equivalente aos exemplos. Documente ambiente virtual, diretório de trabalho, seleção de banco piloto e início do worker em Windows PowerShell e Linux/macOS.

```powershell
python -m buri_tempo climate sources
python -m buri_tempo climate plan --profile piloto --dry-run
python -m buri_tempo climate fetch --profile piloto --once
python -m buri_tempo climate inspect --point buri-sede
python -m buri_tempo climate inspect --point aracacu
python -m buri_tempo climate baseline --source era5 --from 1991 --to 2020 --dry-run
python -m buri_tempo climate verify --profile retrospectivo
python -m buri_tempo climate bulletin --point buri-sede --dry-run
python -m buri_tempo climate export --point buri-sede --format json --output tendencia.json
```

Crie os perfis referenciados. O modo dry-run não baixa dados, não grava edições e não envia mensagens. Se o perfil retrospectivo não encontrar reforecasts compatíveis, informar o diagnóstico e manter o restante funcional.

## 10. Testes obrigatórios

Use banco temporário, relógio controlado, fixtures pequenas e transporte de mensagens desabilitado. Separe validação dos cálculos, integração simulada e piloto real.

| ID | Cenário | Resultado exigido |
|---|---|---|
| E09-01 | Migração com oito etapas existentes | Preservar arquivos, modelos, publicações e preferências |
| E09-02 | Dois pontos em células diferentes | Coordenadas reais registradas e sem alegação de microclima |
| E09-03 | Mesma célula para dois pontos | Mostrar coincidência sem duplicar evidência |
| E09-04 | 27 datas semanais com seis valores válidos | Mostrar seis previsões e indicar horizonte real |
| E09-05 | Nulo entre semanas com dados | Lacuna visível sem apagar períodos válidos seguintes |
| E09-06 | Temperatura disponível e chuva ausente | Cobertura independente por variável |
| E09-07 | Seis meses incluindo o mês atual | Um período em andamento e cinco posteriores |
| E09-08 | HTTP 400 por variável inválida | Diagnóstico por bloco sem repetição indiscriminada |
| E09-09 | Erro 429 e reinício do serviço | Pausa preservada e prioridade da coleta horária |
| E09-10 | Resposta HTTP 200 só com nulos | Não substituir a última edição útil |
| E09-11 | Anomalia de +1,5 K | Mostrar +1,5 °C de diferença |
| E09-12 | Temperatura absoluta de 293,15 K | Mostrar 20 °C |
| E09-13 | Precipitação anômala de −20 mm | Aceitar desvio negativo sem tratá-lo como total |
| E09-14 | Total absoluto negativo | Isolar valor inválido e registrar motivo |
| E09-15 | Média de 100 mm e observado de 80 mm | Diferença de −20 mm e −20% |
| E09-16 | Média de referência igual a zero | Percentual indisponível e diferença absoluta preservada |
| E09-17 | Anomalia SEAS5 e base ERA5 incompatível | Não reconstruir previsão absoluta |
| E09-18 | Apenas 23 anos completos de 30 | Referência parcial sob política padrão |
| E09-19 | Comparação até o dia 12 | Usar o mesmo trecho de cada ano de referência |
| E09-20 | Total mensal previsto inclui dias observados | Sem dupla contagem |
| E09-21 | Dezembro, janeiro e fevereiro bissexto | Trimestre civil completo de 91 dias |
| E09-22 | Temperaturas mensais 20, 22 e 24 °C em 31, 31 e 29 dias | Média ponderada de 1998/91 °C |
| E09-23 | Um mês trimestral ausente | Não exibir total completo |
| E09-24 | Três edições diferentes para três meses | Não montar trimestre de rodada única |
| E09-25 | Trajetória troca EC46 por SEAS5 | Não concatenar membros pelo número |
| E09-26 | Coluna média e membros individuais | Média excluída da contagem de membros |
| E09-27 | 15 de 51 membros completos | Frequência derivada bloqueada pela regra inicial |
| E09-28 | Quantis calculados após acumular cada trajetória | Resultados reproduzíveis sem somar percentis mensais |
| E09-29 | Anomalia sem distribuição ou retrospectivas | Sem probabilidades inventadas |
| E09-30 | Limites dos tercis coincidentes | Sinalização de distribuição degenerada |
| E09-31 | 10, 15 e 25 membros em três classes de 50 | Frequências de 20%, 30% e 50% |
| E09-32 | Classes 34%, 33% e 33% | Sem tendência predominante |
| E09-33 | Três classes com um terço cada | Exibição inteira soma 100% e JSON preserva precisão |
| E09-34 | Dia com exatamente 1 mm | Não é seco pelo critério estrito de menos de 1 mm |
| E09-35 | Falta uma leitura no meio de sequência seca | Não unir as duas partes como sequência comprovada |
| E09-36 | Apenas precipitação mensal | Não gerar dias secos ou datas de temporais |
| E09-37 | Análise ENOS sem previsão regional | Exibir contexto sem ajustar automaticamente Buri |
| E09-38 | RPS com categoria correta e probabilidade de 100% | RPS igual a zero |
| E09-39 | Probabilidade de 100% no extremo oposto ao observado | RPS normalizado igual a 1 |
| E09-40 | RPS médio 0,15 e referência 0,20 | RPSS igual a 0,25 |
| E09-41 | RPS da referência igual a zero | RPSS indisponível |
| E09-42 | Mesmo ano usado na estimação e teste | Impedir vazamento e refazer partição |
| E09-43 | Trimestres sobrepostos | Sem contagem de episódios como independentes |
| E09-44 | Ausência de série instrumental local | Avaliação regional ou de grade identificada separadamente |
| E09-45 | Arquivo com poucos anos | Sem proclamar superioridade |
| E09-46 | Atualização apenas semanal | Edição mensal não é recriada como nova |
| E09-47 | Revisão da fonte | Original e correção reproduzíveis |
| E09-48 | Consulta antiga por data de corte | Não retornar informação posterior |
| E09-49 | Mudança de referência entre edições | Bloquear comparação numérica incompatível |
| E09-50 | Boletim processado repetidamente | Um item lógico, sem notificações duplicadas |
| E09-51 | Tendência de trimestre seco | Nenhum alerta imediato ou mensagem externa |
| E09-52 | Cache vencido e falha da fonte | Data original visível, sem falsa atualização |
| E09-53 | Exportações e versão impressa | Referências, unidades, sinais e períodos preservados |
| E09-54 | Restauração do backup | Reproduzir edições, cálculos e boletins |
| E09-55 | Tela pequena, teclado e zoom | Todos os dados consultáveis sem depender de cores |
| E09-56 | Regressão das etapas 01 a 08 | Nenhum fluxo anterior alterado indevidamente |

## 11. Piloto, entrega e critérios de aceite

1. Em banco isolado, execute as três sondagens da seção 3.1. Registre horário, HTTP, unidade, célula, primeiro e último valor válidos, nulos, quantidade de membros, bytes, hash e parâmetros. Se o fornecedor alterar o contrato, documente e adapte o leitor. Não force resultados iguais à sondagem inicial.
2. Confirme manualmente uma anomalia semanal e uma mensal em cada ponto. Compare os valores antes e depois da normalização. Faça uma segunda coleta controlada ou repita a ingestão do corpo congelado e demonstre idempotência.
3. Inspecione o ERA5 existente, os postos e o arquivo de retrospectivas. Calcule uma distribuição e um trimestre real se houver dados completos. Caso contrário, mostre a lacuna exata e teste os cálculos com amostra sintética separada. Não anuncie validação regional ou instrumental sem evidências.
4. Simule o custo de completar a referência 1991–2020. Não comece download extenso. Exporte boletim de amostra em HTML e JSON, confirme a situação na central e demonstre que nenhuma notificação externa foi enviada.
5. Execute lint, tipos, testes, build, navegador, regressão e restauração. Inspecione desktop e celular. Registre comandos, códigos de saída, versões, limitações e evidências. Corrija falhas reproduzíveis antes de encerrar.

### Documentos obrigatórios

- README em português com instalação, configuração, CLI, acesso ao painel, atualização, cache e recuperação.
- docs/fontes-climaticas.md com matriz por produto, sistema, período, acesso, termos e testes reais.
- docs/metodologia-climatica.md com equações, calendários, unidades, referências, regras de completude e exemplos.
- docs/verificacao-sazonal.md com janelas independentes, limites de comparação e evidência disponível.
- docs/validacao-etapa-09.md com E09-01 a E09-56 classificados como aprovado, falhou ou não executado, diferenciando piloto e simulação.
- docs/contrato-etapa-10.md com inventário das integrações, comandos de regressão, pontos frágeis, dados ausentes, dependências externas e critérios para a auditoria final. Não execute a etapa 10 nesta entrega.

Na resposta final, diga o que foi implementado, quantas semanas e meses têm dados válidos por local, quais estatísticas foram efetivamente calculadas, quais dependem de séries mais longas e se há evidência de habilidade preditiva. Indique como reproduzir os testes. Não transforme uma consulta bem-sucedida em afirmação de precisão.
