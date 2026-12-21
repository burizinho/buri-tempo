# Buri Tempo — Etapa 03 de 10
## Importação de dados meteorológicos históricos

**Instrução para o Codex** — Implemente no repositório aberto uma rotina de importação histórica com planejamento prévio, execução retomável, banco migrável, consulta pela interface, exportação e testes. Execute o código, confira amostras reais, revise a interface e corrija falhas. Entregue a solução integrada às duas primeiras etapas e o resultado de uma carga piloto. Não encerre com um plano ou telas sem dados.

## 1. Resultado esperado e limites

O usuário deve poder escolher Buri ou Aracaçu, período, produto, modelo, variável e antecedência, verificar a disponibilidade e o custo estimado em requisições, realizar a carga e consultar sua cobertura. O arquivo deve permitir responder a perguntas diferentes.

- Qual era a temperatura estimada pela reanálise em uma hora passada?
- O que o GFS previa com antecedência nominal de 24, 48 ou 72 horas?
- Como uma rodada específica do ECMWF descrevia a evolução da chuva?
- O que o próprio Buri Tempo havia efetivamente publicado até certa hora?

Cada resposta deve identificar sua origem. A última pergunta continua sendo respondida exclusivamente pelo arquivo operacional da etapa 02. Se o Buri Tempo ainda não existia naquela data, a resposta operacional permanece indisponível.

**Escopo** — importar séries de grade e previsões arquivadas públicas e gratuitas para uso pessoal não comercial. A integração de estações, o cálculo de desempenho e o treinamento cabem às etapas 04, 05 e 06. Não produzir índices de acerto, treinar modelos, declarar reanálises como medições locais ou preencher lacunas do coletor. Não contratar serviços, criar contas pagas, inserir chaves privadas ou contornar limites.

## 2. Preparação e compatibilidade

1. Leia AGENTS.md, README, documentação, estado do Git e instruções das etapas 01 e 02 disponíveis. Confira código, migrations, tipos, testes, exportação, logs, configuração e banco efetivamente utilizados. Preserve alterações do usuário.
2. Identifique como a aplicação diferencia hora prevista, publicação e coleta. Rode os testes existentes antes das mudanças. Registre falhas anteriores e cubra regressões.
3. Mantenha a arquitetura existente. Referência para módulos ausentes: Python, FastAPI, HTTPX, SQLAlchemy 2, Alembic, SQLite em WAL, pytest e PWA React/TypeScript. Preserve PostgreSQL se já estiver adotado. Reutilize catálogo de pontos, cliente HTTP, controle de cotas, armazenamento de corpos compactados, validadores e formatos da etapa 02.
4. Se a etapa 02 estiver incompleta, crie as interfaces mínimas ausentes em módulos compatíveis. Não apague, renomeie ou repovoe silenciosamente tabelas operacionais. Documente dependências que não puder verificar.
5. Antes de migrar, faça backup verificável. Teste primeiro em cópia isolada com registros anteriores. Não use produção para testes destrutivos. Não altere rotinas de inicialização do sistema nem instale novos serviços privilegiados.
6. Organize o módulo histórico em catálogo, adaptadores, planejamento, fila persistente, normalização, repositório, consulta, API e CLI. O coletor ao vivo deve continuar funcionando mesmo se o importador estiver parado.

## 3. Catálogo e origem dos dados

| Ponto | Identificador | Latitude | Longitude |
|---|---|---:|---:|
| Buri • Sede | buri-sede | -23.80000 | -48.58333 |
| Aracaçu | aracacu | -23.71667 | -48.48333 |

Preserve o ponto solicitado, sua versão e a célula retornada, incluindo altitude quando disponível. Pontos diferentes podem cair na mesma célula. Mostre esse fato quando ocorrer e não conte os resultados como evidências independentes.

