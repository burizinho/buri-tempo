# Buri Tempo — Etapa 10 de 10
## Auditoria final, correções, conclusão das pendências e preparação para uso contínuo

**Instrução ao Codex** — Trabalhe no repositório aberto. Examine as nove etapas, identifique o que existe de fato, implemente as funcionalidades obrigatórias ausentes, corrija erros, execute os testes e entregue uma versão integrada, instalável, verificável e recuperável. A auditoria termina com código e evidências. Não encerre depois de listar problemas.

**Como começar** — Leia as seções 1 a 12 e depois use o Anexo A como inventário verificável. Este arquivo inclui os 356 cenários anteriores e 60 cenários novos. Os 416 identificadores representam obrigações de verificação. Nenhum está automaticamente aprovado. Os anexos são dados de auditoria, não autorização para alterar a instalação de uso diário.

## 1. Definição de pronto

O usuário deve conseguir instalar o Buri Tempo em um computador Windows, consultar Buri e Aracaçu, coletar dados com o navegador fechado, recuperar o histórico, entender as limitações dos resultados e restaurar a instalação em caso de falha. A aplicação deve permanecer útil se um provedor, o radar, a IA, o push ou o módulo climático estiverem indisponíveis.

A entrega deve responder de maneira comprovável:

1. O que funciona com dados reais e o que depende de amostras simuladas?
2. Quais erros foram reproduzidos e corrigidos? Quais funcionalidades passaram a existir?
3. A atualização preserva os dados de quem já usa o projeto?
4. Qual é o consumo medido de recursos e o risco de interromper a coleta?
5. É possível instalar, atualizar, restaurar e reverter sem perder o histórico?
6. Qual é a situação de cada módulo e qual parte pode ser usada hoje?

Conserve as premissas do projeto: dados públicos e gratuitos para o uso previsto, operação local, português brasileiro, CPU sem GPU obrigatória e computador de referência com 16 GB de RAM. Não introduza serviços pagos, tokens comerciais, rastreamento, contas obrigatórias ou dependência de nuvem para as funções básicas.

## 2. Limites e proteção dos dados existentes

- Leia AGENTS.md aplicáveis, README, documentação, instruções anteriores, manifests e configurações. Confira especialmente docs/contrato-etapa-10.md. Se algum documento não existir, use o Anexo A e o comportamento comprovado para prosseguir. Identifique a lacuna sem fingir que leu o arquivo.
- Localize a raiz e a versão corretas. Registre branch, commit de origem, estado do Git, arquivos não rastreados relevantes e versões de ferramentas. Preserve mudanças do usuário. Não use reset destrutivo, limpeza indiscriminada, recriação do banco ou substituição total do projeto.
- Diferencie ambiente de desenvolvimento, cópia de auditoria e instalação de uso diário. Antes de escrever, confirme caminhos efetivos do banco, cache, arquivos compactados, chaves, modelos e filas. Se os caminhos de teste coincidirem com os reais, interrompa a operação de risco e crie isolamento.
- Teste migrações em cópia consistente. Para SQLite em WAL, use o mecanismo de backup do banco. Para PostgreSQL, use ferramentas compatíveis. Não copie apenas o arquivo principal em uso.
- Na cópia, desative transportes externos, agendamentos reais, promoção de modelos e reenvio de mensagens. Remova ou substitua inscrições reais por destinos de teste. Preserve revogações. Nunca inclua chaves, endpoints privados ou dados pessoais nos artefatos entregues.
- Não publique externamente, envie notificações reais, abra portas, altere firewall ou instale serviços persistentes no computador do usuário. Prepare scripts e valide em ambiente isolado. Não altere a previsão principal nem promova um modelo com base no piloto.
- Se não houver código no diretório inicial, examine as raízes autorizadas e os arquivos do projeto antes de concluir que está ausente. Sem o repositório efetivo, não declare auditoria realizada. Produza os instrumentos e testes independentes possíveis e informe o vínculo ausente. Não crie um projeto paralelo para simular conclusão.

## 3. Matriz obrigatória de rastreabilidade

Crie docs/auditoria/matriz.csv e uma versão legível em Markdown ou HTML. Extraia os identificadores das tabelas da seção 10 e do Anexo A. Na primeira etapa os códigos são T01 a T22. Preserve-os. Não os transforme silenciosamente em E01-XX.

| Etapa | Escopo | Identificadores | Quantidade |
|---|---|---|---:|
| 01 | PWA e modelos meteorológicos | T01–T22 | 22 |
| 02 | Coleta contínua e persistência | E02-01–E02-28 | 28 |
| 03 | Arquivo histórico | E03-01–E03-30 | 30 |
| 04 | Estações e pluviômetros | E04-01–E04-36 | 36 |
| 05 | Avaliação dos modelos | E05-01–E05-40 | 40 |
| 06 | Inteligência artificial local | E06-01–E06-44 | 44 |
| 07 | Radar, satélite e projeções | E07-01–E07-48 | 48 |
| 08 | Central de avisos e Web Push | E08-01–E08-52 | 52 |
| 09 | Tendências climáticas | E09-01–E09-56 | 56 |
| 10 | Integração e prontidão operacional | E10-01–E10-60 | 60 |
| **Total** | **Verificações** | **IDs únicos** | **416** |

Cada linha deve conter ID, requisito, módulo, código ou rota correspondente, teste executável ou procedimento manual, ambiente, estado inicial, defeito, prioridade, correção, estado final, tipo de evidência, comando, data, referência ao resultado e pendência. Use campos vazios apenas quando forem realmente irrelevantes.

**Estados permitidos:** APROVADO, FALHOU, BLOQUEADO e NÃO EXECUTADO. Registre separadamente o tipo de evidência: teste determinístico, integração local, dado real, navegador, aparelho físico ou inspeção manual. Um teste com simulação pode aprovar a lógica simulada. Ele não comprova uma entrega a aparelho real ou a disponibilidade atual de um provedor.

Implemente um validador da matriz que exija 416 IDs únicos, sem omissões, duplicações ou aprovações sem evidência. Exiba contagens por etapa e por estado. A soma precisa fechar em 416. Não conte várias execuções do mesmo caso como cenários novos. Mantenha testes adicionais de regressão em lista separada. Se encontrar versões posteriores dos roteiros, documente diferenças e preserve os casos adicionais sem apagar o inventário deste documento.

Quando um cenário como “rodar as suítes anteriores” se repetir, vincule evidências da execução consolidada correspondente. Não crie testes recursivos. Se um critério anterior estiver tecnicamente incorreto ou ambíguo, reproduza o caso, registre a divergência e justifique o critério corrigido. Não altere a expectativa apenas para deixar o teste verde.

## 4. Levantamento, prioridades e ciclo de correção

