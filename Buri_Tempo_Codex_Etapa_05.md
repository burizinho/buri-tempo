# Buri Tempo — Etapa 05 de 10
## Avaliação da precisão das previsões e comparação dos modelos

**Instrução ao Codex** — Implemente no repositório aberto o módulo de verificação meteorológica. Entregue cálculos reproduzíveis, seleção auditável dos casos, banco migrável, API, CLI, painel responsivo, exportações, documentação e testes. Execute uma avaliação piloto com os dados reais disponíveis. Se faltarem medições compatíveis, apresente a cobertura e a causa, sem fabricar desempenho. Corrija falhas antes de encerrar.

## 1. Perguntas que a aplicação deve responder

- Para Buri e Aracaçu, qual modelo apresentou menor erro de temperatura e de volume de chuva em cada antecedência?
- A mediana dos modelos superou os modelos individuais nos mesmos casos?
- Quantas chuvas foram detectadas, perdidas ou previstas sem ocorrer?
- Quando o produto indicou uma chance próxima de 70%, com que frequência o evento realmente ocorreu?
- Quais diferenças são sustentadas pelas amostras e quais ainda são inconclusivas?
- Para cada resultado, quais previsões e medições entraram na conta e quais foram excluídas?

O produto desta etapa é um diagnóstico. Preserve a previsão operacional e seus pesos atuais. A etapa 06 cuidará de treinamento, calibração aprendida, correção de viés e mudanças na combinação dos modelos. Não crie uma pontuação universal que misture graus, milímetros, probabilidades e horizontes. Não anuncie um vencedor para toda a cidade com base em um posto ou variável.

## 2. Compatibilidade e preparação

1. Leia AGENTS.md, README, situação do Git, migrations, contratos, testes e instruções das etapas 01 a 04. Priorize docs/contrato-etapa-05.md, docs/estacoes-qualidade.md e docs/contrato-historico.md quando presentes. Preserve alterações do usuário. Rode a suíte anterior e registre falhas preexistentes.
2. Confirme a estrutura real de publicações, snapshots, importações, sensores, revisões e pares de /api/v1/observations/compatibility. Reutilize os serviços internos correspondentes, evitando uma requisição HTTP por linha. Se faltar um contrato indispensável, implemente a integração mínima compatível e documente o que ficou sem validação.
3. Preserve a arquitetura existente. Referência para módulos ausentes: Python, FastAPI, SQLAlchemy, Alembic, SQLite em WAL ou PostgreSQL já adotado, pytest, React, TypeScript e PWA. Mantenha o cálculo em módulo puro, independente da API e da interface. Não exija GPU, serviço pago, credenciais adicionais ou chamadas externas por abertura de tela.
4. Faça backup verificado e migração aditiva em cópia isolada. Não sobrescreva publicações, observações, correções, arquivos históricos ou resultados anteriores. Não altere os agendamentos das etapas anteriores sem necessidade e autorização.
5. Execute todo o diagnóstico com dados locais públicos e gratuitos já disponíveis. Identifique as lacunas que exigiriam novas cargas pelas etapas 03 ou 04. Não inicie downloads históricos extensos, publique dados externamente ou compre acesso.

### Referências de método

