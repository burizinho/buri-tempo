# Buri Tempo — Etapa 06 de 10
## Inteligência artificial local para corrigir e combinar previsões

**Instrução ao Codex** — Implemente no repositório aberto o ciclo completo de aprendizado supervisionado, desde a seleção dos dados até a emissão de previsões, comparação independente, ativação controlada e reversão. Entregue código funcional, migrações, testes executados, interface integrada e documentação. Não encerre com um plano ou um notebook isolado.

## 1. Resultado esperado

O Buri Tempo deve aprender com erros passados dos modelos meteorológicos e verificar, separadamente para a sede de Buri e Aracaçu, se a previsão local melhora a referência existente. A saída inicial será paralela à previsão normal. A aplicação deve continuar útil quando não houver dados suficientes, quando falhar a inferência ou quando a nova abordagem piorar os resultados.

Entregue três produtos independentes:

| Produto | Unidade e janela | Objetivo principal | Referência operacional |
|---|---|---|---|
| Temperatura a 2 m | °C no instante previsto | Reduzir MAE | Mediana publicada dos modelos |
| Ocorrência de chuva | Probabilidade de precipitação > 0,1 mm na hora definida, quando compatível | Reduzir Brier Score | Probabilidade automática do mesmo evento |
| Volume de chuva | mm acumulados na janela horária completa | Reduzir MAE sem piorar eventos chuvosos | Mediana publicada de volume |

Comece pelos três produtos horários. Avalie também acumulados de 24 horas quando houver janelas completas da mesma decisão. Probabilidade diária exige modelo próprio, evento definido e dados compatíveis. Não some chances horárias. Rajadas e demais alvos podem ficar preparados no contrato, sem exibir produtos inexistentes. Não avance à etapa 07 de radar e satélite.

**Restrições** — Apenas dados públicos e gratuitos com uso permitido. Rodar localmente em CPU, com configuração inicial adequada a um computador de 16 GB de RAM. Não exigir GPU, nuvem, mensalidade, chave de IA, LLM ou serviços externos para a inferência. Não transmitir a base do usuário. Não prometer ganho de precisão.

## 2. Preparação e integração

1. Leia AGENTS.md aplicáveis, README, estado do Git, migrations, testes e documentos das etapas 01 a 05 disponíveis. Procure em especial docs/contrato-etapa-06.md, docs/metodologia-verificacao.md, docs/estacoes-qualidade.md e docs/contrato-historico.md. Confira o que está de fato implementado. Preserve alterações do usuário.
2. Rode as suítes existentes e separe problemas anteriores das regressões. Faça backup verificável antes da migração. Execute a primeira migração e o piloto em cópia isolada. Não altere publicações antigas ou referências dos testes anteriores.
3. Reutilize o backend Python, FastAPI, fila, agendamento, banco atual, CLI e PWA. Preserve SQLite em WAL ou PostgreSQL já instalado. Faça migrações aditivas. Não instale serviços privilegiados, crie tarefas permanentes nem publique externamente sem autorização.
4. Use NumPy, scikit-learn e bibliotecas científicas locais compatíveis. Prefira pipelines simples e versões fixadas. Para árvores, use inicialmente HistGradientBoostingRegressor e HistGradientBoostingClassifier ou equivalentes existentes. Não instale vários motores de boosting sem evidência de necessidade.
5. Organize o módulo de aprendizado em contratos, conjuntos de dados, atributos, divisões temporais, candidatos, treinamento, calibração, avaliação, registro, inferência e monitoramento. Mantenha a mesma transformação de atributos no treino e na previsão.
6. Se uma etapa anterior estiver incompleta, implemente a menor interface compatível e registre a pendência. Nunca invente estações, medições, datas de publicação ou desempenho para desbloquear o treinamento.