### 4.1 Antes das alterações

1. Identifique serviços, dependências, arquivos de configuração, ambientes virtuais, lockfiles, migrations, portas, tarefas e rotas. Desenhe em docs/auditoria/arquitetura.md o percurso real desde a fonte até a tela e o arquivo exportado.
2. Execute a instalação reproduzível em diretório limpo e a suíte disponível. Registre comandos, versões, duração, códigos de saída, falhas de inicialização, testes ignorados e cobertura se disponível.
3. Verifique telas, rotas e ações de ponta a ponta. Procure botões sem efeito, exemplos fixos em produção, credenciais de demonstração, TODO, FIXME, NotImplemented, retornos vazios, tratamento de erro que sempre indica sucesso e funções mencionadas no README sem implementação. Confirme o problema antes de editar.
4. Meça o desempenho inicial usando o mesmo banco de teste, conjunto de dados, hardware e condições que serão usados no final.
5. Registre os problemas em docs/auditoria/achados.md. Para cada um, inclua impacto para o usuário, passos mínimos de reprodução, esperado, obtido, causa identificada, arquivos alterados, teste de regressão e evidência posterior.

### 4.2 Ordem de trabalho

| Prioridade | Critério | Providência |
|---|---|---|
| P0 | Perda ou corrupção de dados, exposição de segredos, mensagem indevida, alerta falso grave, vazamento de dados futuros em resultado operacional | Conter o efeito, preservar evidências, corrigir e retestar antes de liberar a função |
| P1 | Instalação ou coleta inviável, erro de unidade, fuso, ponto, histórico, procedência ou contingência | Corrigir antes de aprovar o fluxo afetado |
| P2 | Funcionalidade obrigatória incompleta, lentidão reproduzível, problema de acessibilidade ou exportação | Implementar e verificar nesta etapa |
| P3 | Polimento visual, redação, documentação e consistência | Corrigir após estabilizar os fluxos principais |

Para cada defeito reproduzível, crie primeiro um teste que mostre a falha quando isso for possível. Aplique a menor correção completa, rode o teste, a suíte do módulo e as integrações afetadas. Não reduza a qualidade dos dados, silencie exceções ou exclua verificações para aumentar o índice de aprovação.

Uma etapa ausente exige implementação das funções obrigatórias identificadas, respeitando as dependências. Se a única lacuna for uma fonte externa indisponível, entregue os fluxos alternativos permitidos, o diagnóstico e o teste repetível. Não prometa que um cadastro de posto garante telemetria nem considere uma tela com dados de demonstração suficiente.

## 5. Revisão funcional por etapa

### 01 — PWA e previsão

- Confirmar as coordenadas da sede (−23,80000, −48,58333) e Aracaçu (−23,71667, −48,48333). Testar mudança rápida de ponto, horários e dias, cache isolado, atualização e recuperação offline.
- Comparar ECMWF IFS, GFS, ICON e GEM separadamente. Manter auto apenas como fonte de probabilidade. Conferir as 168 horas quando disponíveis, a transição da meia-noite, os extremos parciais, a direção circular e a mediana dos acumulados.
- Garantir que atualização de uma aba não multiplique consultas externas quando o backend estiver ativo. Remover dados estáticos apresentados como atuais. Verificar a instalação da build de produção e a atualização do service worker.

### 02 — Banco e coleta

- Confirmar dez consultas nominais por ciclo completo dos dois pontos, sem confundir contagem HTTP com custo ponderado. Medir lacunas, atrasos e concorrência. Verificar trava renovável e rejeição do processo cujo direito de gravação expirou.
- Simular desligamento, retomada, banco temporariamente indisponível, arquivo de configuração ausente e disco cheio. Não fabricar coletas intermediárias. Manter data da última publicação válida.
- Confirmar por consulta de corte que a previsão de 2 mm disponível às 8h e a de 7 mm disponível às 11h preservam o valor de 2 mm às 9h.

### 03 — Arquivo e importações

- Separar prospective_live, reanalysis, stitched_forecast, fixed_lead_forecast e single_run_forecast. Não modificar publicações locais com arquivos importados.
- Verificar retomada, sobreposição de blocos, correções, custo, deduplicação, unidades e exportação. Testar o caso de 168 horários e 167 valores de chuva. Não preencher ausência com zero.
- Confirmar snapshots distintos quando duas consultas têm corpo igual. Rodada, validade, emissão, coleta e disponibilidade são instantes diferentes.

### 04 — Medições

- Conferir o estado documentado de E5-051, E5-005, E5-074 e E5-022. Manter quatro registros candidatos mesmo com coordenadas coincidentes. Não somar observações de postos diferentes.
- Validar origem, instrumento, versão, unidade, janela, qualidade e atrasos. Conferir contadores reiniciados, intervalos móveis, traço, zero e ausência. Não reduzir pressão da estação ao nível do mar sem método validado.
- Testar importadores de arquivos permitidos do INMET, SP Águas, Cemaden e ANA conforme a disponibilidade. Distinguir acesso automático, manual, somente catálogo e pendência real.

### 05 — Verificação meteorológica

- Recalcular de forma independente MAE, RMSE, viés, H/F/M/C, POD, FAR, CSI e Brier nas amostras conhecidas. Conferir nulos, denominadores zero e percentuais.
- A competição entre produtos exige casos comuns e compatíveis. Mostrar também disponibilidade individual. Um modelo ausente nos dias de chuva não pode vencer pelo menor erro em dias secos.
- Bloquear conclusões sem suporte temporal e estatístico. Não classificar uma referência regional como prova de acerto local.

### 06 — Modelo local

- Verificar que as versões de todas as entradas já estavam disponíveis no instante da decisão. Recriar atributos antes e depois de incluir uma revisão futura e verificar identidade dos resultados antigos.
- Conferir divisão temporal, períodos reservados, congelamento do modelo, reprodutibilidade, limites de ativação, isolamento de fixtures e contingência. Exercitar suspensão e reversão apenas em ambiente de teste.
- Não treinar às cegas para preencher o painel. Se faltar evidência independente, manter previsões paralelas separadas da produção e apresentar exatamente o que falta por local e produto.

### 07 — Radar e satélite

- Confira origem, licença de acesso, georreferenciamento, qualidade, hora da varredura, atraso e validade dos produtos. Nuvem fria não é chuva medida. Refletividade em dBZ não equivale diretamente a mm/h.
- Verifique que projeção das 14h48 às 15h15 transporta o campo por 27 minutos. Diferencie borda desconhecida, área sem cobertura e precipitação zero. Não projete chegada com movimento indeterminado.
- Teste a indisponibilidade do mapa durante a coleta de previsões. Não bloqueie a interface principal. Registre se cada fonte foi testada com arquivo, ao vivo, somente visualmente ou por simulação.