| Origem interna | Produto e endpoint GET | Uso e restrição |
|---|---|---|
| prospective_live | Publicações locais da etapa 02 | Única fonte para reproduzir o que o aplicativo publicou |
| reanalysis | [Historical Weather](https://open-meteo.com/en/docs/historical-weather-api) — https://archive-api.open-meteo.com/v1/archive | ERA5 explícito como base. ERA5-Land separado se suportado. Estimativa retrospectiva em grade |
| stitched_forecast | [Historical Forecast](https://open-meteo.com/en/docs/historical-forecast-api) — https://historical-forecast-api.open-meteo.com/v1/forecast | Série contínua montada com trechos de rodadas. Sem antecedência única presumida |
| fixed_lead_forecast | [Previous Runs](https://open-meteo.com/en/docs/previous-runs-api) — https://previous-runs-api.open-meteo.com/v1/forecast | Variáveis com antecedências nominais de 1 a 7 dias conforme o provedor |
| single_run_forecast | [Single Runs](https://open-meteo.com/en/docs/single-runs-api) — https://single-runs-api.open-meteo.com/v1/forecast | Rodada identificada pela inicialização UTC. Preservar o horizonte real retornado |

Consulte os links oficiais e os [termos](https://open-meteo.com/en/terms) na implementação. Grave em docs/fontes-historicas.md a data de consulta, licença, atribuições, política de limites, variáveis, modelos, cobertura declarada, cobertura efetivamente testada e eventuais restrições. Não apresente a série histórica de um produto como homogênea entre mudanças de resolução ou de modelo.

### 3.1 Matriz de capacidades

- Para reanálise, comece com models=era5. Verifique era5_land por variável. Não use seleção automática para completar variáveis ausentes sem identificar a origem.
- Para previsões, investigue e registre separadamente ecmwf_ifs, gfs_global, icon_global e gem_global. Um identificador válido na previsão atual pode ter cobertura diferente no arquivo histórico. Não substitua automaticamente por best_match.
- Classifique cada combinação de endpoint, modelo, variável, período e antecedência como confirmada na amostra, parcial, sem dados, não suportada, falha temporária ou não verificada. Resposta 200 contendo apenas nulos não confirma cobertura.
- Dê prioridade a temperature_2m e precipitation. Em seguida inclua relative_humidity_2m, dew_point_2m, apparent_temperature, pressure_msl, cloud_cover, wind_speed_10m, wind_direction_10m, wind_gusts_10m, shortwave_radiation e cape quando suportadas. Importe precipitation_probability somente se houver produto documentado compatível, com evento e janela definidos. Não a derive de milímetros.
- Registre o primeiro e o último valor válidos encontrados, sem confundir datas da amostra com os limites de todo o arquivo. Evite consultas por força bruta para descobrir datas. Use documentação, sondagens pequenas e cache com data de verificação.

### 3.2 Parâmetros e amostras reproduzíveis

Envie latitude, longitude, timezone=GMT, timeformat=unixtime, models explícito e um único hourly com campos separados por vírgula. Use unidades métricas quando aceitas. Nos serviços por período, start_date e end_date são datas inclusivas da requisição. Para uma rodada, use run em UTC no formato AAAA-MM-DDTHH:MM sem segundos, respeitando horários disponíveis. Não invente run para os outros endpoints.

Amostras para a sede, com os parâmetros comuns acima. Foram consultadas em 21/12/2026 durante a preparação deste documento. São referências para diagnóstico, não resultados de testes da implementação.

| Serviço | Parâmetros adicionais | Resultado da consulta inicial |
|---|---|---|
| Historical Weather | models=era5, start_date=2026-06-01, end_date=2026-06-02, hourly=temperature_2m,precipitation | 48 horários e 48 valores por campo |
| Historical Forecast | models=gfs_global, mesmas datas e campos | 48 horários e 48 valores por campo |
| Previous Runs | models=gfs_global, mesmas datas, hourly=temperature_2m_previous_day1,precipitation_previous_day1 | 48 horários e 48 valores por campo |
| Single Runs | models=ecmwf_ifs, run=2026-06-01T00:00, hourly=temperature_2m,precipitation | 168 horários, 168 temperaturas e 167 valores de precipitação |

Repita as sondagens no ambiente de desenvolvimento. O provedor pode corrigir dados. Uma contagem diferente exige investigação e registro, sem alterar a resposta para coincidir com a amostra. O caso de 167 valores deve ser reproduzido também com fixture determinística.

## 4. Tempo, validade e prevenção de erros

1. Guarde instantes em UTC. Converta segundos Unix uma vez. Na interface use America/Sao_Paulo e pt-BR. Nunca aplique um deslocamento fixo de três horas ao passado. Use as regras históricas da base IANA, inclusive transições à meia-noite.
2. Para datas civis locais inclusivas, determine o primeiro instante válido do primeiro dia e o limite exclusivo do dia seguinte ao último. Ao consultar o provedor, cubra as datas UTC necessárias e inclua a borda de encerramento dos acumulados. Recorte depois de validar os dados.
3. Para temperatura e demais instantâneas, use início ≤ validade < fim. Para precipitação horária, rajada máxima e radiação média da hora anterior, use início < encerramento ≤ fim. Precipitação que termina às 00h pertence ao dia anterior. Uma mesma linha pode ter campos pertencentes a dias locais diferentes.
4. Guarde valid_at, interval_start, interval_end e tipo de agregação ou uma regra versionada equivalente. Para valores instantâneos os dois limites coincidem. Marque intervalos não documentados como desconhecidos. Não some valores acumulados desde a inicialização como se fossem horários.
5. Em Previous Runs mantenha o nome original e normalize o sufixo _previous_dayN em nominal_lead_hours = 24 × N. Não desloque o horário de validade novamente. Se não houver rodada individual comprovada, deixe run_init_at nulo. Não trate _previous_day0 como uma previsão feita exatamente no instante da validade.
6. Para Single Runs preserve run_init_at e calcule lead_to_end_hours a partir da validade final. Para chuva, informe também o tempo até o início do intervalo. Sinalize janelas iniciadas antes da rodada, sem convertê-las em previsões antecipadas completas.
7. Separe inicialização, emissão documentada, disponibilidade pública comprovada, data da importação e publicação local. Se a disponibilização original for desconhecida, use null. Não invente horário de divulgação com base na inicialização. Uma reanálise pode incorporar informações posteriores ao período estimado.
8. Marque todo registro importado como retrospectivo. A consulta operacional as-of da etapa 02 continua restrita a prospective_live. Forneça metadados para que etapas posteriores possam excluir dados indisponíveis no instante simulado. Não promova automaticamente um arquivo retrospectivo a informação disponível em tempo real.

## 5. Planejamento da carga

Implemente quatro perfis configuráveis. Mostre período, pontos, modelos, variáveis, antecedências, chamadas, custo ponderado estimado, volume previsto, espaço livre, partes já existentes e lacunas antes de iniciar.

| Perfil | Comportamento |
|---|---|
| piloto | Dois pontos e os quatro exemplos da seção 3.2. Oito chamadas nominais sem contar retentativas. Executar em banco isolado como parte da entrega |
| base-climatica | ERA5 por mês UTC, inicialmente temperatura e chuva. Oferecer 1991–2020 como período de referência e extensão opcional até o último mês completo disponível |
| previsoes | Modelos confirmados, inicialmente 24, 48 e 72 horas por Previous Runs. Oferecer de 1 a 7 dias quando disponíveis. Série contínua em seleção separada |
| rodadas | Single Runs sob demanda, um modelo e ciclo por chamada, com limites explícitos de datas e horários UTC |

A referência 1991–2020 é uma escolha de período para a aplicação. Não rotule estatísticas de grade como normais oficiais de uma estação. Não iniciar décadas de download, todos os modelos ou todas as rodadas automaticamente. Entregar comandos para ampliar o intervalo sem editar código.

- A simulação do plano deve funcionar sem rede com o catálogo existente. Sondagens externas são uma ação separada, contabilizada. Se a capacidade for desconhecida, exiba a incerteza.
- Divida períodos longos por mês ou blocos menores conforme a fonte. Para reduzir repetições, agrupe variáveis compatíveis respeitando cotas e tamanho de URL. Particione por rodada no serviço Single Runs. Não use uma requisição por hora.
- Compute uma assinatura canônica com origem, modelo, ponto e coordenadas versionadas, campos ordenados, datas ou run, unidades, antecedências e versão do adaptador. Não inclua timestamps aleatórios nessa assinatura. Planeje somente o que falta, inclusive quando o período solicitado for parcialmente coincidente com uma carga anterior.
- Trate lacunas confirmadas, falhas de rede, valores nulos e variáveis não suportadas de modo distinto. A repetição padrão não deve entrar em laço tentando preencher ausência estrutural. Ofereça rechecagem explícita e limitada.
- Use limites por minuto, hora e dia conforme os termos verificados. Compartilhe o orçamento com o coletor da etapa 02, dando preferência ao serviço operacional. Reserve margem para as próximas coletas e retentativas. Se o orçamento for insuficiente, pause e registre o próximo instante elegível. Não crie filas independentes que gastem a mesma cota.
- Comece com uma requisição histórica por vez. Use timeout configurável, no máximo duas novas tentativas transitórias com espera progressiva e variação aleatória. Para 429 respeite Retry-After e a pausa persistida do provedor. Para 400 identifique a combinação inválida. Não troque modelo ou fonte sem registro.

## 6. Persistência, revisões e retomada

Crie migração aditiva. Reutilize payloads da etapa 02, com bytes antes de reserializar, compactação e SHA-256. Não grave centenas de cópias do mesmo corpo. Nunca crie ciclos operacionais fictícios para importar dados passados.

| Estrutura sugerida | Conteúdo mínimo |
|---|---|
| archive_capabilities | Fonte, modelo, variável, antecedência, período verificado, status, evidência e data |
| import_jobs | UUID, plano imutável, perfil, origem, estado, progresso, orçamento, início, fim, solicitante local e versão |
| import_chunks | Assinatura, janela ou rodada, ponto, tentativas, trava com prazo, próxima execução, estado, erro e vínculo ao corpo |
| archive_series | Ponto e versão, célula, altitude, origem, modelo, configuração, variável, unidade, agregação, antecedência e rodada quando aplicáveis |
| archive_values | Série, validade UTC, valor anulável, qualidade, revisão, vínculo ao lote de origem e instante de inclusão |
| archive_coverage | Período, série, contagens, lacunas, motivo, revisão usada e data de cálculo |

Adapte o desenho ao volume. Pode usar linhas largas, blocos compactados por série ou outra solução indexável, preservando consulta por horário e rastreabilidade por campo. Demonstre desempenho com amostra representativa. Não obrigue o navegador a carregar décadas de dados.

### Regras de consistência

- A identidade lógica deve diferenciar origem, ponto, modelo, variável, validade, antecedência e rodada. Duas rodadas para a mesma hora são previsões diferentes. Dois valores da mesma série em arquivos sobrepostos, com conteúdo idêntico, não são duas observações.
- Não dependa de UNIQUE com campos opcionais nulos para combater duplicidade. Use chave canônica não nula ou índices parciais e teste em SQLite. Mantenha idempotência também após reiniciar o programa.
- Se a fonte corrigir um valor para a mesma identidade, preserve a revisão anterior e o novo corpo. Registre a diferença, versão, hora da detecção e procedência. Uma resposta incompleta não deve apagar automaticamente um valor válido anterior. Permita reproduzir a versão original de uma exportação.
- Use transações curtas por bloco e HTTP fora da transação. Não mantenha trava de escrita durante download ou espera de cota. Use fila persistente com reivindicação atômica, prazo renovável e conferência do proprietário ao confirmar. Uma tarefa interrompida pode ser retomada após expiração da trava.
- Estados mínimos do trabalho: planejado, em fila, executando, pausado, aguardando cota, parcial, concluído, cancelado e falhou. Cancelar interrompe novas chamadas e preserva blocos confirmados. Retomar não repete blocos concluídos. Uma nova execução idêntica deve reutilizar resultados sem novas chamadas, salvo rechecagem solicitada.
- Grave contagens de requisições, valores válidos, ausentes, inválidos, duplicados, revisados e rejeitados. Diferencie andamento do trabalho e cobertura científica. Um download concluído pode ter cobertura parcial.
- Atualize os comandos backup, restore, doctor e status da etapa 02. Confirme restauração isolada com dados antigos e novos e preveja comportamento seguro das filas restauradas, sem disparar downloads por engano.

## 7. Qualidade dos dados e resumos

Valide estrutura JSON, coordenadas, vetor temporal, comprimento por campo, unidades e valores finitos. Preserve zeros e temperaturas negativas. Marque ausências e unidades inesperadas. Chuva e velocidade negativas são inválidas. Umidade, nebulosidade e probabilidade precisam estar entre 0 e 100%. Valores extremos fisicamente possíveis devem ser sinalizados para revisão, sem exclusão arbitrária.

- Não interpolar lacunas, substituir null por zero ou combinar modelos para fechar uma série. Manter o original e qualquer conversão de unidade documentada. Uma falha em radiação não invalida a temperatura do mesmo horário.
- Para cada série e janela, calcular esperados, válidos únicos, nulos, ausentes do eixo, inválidos e cobertura = 100 × válidos únicos / esperados. Sem denominador aplicável, mostrar “não aplicável”. Manter duplicatas fora do numerador. Explicitar cobertura do período pedido e da parcela suportada pelo produto quando forem diferentes.
- Para rodada individual, separar horizonte real retornado da cobertura dentro dele. Não contar horas fora do horizonte como falhas do provedor. Listar lacunas internas por início, fim e duração.
- Somar chuva apenas em intervalos homogêneos sem dupla contagem. Se incompleto, mostrar “Subtotal parcial” com cobertura. Proibir comparação silenciosa entre mês completo e parcial. Não somar probabilidades. Para temperatura, usar mínimo, média e máximo dos horários válidos, sinalizando incompletude. Não aplicar média aritmética à direção do vento.
- Apresentar resumos diários e mensais por fonte e modelo. Não construir um produto único misturando ERA5, séries contínuas e previsões anteriores. A cada resumo deve corresponder uma forma de consultar os dados e reproduzi-lo.

## 8. CLI, API e interface

### 8.1 Comandos locais

Implemente o contrato abaixo ou equivalentes claramente documentados. Exemplo em PowerShell com o ambiente Python da etapa 02 ativado. Substitua os identificadores pelos valores retornados. O perfil piloto deve usar uma base isolada definida explicitamente, com as migrações aplicadas.

```powershell
python -m buri_tempo archive catalog
python -m buri_tempo archive plan --profile piloto --dry-run
python -m buri_tempo archive plan --profile piloto --save
python -m buri_tempo archive start --plan-id ID_DO_PLANO
python -m buri_tempo archive worker --until-idle
python -m buri_tempo archive status --job-id ID_DA_CARGA
python -m buri_tempo archive pause --job-id ID_DA_CARGA
python -m buri_tempo archive resume --job-id ID_DA_CARGA
python -m buri_tempo archive cancel --job-id ID_DA_CARGA
python -m buri_tempo archive coverage --point buri-sede --source reanalysis --model era5 --from 2026-06-01 --to 2026-06-02 --timezone UTC
python -m buri_tempo archive export --job-id ID_DA_CARGA --format csv --output piloto.csv
```

Pause, resume e cancel são alternativas operacionais aplicáveis ao estado atual. Não execute cancel em uma carga que deseja concluir. Explique como iniciar o worker em outro terminal, acompanhar e interromper com segurança. O worker deve funcionar sem navegador. Se parar por cota, informe quando retomar e como fazê-lo.

Exemplos de simulação para cargas maiores:

```powershell
python -m buri_tempo archive plan --profile base-climatica --points buri-sede,aracacu --model era5 --from 1991-01-01 --to 2020-12-31 --fields temperature_2m,precipitation --dry-run
python -m buri_tempo archive plan --profile previsoes --points buri-sede,aracacu --model gfs_global --from 2026-06-01 --to 2026-06-30 --leads 24,48,72 --fields temperature_2m,precipitation --dry-run
python -m buri_tempo archive plan --profile rodadas --points buri-sede --model ecmwf_ifs --run 2026-06-01T00:00Z --dry-run
```

Documente datas locais como padrão nos filtros civis e UTC para run. A CLI converte o argumento da rodada para a sintaxe do provedor. A simulação não deve modificar o banco ou disparar downloads. Salvar um plano registra os parâmetros sem iniciar a carga.

### 8.2 API local

Prefixo sugerido /api/v1/archive. Reaproveite validação, paginação, documentação OpenAPI e tratamento de erros. Restrinja controles de escrita à origem local autorizada, valide Origin e proteja requisições que alteram estado. Não aceite destinos de rede, SQL ou caminhos de servidor fornecidos pelo navegador.

| Método e caminho | Função |
|---|---|
| GET /catalog | Capacidades, limitações, termos e evidências |
| POST /plans/preview | Validar seleção e estimar carga sem iniciá-la |
| POST /jobs | Enfileirar um plano validado com chave de idempotência e retornar 202 |
| GET /jobs e GET /jobs/{id} | Listar e detalhar progresso, custo, erros e blocos |
| POST /jobs/{id}/pause, /resume ou /cancel | Aplicar transições válidas sem apagar dados |
| GET /coverage | Resumo por dimensão e intervalos de lacunas |
| GET /series | Valores paginados por fonte, ponto, modelo, variável, validade, rodada ou antecedência |
| GET /summary | Resumos diários e mensais, fuso e completude |
| GET /export | CSV ou JSON para seleção delimitada, com proveniência |

Em /series, exija seleção inequívoca ou retorne séries distintas com identificadores. Limite páginas e volumes. Use 422 para filtros inválidos e 409 para conflitos de estado. Não altere /forecast/latest nem /forecast/as-of. GET nunca inicia importação externa.

### 8.3 PWA

Inclua uma área “Arquivo meteorológico” distinta de “Histórico de previsões publicadas”. Na seleção de fonte, explique em linguagem simples o que é estimativa de grade, previsão de uma rodada e previsão efetivamente publicada pelo Buri Tempo.

1. **Importar** — escolha de perfil e filtros. Mostre resumo do plano antes do botão “Iniciar importação”. Indique por que combinações não suportadas estão desabilitadas. Exiba duração apenas se fundamentada em taxa medida.
2. **Acompanhar** — situação do worker, progresso por blocos, tempo desde o último avanço, cota, próxima tentativa e comandos de pausa, retomada e cancelamento. Atualize pela API local. Fechar a aba não cancela o processo.
3. **Cobertura** — calendário ou tabela mensal acessível, percentuais e contagens, legenda textual para completo, parcial, sem dados e não verificado. Permita detalhar lacunas e planejar nova tentativa delimitada.
4. **Explorar** — gráfico e tabela com unidades, período, modelo, rodada, antecedência e indicação de série retrospectiva. Não ligue pontos sobre lacunas. Disponibilize tabela navegável e opção de alternar horário local e UTC.
5. **Exportar** — CSV UTF-8 em formato longo e JSON versionado. Inclua fonte, modelo, ponto e célula, validade, intervalo, inicialização, antecedência, unidade, valor, qualidade, revisão, horário de importação, hash de origem e créditos. Diferencie vazio e zero. Documente separador e representação decimal. Impeça execução de fórmulas em campos textuais de CSV.

Em modo offline, mantenha as telas anteriores da PWA e identifique dados armazenados. Não anuncie início de carga enquanto não houver confirmação do servidor. Não envie repetidamente trabalhos quando a conexão voltar. Valide teclado, toque, contraste e larguras de 390 e 1440 px.

## 9. Testes de aceitação

Use banco temporário real, relógio controlado e HTTP simulado na suíte determinística. Mantenha as verificações ao vivo separadas. Identifique os testes pelos códigos abaixo no relatório.

| ID | Cenário | Resultado esperado |
|---|---|---|
| E03-01 | Migração com dados da etapa 02 | Publicações, corpos e consultas históricas anteriores preservados |
| E03-02 | Simulação de 30 anos | Plano particionado, estimativa de custo e zero chamadas externas ou gravações |
| E03-03 | Piloto de dois pontos e quatro serviços | Oito combinações rastreáveis sem troca de pontos |
| E03-04 | Resposta 200 com todos os valores nulos | Cobertura zero e ausência explícita |
| E03-05 | 168 horários, 167 chuvas válidas | Uma lacuna preservada e cobertura de 99,40% arredondada |
| E03-06 | Temperatura negativa, chuva zero e null | Três condições diferenciadas na tela e exportação |
| E03-07 | Vetor incompleto ou unidade inesperada | Campo isolado sem deslocar os demais horários |
| E03-08 | Previous Runs de 1, 2 e 3 dias | Mesma validade com três séries de 24, 48 e 72 horas |
| E03-09 | Rodadas distintas para a mesma validade | Ambas persistem sem sobrescrita |
| E03-10 | Série contínua e reanálise | Nenhuma recebe antecedência ou publicação inventada |
| E03-11 | Consulta as-of anterior à instalação | Arquivo retrospectivo não altera a resposta operacional |
| E03-12 | Coleta ao vivo perdida durante um dia | Lacuna operacional continua registrada após importação |
| E03-13 | Chuva às 03h UTC de 02/06/2026 | Acumulado pertence a 01/06 em Buri e temperatura instantânea ao dia 02 |
| E03-14 | 04/11/2018 e 16/02/2019 em São Paulo | Respectivamente 23 e 25 horas civis, sem duplicar instantes UTC |
| E03-15 | Fevereiro de 2024 completo em UTC | 696 horas e dia 29 incluído |
| E03-16 | Blocos adjacentes com borda repetida | Cada intervalo entra uma vez nos resumos |
| E03-17 | Repetição idêntica após reiniciar | Sem novas chamadas ou valores duplicados |
| E03-18 | Períodos parcialmente coincidentes | Reutilização do trecho aceito e carga apenas do necessário |
| E03-19 | Fonte corrige valor anterior | Revisão preservada e exportação original reproduzível |
| E03-20 | Dois workers pegam o mesmo bloco | Um único proprietário efetiva a gravação |
| E03-21 | Queda durante transação | Rollback do bloco e retomada sem repetir blocos concluídos |
| E03-22 | Pausa, retomada e cancelamento | Transições consistentes, sem perda dos blocos aceitos |
| E03-23 | 429, reinício, 400, timeout e 5xx | Pausa persistente e retentativas limitadas |
| E03-24 | Coletor horário concorrente e cota baixa | Prioridade operacional sem ultrapassar o orçamento compartilhado |
| E03-25 | Mês com ausência de uma hora de chuva | Subtotal parcial e indicação de cobertura |
| E03-26 | Mesma célula de grade para dois pontos | Proveniência dos dois pontos e aviso de coincidência |
| E03-27 | Backup, restauração e fila pendente | Dados íntegros e nenhuma carga automática inesperada |
| E03-28 | Exportações CSV e JSON | Filtros, unidades, proveniência e nulidade preservados |
| E03-29 | Navegador fechado, retorno e falha de conexão | Trabalho continua no worker e interface recupera o estado sem duplicação |
| E03-30 | Testes das etapas 01 e 02 | Previsão atual, histórico, PWA, exportação e coleta seguem funcionais |

## 10. Verificação real e entrega

1. Execute lint, tipos, testes, migração, build e navegador. Teste o piloto em base separada com caminho explicitamente registrado e confirme que o banco operacional não recebeu dados de teste.
2. Registre por combinação o horário da consulta, HTTP, parâmetros sanitizados, coordenadas retornadas, campos, contagens, primeira e última validade, lacunas e hash do corpo. Recalcule independentemente uma cobertura e um acumulado em dia completo. Se faltar a borda de fechamento, faça a consulta adicional mínima dentro da cota ou identifique o período como parcial.
3. Repita o piloto e comprove a idempotência. Faça a simulação de 1991–2020 sem baixar o período. Meça armazenamento e tempo por bloco. Diferencie projeções e valores efetivamente medidos.
4. Compare as respostas de latest e as-of antes e depois da importação em banco isolado com relógio controlado. Confirme que uma consulta anterior ao primeiro registro prospectivo continua sem publicação. Faça restauração em diretório novo e verifique resultados.
5. Inspecione a interface em celular e desktop. Se uma fonte, navegador ou ambiente estiver indisponível, registre a limitação específica, conclua os testes independentes e forneça o comando para repetir a verificação. Não trate dados simulados como comprovação de acesso real.

### Arquivos e critérios de conclusão

- [ ] Código integrado, migrations, configuração de exemplo, índices e dependências reproduzíveis.
- [ ] Quatro adaptadores históricos com capacidades verificadas ou limitações explicitadas.
- [ ] Planejamento, fila, retomada, revisão, controle de cota e preservação da coleta ao vivo.
- [ ] API, CLI, PWA, cobertura, gráficos acessíveis e exportações CSV e JSON.
- [ ] README em português com comandos reais de Windows PowerShell e equivalentes para Linux/macOS. Incluir instalação, ambiente piloto, execução, expansão, pausa e recuperação.
- [ ] docs/fontes-historicas.md, docs/importacao-historica.md, docs/contrato-historico.md e docs/validacao-etapa-03.md.
- [ ] Relatório com E03-01 a E03-30, comandos, códigos de saída, evidências, fontes confirmadas, lacunas e pendências. Marcar cada item como aprovado, falhou ou não executado.
- [ ] Registro para a etapa 04 explicando como relacionar no futuro as séries de grade às estações por coordenadas, variável, unidade e janela temporal, sem fundir registros de origens distintas.

Na resposta final, informe o que foi implementado, quais dados foram realmente importados, em qual banco, como abrir a interface, como ampliar a carga e quais verificações ficaram pendentes. Corrija falhas reproduzíveis. Não avance para a etapa 04.