Confira as [orientações da OMM sobre verificação](https://community.wmo.int/site/knowledge-hub/programmes-and-initiatives/wmo-integrated-processing-and-prediction-system-wipps/forecast-verifications), as [recomendações de verificação de Pertti Nurmi](https://www.cawcr.gov.au/projects/verification/Rec_FIN_Oct.pdf) e a [definição das variáveis do Open-Meteo](https://open-meteo.com/en/docs). Registre a versão da definição do evento e a data consultada. Os limites de amostragem e os perfis de relatório deste documento são parâmetros iniciais do Buri Tempo, sujeitos a validação, sem atribuí-los a uma norma externa.

## 3. Defina o protocolo antes de calcular

Crie um objeto VerificationSpec versionado, serializável e validado. Grave-o com cada execução. O botão de cálculo deve mostrar uma prévia dos filtros, séries, unidades, janela de avaliação e casos potenciais.

| Dimensão | Regra |
|---|---|
| Ponto | buri-sede e aracacu em análises separadas |
| Referência | Rede, posto, versão, instrumento e revisão da medição. Seleção explícita, sem troca automática |
| Localização | Local compatível, contexto regional ou localização insuficiente. Mostrar distância, altitude disponível e célula de previsão |
| Origem | Operacional, arquivo de antecedência fixa, rodada arquivada ou diagnóstico de grade |
| Produtos | ecmwf_ifs, gfs_global, icon_global, gem_global, mediana, auto e referências simples, conforme a variável |
| Alvo | Variável, unidade, altura, tipo de agregação, intervalo, limiar e operador, se houver |
| Tempo | Período local, fuso, regra de corte, antecedência solicitada e efetiva, instante da avaliação e política de revisão |
| Comparação | Cobertura individual, interseção de todos ou comparação pareada explicitamente identificada |
| Estatística | Métrica principal, baselines, população, janelas de reamostragem, semente e critérios de suficiência |

### 3.1 Separação das origens

- **Operacional** — use unicamente prospective_live e publicações efetivamente disponíveis no instante de decisão. É a trilha para responder o que o aplicativo informou ao usuário. Use a mediana e os participantes gravados na publicação, com sua versão de cálculo.
- **Retrospectiva por antecedência** — use fixed_lead_forecast com os deslocamentos nominais documentados. Não deduza uma publicação real do sufixo previous_dayN.
- **Retrospectiva por rodada** — use single_run_forecast identificando run_init_at. Separe antecedência desde a inicialização e antecedência desde a divulgação comprovada. Com divulgação desconhecida, classifique como simulação por rodada.
- **Diagnóstico de grade** — stitched_forecast sem antecedência comprovada e reanalysis podem aparecer em aba técnica separada. Não contam como previsões operacionais, observações instrumentais ou base para proclamar o melhor modelo local.
- **Medição** — station_observation válida da etapa 04. Preserve o modo de aquisição, qualidade e disponibilidade. Uma leitura histórica pode verificar um evento passado sem ter estado disponível na ocasião para alimentar uma previsão.

Não empilhe as trilhas em um mesmo ranking. Uma única previsão obtida por dois canais não é uma segunda evidência independente.

### 3.2 Seleção temporal determinística

1. Armazene UTC e apresente America/Sao_Paulo. Interprete o período civil pelo início local inclusivo e limite exclusivo do dia seguinte. Para instantes use início ≤ t < fim. Para somas encerradas no horário use início < t ≤ fim. Respeite dias de 23 e 25 horas.
2. Para alvo instantâneo em t, o corte operacional com antecedência h é t − h. Para evento no intervalo (a,b], use a − h. Guarde também antecedência até b. Exemplo: chuva das 15h às 16h com 6 h de antecedência exige publicação disponível até 9h. Uma coleta às 9h publicada às 9h03 não atende ao corte.
3. Para cada alvo e antecedência, escolha a última publicação finalizada do ponto até o corte. Use desempate estável por instante e ID. Limite inicial configurável de defasagem da publicação em relação ao corte de 90 minutos. Exiba a defasagem. Se a publicação for parcial, não busque um modelo faltante em outro ciclo. Preserve sua ausência.
4. Avalie inicialmente 1, 3, 6, 12, 24, 48, 72, 120 e 168 h quando disponíveis. Ofereça filtros de 1–6, 7–24, 25–48, 49–72 e 73–168 h. Mostre horizontes exatos na comparação principal. Em faixas, explicite composição e conte alvos únicos. Não trate repetições do mesmo evento em vários horizontes como dias independentes.
5. Para arquivos de deslocamento nominal referido ao fim do intervalo, derive o tempo até o início subtraindo a duração. Exemplo: 24 h até o fim de uma chuva horária equivalem a 23 h até o início. Não compare isso como se fossem 24 h antes do início. Não arredonde silenciosamente. Exiba quando a janela exceder o horizonte disponível.
6. Para dia civil ou intervalo de 24 horas, defina um corte antes do início. Use uma publicação ou rodada que cubra todos os intervalos. Não some as melhores atualizações ao longo do dia. Não monte um dia de rodada única a partir de deslocamentos fixos de diferentes rodadas. Se faltar parte do dia, exclua o total da comparação principal.
7. Congele as revisões de medições disponíveis até o instante de avaliação. O resultado consolidado pode incorporar correções recebidas após o evento. A persistência, a climatologia e demais entradas de previsão só podem consultar informação comprovadamente disponível até a decisão. Registre as duas datas de corte separadamente.

### 3.3 Aceite e exclusões

Consuma eligible, reason_codes e os identificadores da etapa 04. Verifique versão do posto, unidade, altura, agregação, intervalo completo, condição instrumental e correspondência temporal. Preserve todos os motivos e escolha um motivo primário por precedência determinística para a contagem reconciliável. Ausência de dado não vale zero.

A comparação principal exige referência local elegível. Uma estação regional só entra em análise regional separada se houver compatibilidade física e temporal comprovada. Nunca ignore inelegibilidade de qualidade ao trocar de escopo. Com dados exclusivamente regionais, exiba “Sem medição local compatível” e identifique o município de referência. Não funda os quatro postos E5-051, E5-005, E5-074 e E5-022 pela proximidade das coordenadas.

Use uma chave de caso independente do candidato, contendo ponto, versão do sensor, alvo, unidade, janela, evento, antecedência, política de corte e trilha de avaliação. Cada candidato tem no máximo uma previsão por caso. Deduplicate republicações da mesma medição. Não conte como eventos separados duas cópias do mesmo sensor.

## 4. Comparação justa e cobertura

Construa primeiro uma grade de casos esperados no período, independentemente das previsões disponíveis. Para cada caso registre presença de medição válida, presença dos candidatos e elegibilidade. Use frequência e vigência reais do instrumento. Se o denominador não puder ser determinado, declare cobertura indeterminada.

- **Individual** — cada produto em todos os seus casos elegíveis. Serve para descrever uso e cobertura. Não ordenar como competição se os conjuntos diferirem.
- **Comum** — interseção dos casos válidos para todos os candidatos selecionados. É a base da tabela comparativa principal. Mostre número e percentual de casos removidos. Não remova um modelo silenciosamente para ampliar a amostra.
- **Pareada** — comparar dois candidatos apenas nos casos compartilhados. Uma tabela pareada não autoriza um ranking transitivo sobre conjuntos distintos.
- Exiba N esperado, N com observação válida, N de previsões disponíveis, N elegível por candidato, N comum, dias distintos, eventos positivos, negativos e causas das exclusões. Informe cobertura das medições sobre o esperado e cobertura dos candidatos sobre os casos observáveis. Para janelas sobrepostas, informe também dias ou episódios independentes quando definidos.
- Produza uma tabela de disponibilidade em dias chuvosos e secos. Se um produto faltar justamente em tempestades, destaque a limitação e não conclua que é mais preciso por seu erro individual menor.

Exemplo obrigatório: A tem erros absolutos [1, 9] e B tem [2, ausente]. O MAE individual de A é 5 e o de B é 2. No único caso comum, A tem 1 e B tem 2. Exiba ambas as visões como amostra insuficiente. Não anuncie um vencedor.

## 5. Métricas com contratos explícitos

Todos os cálculos usam valores sem arredondamento de tela. Preserve precisão e unidades. Denominador zero gera null com explicação exibida como “Não calculável”. Não devolva NaN, infinito ou zero inventado. Defina previsão f, observação o, erro e = f − o e N = quantidade de pares válidos.

### 5.1 Variáveis contínuas

| Indicador | Fórmula | Interpretação |
|---|---|---|
| MAE | média de abs(e) | Erro absoluto médio, menor é melhor |
| RMSE | raiz quadrada da média de e² | Dá mais peso a erros grandes |
| Viés | média de e | Positivo indica superestimação, negativo indica subestimação |
| Mediana do erro absoluto | mediana de abs(e) | Erro típico menos sensível a extremos |
| P90 absoluto | quantil 0,90 de abs(e) | Documentar interpolação linear do quantil |
| Dentro da tolerância | contagem de abs(e) ≤ tolerância dividida por N | Mostrar valor e unidade da tolerância previamente definida |

Use MAE como métrica principal inicial para temperatura, volume de chuva e velocidade do vento. Para temperatura, oferecer tolerâncias de ±1 °C e ±2 °C e recortes por hora local. Mostrar umidade em pontos percentuais, pressão em hPa somente para mesma referência, vento e rajada em km/h com alturas e agregações compatíveis. Para direção de vento, aplicar diferença absoluta circular mínima em graus, excluindo calmaria ou direção inválida. Não use MAPE para chuva ou temperatura próxima de zero.

### 5.2 Volume e ocorrência de chuva

Separe montante, ocorrência e probabilidade. Para quantidade em mm, calcule MAE em todas as janelas completas, MAE condicionado a chuva observada acima do limiar escolhido, soma prevista, soma observada e diferença acumulada em janelas não sobrepostas. Viés relativo acumulado somente se a soma observada for positiva. Não misture janelas móveis sobrepostas em totais mensais.

Defina eventos com identificador, duração, alinhamento, unidade, operador e limiar. Perfis iniciais:

- Chuva horária acima de 0,1 mm, estritamente maior, se o instrumento e a definição do produto permitirem.
- Chuva de pelo menos 1 mm em 24 h completas. Permita ainda cortes analíticos de 10 e 25 mm em 24 h, separados e identificados como critérios de análise. Não os apresente como alertas oficiais.
- Diferencie dia civil e janela exata de 24 h. Não avalie um limiar que a resolução ou convenção da leitura não permita distinguir. Não transforme traço em ausência.

Para cada modelo determinístico aplique o mesmo evento ao volume previsto e observado. Na classificação por probabilidade, use limiar de decisão separado, inicialmente p ≥ 0,50, configurável antes da execução. Não escolha o melhor limiar depois de ver os resultados.

| Contagem | Previsto | Observado |
|---|---|---|
| H — acerto de evento | Sim | Sim |
| F — falso alarme | Sim | Não |
| M — perda | Não | Sim |
| C — acerto de ausência | Não | Não |

Calcule POD = H/(H+M), razão de falsos alarmes FAR = F/(H+F), taxa de falso positivo = F/(F+C), CSI = H/(H+F+M), viés de frequência = (H+F)/(H+M) e acurácia global = (H+C)/N. Exiba CSI como indicador principal inicial de ocorrência, acompanhado por POD e FAR. Mostre sempre a matriz de contagens. Não confunda FAR com taxa de falso positivo. Um método que prevê sempre tempo seco pode ter acurácia elevada e perder todas as chuvas.

### 5.3 Probabilidade e calibração

- Avalie apenas probabilidades genuínas para o evento idêntico ao observado. O produto auto é separado dos quatro modelos determinísticos. Na documentação consultada, precipitation_probability refere-se a mais de 0,1 mm na hora anterior. Confirme a definição e sua vigência. Se desconhecida, marque incompatível. Exatamente 0,1 mm não supera o limiar.
- Converta percentuais de 0 a 100 para p de 0 a 1 uma única vez. Rejeite fora da faixa. Preserve 0% e 100%. Não use fração de modelos chuvosos como probabilidade calibrada. Não some nem multiplique chances horárias para estimar eventos diários.
- Com y em {0,1}, calcule Brier Score BS = média de (p − y)². Menor é melhor. Brier Skill Score BSS = 1 − BS/BS_ref, somente em mesmos casos e com BS_ref > 0. Não atribua BS ao ECMWF, GFS, ICON ou GEM se a aplicação só possuir a chance automática.
- Diagrama de confiabilidade com dez intervalos de largura 0,10, fechados à esquerda e abertos à direita, usando ponto decimal no código e incluindo 1,0 no último. Mostre média das probabilidades realmente emitidas, fração observada, N e frequência de uso por classe. Deixe classes vazias sem ponto. Destaque classes pouco povoadas. Não aplique recalibração nesta etapa.
- Para uma única série de probabilidades, compare contra referência compatível ou apresente diagnóstico descritivo. Não invente competição entre probabilidades inexistentes.

## 6. Referências, suficiência e incerteza

### Referências simples

1. **Mediana operacional** — preserve a composição efetivamente publicada. Mostre quantos modelos contribuíram por caso. Para diagnóstico retrospectivo opcional, recalcule a mediana em composição fixa sob outro nome. Em acumulados, distinga mediana de totais e soma das medianas horárias. Nunca substitua o resultado publicado por uma reconstrução.
2. **Persistência** — para temperatura, última medição válida conhecida até o corte, com idade máxima configurada. Para chuva, use uma janela anterior completa de mesma duração que já estivesse disponível. Se a alimentação da estação só começou depois, marque indisponível. Não use a observação do próprio alvo.
3. **Climatologia** — frequência do evento ou valor típico por posto, mês e hora quando pertinente, com dados estritamente anteriores ao corte e disponibilidade comprovada. Adote janela histórica predefinida, registre tamanho, período e versão. Sem amostra independente suficiente, não gere a referência. Não estime a frequência usando o mesmo conjunto que será avaliado.
4. Exiba ganho relativo em MAE como 1 − MAE_candidato/MAE_referência com referência positiva. Ganhos negativos são válidos. Se faltar referência, apresente o erro absoluto do candidato sem alegar melhoria.

### Política inicial de divulgação

Separe “Sem dados”, “Amostra insuficiente”, “Resultado inconclusivo” e “Vantagem observada no recorte”. Valores abaixo são parâmetros conservadores iniciais, configuráveis antes da execução. Não constituem garantia estatística.

- Para destacar diferença entre candidatos, exigir no mínimo 30 dias locais distintos, 100 pares horários ou 30 pares diários comuns e cobertura comum de pelo menos 70% dos casos observáveis. Exigir ainda cobertura das medições de pelo menos 70% dos esperados. Com denominador desconhecido, manter o diagnóstico descritivo.
- Para ocorrência e probabilidade, exigir também ao menos 20 positivos e 20 negativos, distribuídos em pelo menos 10 dias com evento e 10 dias com ausência. Mostrar a contagem mesmo se insuficiente. Sinalizar classes de calibração com menos de 20 casos.
- Medir diferença pareada dos indicadores em vez de comparar intervalos individuais. Reamostrar os mesmos blocos de datas locais para os dois candidatos. Padrão inicial: 2.000 reamostragens, semente fixa registrada, blocos móveis de três dias consecutivos e intervalo percentil de 95%. Não atravessar lacunas como se os dias fossem consecutivos. Recalcular a métrica completa em cada réplica.
- Para observações sobrepostas ou horizontes longos, testar sensibilidade ao tamanho do bloco, incluindo sete dias se houver suporte. Exigir no mínimo dez blocos não sobrepostos utilizáveis para qualquer conclusão e registrar quantos há. Se menos de 90% das réplicas forem válidas, não destacar vantagem.
- Oriente a diferença para que ganho positivo sempre favoreça o candidato: referência menos candidato para MAE e BS, candidato menos referência para CSI. Se o intervalo incluir zero, se a direção mudar em análise de sensibilidade viável ou se faltarem critérios, não declare superioridade.
- Pré-especifique o contraste principal e a métrica por alvo. Para vários comparativos simultâneos, mantenha resultados exploratórios ou controle multiplicidade com método documentado, como intervalos ajustados de Bonferroni. Não promova automaticamente o primeiro colocado por uma diferença pequena. Mostre tamanho do efeito e período. Não extrapole um mês para o ano inteiro.

## 7. Processamento e persistência

Crie serviço de verificação reutilizável pela CLI e pela API. Execute em segundo plano pela fila existente, com leitura consistente, paginação no banco e escrita em blocos. Não mantenha trava enquanto calcula reamostragens. Dê prioridade à coleta horária.

| Entidade sugerida | Campos principais |
|---|---|
| verification_runs | ID, protocolo canônico, hash, versão de software, corte de dados, semente, estado, início, fim e diagnóstico |
| verification_cases | Chave de caso, alvo, janela, estação, sensor, observação e revisão, cobertura e escopo |
| verification_predictions | Caso, candidato, publicação ou rodada, valor, antecedências, unidade, disponibilidade e elegibilidade |
| verification_exclusions | Caso, produto, motivo primário, motivos adicionais e evidência |
| verification_scores | Execução, segmento, conjunto comum, métrica, N, numerador, denominador, valor, unidade e motivo de null |
| verification_contrasts | Par de candidatos, diferença, intervalo, parâmetros, réplicas válidas e estado de evidência |
| verification_bins | Evento, limites de classe, N, média prevista e frequência observada |

- Registre IDs e versões exatas das entradas, inclusive revisões e definições dos eventos. Use uma impressão digital do conjunto ordenado de entradas, configuração e versão do cálculo. A mesma solicitação com as mesmas entradas deve ser idempotente. Novos dados ou correções geram nova execução vinculada, sem apagar a anterior.
- Não use apenas o período como chave de cache. Diferencie execuções com a mesma data e diferentes estações, filtros, comparadores, sementes ou exclusões. Nunca silencie troca de candidatos entre execuções.
- Estados mínimos: em fila, executando, concluído, concluído sem amostra, cancelado e falhou. Não disponibilize resultados parciais como finais. Permita repetir uma execução com o conjunto original congelado e iniciar outra com as revisões atuais.
- Ofereça atualização incremental opcional quando chegarem medições. Recalcule segmentos afetados e seus contrastes. Não some médias de lotes como se tivessem o mesmo tamanho. Teste equivalência com recálculo integral.
- Atualize os comandos de backup, recuperação e diagnóstico. Confirme que a restauração isolada mantém contagens, IDs, exclusões e reprodução das métricas.

## 8. Interface “Precisão das previsões”

Implemente o painel em português brasileiro na PWA existente. Mantenha filtros visíveis, acessibilidade por teclado, unidades e estados de carregamento. Não use verde e vermelho como únicos sinais. Teste 390, 768 e 1440 px, zoom de 200% e navegação sem mouse.

1. **Filtros** — sede ou Aracaçu, estação, período, origem, variável, duração, antecedência, evento, modelos e amostra. Ofereça últimos 7, 30, 90 e 365 dias completos e datas personalizadas. Exiba o último intervalo realmente verificado.
2. **Resumo** — erro na unidade original, cobertura, dias, eventos e situação da evidência. Em vez de “Precisão de 95%”, use linguagem concreta, como “Erro médio absoluto de 1,4 °C em 320 previsões de 24 horas”. O exemplo é ilustrativo e não pode aparecer como resultado real.
3. **Comparar modelos** — tabela com conjunto comum por padrão, direção da métrica, indicador, incerteza pareada e disponibilidade. Ao mudar para dados individuais, retire qualquer selo de vencedor. Indique participantes da mediana.
4. **Chuva** — abas separadas para volume, ocorrência e probabilidade. Mostre matriz H/F/M/C com explicações, eventos perdidos, falsos alarmes, confiabilidade e distribuição das probabilidades. Informe limiar, operador e janela em cada visualização.
5. **Evolução** — gráficos por antecedência, hora local e mês, com tamanho da amostra. Deixe lacunas onde não há dados. Avise sobre mudanças de estação ou composição. Evite linhas ligando períodos sem medições.
6. **Auditoria** — ao selecionar uma célula, abrir tabela dos casos usados e excluídos. Exibir previsão, observação, erro, horário de corte, publicação, sensor, revisão e motivo de exclusão. Permitir rastrear os registros às etapas 02, 03 e 04.
7. **Sem dados** — explicar qual requisito está faltando e oferecer acesso ao arquivo ou às estações. Exemplos: “Há previsões, mas falta chuva medida nesta janela” e “O posto só informa totais diários”. Nunca desenhar zeros para preencher o painel.
8. **Exportar** — CSV UTF-8 para métricas, casos e exclusões, JSON versionado com protocolo, origens e evidências e relatório HTML imprimível. Proteger campos textuais de CSV contra fórmulas. Preservar valores numéricos negativos. Respeitar as permissões de redistribuição. No modo offline, indicar a data do resultado salvo.

## 9. API local e comandos do Codex

Prefixo sugerido /api/v1/verification. Reaproveite autenticação local, controles de origem e padrões de erro. Valide filtros, parâmetros, limites, identificadores e duração. Evite SQL construído por concatenação ou caminhos arbitrários. Não exponha dados privados nem segredos.

| Método e rota | Entrega |
|---|---|
| POST /preview | Estimativa de cobertura e incompatibilidades antes de calcular |
| POST /runs | Enfileirar protocolo validado com chave de idempotência |
| GET /runs e GET /runs/{id} | Lista, estado, progresso, versões, configuração e diagnóstico |
| GET /runs/{id}/scores | Métricas por segmento e população |
| GET /runs/{id}/contrasts | Comparações pareadas e incerteza |
| GET /runs/{id}/reliability | Classes, contagens e frequência observada |
| GET /runs/{id}/cases | Casos paginados, incluindo filtro por exclusão |
| GET /runs/{id}/export | CSV, JSON ou HTML da execução congelada |
| POST /runs/{id}/cancel | Interrupção controlada sem alterar entradas |

Exponha comandos equivalentes aos seguintes, com perfis de exemplo versionados no repositório. Documente os parâmetros efetivamente implementados e os comandos de execução do worker. O piloto deve usar banco isolado e IDs reais encontrados na inspeção.

```powershell
python -m buri_tempo verify inventory
python -m buri_tempo verify preview --spec examples/verification/temperatura-24h.json
python -m buri_tempo verify run --spec examples/verification/temperatura-24h.json
python -m buri_tempo verify run --spec examples/verification/chuva-horaria.json
python -m buri_tempo verify status --run-id ID
python -m buri_tempo verify audit --run-id ID
python -m buri_tempo verify reproduce --run-id ID
python -m buri_tempo verify export --run-id ID --format json --output resultado.json
```

Inclua exemplos separados para temperatura, chuva horária, chuva diária e probabilidade automática. Não codifique uma estação fictícia como disponível. Se o inventário não contiver um posto compatível, devolva diagnóstico reproduzível, sem trocar silenciosamente de cidade.

## 10. Testes de aceitação

Use banco temporário, tempo controlado, medições sintéticas claramente identificadas e verificação numérica independente. Tolerância inicial para escalares de dupla precisão: 1e-9 antes de arredondar para a interface. Para reamostragem, fixe a semente, método e versões.

| ID | Entrada ou cenário | Resultado esperado |
|---|---|---|
| E05-01 | Migração com publicações, arquivo e observações | Entradas anteriores preservadas |
| E05-02 | Previsões [20,23,25] e medições [21,21,24] | MAE 4/3, RMSE raiz de 2, viés 2/3 e mediana absoluta 1 |
| E05-03 | Mesmos dados com tolerância de ±1 °C | 2 de 3 dentro da tolerância |
| E05-04 | Direções 359° e 1° | Erro circular de 2° |
| E05-05 | Nulo, zero e temperatura negativa | Nulo excluído, demais valores válidos |
| E05-06 | Previsões [0,2,3] e chuva observada [0,1,5] em mm | MAE 1 mm, diferença acumulada −1 mm e MAE de 1,5 mm nos eventos ≥1 mm |
| E05-07 | Chuva de exatamente 0,1 mm | Não ocorre o evento >0,1 mm |
| E05-08 | H=3, F=1, M=2, C=4 | POD 0,6, FAR 0,25, falso positivo 0,2, CSI 0,5, viés 0,8, acurácia 0,7 |
| E05-09 | 99 janelas secas, uma chuvosa, previsão sempre seca | Acurácia 99%, POD e CSI zero, FAR nula, sem alegação de excelência |
| E05-10 | Nenhum evento previsto ou observado | POD, FAR e CSI não calculáveis |
| E05-11 | p = [20%, 80%] e y = [0, 1] | BS 0,04 e BSS 0,84 contra BS de referência 0,25 |
| E05-12 | BS de referência zero | BSS nulo com explicação |
| E05-13 | Probabilidades 0%, 10%, 90% e 100% | Classes corretas, sem dupla contagem de bordas |
| E05-14 | Produto horário e evento de 1 mm em 24 h | Brier bloqueado por eventos incompatíveis |
| E05-15 | Apenas modelos determinísticos em mm | Sem inventar chances ou Brier por modelo |
| E05-16 | A=[1,9] e B=[2,ausente] em erros absolutos | MAE individual 5 e 2, comum 1 e 2, sem vencedor |
| E05-17 | Produto ausente em todos os dias de chuva | Cobertura condicionada e aviso de limitação |
| E05-18 | Mediana de composição variável | Participantes preservados por publicação |
| E05-19 | Chuva 15h–16h, antecedência 6 h, publicação 9h03 | Publicação rejeitada para o corte das 9h |
| E05-20 | Arquivo nominal de 24 h até o fim de janela horária | 23 h até o começo, sem equiparar a 24 h operacionais |
| E05-21 | Série contínua e reanálise | Fora do ranking operacional e da referência instrumental |
| E05-22 | Apenas estação regional | Diagnóstico regional separado, sem conclusão local |
| E05-23 | Duas redes republicam o mesmo sensor | Uma única evidência por caso |
| E05-24 | Temperatura instantânea comparada à máxima horária | Par excluído por incompatibilidade |
| E05-25 | Dia com intervalo de chuva ausente | Total diário excluído da competição |
| E05-26 | Dia civil com 23 ou 25 h | Contagem civil correta e separada da janela de 24 h |
| E05-27 | Revisão recebida após o corte do preditor | Não alimenta persistência ou climatologia daquela decisão |
| E05-28 | Medição consolidada após a primeira avaliação | Nova execução, anterior reproduzível |
| E05-29 | Mesma amostra e semente repetidas | Mesmas métricas e mesmos intervalos |
| E05-30 | Dois candidatos idênticos | Diferença e limites zero, sem superioridade |
| E05-31 | Um único dia com centenas de previsões | Amostra insuficiente para afirmar vantagem |
| E05-32 | Réplicas sem denominador, menos de 90% válidas | Sem destaque de vantagem |
| E05-33 | Interseção de todos os candidatos vazia | Mostrar motivo, sem troca automática para amostra individual |
| E05-34 | Filtros distintos com mesmo intervalo civil | Cache não mistura pontos, horizontes ou versões |
| E05-35 | Reexecução idêntica e concorrente | Sem duplicar resultados ou bloquear o coletor |
| E05-36 | Exportação e auditoria | IDs, inclusões, exclusões e valores reconciliáveis |
| E05-37 | PWA em celular, computador e offline | Painel legível, filtros preservados e idade do cache indicada |
| E05-38 | Backup e recuperação isolada | Protocolo e execução reproduzíveis após restauração |
| E05-39 | Testes anteriores e coleta simultânea | Etapas 01–04 continuam funcionais |
| E05-40 | Banco sem referências elegíveis | Diagnóstico de ausência de dados, sem métricas fictícias |

## 11. Piloto, documentação e aceite

1. Inspecione a cobertura real para os dois pontos. Relate período comum, redes, variáveis, antecedências e medições efetivamente disponíveis. Use um período fechado, sem escolher datas pelo desempenho dos modelos.
2. Tente uma avaliação de temperatura e uma de chuva. Para os mesmos casos, compare os candidatos disponíveis e a mediana. Calcule Brier separadamente apenas se a probabilidade correspondente existir. Se não houver amostra operacional, ofereça a trilha retrospectiva identificada, sem renomeá-la como operacional.
3. Confira independentemente pelo menos dez pares por alvo ou todos quando houver menos. Reconstrua MAE, contagens H/F/M/C e Brier quando aplicáveis, usando operações simples fora do motor principal. Verifique manualmente uma exclusão e uma revisão. Registre divergências e corrija antes do aceite.
4. Se os dados reais forem insuficientes, entregue a quantidade exata que falta por critério, as fontes disponíveis e os próximos passos de coleta. Execute o fluxo completo com fixtures isoladas. Não apresente o ranking sintético como desempenho de Buri.
5. Execute lint, tipos, testes, build, navegador, migração e restauração. Informe comandos e códigos de saída. Não marque testes indisponíveis como aprovados.
6. Entregue README atualizado em português, docs/metodologia-verificacao.md, docs/api-verificacao.md, docs/validacao-etapa-05.md e docs/contrato-etapa-06.md. Inclua parâmetros, fórmulas, exemplos, resultados, evidências, limitações, estado de E05-01 a E05-40 e comandos para Windows PowerShell e Linux/macOS.
7. No contrato da etapa 06, descreva como extrair observações, previsões, referências, disponibilidade e identificação temporal sem vazamento de informação. Indique que seleção e treinamento futuros exigirão divisão cronológica e período final independente. Não use resultados já explorados como comprovação independente de um modelo futuro.

### Lista final

- [ ] As previsões em produção permanecem inalteradas.
- [ ] É possível comparar candidatos nos mesmos casos e conferir as exclusões.
- [ ] Resultados locais, regionais, operacionais e retrospectivos estão identificados separadamente.
- [ ] Valores nulos, eventos raros, denominadores zero e coberturas insuficientes recebem tratamento explícito.
- [ ] Não existe destaque de vencedor sem evidência compatível com o protocolo.
- [ ] Piloto, auditoria numérica, exportação, backup e regressão estão documentados.

Na resposta final, descreva o que implementou, como executar, quais modelos e amostras foram realmente avaliados, quais conclusões os dados sustentam e quais verificações ficaram pendentes. Não avance para a etapa 06.