Referências para conferir decisões técnicas: [prevenção de vazamento de dados](https://scikit-learn.org/stable/common_pitfalls.html), [validação temporal](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html), [calibração de probabilidades](https://scikit-learn.org/stable/modules/calibration.html) e [persistência de modelos](https://scikit-learn.org/stable/model_persistence.html). Confirme as APIs da versão instalada.

## 3. Contrato temporal e elegibilidade

### 3.1 Fontes de entrada

| Origem | Uso permitido |
|---|---|
| prospective_live | Previsões e probabilidades realmente disponíveis na publicação local. Base prioritária para a operação |
| station_observation | Alvo local validado. Como atributo, apenas leituras comprovadamente disponíveis no instante de decisão |
| fixed_lead_forecast | Experimento retrospectivo por antecedência nominal, separado da avaliação operacional |
| single_run_forecast | Experimento por rodada, com inicialização e disponibilidade distinguidas |
| stitched_forecast e reanalysis | Diagnóstico histórico separado. Proibido usá-los como observação instrumental ou informação futura na inferência operacional |
| verification_cases e tabelas da etapa 05 | Identificadores, amostras elegíveis e referências auditáveis. Métricas gerais do período completo não são atributos |

Preserve a distinção entre previsão de grade, medição local e medição regional. Não use estação regional como alvo para declarar precisão na sede. Uma estação regional pode fornecer atributo auxiliar, com distância, versão e disponibilidade conhecidas. Sem alvo local, mantenha o diagnóstico regional separado. Não misture os códigos E5-051, E5-005, E5-074 e E5-022 por coincidência de coordenadas.

### 3.2 Regra central contra vazamento

Para cada previsão, congele o instante de decisão D, o instante ou intervalo alvo, o ponto e os identificadores exatos das entradas. Um valor só entra como atributo se sua versão já estava disponível no sistema até D. A validade meteorológica de uma previsão pode estar no futuro. Uma medição usada como entrada precisa ter terminado e estar disponível até D.

Exemplo: previsão de chuva das 15h às 16h com decisão às 9h. Uma previsão publicada às 9h03 é tardia. Uma medição encerrada às 8h e recebida às 9h05 também é tardia. Uma correção de ontem recebida amanhã não pode alterar os atributos usados hoje. A chuva das 15h às 16h poderá entrar como resposta depois de encerrada, recebida e validada.

- Para treino no instante T, use apenas respostas cujas janelas terminaram e cuja revisão estava disponível até T. Em cada validação histórica, reconstrua o que era conhecido no respectivo corte. Para pontuação posterior, congele as respostas na data de avaliação e registre revisões posteriores em nova execução.
- Exclua da trilha operacional atributos de disponibilidade desconhecida. Se um arquivo foi importado hoje, a data de validade de anos atrás não prova acesso naquela época. Experimentos retrospectivos devem declarar as hipóteses e não habilitam ativação por si sós.
- Armazene UTC, exiba America/Sao_Paulo. Para temperatura, antecedência = instante alvo − D. Para chuva, antecedência = início da janela − D. Registre também o tempo até o encerramento. Não confunda o deslocamento de 24 h até o fim de uma hora com 24 h até o início.
- Exclua janelas de chuva já iniciadas da previsão integral antecedente. Preserve a regra da etapa 05 para escolher publicações em cortes nominais, inclusive tolerância e cobertura. Registre ainda o momento real em que a previsão local ficou acessível. Uma inferência concluída depois do corte não conta como previsão publicada a tempo.
- Cada atributo deve ter origem, unidade, versão, timestamp de disponibilidade ou indicação de transformação determinística. Implemente uma asserção automática que impeça a geração de um lote operacional com atributos tardios.

### 3.3 Contrato mínimo do experimento

Grave uma especificação imutável por execução contendo ponto, referência instrumental e versão, variável, operador e limiar, janela, horizontes, trilha, protocolo da etapa 05, período de desenvolvimento, período reservado, atraso de confirmação, atributos, candidatos, hiperparâmetros, sementes, recursos, critérios de escolha e política de ativação. Gere um manifesto com IDs e revisões, versão do código, dependências, assinatura dos dados, exclusões e datas de corte.

## 4. Construção dos atributos

Monte uma linha por decisão, local, alvo, intervalo e horizonte. Não replique a mesma observação como se cada modelo fosse um caso independente. Para vários horizontes que preveem o mesmo evento, mantenha um grupo de alvo comum e controle sua influência no treinamento.

| Grupo | Atributos a testar |
|---|---|
| Previsões individuais | Valores ECMWF IFS, GFS, ICON e GEM da mesma publicação. Probabilidade automática separada, se disponível e com evento compatível |
| Concordância | Mediana, média, mínimo, máximo, amplitude, dispersão, quantidade e identidade dos participantes |
| Condições previstas | Umidade, ponto de orvalho, nuvens, pressão, radiação, CAPE, rajadas, vento e diferença entre temperatura e ponto de orvalho |
| Tempo e localização | Hora local e época do ano em pares seno/cosseno, antecedência efetiva, ponto e distância da célula |
| Observações anteriores | Última medição disponível, idade, variações recentes, acumulados completos anteriores de 1, 6 e 24 h, indicador de ausência |
| Erros passados | Viés e MAE anteriores por modelo e horizonte em janelas de 7 e 30 dias, usando somente eventos encerrados e validados antes da decisão |
| Evolução entre rodadas | Diferença entre duas previsões já disponíveis para o mesmo alvo, com idade da rodada e indicador de mudança de composição |

Comece com um conjunto mínimo de previsões individuais, mediana e calendário. Acrescente grupos em experimentos separados para medir contribuição. Não exija medições recentes de todos os postos para emitir uma previsão básica.

- Calcule defasagens por tempo de calendário, não por posição de linha. Não use médias móveis centradas, preenchimento com valores posteriores, normalização global ou indicadores calculados com o próprio alvo.
- Trate direção de vento como variável circular e preserve calmaria. Não preencha chuva ausente com zero. Ajuste imputadores, escalas, seleção de colunas e codificadores dentro de cada conjunto de treino. Preserve indicadores de ausência e mudanças de unidade.
- Congele nomes, tipos, ordem, faixas, tolerâncias, campos essenciais e estratégia para nulos. A inferência deve recusar esquema incompatível e usar a referência vigente. Não altere silenciosamente o significado de uma variável.
- Gere relatório de disponibilidade por atributo, local e horizonte, com custo e motivos de exclusão. Se a mesma linha histórica for reconstruída com uma medição futura adicionada ao banco, seus atributos devem continuar idênticos.

## 5. Candidatos de aprendizado

Compare métodos de complexidade crescente. O método mais simples continua sendo uma opção válida. Para cada alvo mantenha a previsão da etapa 01, o melhor concorrente individual selecionado exclusivamente no desenvolvimento e as referências elegíveis da etapa 05. Compare sempre em casos comuns.

### 5.1 Temperatura

1. Mediana publicada sem correção.
2. Correção simples usando a mediana dos resíduos recentes observados, com quantidade mínima de casos e recuo para agrupamento mais amplo se faltar histórico.
3. Regressão Ridge para prever o resíduo observado menos mediana. Na inferência, somar a correção à previsão de referência. Documente o sinal oposto ao viés da etapa 05, definido como previsão menos observação.
4. Combinação linear com pesos não negativos que somem 1, ajustados em treino. Se faltarem entradas, use regra de contingência testada previamente. Não renormalize indiscriminadamente.
5. Boosting de regressão com perda absoluta ou equivalente, profundidade limitada e regularização. Avalie extremos e erros em manhãs frias e tardes quentes, não apenas a média.

### 5.2 Probabilidade de chuva

1. Compare a probabilidade automática e a frequência sazonal calculada somente com o histórico elegível anterior.
2. Treine regressão logística regularizada com o evento binário estritamente definido. Compare com boosting de classificação se a amostra suportar. Não atribua probabilidade oficial a modelos que só fornecem mm.
3. Guarde probabilidade bruta e calibrada. Teste calibração sigmoide com previsões fora da amostra de treino e cronologicamente posteriores. Teste isotônica apenas com suporte suficiente declarado no protocolo. Nunca ajuste o calibrador no teste final ou nas próprias previsões ajustadas em treino.
4. Se houver uma única classe, poucos dias chuvosos ou resolução incompatível do pluviômetro, bloqueie a variante afetada. Não crie exemplos sintéticos no tempo. Se usar pesos de classe, valide o efeito sobre a calibração em distribuição natural.
5. Respeite p entre 0 e 1 no backend e converta para percentual uma vez na tela. Não misture o limiar físico da chuva com o corte de probabilidade usado para emitir uma classificação.

### 5.3 Volume de chuva

- Compare mediana, regressão direta não negativa e, se possível, abordagem em duas partes. Para a média esperada de precipitação com massa em zero, use P(Y > 0) × E(Y | Y > 0) apenas quando o sensor distinguir o evento e as definições coincidirem. Não multiplique a chance de Y > 0,1 pela média positiva ignorando os valores menores.
- A média esperada não é a mediana que minimiza o MAE. Nomeie cada estimativa corretamente. Se usar transformação logarítmica, documente a volta à escala original e avalie em mm. Não arredonde antes de calcular erros.
- Avalie separadamente horas secas, horas chuvosas, eventos de maior volume e viés acumulado em intervalos não sobrepostos. Uma previsão sempre seca não pode ser promovida só por apresentar MAE geral menor.
- Para acumulados diários, use janelas completas da mesma decisão. Se houver intervalos preditivos, ajuste quantis em treino, evite cruzamento e reporte cobertura e largura fora da amostra. A amplitude entre modelos não é um intervalo probabilístico.

## 6. Divisão cronológica e seleção independente

1. Antes de medir os candidatos, registre datas de treino, validação, calibração e teste final. Exclua do teste confirmatório qualquer período previamente explorado na etapa 05 ou usado para decidir parâmetros. Se todo o histórico já foi analisado, use-o para desenvolvimento e reserve um período futuro de operação paralela.
2. Implemente validação com janela crescente. Exemplo configurável: treinar nos meses anteriores, validar no mês seguinte e avançar um mês por dobra. Prefira pelo menos três dobras válidas e segmentos sazonais distintos. Não use embaralhamento, KFold aleatório ou divisão estratificada aleatória.
3. Faça cortes por timestamps e grupos de eventos. Remova do treino os casos cujo intervalo alvo toque o período reservado de forma sobreposta ou cuja resposta ainda não estivesse disponível no corte. Use separação temporal suficiente para os horizontes e atrasos reais. Não suponha que 168 linhas sempre equivalham a sete dias. Com lacunas ou múltiplos pontos, construa divisões por calendário.
4. Em cada dobra, ajuste pré-processamento e modelo só no passado. Se usar calibração ou empilhamento, gere previsões temporais fora da amostra dentro do desenvolvimento. Nunca use o próprio bloco avaliado para ajustar novos pesos, calibradores, parada antecipada ou limiares. Desative validação aleatória interna de estimadores que a adotem por padrão.
5. Selecione candidatos por métrica principal e restrições secundárias, com orçamento finito. Padrão inicial de até 12 combinações por alvo e agrupamento de horizonte, até dois processos simultâneos, uma thread interna por ajuste e limite configurável de memória. Registre tentativas interrompidas. Não bloqueie a coleta horária.
6. Use os horizontes exatos e faixas da etapa 05. Com pouca amostra, prefira um modelo compartilhado com antecedência como atributo e avalie cada faixa separadamente. Não publique melhoria em 72 h com evidência apenas de 6 h.
7. Congele um candidato por segmento, suas transformações e referências antes do período confirmatório. Avalie uma única vez ao final da janela definida. Se houver mudança de código, limiar, modelo ou atributos motivada pelo resultado, o período passa a ser de desenvolvimento. Reserve outro período para confirmação.
8. Não trate o reajuste em todos os dados como o mesmo modelo testado. Um artefato reajustado ganha versão própria e passa por nova comparação paralela. Se o histórico for insuficiente, entregue diagnóstico de viabilidade e mantenha o método original.

## 7. Avaliação e critérios de ativação

Reutilize o motor da etapa 05. Registre o candidato local como novo produto de comparação sem alterar o arquivo dos modelos originais. Para o mesmo horizonte compare a operação completa, incluindo os momentos em que o sistema precisou recorrer à referência. Exiba em separado os casos de inferência realmente produzida. Não permita vantagem por omissão em situações difíceis.

| Produto | Métrica principal | Verificações adicionais |
|---|---|---|
| Temperatura | MAE em °C | RMSE, viés, P90 absoluto, tolerâncias de 1 e 2 °C, hora local |
| Probabilidade | Brier Score | BSS, confiabilidade, contagens, CSI, detecção e falsos alarmes com corte pré-especificado |
| Volume | MAE em mm | MAE em chuva observada, viés acumulado, detecção, extremos e cobertura |

### Política inicial configurável

Estes valores são escolhas iniciais do projeto. Registre-os no protocolo antes de abrir o teste. Aplique os critérios mais restritivos entre esta política e a etapa 05. Não os apresente como normas meteorológicas.

- Exigir ao menos 30 dias locais distintos, 100 pares horários ou 30 pares diários, cobertura observacional e cobertura comum de pelo menos 70% cada. Para chuva, exigir também 20 positivos e 20 negativos, distribuídos em pelo menos 10 dias com evento e 10 com ausência. São pisos de avaliação, não garantia de treinamento adequado. Exigir ambos os rótulos também nos blocos de ajuste e calibração de classificação.
- Exigir pelo menos 90% de inferências próprias utilizáveis sobre as oportunidades com referência operacional disponível no segmento. Informar as falhas por causa. Segmentar faltas em períodos secos e chuvosos.
- Ganho inicial mínimo de 2% na métrica principal sobre a referência operacional, com redução absoluta exibida na unidade correta. Para erro de referência positivo, ganho = 1 − erro_local/erro_referência. Referência com erro zero bloqueia promoção por ganho relativo. Para Brier, usar o produto automático compatível no contraste principal e distinguir o BSS contra climatologia.
- Calcular diferença pareada de perdas em blocos de dias, com método da etapa 05, 2.000 réplicas, semente registrada e intervalo de 95%. Exigir limite inferior do ganho absoluto estritamente positivo, pelo menos dez blocos não sobrepostos, 90% de réplicas válidas e estabilidade em análise de sensibilidade viável. Respeitar ajustes por múltiplas comparações. Um resultado apenas exploratório não autoriza ativação.
- Definir antes do teste as margens de deterioração toleráveis. Padrão conservador: não aumentar o P90 absoluto de temperatura nem o MAE em horas chuvosas. Para ocorrência, não reduzir POD nem aumentar FAR em mais de 0,02 absoluto no mesmo corte. Se faltar evidência para uma verificação obrigatória, permanecer em avaliação. Relatar episódios fortes separadamente e explicitar quando não há casos suficientes.
- Bloquear se houver vazamento temporal, mudança não avaliada de sensor ou unidade, divergência entre treino e inferência, cobertura desconhecida, fonte regional usada como verdade local, artefato inválido ou ausência de período independente.
- Se não existir produto operacional compatível, mostrar o resultado exploratório sem substituir outro produto de significado diferente. Não trocar a referência depois de conhecer o teste.

## 8. Registro, inferência e reversão

### Persistência

| Estrutura sugerida | Dados mínimos |
|---|---|
| ml_datasets | Manifesto imutável, assinatura, corte, origem, contagens, exclusões e divisão temporal |
| ml_experiments | Especificação, orçamento, semente, código, versões, estado e duração |
| ml_folds | Intervalos, purgas, datas de disponibilidade, candidatos, parâmetros e métricas |
| ml_models | Versão, produto, escopo, esquema, transformações, calibrador, arquivo, hash e dependências |
| ml_predictions | Decisão, emissão efetiva, alvo, referência original, candidato, saída bruta, final, origem e motivo de contingência |
| ml_evaluations | Vínculo à etapa 05, período independente, critérios e decisão por segmento |
| ml_deployments | Ativação, versão anterior, ator, justificativa, horário e reversão |
| ml_monitoring | Falhas, cobertura, alterações das entradas, perda observada e estado do serviço |

Use transações curtas, chaves de idempotência, índices por versão, ponto e validade. Preserve a versão que gerou cada previsão. Guarde os artefatos em diretório privado versionado fora da raiz estática, com escrita temporária e troca atômica. Verifique integridade, formato, compatibilidade e procedência antes de carregar. Não aceite upload de modelos arbitrários ou desserialização de arquivos não confiáveis. Inclua artefatos, manifestos e ponteiros de versão no backup. Teste restauração sem reativar modelos automaticamente.

### Fluxo operacional

1. Estados mínimos: criado, treinado, validado em desenvolvimento, em paralelo, elegível, ativo, suspenso, rejeitado e arquivado. Transições inválidas devem falhar com motivo auditável.
2. Após cada publicação da etapa 02, processe a inferência em tarefa independente e idempotente. O coletor não deve esperar o modelo. Use chave composta por versão, publicação, ponto, produto e alvo. Grave uma previsão por chave. Não reescreva o passado com a versão atual.
3. **Modo paralelo por padrão** — registre a saída local e a referência na mesma oportunidade. A tela principal continua exibindo a previsão anterior. Mostre a versão experimental em seção claramente identificada. Uma simulação retrospectiva nunca deve contar como previsão paralela emitida ao vivo.
4. **Ativação explícita** — somente após passar pelos critérios e mediante ação local autorizada. Na entrega desta etapa, não ative nenhum modelo em produção. Demonstre a transição em ambiente isolado. Controle por ponto, produto e faixa de antecedência. Não altere segmentos não aprovados.
5. **Contingência** — se faltar campo essencial, houver incompatibilidade, valor não finito, probabilidade fora de faixa, chuva negativa, indisponibilidade, atraso ou orçamento de inferência excedido, mantenha a referência original e registre o motivo. Se a referência também faltar, mostre indisponível. Nunca use zero ou previsão de outro ponto como substituto.
6. **Reversão** — disponibilize retorno à referência original em uma operação local, com histórico de auditoria. Versão anterior só pode ser restaurada se ainda for compatível. Preserve previsões e estudos anteriores.
7. **Monitoramento** — acompanhe latência, ausência de campos, composição dos modelos, desvios de distribuição, frequência de contingência e desempenho após chegada das medições. Compare janelas móveis de 7 e 30 dias como diagnóstico. Não trate alvo sem medição confirmada como erro zero.
8. Falha de integridade deve suspender imediatamente a versão. Como regra inicial, três falhas técnicas consecutivas no segmento acionam suspensão. Para piora estatística, configure previamente janelas fechadas não sobrepostas e critérios de suficiência. Não retreine nem promova modelos automaticamente por flutuação de um dia. Ofereça retreino manual e agendamento opcional desativado por padrão.

## 9. API, comandos e PWA

Mantenha a API na origem local, com autorização e proteção de escritas existentes. Valide IDs, escopos e limites de recursos. Não execute comandos ou caminhos enviados pelo navegador. GET é somente leitura. Trabalhos longos retornam ID e progresso.

| Rota sugerida sob /api/v1/ml | Função |
|---|---|
| GET /readiness | Cobertura, eventos, datas elegíveis e impedimentos por alvo |
| POST /datasets/preview | Plano de amostra e verificação dos cortes sem iniciar treino |
| POST /experiments | Enfileirar experimento validado de forma idempotente |
| GET /experiments/{id} | Dobras, exclusões, recursos e resultados |
| POST /experiments/{id}/cancel | Cancelar sem alterar versão ativa |
| GET /models e GET /models/{id} | Registro e ficha técnica por versão |
| POST /models/{id}/shadow | Iniciar comparação paralela autorizada |
| GET /models/{id}/evaluation | Evidências, critérios e justificativa do estado |
| POST /models/{id}/activate | Verificar elegibilidade e autorização para ativação delimitada |
| POST /deployments/{id}/rollback | Reverter com justificativa |
| GET /predictions e GET /monitoring | Histórico local, referências, falhas e cobertura |

Forneça CLI equivalente. Exemplos em PowerShell com ambiente Python ativado e banco piloto selecionado. Crie perfis de configuração válidos no repositório. Não invente IDs de postos. Os exemplos com ID exigem substituição pelo resultado do comando anterior.

```powershell
python -m buri_tempo ml readiness --point buri-sede
python -m buri_tempo ml readiness --point aracacu
python -m buri_tempo ml preview --spec examples/ml/temperatura.json
python -m buri_tempo ml train --spec examples/ml/temperatura.json
python -m buri_tempo ml train --spec examples/ml/chuva-probabilidade.json
python -m buri_tempo ml train --spec examples/ml/chuva-volume.json
python -m buri_tempo ml status --experiment ID
python -m buri_tempo ml evaluate --experiment ID --split development
python -m buri_tempo ml reproduce --experiment ID
python -m buri_tempo ml report --experiment ID --output relatorio.html
```

Documente separadamente como iniciar o worker e a comparação paralela, fechar o teste final, autorizar a ativação e reverter. O comando de reprodução deve usar entradas congeladas sem consumir novamente o período reservado para seleção.

### Experiência de uso

Crie a área **Modelo local** em português brasileiro. Preserve navegação móvel, estados offline e telas anteriores.

- **Prontidão** — por ponto e produto, mostre dados disponíveis, faltantes, dias, chuvas, estações e impedimentos. Diferencie falta de dados, treino pendente e ausência de ganho.
- **Experimentos** — janela temporal, candidatos, progresso, custo, modelo selecionado, recursos e critérios. Não mostrar resultados do teste reservado enquanto o protocolo estiver aberto.
- **Comparação** — mostrar lado a lado referência e saída local com a mesma validade, erro, ganho, cobertura e incerteza. Explicar por que uma versão permanece em paralelo. Evitar rótulos vagos de confiança.
- **Previsão** — identificar claramente a origem de cada produto, a hora de emissão e a versão. Em contingência exibir a referência com aviso. Não confundir probabilidade calibrada com a certeza de que o modelo está correto.
- **Auditoria** — mostrar variáveis e fontes usadas, ausências, contribuição dos grupos por avaliação fora da amostra de desenvolvimento, versão e limitações. Não apresentar importância estatística como causalidade. Exportar ficha em JSON e HTML imprimível.
- **Operação** — controles separados para treinar, comparar em paralelo, ativar e reverter. Bloquear ações sem evidência ou offline. Testar teclado, toque, contraste, zoom de 200% e larguras de 390, 768 e 1440 px.

## 10. Testes obrigatórios

Use banco isolado, relógio controlado e pequenas amostras sintéticas determinísticas identificadas. Separe o piloto real. Execute verificações numéricas independentes do código de treino e preserve evidências.

| ID | Cenário | Resultado exigido |
|---|---|---|
| E06-01 | Migração em base das cinco etapas | Publicações, arquivos, estações e avaliações anteriores preservados |
| E06-02 | Sede e Aracaçu com mesma célula de grade | Pontos separados e coincidência documentada |
| E06-03 | Apenas estação regional disponível | Sem promoção local e sem inventar alvo na sede |
| E06-04 | Reanálise no lugar de medição | Rejeição na trilha operacional |
| E06-05 | Publicação às 9h03 para decisão às 9h | Entrada tardia excluída |
| E06-06 | Leitura das 8h recebida às 9h05 | Não entra na decisão das 9h |
| E06-07 | Correção retroativa recebida amanhã | Atributos congelados de hoje permanecem iguais |
| E06-08 | Alvo terminado mas sem confirmação até o treino | Fora do ajuste daquela dobra |
| E06-09 | Lead nominal de 24 h até o fim de uma hora | 23 h até o início, sem reclassificação silenciosa |
| E06-10 | Janela de chuva já iniciada | Não conta como previsão integral antecipada |
| E06-11 | Mesma tempestade em vários horizontes | Agrupamento temporal sem contaminação entre treino e teste |
| E06-12 | Lacunas, horário de verão e dias incompletos | Cortes por tempo real, sem assumir número fixo de linhas |
| E06-13 | Valor extremo inserido apenas no futuro | Escalas, imputação e treino anteriores permanecem idênticos |
| E06-14 | Ausência de modelo ou sensor | Indicador de falta, sem transformar chuva ausente em zero |
| E06-15 | Médias de erro recente | Nenhuma resposta indisponível no corte é utilizada |
| E06-16 | Mediana 26 °C, observado 24 °C | Resíduo de treino −2 °C e viés da previsão +2 °C |
| E06-17 | Pesos aprendidos de combinação convexa | Todos não negativos e soma 1 dentro da tolerância |
| E06-18 | Chuva de 0,1 mm e de 0,2 mm | Classes 0 e 1 para o evento estritamente maior que 0,1 mm |
| E06-19 | Treino com uma única classe | Variante bloqueada com motivo legível |
| E06-20 | Calibrador usa as próprias previsões de treino | Protocolo inválido, ajuste impedido |
| E06-21 | 0%, 70% e 100% | Conversão consistente para 0, 0,7 e 1 sem duplicar a escala |
| E06-22 | Modelo de quantidade com evento incompatível | Não calcular média total pela fórmula indevida |
| E06-23 | Previsão sempre seca com baixo MAE geral | Bloqueio se degradar os critérios de chuva |
| E06-24 | Período explorado anteriormente pela etapa 05 | Reservar outro período para confirmação |
| E06-25 | Alteração de parâmetro após abrir o teste final | Exigir nova janela independente |
| E06-26 | Candidato cobre só os melhores dias | Apurar cobertura e impedir ganho por seleção |
| E06-27 | Referência MAE 2,0 e candidato 1,8 | Ganho relativo 10% e absoluto 0,2 na unidade do alvo |
| E06-28 | Erro de referência zero | Ganho relativo indisponível (null), sem divisão por zero |
| E06-29 | Intervalo de diferença cruza zero | Resultado inconclusivo e ativação bloqueada |
| E06-30 | Amostra abaixo do mínimo | Mostrar faltantes e manter a referência |
| E06-31 | Mesma configuração, dados e sementes | Mesmas divisões e previsões dentro da tolerância documentada |
| E06-32 | Atributos de treino e de inferência para o mesmo caso | Paridade de nomes, tipos, valores, unidades e ordem |
| E06-33 | Artefato corrompido ou esquema incompatível | Não carregar, suspender conforme motivo e manter referência |
| E06-34 | Valor negativo de chuva, NaN ou probabilidade acima de 1 | Bloqueio e registro de contingência |
| E06-35 | Duas tarefas concorrentes para a mesma emissão | Uma previsão por chave, sem sobrescrita |
| E06-36 | Operação paralela | Previsão principal original e previsão experimental distinguíveis |
| E06-37 | Versão aprovada só em 6 h para a sede | Não altera 24 h, outro produto ou Aracaçu |
| E06-38 | Ativação sem autorização ou evidências | Rejeição no backend, mesmo se chamada fora da interface |
| E06-39 | Reversão com dados históricos existentes | Referência restaurada e trilha de decisões preservada |
| E06-40 | Três falhas técnicas consecutivas | Suspensão do segmento e continuidade da coleta |
| E06-41 | Retreino ou cancelamento durante a coleta | Coletor e versão ativa não interrompidos |
| E06-42 | Backup e restauração isolada | Manifestos e artefatos íntegros, sem promoção involuntária |
| E06-43 | Interface offline e em celular | Origem, idade e estado visíveis, sem ações de escrita indevidas |
| E06-44 | Regressão das etapas 01 a 05 | Fluxos existentes preservados e falhas anteriores distinguidas |

## 11. Piloto e entrega

1. Gere inventário de viabilidade nos dois pontos. Liste sensores elegíveis, períodos, antecedências, última revisão, casos positivos e negativos, lacunas e meses que já foram explorados. Não escolha períodos pelo desempenho do candidato.
2. Em banco isolado, tente treinar os três produtos com dados reais. Comece por um modelo simples e selecione uma configuração de custo moderado. Meça tempo, pico de memória, volume em disco e latência de inferência. Compare com a referência nos mesmos casos.
3. Confira pelo menos dez linhas de atributos ou todas quando houver menos. Reconstrua manualmente uma correção de temperatura, uma probabilidade e um volume quando disponíveis. Recalcule MAE e Brier sem usar o motor principal. Verifique uma exclusão temporal.
4. Se não houver dados suficientes, não reduza critérios para obter um resultado. Execute o fluxo completo em base sintética separada do registro operacional. Marque saídas como teste e impeça sua ativação. Entregue diagnóstico das pendências reais, sem confundir desempenho simulado com o clima de Buri.
5. Demonstre em ambiente isolado o ciclo de comparação paralela, versão inelegível, ativação autorizada de teste, falha de inferência e reversão. Não aguarde meses para concluir a implantação técnica. Registre como pendente o período prospectivo ainda não transcorrido.
6. Execute lint, checagem de tipos, testes, build, navegador, restauração e regressão. Informe comandos, códigos de saída, versões e evidências. Corrija erros reproduzíveis. Não declare validação integral se houver teste obrigatório pendente.

### Documentos e critérios finais

- [ ] README em português, com instalação, comandos PowerShell e Linux/macOS, inicialização do worker e operação em computador local.
- [ ] docs/ml-dados.md com catálogo de atributos, origens, disponibilidade, cortes e auditoria temporal.
- [ ] docs/ml-metodologia.md com candidatos, seleção, separação cronológica, critérios de promoção, limites e exemplos numéricos.
- [ ] docs/ml-operacao.md com registro, comparação paralela, monitoramento, backup, contingência e reversão.
- [ ] docs/validacao-etapa-06.md com E06-01 a E06-44, status aprovado, falhou ou não executado, piloto e custos medidos.
- [ ] Ficha por modelo real com versão, alvo, abrangência, período, dados, métricas, restrições, próxima revisão e situação de ativação.
- [ ] docs/contrato-etapa-07.md com interface futura para atributos de radar e satélite, exigindo horário de aquisição e disponibilidade, sem integrar essas fontes agora.

Na resposta final, informe o que foi implementado, quais modelos foram realmente treinados, em quais dados, qual foi o ganho ou perda em cada alvo, se existe teste independente concluído e qual previsão permanece ativa. Identifique o que ainda precisa de observações futuras. Não avance para a etapa 07.