### 08 — Avisos

- Teste instalação, adesão, revogação, horários silenciosos, expiração, atualizações fora de ordem, cancelamento e fila com transporte falso. Proíba envio real na auditoria.
- Preserve identidade dos emissores e distinção entre comunicado oficial, regra pessoal, medição e projeção experimental. Confirme que 2xx do provedor significa aceite, não leitura.
- Confira HTTPS, escopo do worker e instruções para iPhone, iPad, Android e desktop. Não afirme compatibilidade física com base apenas em emulação.

### 09 — Clima

- Confira anomalias semanais e mensais por variável e ponto. Vinte e sete datas com seis valores correspondem a seis previsões úteis. Não somar anomalias a uma referência incompatível.
- Preservar a climatologia do sistema, a referência ERA5 e o histórico instrumental como bases distintas. Validar trimestres completos, ano bissexto, membros, tercis e períodos secos.
- Confirmar que o boletim climático não dispara aviso de chuva iminente e não apresenta probabilidade ou habilidade sem evidência.

## 6. Verificação integrada independente

Crie um conjunto de referência pequeno e versionado em tests/fixtures/auditoria, ou equivalente. Separe valores originais das expectativas calculadas. Não derive resultados esperados chamando a própria função sob teste. Use relógio injetável, semente fixa, destinos simulados e banco descartável.

### 6.1 Caso completo de Buri

1. Configure relógio para 21/12/2026 em America/Sao_Paulo. Crie um episódio sintético de chuva das 15h às 16h, encerrado às 19h UTC. A decisão de seis horas antes do início ocorre às 9h locais.
2. Crie uma publicação às 8h55 com volumes de 0, 1, 2 e 5 mm e chance automática de 70%. A mediana é 1,5 mm. Crie outra publicação coletada às 8h59, mas disponível às 9h03, com mediana de 6 mm. O corte das 9h só admite a primeira publicação.
3. Registre seis incrementos de dez minutos de 0,2 mm no intervalo, recebidos integralmente depois do fechamento. O total é 1,2 mm. Para a primeira mediana, erro absoluto e viés são 0,3 mm. Para o evento > 0,1 mm, y=1 e Brier=(0,70−1)²=0,09.
4. Corrija, no dia seguinte, um incremento de 0,2 para 0,5 mm. A nova soma passa a 1,5 mm. Uma avaliação com a revisão atual pode mudar. A execução congelada, previsão publicada e atributos disponíveis às 9h devem continuar idênticos.
5. Repita com um intervalo ausente. O subtotal de cinco incrementos originais é 1,0 mm. A cobertura é 83,33%. Não avaliar como hora completa nem disparar regra de total completo.
6. Acrescente um arquivo retrospectivo com valor diferente para a mesma validade, um resultado de IA em modo paralelo, uma trajetória experimental e um boletim mensal. Confira a separação na API, tela, histórico, exportação e central de avisos.
7. Repita a seleção em Aracaçu com valores distintos e uma estação regional. Verifique que nenhum cache, modelo, gráfico ou notificação reutiliza a sede sem indicação.

### 6.2 Falhas encadeadas

Com o simulador, provoque nesta ordem: fonte automática ausente, timeout de radar, importação em execução, perda de rede, correção de medição, reinício do worker e retorno da internet. Verifique que o coletor preserva o último sucesso, a interface informa a idade dos dados, nenhuma previsão ganha hora de publicação retroativa, importações retomam sem duplicação e avisos vencidos não saem da fila.

### 6.3 Piloto real controlado

- Use banco próprio de auditoria. Consulte os dois pontos em um ciclo autorizado, respeitando cotas e pausas existentes. Não dispare chamadas extras por aba. Reutilize amostras históricas e arquivos já disponíveis quando possível.
- Para cada origem, registre data, horário, parâmetros sanitizados, status, tamanho, cobertura, unidade, período real, hash e motivo de qualquer limitação. Diferencie acesso atual de reprodução de arquivo anterior.
- Faça uma conferência por caminho independente, lendo o corpo original e o JSON exportado. Confira pelo menos dez valores distribuídos entre pontos e variáveis, ou todos quando houver menos. Registre diferenças de arredondamento e corrija divergências materiais.
- Não inicie downloads de décadas, cargas nacionais desnecessárias, envio push, criação de contas ou coleta onde a automação não estiver autorizada. Se não houver medição local suficiente, valide a comunicação dessa limitação sem atribuir precisão a Buri.

## 7. Operação, desempenho, privacidade e interface

### 7.1 Instalação e manutenção

Entregue caminhos documentados para instalação limpa, atualização, execução manual, início automático opcional, diagnóstico, backup, restauração, reversão e remoção dos componentes do aplicativo. Priorize Windows PowerShell. Preserve comandos equivalentes de Linux e macOS existentes.

- Use versões fixadas, lockfiles e caminhos absolutos calculados a partir da instalação. Teste perfil com espaço e caracteres acentuados. O funcionamento normal não deve depender de uma janela de terminal aberta ou de executar diariamente com privilégios administrativos.
- Se já existirem scripts, corrija-os sem criar outro mecanismo de inicialização. Instalação repetida não duplica agendamento, configuração ou banco. Remoção não apaga histórico, modelos ou backups por padrão.
- Tenha um comando doctor que exiba banco efetivo, migração, espaço livre, versões, fuso, API, worker, próxima coleta, última tentativa, último sucesso por ponto, filas, idade das fontes, condição da IA e transporte de avisos. Oculte segredos. Distinguir processo ativo de dados atualizados.
- Registre paradas, pausas por cota, travas vencidas e falhas consecutivas. Teste uma janela acelerada de 24 horas com desligamento simulado, recuperação e 24 ciclos normais em teste separado. Sem falhas ou retries, o cenário nominal tem 240 requisições horárias de previsão, excluídos outros produtos.
- Forneça verificador de 24 horas reais que leia o histórico e informe slots devidos, completos, parciais, ausentes e falhos. Se não houver uma janela real, marque a confirmação prolongada pendente. Não confunda relógio acelerado com operação contínua comprovada.

### 7.2 Medição e otimização

Meça antes e depois em condições equivalentes. Registre hardware, sistema, versões, tamanho do banco, dados, concorrência, uso de memória e CPU, p50, p95, máximo, chamadas HTTP e bytes transferidos. Separe cache frio de cache quente, latência local de espera pelo provedor e abertura do painel de processamento em segundo plano.

Use como metas iniciais de engenharia, ajustáveis com justificativa registrada antes do ensaio:

| Fluxo local | Meta proposta |
|---|---|
| Status e previsão atual sem download externo | p95 até 500 ms, com pelo menos 50 leituras aquecidas |
| Primeira página do histórico de 30 dias | p95 até 1 s, com paginação e sem corpos brutos |
| Troca de dia ou variável já em memória | p95 até 250 ms, sem nova requisição meteorológica |
| Uso durante importação e processamento de imagens | Nenhum slot perdido por bloqueio interno, nenhuma corrupção ou falha por memória |
| Repetir 100 navegações entre abas | Sem multiplicação persistente de temporizadores, listeners ou chamadas |
| Armazenamento | Projeções separadas para 30, 90 e 365 dias, com hipóteses e teto de cache documentados |

Inspecione planos das consultas lentas, índices, serialização, tamanhos de resposta e carregamento indevido de mapas ou arquivos grandes. Aplique paginação, carregamento sob demanda, cache por versão e transações curtas quando as medições justificarem. Não apague histórico nem reduza o horizonte para atingir metas. Diferencie resultados de hardware de teste de estimativas para o computador do usuário.

### 7.3 Continuidade e proteção de dados

- Revise configurações e dependências do próprio aplicativo. Confira permissões, segregação entre instalações, tratamento de entradas, rotas administrativas, arquivos compactados, parâmetros de exportação e credenciais em logs. Faça verificações em ambiente local isolado, sem investigar sistemas de terceiros.
- Mantenha HTTPS para acesso autorizado em celular, API local por padrão e controles das etapas 07 e 08. Não exponha chaves VAPID privadas, URLs de inscrição, dados pessoais, tokens, arquivos .env ou material de autenticação em documentação, CSV, ZIP, erros ou capturas.
- Valide o backup com escrita em andamento, restaure em destino novo, compare contagens e hashes, abra publicações e reproduza uma avaliação. Inclua banco, arquivos externos, modelos necessários e manifesto de dependências. Documente separadamente o tratamento seguro dos segredos.
- Simule falha durante atualização e valide a volta à versão anterior em ambiente isolado. Não restaurar automaticamente uma cópia antiga sobre dados novos. Explique como preservar gravações posteriores e interromper a reversão se houver risco de perda.
- Após restauração, mantenha entrega, filas externas e promoção de IA suspensas até revisão. Trate inscrição revogada depois do backup como bloqueada até reconciliação.

### 7.4 Revisão visual e de linguagem

Abra a build de produção em 360, 390, 768 e 1440 px, com zoom de 200% e teclado. Verifique tema, contraste, foco, nomes acessíveis, áreas de toque, textos longos, gráficos, rolagem, tabelas e impressão. Inspecione estados carregando, vazio, parcial, antigo, vencido, offline e erro. Não dependa só de cor. Corrija erros visuais e de navegação, preservando a identidade Buri Tempo.

Padronize fuso, datas, formato pt-BR, unidades, arredondamento e termos. A pessoa deve distinguir observação, previsão, cenário, projeção experimental e aviso oficial sem consultar o manual. Cada tela precisa informar fonte, local, validade e limitação pertinente. Não prometa que vai chover ou que uma notificação foi recebida sem evidência.

## 8. Instrumentos de auditoria e comandos consolidados

Implemente um executor local reproduzível. Adapte a estrutura ao projeto e registre os comandos exatos em COMANDOS_BURI_TEMPO.txt. Os exemplos indicam o contrato esperado. Não deixe comandos fictícios no manual final.

```powershell
python -m buri_tempo audit doctor
python -m buri_tempo audit inventory
python -m buri_tempo audit run --profile offline
python -m buri_tempo audit run --profile integration
python -m buri_tempo audit run --profile live-limited
python -m buri_tempo audit run --profile performance
python -m buri_tempo audit restore-check
python -m buri_tempo audit verify-matrix
python -m buri_tempo audit report
```

- offline usa dados determinísticos e bloqueia rede externa. integration usa serviços locais e banco temporário. live-limited aceita apenas consultas públicas de leitura dentro do orçamento. performance usa dados dimensionados e origem controlada. restore-check nunca escreve na instalação de uso.
- Disponibilize um comando consolidado para executar toda a parte automática segura. Separe testes físicos, consultas externas e procedimentos que dependem de infraestrutura. Uma opção de execução simulada não pode produzir efeitos reais.
- Execute também os scripts reais do frontend, com instalação limpa a partir do lockfile, lint, checagem TypeScript, testes, build e testes de navegador. Execute testes backend, migrações e verificações de contrato. Registre versões, comando, diretório, duração, saída sanitizada e código de retorno.
- O executor deve falhar ao encontrar erro, vazamento entre ambientes ou matriz inválida. Diferencie falha técnica, caso bloqueado e teste não executado no resumo. Não use contadores fixos, testes vazios ou registros pré-aprovados. Não esconda falhas com repetição ilimitada.
- Gere evidência legível e estruturada. Cada execução tem ID, timestamp, versão do código, hash do protocolo, perfil e pasta de resultados. Não versionar bancos volumosos ou dados pessoais no Git.

## 9. Decisão de aceite

Emita decisão por módulo e decisão global. Use critérios técnicos, sem substituir a decisão do usuário de ativar serviços externos.

| Situação | Condição |
|---|---|
| Apto para uso local no escopo validado | Instalação, atualização, consulta, coleta, preservação, contingência, backup e restauração validados. Sem P0/P1 abertos no escopo. Todas as funções anunciadas têm evidência compatível |
| Apto com restrições | Núcleo operacional validado e nenhuma falha crítica atingindo-o. Dependências ou testes externos pendentes estão isolados e indicados na interface e no relatório |
| Não apto | Perda de integridade, risco de mensagem indevida, previsão enganosa, falha crítica de instalação, recuperação não comprovada ou bloqueio que impeça validar o núcleo |

Nunca classifique como integralmente aprovado um módulo dependente de teste físico, licença, credencial ou dados inexistentes. Um recurso opcional sem fonte pode permanecer indisponível sem bloquear todo o sistema, desde que a interface seja honesta, a falha esteja isolada e os demais fluxos tenham sido verificados. Não use “apto com restrições” para adiar correções realizáveis.

## 10. Sessenta cenários adicionais de integração

