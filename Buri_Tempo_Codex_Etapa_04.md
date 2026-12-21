# Buri Tempo — Etapa 04 de 10
## Integração com estações meteorológicas e pluviômetros

**Instrução ao Codex** — Implemente esta etapa no repositório aberto. Entregue catálogo geográfico, conectores, importação de arquivos, coleta periódica quando autorizada, controle de qualidade, persistência, API, interface e testes. Execute uma carga piloto isolada, confira a origem dos registros e documente o que foi efetivamente validado. Não encerre com uma proposta ou tela estática.

## 1. Objetivo e limites

Ao abrir o Buri Tempo, o usuário deve identificar **onde, quando e por qual instrumento** foram medidos temperatura, precipitação, vento e outras variáveis disponíveis. Para cada valor, mostre a estação, a distância ao ponto escolhido, o intervalo, a última atualização e eventuais limitações. Se não houver medição local, informe a lacuna. Uma medição regional pode aparecer em bloco separado, com o município e a distância.

Entregue respostas verificáveis para estas perguntas:

1. Quais estações têm dados disponíveis na sede de Buri, em Aracaçu e na região?
2. Qual foi a última medição de cada variável e quando o sistema a recebeu?
3. Quanto choveu em cada posto no período selecionado? A série está completa?
4. Quais medições são temporal e fisicamente compatíveis com as previsões arquivadas?
5. Quais registros precisam de revisão antes de uma futura avaliação de desempenho?

Use apenas fontes públicas e gratuitas para o uso pretendido. A etapa 05 medirá acertos e erros. A etapa 06 treinará modelos. Não implemente rankings de acurácia, pesos, correção automática de previsões, aprendizagem de máquina, interpolação espacial, radar ou alertas nesta entrega. Não compre dados nem exija uma estação particular.

## 2. Integração com o projeto existente

1. Leia AGENTS.md, README, estado do Git, migrations, contratos, testes e arquivos Buri_Tempo_Codex_Etapa_01.md a Buri_Tempo_Codex_Etapa_03.md disponíveis. Consulte docs/inventario-fontes.md e docs/contrato-historico.md, quando existirem. Preserve o trabalho do usuário.
2. Execute a suíte anterior e registre o estado inicial. Confira o código real antes de criar novas abstrações. Não substitua o cliente ou o banco atual. Reaproveite o serviço Python, FastAPI, modelos, CLI, PWA, fila, agendador, cotas, logs, backup e exportações existentes. Se algum módulo indispensável faltar, implemente a menor interface compatível e declare a pendência.
3. Faça backup verificável antes da migração. Teste a atualização em cópia isolada. Adote migrações aditivas com Alembic ou ferramenta existente, compatíveis com SQLite em WAL ou PostgreSQL já instalado. Não exija migração de tecnologia.
4. Mantenha separadas as origens prospective_live, reanalysis, stitched_forecast, fixed_lead_forecast e single_run_forecast. Adicione o domínio station_observation, com modos históricos e operacionais próprios. Nunca grave uma medição em forecast_hours nem altere uma publicação passada.
5. Preserve as rotas /forecast/latest, /forecast/as-of, o histórico de publicações e o arquivo da etapa 03. O painel principal deve continuar utilizável mesmo se todas as fontes de estações estiverem indisponíveis.
6. Organize o novo módulo em catálogo, adaptadores, validação, geografia, persistência, coleta, compatibilidade, API e CLI. Mantenha a lógica de cálculo independente da interface.

## 3. Área de interesse e descoberta das estações

| Ponto de previsão | ID estável | Latitude | Longitude |
|---|---|---:|---:|
| Buri • Sede | buri-sede | -23.80000 | -48.58333 |
| Aracaçu | aracacu | -23.71667 | -48.48333 |