| ID | Cenário | Critério de aceite |
|---|---|---|
| E10-01 | Repositório limpo e instalação do zero | Dependências reproduzíveis, banco criado e interface funcional |
| E10-02 | Instalação em caminho com espaços e acentos | API, scripts, worker e backup usam o destino correto |
| E10-03 | Atualização de cópia com dados das nove etapas | Contagens, relações, revisões e origens preservadas |
| E10-04 | Segunda execução dos instaladores | Nenhum banco, tarefa, worker ou agendamento duplicado |
| E10-05 | Falha no meio da migração | Estado consistente e procedimento de recuperação verificado |
| E10-06 | Tentativa de usar diretório real no perfil de testes | Execução interrompida antes de qualquer escrita indevida |
| E10-07 | Restauração com artefato ausente ou hash divergente | Diagnóstico explícito, sem ativação do componente inválido |
| E10-08 | Backup com escrita concorrente | Restauração isolada íntegra e reproduzível |
| E10-09 | Retorno à versão anterior | Compatibilidade verificada sem apagar gravações posteriores |
| E10-10 | Remoção do serviço de teste | Histórico e backups continuam disponíveis |
| E10-11 | Caso completo das 8h55 e 9h03 | Decisão de 9h usa mediana de 1,5 mm |
| E10-12 | Seis leituras de 0,2 mm | Total 1,2 mm, erro 0,3 mm e Brier 0,09 |
| E10-13 | Correção tardia de uma leitura para 0,5 mm | Total revisado 1,5 mm e resultado anterior congelado |
| E10-14 | Ausência de um dos seis intervalos originais | Subtotal 1,0 mm, sem avaliação ou alerta da hora completa |
| E10-15 | Mesma validade nas etapas 02, 03, 04, 06 e 07 | Cada origem mantém identidade e finalidade |
| E10-16 | Aracaçu e sede consultados em abas alternadas | Valores, filtros e exportações não se misturam |
| E10-17 | Fuso do navegador diferente do servidor | Horário de Buri idêntico nas telas, API interpretada e exportações |
| E10-18 | Meia-noite, fevereiro bissexto e horário histórico de verão | Mesma janela em todos os módulos |
| E10-19 | Consulta em instante anterior à primeira publicação | Sem dados operacionais futuros ou retroativos |
| E10-20 | Ausente, zero, negativo permitido, inválido e fora de cobertura | Cinco situações diferenciadas em toda a aplicação |
| E10-21 | 24 ciclos completos simulados | 240 consultas nominais aos modelos sem interferência de outras rotinas |
| E10-22 | Coletor, importador, IA e radar concorrentes | Sem perda de ciclo ou bloqueio prolongado |
| E10-23 | Encerramento abrupto do proprietário da trava | Retomada única e sem gravar por proprietário vencido |
| E10-24 | Cota quase esgotada com dois pontos e várias abas | Prioridade operacional respeitada e chamadas extras evitadas |
| E10-25 | Provedor 429 com reinício durante a espera | Pausa mantida e demais fontes independentes |
| E10-26 | Falha total de internet e posterior recuperação | Última edição identificada, lacunas reais e retomada sem avalanche |
| E10-27 | Resposta HTTP 200 vazia ou incompatível | Conjunto útil anterior preservado e limitação comunicada |
| E10-28 | Disco cheio durante lote histórico | Sem corrupção, rollback verificável e retomada após liberar espaço |
| E10-29 | Alteração de formato de uma fonte | Só o adaptador afetado entra em situação de erro |
| E10-30 | API acessível e worker interrompido | Diagnóstico distingue servidor disponível de coleta parada |
| E10-31 | Fonte automática de probabilidade indisponível | Sem porcentagem inventada em painel, avaliação ou aviso |
| E10-32 | Modelo indisponível nos eventos chuvosos | Classificação comum e advertência de cobertura preservadas |
| E10-33 | Revisão de observação recebida após o treino | Atributos anteriores idênticos, avaliação nova separada |
| E10-34 | IA em paralelo apresenta previsão melhor | Sem promoção automática ou alerta indevido |
| E10-35 | Versão de IA incompatível após atualização | Referência vigente mantida, diagnóstico e histórico preservados |
| E10-36 | Eco se aproxima, mas corredor perde cobertura | Abstenção no mapa e bloqueio de mensagem tardia |
| E10-37 | Quadro de 14h48 projetado até 15h15 | Transporte de 27 minutos e contagem de chegada coerente |
| E10-38 | Infravermelho isolado ou máscara inválida | Sem chuva medida ou projeção falsa na central |
| E10-39 | Estação regional como única referência | Todas as telas e boletins indicam a abrangência real |
| E10-40 | Semanas com 27 datas e seis valores | Seis previsões úteis no painel, relatório e boletim |
| E10-41 | Mudança de sistema sazonal ou base climatológica | Sem trimestre ou comparação incompatível |
| E10-42 | Boletim de trimestre seco | Sem aviso urgente e sem gatilho retrospectivo de push |
| E10-43 | Aviso municipal para aparelho inscrito nos dois pontos | Uma entrega lógica no transporte simulado |
| E10-44 | Cancelamento e revogação antes do envio | Nenhuma notificação indevida após reconciliação |
| E10-45 | Reinício com caixa de saída vencida | Mensagens antigas expiradas e nenhuma transmissão externa |
| E10-46 | PWA atualizada com service worker anterior | Um escopo consistente, nova versão disponível e cache válido |
| E10-47 | Central offline e retorno à rede | Datas reais e reconciliação sem reativar episódios cancelados |
| E10-48 | Navegação por teclado e zoom de 200% | Ações e dados acessíveis em todas as telas críticas |
| E10-49 | Quatro larguras de tela e impressão | Sem conteúdo essencial truncado ou sobreposto |
| E10-50 | Comparação entre tela, PDF ou HTML imprimível, CSV e JSON disponíveis | Mesma origem, período, unidade e valor antes do arredondamento |
| E10-51 | Cem trocas de aba e filtro | Sem crescimento persistente de timers ou chamadas duplicadas |
| E10-52 | Banco dimensionado, cache frio e quente | Medições p50 e p95 documentadas e gargalos tratados |
| E10-53 | Consumo projetado de disco por módulo | Cálculo reproduzível com projeções de 30, 90 e 365 dias |
| E10-54 | Execução segura sem internet | Testes determinísticos independem de provedores reais |
| E10-55 | Revisão dos artefatos finais e logs | Sem segredos, inscrições, arquivos privados ou dados de teste em produção |
| E10-56 | Instalação sem autorizações de integrações opcionais | Núcleo utilizável e limitações explícitas |
| E10-57 | Evidência de 24 horas simuladas sem histórico real | Relatório não declara operação prolongada comprovada |
| E10-58 | Matriz com ID repetido, ausente ou aprovação sem evidência | Validador recusa a matriz |
| E10-59 | Reexecução limpa após correções | Resultado vinculado à versão final, sem reaproveitar aprovação obsoleta |
| E10-60 | Entrega reproduzida a partir do manual | Instalação, piloto, diagnóstico e restauração conferidos sem instruções ocultas |

## 11. Entregáveis no repositório

- Código corrigido, funções obrigatórias concluídas, testes e migrações. Não manter cópias conflitantes da aplicação.
- README.md atualizado e COMANDOS_BURI_TEMPO.txt com comandos verificados, agrupados por instalação, operação, diagnóstico, testes, atualização e recuperação. Não incluir valores privados.
- docs/auditoria/arquitetura.md, matriz.csv, matriz.md ou matriz.html, achados.md, desempenho.md, fontes.md e relatorio-final.md.
- docs/operacao/manual-usuario.md com orientações simples para consultar os dois pontos, interpretar incertezas, conferir dados antigos, habilitar recursos opcionais e sair do modo offline.
- docs/operacao/instalacao-atualizacao.md e docs/operacao/backup-restauracao.md com versões, caminhos, pré-requisitos, reversão e diagnóstico de falhas.
- CHANGELOG.md e manifesto da versão candidata, com identificação do código, dependências, compatibilidade de banco, alterações de configuração, testes executados e limitações. Preserve o esquema de versionamento existente. Não crie tag pública nem publique release sem autorização.
- Pacote de distribuição local reproduzível se o projeto já oferecer empacotamento ou se for necessário para a instalação. Inspecione o conteúdo e teste a extração em diretório novo. Exclua dados privados, ambientes virtuais, bancos de uso e credenciais.

## 12. Relatório final e instrução de encerramento

Apresente decisão global e por módulo, o que foi corrigido, o que foi implementado, diferenças antes/depois e riscos restantes. Informe a soma dos quatro estados para os 416 casos e, separadamente, testes novos além da matriz. Liste as fontes verificadas com dados reais, os módulos apenas simulados, as pendências de aparelho físico, acesso ou tempo e o estado de instalação efetiva do coletor, IA e notificações.

Para cada pendência residual, informe causa, impacto, evidência, alternativa disponível e condição objetiva para concluir. Se ainda houver correção viável dentro do escopo, execute-a e repita a validação antes de encerrar. Não confunda build bem-sucedida com aprovação funcional. Não atribua melhora meteorológica à simples eliminação de bugs de software.

Na resposta ao usuário, inclua os caminhos do relatório e do manual, os comandos mínimos confirmados de inicialização e diagnóstico e uma explicação curta das restrições. Não faça implantação pública, disparos reais, promoção de modelos ou alteração irreversível. Esta é a última etapa do roteiro original.

# Anexo A — Inventário consolidado dos 356 cenários anteriores

As tabelas a seguir preservam o texto dos cenários das etapas 01 a 09. Alguns títulos foram uniformizados para facilitar a leitura. Os testes devem ser executados contra o código existente. Uma linha neste anexo não constitui evidência de aprovação.

## A.1 — Aplicação web instalável e comparação de previsões para Buri/SP

Fonte: Buri_Tempo_Codex_Etapa_01.md · 22 cenários.

| ID | Cenário | Resultado esperado |
|---|---|---|
| T01 | Temperaturas 28, 30, 31 e 33 | Mediana 30,5 °C, faixa 28–33 e quatro participantes |
| T02 | Chuva 0, 0, 0 e 1,7 mm com chance automática de 31% | Mediana zero, um modelo com chuva e chance de 31% preservada |
| T03 | Valores null, 0, 2 e 4 | Mediana 2 com três participantes |
| T04 | Apenas uma leitura e depois nenhuma | Modelo único sem faixa e depois indisponível |
| T05 | Vento de 359° e 1° | Não gerar direção sul por média linear |
| T06 | Produto automático fora do ar | Comparação preservada, chance ausente |
| T07 | Modelos em ordens diferentes, com lacuna e vetor inválido | Alinhamento por instante e isolamento da série inválida |
| T08 | 21/12/2026 às 15h20 UTC, navegador em outro fuso | Primeira previsão às 13h de Buri, chuva de 12h a 13h |
| T09 | Precipitação em 22/12/2026 às 03h UTC | Conta no intervalo de 23h a 00h de 21/12 em Buri |
| T10 | Dois intervalos com totais por modelo A=[0,10], B=[10,0], C=[0,0] | Mediana dos totais igual a 10 mm, com período parcial sinalizado |
| T11 | Janela completa e produto de horizonte menor | Até 168 horários sem inventar dados após o fim de cada série |
| T12 | Troca rápida de ponto e retorno tardio da sede | Nenhum dado da sede contamina Aracaçu |
| T13 | Falha de conexão com e sem cache, depois recuperação | Idade correta, opção de tentar de novo e recuperação sem recarregar |
| T14 | Cache com 7 horas e cache sem previsão futura | Avisos distintos de antigo e vencido |
| T15 | HTTP 400, 429, 500 e timeout | Respeito às regras de repetição e limite de chamadas |
| T16 | Atualização parcial após ciclo completo | Sem mistura de ciclos, contagens corretas |
| T17 | Exportação JSON | Arquivo válido, dados reproduzíveis, null preservado e ponto correto |
| T18 | Navegação em celular e desktop | Trocar local, dia e hora atualiza cartões, gráfico e tabela sem rolagem global |
| T19 | Build de produção, visita online e reabertura offline | Interface e última previsão recuperadas, com aviso de cache |
| T20 | Só o produto automático responde | Exibir chance com origem e ausência de modelos, sem fabricar temperaturas |
| T21 | Trocar dia e hora dez vezes e retornar de aba suspensa | Nenhuma coleta pelos cliques, no máximo um ciclo vencido ao retornar |
| T22 | Probabilidade de 0%, chuva ausente e temperatura negativa | Diferenciar zero, ausência e valor negativo válido |

## A.2 — Banco de dados, coleta automática 24 horas e histórico de previsões

Fonte: Buri_Tempo_Codex_Etapa_02.md · 28 cenários.