Os pontos são referências do projeto. A proximidade de coordenadas cadastrais não comprova a localização atual de um sensor. Inicie o catálogo com os seguintes registros do [SP Águas](https://ph.spaguas.sp.gov.br/Pluviometricos), após reconferir o portal.

| Prefixo | Nome cadastral | Coordenadas de referência |
|---|---|---|
| E5-051 | Buri | 23°48′ S, 48°35′ O |
| E5-005 | Buri (EFS) | 23°48′ S, 48°35′ O |
| E5-074 | Aracacu | 23°43′ S, 48°29′ O |
| E5-022 | Aracacu (EFS) | 23°43′ S, 48°29′ O |

- Cadastre os quatro como candidatos a verificar. Não marque como ativos ou automáticos só por aparecerem no portal. Os pares têm coordenadas coincidentes na precisão publicada. Não some as séries nem presuma continuidade, redundância ou instrumentos distintos sem documentação.
- Pesquise por município e por coordenadas nas redes disponíveis. Inclua todos os registros atribuídos oficialmente a Buri, inclusive fora do raio inicial. Para cada ponto, pesquise também em até 50 km. Permita ampliar para 100 km. São parâmetros configuráveis de descoberta, sem valor de certificação meteorológica.
- Calcule a distância geodésica em WGS84 ou use Haversine com raio médio de 6.371,0088 km. Registre método e precisão. Calcule a diferença de altitude apenas quando as duas altitudes e referências forem conhecidas. Conserve null para desconhecidos. Não apresente distância exatamente zero como prova de que o sensor está no endereço do usuário.
- Distinga localização municipal, proximidade espacial e representatividade meteorológica. Mostre localidade oficial e distância separadamente. Uma estação de outro município permanece regional mesmo que seja a mais próxima. Sem posição confiável, permita consulta documental sem seleção espacial automática.
- Guarde vínculo com a página de origem, código da rede, entidade operadora, nomes originais, município, UF, situação declarada, precisão, data da consulta e evidência. Se houver mudança de local, altitude, instrumento ou código, crie versão temporal. Preserve versões anteriores.
- Quando duas redes divulgarem a mesma medição, registre a relação entre origem e republicação. Use código do operador, metadados e documentação. Sem prova, marque duplicidade potencial e mantenha as séries separadas.

## 4. Fontes e meios de acesso

Verifique os termos vigentes diretamente nas fontes na data da implementação. Documente acesso, licença ou restrição de redistribuição, atribuição e frequência autorizada. Dado visível em página pública não garante API aberta. Priorize um caminho funcional por fonte. Não deixe botões que apenas simulem integração.

| Prioridade | Fonte oficial | Entrega |
|---|---|---|
| 1 | [SP Águas — postos pluviométricos](https://ph.spaguas.sp.gov.br/Pluviometricos) | Inventário dos quatro códigos, período consultável, unidade, resolução, situação e importação do formato público disponível |
| 2 | [INMET — históricos anuais](https://portal.inmet.gov.br/dadoshistoricos/) e [mapa de estações](https://mapas.inmet.gov.br/) | Inventário regional e adaptador de históricos anuais ZIP/CSV. Avaliar acesso permitido a dados recentes separadamente |
| 3 | [Cemaden — Mapa Interativo](https://mapainterativo.cemaden.gov.br/) e [orientações](https://www2.cemaden.gov.br/contato-cemaden/) | Pesquisar pluviômetros e importar arquivo oficial disponibilizado. Confirmar UTC, intervalos e significado de cada leitura |
| 4 | [ANA — HidroWeb](https://www.snirh.gov.br/hidroweb/) e [orientações de acesso à API](https://www.snirh.gov.br/hidroweb/acesso-api) | Levantar séries pluviométricas e importar arquivo público compatível. Ativar serviço autenticado somente quando houver autorização gratuita válida |

Investigue CIIAGRO e outras redes oficiais estaduais como complemento, sem criar dependência obrigatória de fonte sem formato ou licença verificável. Não inclua estações particulares apenas porque exibem dados em uma página.

### 4.1 Contrato de cada adaptador

Implemente descoberta, inspeção de formato, leitura de amostra, normalização e relatório de cobertura. Só implemente download recorrente se o acesso autorizado e seu contrato puderem ser confirmados. Exponha capacidades como catalog, file_import, historical_download e live_poll separadamente.

- Para cada fonte, registre situação por capacidade: validada com dados reais, implementada com amostra de teste, somente catálogo, indisponível, requer ação externa ou não suportada. Diferencie disponibilidade técnica da situação operacional da estação.
- O portal da ANA orienta solicitar acesso à API. Não envie e-mails, cadastre o usuário, aceite termos em seu nome ou contorne autenticação, CAPTCHA, formulário ou limitação. Se faltarem credenciais, ofereça importação legítima de arquivo e explique a limitação.
- Quando uma fonte exigir solicitação por formulário, informe como obter o arquivo, como selecioná-lo no aplicativo e quais campos conferir. Não colete dados pessoais do solicitante nos logs ou na exportação.
- Não invente endpoints, códigos de estações, frequência, fechamento diário ou unidades. Se não houver amostra real para um leiaute, forneça mapeamento assistido e identifique o adaptador como pendente de validação. Não afirme integração automática.
- Preserve páginas oficiais como ponto de partida. Se o endereço ou formato mudar, registre o novo endereço confirmado e data. Uma alteração de esquema deve suspender apenas a leitura afetada.

### 4.2 Cuidados específicos

**INMET.** Obtenha o link anual pelo portal oficial. Antes de abrir um arquivo, confira status, assinatura, tamanho e integridade. Uma página HTML ou texto de erro com nome .zip deve ser rejeitada. Leia metadados e cabeçalhos do CSV, sem depender exclusivamente do nome do arquivo ou de contagem fixa de linhas. Distinga temperatura instantânea, máxima e mínima da hora, vento médio e rajada, pressão local e nível do mar. Preserve os códigos de ausência definidos no leiaute. Selecione arquivos regionais pelos metadados e reutilize o pacote anual em consultas subsequentes.

**SP Águas.** Verifique se os dados são diários, mensais ou subdiários e como o dia é rotulado. Preserve eventual dia pluviométrico com horário de fechamento próprio. Diferencie traço de precipitação, falha e zero conforme legenda oficial. Em planilha mensal com colunas de dias, respeite a duração real do mês e não trate totais como leituras diárias.

**Cemaden.** O portal informa uso de UTC. Confirme o contrato do arquivo obtido antes da conversão. Não assuma que ausência de linha significa ausência de chuva. Identifique se o equipamento envia em frequência variável, se a precipitação é incremental, acumulada desde um marco ou calculada em janela móvel. Não some janelas sobrepostas.

**ANA.** Preserve código como texto, inclusive zeros à esquerda, tipo de estação, nível de consistência e situação da leitura. Mantenha dados brutos e consistidos como versões rastreáveis. Não some séries paralelas ou níveis de consistência. Diferencie chuva, cota de rio e vazão. Use apenas variáveis meteorológicas compatíveis nesta etapa.

## 5. Importação assistida e coleta automática

Implemente o fluxo completo pela CLI e pela interface local:

1. Escolher fonte e arquivo, ou uma consulta pública autorizada. Mostrar nome, tamanho, origem, hash, tipo detectado e versão do adaptador. Não aceitar caminhos arbitrários do servidor ou URLs externas enviadas pelo navegador.
2. Detectar UTF-8 com ou sem BOM e, quando aplicável, Latin-1 ou Windows-1252, separador, decimal, cabeçalhos e metadados. Dar preferência ao contrato oficial. Datas ambíguas, unidades, fuso e códigos de ausência não documentados exigem confirmação no mapeamento.
3. Mostrar prévia original e normalizada de pelo menos cinco linhas quando existirem. Exibir estação, variável, unidade, janela, fuso, totais, falhas e duplicatas. Persistir o mapeamento por versão de leiaute. Não reutilizá-lo automaticamente se mudar a assinatura das colunas.
4. Permitir simulação sem gravar medições. Confirmar importação por lote. Em situações incertas, admitir arquivamento bruto com quarentena e motivo claro. Não publicar valores interpretados sem base.
5. Processar em blocos com progresso, pausa, cancelamento e retomada. Aceitar lotes parcialmente válidos, contabilizando rejeições e apontando arquivo, linha e campo. Não descartar o restante por causa de um campo incorreto.
6. Reutilizar deduplicação por SHA-256 do corpo e chave lógica por medição. Repetir um arquivo idêntico não duplica dados. Uma correção do provedor gera revisão preservando o conteúdo anterior.
7. Validar arquivos compactados com limites configuráveis de bytes de entrada, total descompactado, quantidade de membros e expansão. Usar leitura em fluxo, bloquear caminhos absolutos, travessia de diretórios, links e arquivos executáveis. Não executar macros, fórmulas ou conteúdo incorporado.
8. Para acesso automático autorizado, usar fila persistente com janela incremental, margem de sobreposição documentada para correções, controle por provedor, timeout, espera progressiva e Retry-After. Não consultar pacotes anuais a cada hora. Usar ETag ou Last-Modified quando disponíveis. Se não houver atualização autorizada, indicar “Importação manual”.
9. O processo de estações deve funcionar com o navegador fechado e compartilhar os mecanismos de trava e agendamento da etapa 02. Manter prioridade do coletor de previsões, respeitar cotas separadas de cada provedor e não bloquear a API durante download ou processamento. Não instalar persistência no sistema sem autorização.

## 6. Persistência e proveniência

Adapte o desenho às convenções existentes. Use chaves estáveis, índices por estação, variável, intervalo e disponibilidade, restrições de integridade e transações curtas. Preserve identificadores externos como texto. Reutilize armazenamento de corpos compactados e metadados de tarefas.

| Entidade sugerida | Responsabilidade |
|---|---|
| station_sources | Rede, operador, URL, termos, capacidades, política de acesso, adaptador e data de verificação |
| stations | ID interno, rede, código externo, nome, município e situação oficial |
| station_versions | Coordenadas, precisão, altitude, referência, início e fim de vigência e evidência da mudança |
| station_sensors | Variável, instrumento, altura, unidade, tipo de medição, frequência, resolução, fuso, regra temporal e versão |
| station_links | Relações entre redes, republicações, possíveis equivalências e evidências |
| station_imports | Origem, modo, arquivo ou consulta, hash, configuração, mapeamento, versão, tempos, progresso e contagens |
| observations | Identidade do sensor e estação na data, variável, instante ou intervalo, agregação, referência ao registro original |
| observation_revisions | Valor original, unidade, valor normalizado, fonte, consistência, publicação conhecida, recebimento, disponibilização local e revisão |
| observation_flags | Regra, versão, gravidade, evidência, estado, justificativa e data de revisão |
| point_station_links | Ponto, versão da estação, distância, diferença de altitude, tipo de vínculo e validade |
| observation_coverage | Janela, variável, esperados quando calculáveis, válidos, lacunas, revisões e cobertura |

Identidade mínima: rede de origem, código, versão da estação, sensor ou série, variável, tipo de agregação, início e fim do intervalo ou instante. Para identidade com campos nulos, use chave canônica não nula ou índices parciais. Preserve séries independentes do mesmo posto. Registre cada arquivo e linha de proveniência mesmo se o valor já existir. Separe linhas repetidas, revisões e conflitos sem origem resolvida.

Nunca sobrescreva uma leitura anterior. Uma revisão recebida hoje sobre chuva de ontem não estava disponível ontem. Se o dado revisado vier vazio, não apague silenciosamente um valor válido. Registre invalidações explícitas da fonte. Faça a seleção de revisão por regra documentada e permita reconstruir a versão válida em determinada data.

## 7. Regras meteorológicas e controle de qualidade

### Tempo

- Preserve a data textual original, fuso, convenção de início ou fim de intervalo, hora de publicação da fonte quando conhecida, hora de recebimento e disponibilização local. Use UTC na API e America/Sao_Paulo na tela. Não converta duas vezes horários já em UTC.
- Diferencie instante, média, máximo, mínimo, soma incremental, contador acumulado, janela móvel e total diário. Para instantâneo use início igual ao fim. Para intervalo use convenção explícita, por exemplo (início, fim]. Uma chuva encerrada à meia-noite pertence ao período anterior quando essa for a convenção da série.
- Trate dias civis com 23 ou 25 horas segundo a base IANA. Horário local ambíguo ou inexistente exige evidência adicional ou quarentena. Só interprete 24:00 como fim do dia se o leiaute o permitir.
- Se houver apenas data sem horário de fechamento confirmado, conserve o rótulo e a resolução originais. Não atribua 00h ou 07h por conveniência. Não distribua um total diário pelas 24 horas.

### Variáveis e unidades

| Variável | Unidade de trabalho | Regra |
|---|---|---|
| Temperatura e ponto de orvalho | °C | Comparar grandezas e alturas compatíveis. Separar extremos de instantâneos |
| Umidade relativa | % | Aceitar 0 a 100 inclusive e preservar zero |
| Chuva | mm por intervalo | Manter intervalo, resolução e significado do acumulado |
| Vento e rajada | km/h | m/s × 3,6. Preservar altura e período de média ou máximo |
| Direção | graus | Tratar circularidade e códigos de calmaria. Não calcular média aritmética de ângulos |
| Pressão | hPa | Pa ÷ 100. Nunca confundir pressão da estação e reduzida ao nível do mar |
| Radiação | W/m² ou energia original | Para energia em kJ/m², multiplicar por 1.000 e dividir pelos segundos do intervalo apenas se a duração for conhecida e compatível |

Mantenha o valor e a unidade originais. Trate sentinelas segundo cada contrato. Não transforme traço, ausência, falha ou texto em zero. Não apresente CAPE, sensação térmica ou probabilidade de chuva como medição instrumental sem indicação específica de origem e método.

### Chuva e agregação

- Some apenas incrementos de intervalos contíguos, sem sobreposição, do mesmo instrumento e versão compatível. Seis incrementos completos de dez minutos podem gerar uma hora. Cinco de seis geram subtotal parcial, com lacuna identificada.
- Para contador crescente, calcule a diferença entre leituras consecutivas válidas somente se a semântica for confirmada. Exemplo: 12,4 → 12,9 mm corresponde a 0,5 mm no intervalo. Se cair para 0,2, sinalize reinício ou correção. Não compute chuva negativa nem presuma 0,2 mm sem evidência.
- Um intervalo de duas horas com uma diferença de contador pode informar o total das duas horas se comprovadamente contínuo, mas não o total de cada uma. Não some acumulados móveis sucessivos. Não some precipitação de postos distintos como chuva municipal.
- Para grades regulares, conte intervalos válidos únicos e esperados. Para frequência variável, calcule cobertura pela união dos intervalos documentados, ou apresente “Cobertura indeterminada”. Não penalize como lacuna uma mudança prevista de frequência nem presuma cobertura total.
- Produza resumos de 1 h, 6 h, 24 h móveis e dia civil quando suportados. Exiba início, fim, última leitura e cobertura. Diferencie “últimas 24 horas” de “hoje”. Sem fechamento ou cobertura suficientes, indicar subtotal ou indisponível.

### Qualidade e elegibilidade

Classifique como válido, suspeito, inválido, ausente ou pendente de interpretação. Guarde status original do provedor em campo separado. Sinalize horário futuro fora da tolerância documentada, duplicidade conflitante, falha de unidade, sensor constante por intervalo incomum, salto de contador e inconsistências entre mínimo e máximo. Não rejeite automaticamente tempestades ou máximas raras por divergirem de outra estação. Não use a previsão como critério para descartar uma observação.

Uma longa sequência sem chuva pode ser real. Não aplique regra genérica de sensor travado a zeros de precipitação. Documente regras por variável, versão, limiar e justificativa. Revisão manual deve preservar o bruto e registrar decisão e motivo. Por padrão exclua inválidos, suspeitos e pendentes dos conjuntos elegíveis para a etapa 05. Mostre-os na auditoria.

## 8. Vínculo com previsões e preparação da etapa 05

Implemente uma consulta de compatibilidade reproduzível, sem calcular desempenho. O resultado deve permitir inspecionar lado a lado uma previsão arquivada e uma observação, com IDs, versões, coordenadas, unidades, tipo de agregação, janela, qualidade, origem e motivo de aceitação ou exclusão.

1. Escolha explicitamente ponto, estação, sensor, modelo, variável, intervalo e antecedência quando aplicável. Não troque de estação automaticamente no meio da série. Mostre a distância entre estação e ponto solicitado e, se disponível, a distância até a célula do modelo.
2. Valide dimensão física, altura, unidade, janela, fuso e agregação. Compare chuva horária apenas com incrementos compatíveis e completos. Para total diário com fechamento conhecido, agregue previsões sobre o mesmo intervalo usando uma única edição ou política de antecedência documentada. Não misture previsões posteriores ao início do evento com anteriores.
3. Separe compatibilidade temporal, espacial e instrumental. Uma estação regional pode ser referência regional, sem comprovar acerto na sede. Se não houver correspondência espacial defensável, indique “Apenas contexto regional”. Distância pequena por si só não comprova representatividade.
4. Para observações consultadas com corte histórico, selecione apenas revisões disponíveis localmente até aquele instante. Para validação retrospectiva posterior, permita usar uma revisão consolidada posterior, identificando-a como resultado observado após o evento. Não deixe essa revisão entrar como informação disponível antes da previsão.
5. Mantenha reanálise e arquivo contínuo identificados como séries de grade. Não use reanálise como instrumento. Não equipare inicialização de rodada a publicação comprovada. Preserve as limitações da etapa 03.
6. Exporte uma matriz com eligible, reason_codes, tipo de comparação e evidências. Exemplos de motivo: intervalo incompleto, horário desconhecido, altura incompatível, pressão de natureza distinta, estação regional, revisão futura, duplicidade potencial ou previsão tardia. Diferencie “sem evidência suficiente” de “valor medido igual a zero”.
7. Não calcule MAE, Brier, taxa de acerto ou classificação de modelos nesta etapa. Deixe o conjunto verificável para a etapa 05.

## 9. API, CLI e interface

### API local

Use o prefixo /api/v1, controle de acesso local e paginação existentes. Operações GET consultam o banco sem disparar downloads. Proteja escritas contra ações entre origens, valide tipos, intervalos e tamanhos e impeça acesso arbitrário ao sistema de arquivos. Exemplos de rotas a implementar ou adaptar:

| Método e caminho | Resultado |
|---|---|
| GET /stations/sources | Capacidades, termos, situação de acesso e última execução de cada rede |
| GET /stations | Filtro por ponto, raio, município, rede, variável e cobertura |
| GET /stations/{id} | Dados cadastrais, versões, sensores e vínculos |
| POST /station-imports/preview | Inspeção de arquivo ou plano de consulta autorizado, sem publicar medições |
| POST /station-imports | Confirmação idempotente de prévia válida e retorno de ID |
| GET /station-imports/{id} | Progresso, contagens, problemas e detalhes de origem |
| GET /observations/latest | Último registro recebido e última leitura válida por sensor, com idades distintas |
| GET /observations | Série paginada, filtros por intervalo, revisão, qualidade e instante de corte |
| GET /observations/coverage | Cobertura, intervalos sem dado e limitações |
| GET /observations/summary | Resumos móveis e civis com completude |
| GET /observations/compatibility | Pares auditáveis e motivos de inelegibilidade |
| GET /observations/export | CSV e JSON versionados, respeitando direitos de redistribuição |

No CSV, proteja campos textuais contra execução de fórmulas e preserve códigos com zeros na origem. No JSON, null representa ausência. Exportar proveniência, unidade, intervalo, revisão e qualidade. Não incluir e-mails, credenciais, URLs assinadas ou diretórios internos.

### CLI

Disponibilize comandos equivalentes aos exemplos abaixo. Ajuste nomes e caminhos ao repositório. Documente uso com PowerShell e Linux/macOS. Para o piloto use banco isolado e substitua IDs pelos obtidos nas consultas. A simulação deve ser claramente separada da execução.

```powershell
python -m buri_tempo stations sources
python -m buri_tempo stations discover --point buri-sede --radius-km 50
python -m buri_tempo stations discover --point aracacu --radius-km 50
python -m buri_tempo stations inspect --source inmet --file "dados/ano.zip"
python -m buri_tempo stations import --source inmet --file "dados/ano.zip" --dry-run
python -m buri_tempo stations import --source inmet --file "dados/ano.zip" --station CODIGO
python -m buri_tempo stations sync --source REDE --once
python -m buri_tempo stations coverage --station ID --from 2026-06-01 --to 2026-06-30
python -m buri_tempo stations doctor
```

O comando sync deve informar “Acesso automático indisponível” quando a rede for manual. Não substituir a fonte por dados sintéticos ou por previsão. Inclua exemplos de como executar o worker, retomar, exportar e verificar o último sucesso.

### PWA em português

- **Resumo da previsão** — bloco “Medições” separado do horário previsto. Informe posto, município, distância, horário de medição e atualização. Não rotule o dado como “agora” quando houver atraso ou frequência desconhecida. Se só existir histórico, mostre “Último registro histórico”.
- **Estações** — lista ordenável por distância, rede, variável e última medição. Ofereça filtros por sede e Aracaçu. Para localização visual, use mapa gratuito compatível com os termos ou diagrama geográfico local simples com escala e norte. Sempre fornecer a lista acessível, mesmo offline.
- **Detalhes** — séries por instrumento, gráfico e tabela, acumulados de chuva, intervalos, lacunas, versões de local, origem e qualidade. Não ligar pontos sobre falhas. Não unir em uma única curva séries de postos distintos.
- **Importação e fontes** — prévia, mapeamento, confirmação, fila, contagens, capacidade automática ou manual, último sucesso e ação recomendada em caso de erro.
- **Conferência** — seleção de uma janela, visualização de previsão e medição compatíveis e explicação em linguagem comum quando o vínculo não for possível.
- **Acessibilidade** — teclado, foco, toque, contraste, zoom de 200%, legendas textuais e validação em 390 e 1440 px. Sem rede, sinalize dados salvos e sua data, sem fingir atualização ou confirmação de tarefa.

## 10. Piloto real e evidências

Execute em ambiente isolado, sem alterar o histórico normal da aplicação.

1. Confira os quatro códigos de SP Águas e registre, para cada um, o que efetivamente foi encontrado. Pesquise ambas as localidades nas quatro redes. Documente endereço oficial, data, filtros, último registro verificável e eventuais barreiras.
2. Priorize uma amostra local de chuva e uma amostra multivariável regional do INMET. Quando possível, selecione intervalo que coincida com o piloto da etapa 03, de 1 a 2 de junho de 2026 UTC, incluindo bordas de fechamento. Se indisponível, escolha período completo verificável e registre o motivo. Não invente valores para obter coincidência.
3. Se uma fonte falhar, tente outras fontes oficiais autorizadas e arquivos existentes. Caso um download retorne HTML ou texto de erro, preserve diagnóstico sanitizado e não o trate como série vazia. Não baixe vários pacotes nacionais sem necessidade. Se a fonte exigir ação externa, siga com os módulos independentes.
4. Confira manualmente no original pelo menos um registro de cada variável piloto e recalcule um acumulado completo, quando disponível. Registre estação, código, data original, conversão UTC/local, janela e valores. Mostre uma lacuna real se houver. Não inclua dados pessoais ou arquivos cuja redistribuição não esteja confirmada.
5. Repita a importação, comprove que não duplicou medições e teste uma revisão em amostra controlada. Execute o coletor operacional em paralelo com o piloto, em ambiente de testes, e confira que não houve alteração de publicações anteriores.
6. Verifique o vínculo com uma previsão existente. Se a janela, estação ou grandeza for incompatível, demonstre a exclusão correta. Nunca force uma comparação para satisfazer o piloto.
7. Restaure um backup em base separada. Confira totais, hash de uma amostra, revisões, cobertura e integridade das etapas anteriores. Não reative filas restauradas automaticamente.
8. Se nenhuma série real puder ser obtida, classifique o piloto como pendente. Entregue testes automatizados com amostras sintéticas identificadas, registre tentativas e indique o formato necessário para concluir a validação. Nunca apresente um conector simulado como fonte operacional.

## 11. Testes obrigatórios

Use banco temporário real, relógio injetável e respostas locais determinísticas. Mantenha testes ao vivo separados e registre seus resultados. Para cada código abaixo, informe no relatório o teste correspondente, resultado e evidência.

| ID | Cenário | Critério |
|---|---|---|
| E04-01 | Migração com dados das etapas 02 e 03 | Publicações e séries anteriores preservadas |
| E04-02 | Quatro registros SP Águas em duas posições | Quatro identidades candidatas, sem soma ou fusão automática |
| E04-03 | Estação próxima em outro município | Identificada como regional com distância correta |
| E04-04 | Coordenadas ou altitude ausentes | Sem inventar distância ou desnível zero |
| E04-05 | Mudança de local ou sensor | Registros históricos vinculados à versão correta |
| E04-06 | Código com zeros à esquerda e republicação | Código intacto e duplicidade potencial sinalizada |
| E04-07 | ZIP válido, arquivo corrompido e HTML disfarçado | Só o pacote válido entra no processamento |
| E04-08 | Caminho indevido ou expansão excessiva em ZIP | Rejeição segura sem escrita fora do destino |
| E04-09 | CSV com BOM, Latin-1, vírgula decimal e cabeçalho variável | Valores e metadados preservados ou prévia bloqueada por ambiguidade |
| E04-10 | Código sentinela, traço, zero e vazio | Quatro situações distinguíveis segundo o leiaute |
| E04-11 | Arquivo idêntico importado duas vezes | Contagem de observações inalterada |
| E04-12 | Mesma medição corrigida posteriormente | Revisão preservada e corte anterior recupera valor original |
| E04-13 | Leitura de 15h UTC em 01/06/2026 | Exibida às 12h em Buri sem dupla conversão |
| E04-14 | Hora local ambígua ou inexistente | Resolução com evidência ou quarentena |
| E04-15 | Intervalo que termina às 00h local | Chuva atribuída ao período anterior e temperatura instantânea ao novo dia |
| E04-16 | Seis intervalos de dez minutos com 0,2 mm cada | Total de 1,2 mm em uma hora completa |
| E04-17 | Apenas cinco desses intervalos | Subtotal de 1,0 mm, cobertura de 83,33% e hora incompleta |
| E04-18 | Contador 12,4 → 12,9 → 0,2 mm | Incremento de 0,5 mm e reinício sinalizado |
| E04-19 | Dois acumulados móveis sobrepostos | Nenhuma soma duplicada |
| E04-20 | Total diário sem fechamento confirmado | Sem distribuição horária ou vínculo automático |
| E04-21 | Frequência irregular sem regra de cobertura | Cobertura indeterminada, sem inferir seca |
| E04-22 | Vento de 5 m/s e energia de 360 kJ/m² em uma hora | 18 km/h e 100 W/m², originais preservados |
| E04-23 | Pressão local versus pressão ao nível do mar | Comparação indevida bloqueada |
| E04-24 | Faixa longa de chuva zero e evento extremo | Sem rejeição automática por constância ou divergência do modelo |
| E04-25 | Registro inválido após leitura válida | Mostrar última leitura recebida e última válida separadamente |
| E04-26 | Fonte por formulário ou sem credenciais | Sem automação indevida, importação manual disponível |
| E04-27 | 429, timeout e mudança de esquema | Respeito à pausa e isolamento da falha |
| E04-28 | Interrupção e retomada em lote | Só blocos pendentes processados |
| E04-29 | Coleta de previsão simultânea | Sem bloqueio prolongado ou perda de ciclo |
| E04-30 | Revisão hoje para uma leitura de ontem | Não aparece como conhecida ontem |
| E04-31 | Série regional e previsão de Buri | Qualificação espacial preservada sem alegação de acerto local |
| E04-32 | Chuva prevista após o início da janela | Fora da comparação antecipada completa |
| E04-33 | Dados de grade e observações com mesma validade | Origens distintas na API, tela e exportação |
| E04-34 | Navegação offline, teclado e celular | Última atualização visível sem falsa solicitação de coleta |
| E04-35 | Backup e restauração isolada | Proveniência, revisões, vínculos e dados anteriores íntegros |
| E04-36 | Suítes das etapas 01 a 03 | Ausência de regressões introduzidas nesta etapa |

## 12. Documentação e critérios de conclusão

Entregue os arquivos a seguir ou equivalentes integrados à documentação atual:

- README.md atualizado com instalação, migração, escolha do banco piloto, importação, coleta e operação em Windows PowerShell e Linux/macOS.
- docs/estacoes-fontes.md com matriz de redes, termos, acesso, estações, cobertura verificada, evidências e pendências.
- docs/estacoes-importacao.md com formatos suportados, mapeamentos, códigos de ausência, erros comuns, exemplos de comandos e restrições.
- docs/estacoes-qualidade.md com convenções de horário, unidades, acumulados, revisões, cobertura e regras de elegibilidade.
- docs/contrato-etapa-05.md com esquema dos pares, motivos de exclusão e exemplos elegível e inelegível. Identifique exemplos sintéticos.
- docs/validacao-etapa-04.md com E04-01 a E04-36, comandos, versões, códigos de saída, tamanho da base piloto, registros aceitos e rejeitados, capturas de tela quando disponíveis e resultados reais separados dos simulados.

### Antes de encerrar

- [ ] Migração e restauração testadas sem modificar os dados anteriores.
- [ ] Catálogo pesquisável nos dois pontos, com fontes e situação comprováveis.
- [ ] Pelo menos um fluxo completo de dados reais conferido ou pendência de validação declarada.
- [ ] Importação idempotente, qualidade, cobertura e revisão verificadas.
- [ ] Automação restrita às fontes confirmadas, com alternativa manual documentada.
- [ ] API, PWA, CLI, exportação e vínculo temporal e espacial funcionando.
- [ ] Lint, tipos, testes, build, verificação de navegador e regressão executados quando disponíveis.

Corrija falhas reproduzíveis. Na resposta final, identifique o que foi implementado, quais postos forneceram dados reais, datas disponíveis, quais fontes estão automatizadas, quais dependem de intervenção e como executar uma nova importação. Diferencie aprovado, falhou e não executado. Se uma dependência externa impedir a validação, descreva o bloqueio sem afirmar conclusão integral. Não avance para a etapa 05.