| ID | Cenário | Resultado esperado |
|---|---|---|
| E02-01 | Instalação limpa e segunda migração | Esquema íntegro e dados preservados |
| E02-02 | Dois pontos e cinco produtos | Dez consultas no ciclo normal, quatro modelos por ponto e chance isolada |
| E02-03 | Reexecução do mesmo slot finalizado | Nenhuma nova consulta ou duplicação |
| E02-04 | Dois processos disputando a trava | Um único coletor efetivo |
| E02-05 | Queda após três produtos aceitos | Recuperação do mesmo slot consulta apenas os sete faltantes |
| E02-06 | Trava expirada e processo antigo retomado | Processo antigo perde direito de publicar |
| E02-07 | Corpo idêntico em ciclos distintos | Um BLOB, dois snapshots e duas disponibilidades |
| E02-08 | Previsões de 2 e 7 mm para a mesma hora | Corte entre publicações retorna 2 mm e revisão seguinte retorna 7 mm |
| E02-09 | Coleta às 08h00 e publicação às 08h03 | Corte às 08h02 não enxerga a nova publicação |
| E02-10 | Rodada não informada e hora de chuva já iniciada | Emissão nula e janela parcial identificada |
| E02-11 | Equipamento parado por seis horários | Lacunas registradas sem criação retroativa de previsões |
| E02-12 | HTTP 400, 429 com reinício, 500 e timeout | Retentativas limitadas e pausa persistente |
| E02-13 | Um modelo falha, depois falta a chance | Consenso parcial sem mistura de ciclos ou valores inventados |
| E02-14 | Falha total e primeiro uso sem dados | Último sucesso preservado ou estado vazio explícito |
| E02-15 | Vetores desalinhados, unidade errada, zero, null e hora repetida | Isolamento por campo e integridade temporal |
| E02-16 | Meia-noite de Buri e dispositivo em outro fuso | Mesmo intervalo UTC e dia de chuva correto |
| E02-17 | Falha entre gravação do corpo e inserção dos horários | Rollback sem publicação incompleta ou órfãos |
| E02-18 | Corte anterior ao início do arquivo | Resposta de ausência sem vazamento de informação posterior |
| E02-19 | Paginação e filtros por ponto, produto e validade | Sem duplicatas, cruzamentos ou perda de registros |
| E02-20 | Exportação antiga após nova coleta | Originais, hash, horários e consenso reproduzíveis |
| E02-21 | Várias abas, troca de ponto e atualização manual | Nenhuma chamada extra ao provedor no modo local |
| E02-22 | API desligada e depois recuperada | Cache identificado, data preservada e retorno ao serviço |
| E02-23 | Backup com escrita ativa e restauração isolada | Integridade, contagens e consulta histórica conferidas |
| E02-24 | Disco cheio ou pasta sem permissão | Erro visível, sem perda do histórico anterior |
| E02-25 | Coletor sem navegador e API parada | Banco recebe novo ciclo e a API o lê ao reiniciar |
| E02-26 | Instalação simulada duas vezes e remoção | Tarefas sem duplicação e banco intacto |
| E02-27 | Revisão visual a 390 e 1440 px | Histórico, estado da coleta e retorno à previsão atual utilizáveis |
| E02-28 | Simulação de 24 slots completos | 24 ciclos, 240 consultas normais e nenhum intervalo duplicado |

## A.3 — Importação de dados meteorológicos históricos

Fonte: Buri_Tempo_Codex_Etapa_03.md · 30 cenários.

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

## A.4 — Integração com estações meteorológicas e pluviômetros

Fonte: Buri_Tempo_Codex_Etapa_04.md · 36 cenários.

| ID | Cenário | Resultado esperado |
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

## A.5 — Avaliação da precisão das previsões e comparação dos modelos

Fonte: Buri_Tempo_Codex_Etapa_05.md · 40 cenários.

| ID | Cenário | Resultado esperado |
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

## A.6 — Inteligência artificial local para corrigir e combinar previsões

Fonte: Buri_Tempo_Codex_Etapa_06.md · 44 cenários.

| ID | Cenário | Resultado esperado |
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

## A.7 — Radar, satélite e previsão de deslocamento da chuva nas próximas duas horas

Fonte: Buri_Tempo_Codex_Etapa_07.md · 48 cenários.

| ID | Cenário | Resultado esperado |
|---|---|---|
| E07-01 | Migração com as seis etapas anteriores | Dados, publicações, avaliações e versões preservados |
| E07-02 | Radar somente visual | Sem dBZ extraído de cores nem chegada por radar |
| E07-03 | Produto sem licença automática confirmada | Coleta automática desabilitada e limitação explícita |
| E07-04 | Canal errado em CMIPF | Rejeição ou seleção correta de C13 |
| E07-05 | Virada de hora, ano e dia bissexto | Prefixos UTC e dia ordinal corretos |
| E07-06 | Mesma chave processada duas vezes | Um quadro, sem duplicar previsão |
| E07-07 | Revisão de quadro anterior | Nova versão preservada sem reescrever saída passada |
| E07-08 | HTML, arquivo truncado ou dimensões excessivas | Falha controlada e sem mapa enganoso |
| E07-09 | Dois pontos de Buri | Localização correta sobre a grade de origem |
| E07-10 | Grade com eixo y invertido | Norte e sul corretos no mapa e no vetor |
| E07-11 | Escala e offset já aplicados | Sem segunda conversão |
| E07-12 | Temperatura de brilho de 250 K | −23,15 °C identificados como brilho |
| E07-13 | FillValue, qualidade inválida e chuva zero válida | Três estados diferenciados |
| E07-14 | Radar fora da cobertura | Sem falso zero de precipitação |
| E07-15 | Refletividade sem relação Z–R validada | Unidade dBZ preservada, sem volume inventado |
| E07-16 | Taxa média de 6 mm/h por dez minutos completos | 1 mm apenas sob contrato temporal válido |
| E07-17 | Uma única taxa instantânea | Sem acumulado presumido |
| E07-18 | Quadro antigo recebido agora | Idade baseada na aquisição |
| E07-19 | Quadro iniciado antes e disponível depois da decisão | Excluído da inferência original |
| E07-20 | Três quadros com intervalos irregulares | Velocidade calculada com tempo real |
| E07-21 | Deslocamento de 6 km para leste em dez minutos | 36 km/h para leste dentro da tolerância documentada |
| E07-22 | Campo uniforme ou sem textura | Movimento indeterminado |
| E07-23 | Máscara inferior ao mínimo de cobertura | Abstenção no entorno afetado |
| E07-24 | Aquisição 14h48 e projeção 15h15 | Transporte de 27 minutos |
| E07-25 | Horizonte além do limite total validado | Indisponibilidade indicada, sem extrapolação silenciosa |
| E07-26 | Eco sai pela borda direita | Não reaparece na borda esquerda |
| E07-27 | Objeto mais próximo se afasta | Sem previsão de chegada baseada somente na distância |
| E07-28 | Sinal já presente no raio | Situação atual, sem contagem regressiva fictícia |
| E07-29 | Borda do eco a 12 km do limite do entorno, aproximação direta de 36 km/h | Janela de chegada contém 20 minutos em teste sem atraso |
| E07-30 | Somente nuvem fria detectada | Sem afirmar chuva em solo |
| E07-31 | Radar e satélite discordantes | Fontes separadas e idades visíveis |
| E07-32 | Futuro anexado após decisão congelada | Atributos anteriores idênticos |
| E07-33 | Persistência e movimento em datas diferentes | Comparação principal restrita aos alvos comuns |
| E07-34 | FSS em campos idênticos com sinal | Resultado 1 |
| E07-35 | FSS em dois campos sem evento | Resultado null explicado |
| E07-36 | Apenas pluviômetro diário disponível | Sem alegar validação de chegada em minutos |
| E07-37 | Dois candidatos para o mesmo episódio observado | Pareamento um para um, sem acerto duplicado |
| E07-38 | Estação regional sem referência local | Resultado regional identificado |
| E07-39 | Falha de rede, 429 e reinício | Espera persistente e sem requisições em laço |
| E07-40 | Duas abas e dois locais | Sem downloads duplicados do mesmo objeto |
| E07-41 | Disco insuficiente | Pausa segura e evidências preservadas |
| E07-42 | Restauração isolada | Recortes, máscaras e versões reproduzíveis |
| E07-43 | Coleta horária e IA em paralelo | Processamento de imagem não impede os serviços existentes |
| E07-44 | PWA offline | Marca de arquivo, data e projeções vencidas sinalizadas |
| E07-45 | Linha do tempo com falha de aquisição | Lacuna explícita sem quadro inventado |
| E07-46 | Teclado, celular e movimento reduzido | Mapa e controles acessíveis, com alternativa textual |
| E07-47 | Falha do módulo geográfico | Previsão convencional permanece disponível |
| E07-48 | Suítes das etapas 01 a 06 | Regressões introduzidas corrigidas e pendências anteriores identificadas |

## A.8 — Central de avisos meteorológicos e notificações Web Push

Fonte: Buri_Tempo_Codex_Etapa_08.md · 52 cenários.

| ID | Cenário | Resultado esperado |
|---|---|---|
| E08-01 | Migração com dados das sete etapas | Histórico e versões originais preservados |
| E08-02 | Primeiro acesso | Central disponível e nenhuma solicitação automática de permissão |
| E08-03 | Dispositivo com push desativado | Nenhuma tentativa externa |
| E08-04 | Permissão negada | Sem novas solicitações automáticas e histórico acessível |
| E08-05 | Navegador sem PushManager | Orientação de compatibilidade sem travar a PWA |
| E08-06 | iPhone fora da Tela de Início | Orientação de instalação antes de solicitar adesão quando exigida |
| E08-07 | IP da rede doméstica por HTTP | Diagnóstico de contexto inseguro |
| E08-08 | Dois aparelhos com preferências diferentes | Apenas o aparelho elegível entra na fila |
| E08-09 | Mesma inscrição registrada duas vezes | Um destino ativo, sem duplicação |
| E08-10 | Aparelho revogado antes do envio | Item pendente bloqueado |
| E08-11 | Tentativa de alterar inscrição de outro usuário | Acesso negado sem revelar dados |
| E08-12 | Destino de push incompatível ou interno | Rejeição antes de chamada externa |
| E08-13 | Aviso municipal para Buri e dois pontos assinados | Uma notificação por aparelho |
| E08-14 | Município citado no texto fora da área oficial | Sem falso enquadramento local |
| E08-15 | Coordenadas CAP e GeoJSON | Conversão correta de eixos e teste de borda |
| E08-16 | CAP de teste ou escopo privado | Fora do envio operacional |
| E08-17 | Update e Cancel válidos | Revisões vinculadas, conteúdo anterior preservado e fila antiga invalidada |
| E08-18 | Cancelamento chega antes do original | Sem reativação indevida |
| E08-19 | Falha do portal oficial | Situação desconhecida, sem afirmar ausência de avisos |
| E08-20 | Previsão de 70% e limiar ≥ 70% | Condição satisfeita na hora correta |
| E08-21 | Três horas com 40%, 50% e 60% | Sem soma nem probabilidade agregada inventada |
| E08-22 | Janela incompleta de precipitação | Sem alerta de total completo |
| E08-23 | Taxa instantânea em mm/h | Não tratada como acumulado em mm |
| E08-24 | Posto regional ou histórico importado | Sem comunicação de chuva atual na sede |
| E08-25 | IA em paralelo e referência ativa | Uso apenas do produto efetivamente publicado |
| E08-26 | Infravermelho com nuvem fria isolada | Sem notificação de chegada da chuva |
| E08-27 | Projeção com cobertura insuficiente | Abstenção e motivo na auditoria |
| E08-28 | Projeção experimental sem adesão específica | Sem push experimental |
| E08-29 | Chegada às 15h15 e fila processada às 15h10 | Prazo útil recalculado, sem reutilizar estimativa antiga |
| E08-30 | Janela de chegada vencida antes do envio | Trabalho expirado sem chamada externa |
| E08-31 | Cinco quadros do mesmo episódio | Uma mensagem inicial e atualizações apenas quando materiais |
| E08-32 | Probabilidade oscila entre 69% e 71% | Sem reabertura repetida |
| E08-33 | Duas consultas ao mesmo registro abaixo de 60% | Não conta como duas publicações independentes |
| E08-34 | Silêncio das 22h às 7h em Buri | 23h e 6h59 silenciados, 7h reavaliado |
| E08-35 | Evento expirou durante a madrugada | Sem enxurrada de avisos ao amanhecer |
| E08-36 | Exceção oficial desmarcada | Horário silencioso respeitado |
| E08-37 | Dois workers tentam o mesmo envio | Uma reivindicação válida e uma entrega lógica |
| E08-38 | Resposta HTTP 2xx do provedor | Aceite registrado sem alegar leitura ou entrega ao aparelho |
| E08-39 | Resposta 404 ou 410 do serviço de push | Inscrição obsoleta desativada |
| E08-40 | Resposta 401 ou 403 | Configuração diagnosticada sem revogar todos os aparelhos |
| E08-41 | Resposta 429 com prazo superior à validade | Expiração sem nova tentativa tardia |
| E08-42 | Timeout após transmissão possivelmente aceita | Estado ambíguo sem repetição cega |
| E08-43 | Mensagem antiga após revisão mais nova | Sem reverter situação ou apresentar condição vencida como atual |
| E08-44 | Clique em aviso com rota externa no payload | Somente rota interna segura |
| E08-45 | Clique sem acesso à API local | Cópia local datada ou explicação de indisponibilidade |
| E08-46 | Simulação com transporte real configurado | Zero chamadas externas e zero efeitos na fila real |
| E08-47 | Atualização do service worker | Um escopo funcional, cache e telas anteriores preservados |
| E08-48 | Backup restaurado ou computador reiniciado | Sem envio automático de episódios antigos |
| E08-49 | Logs, API e exportação | Sem chave privada, endpoints completos ou segredos de inscrição |
| E08-50 | PWA em celular e desktop | Preferências e cronologia acessíveis por toque e teclado |
| E08-51 | Serviço de entrega interrompido | Central, coleta, mapas e previsão continuam funcionando |
| E08-52 | Suítes das etapas 01 a 07 | Regressões introduzidas corrigidas e pendências anteriores identificadas |

## A.9 — Tendências climáticas semanais, mensais e trimestrais

Fonte: Buri_Tempo_Codex_Etapa_09.md · 56 cenários.

| ID | Cenário | Resultado esperado |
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
