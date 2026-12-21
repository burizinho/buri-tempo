# Buri Tempo — Etapa 08 de 10
## Central de avisos meteorológicos e notificações Web Push

**Instrução para o Codex** — Implemente no repositório aberto a central de avisos, o motor de regras, preferências por dispositivo, fila persistente, Web Push para a PWA, histórico, diagnóstico, simulação e testes. Entregue código funcional, migrações e manual de operação. Execute a aplicação, inspecione a interface e corrija falhas. Não encerre com um plano ou uma demonstração estática.

## 1. Objetivo e limites

A pessoa poderá acompanhar Buri • Sede, Aracaçu ou ambos, escolher os eventos de interesse, receber uma notificação pertinente por episódio e saber por que ela apareceu. Ao abrir o aviso, verá a fonte, o local, a hora da informação, a previsão ou medição, as limitações e a situação atual.

Entregue três canais separados:

| Canal | Uso | Padrão inicial |
|---|---|---|
| Central na PWA | Avisos ativos, atualizações, histórico e situação das fontes | Disponível sem permissão de notificação |
| Web Push | Notificação visível no sistema, inclusive com a página fechada em plataformas compatíveis | Desativado até adesão explícita por dispositivo |
| Simulador local | Exercitar regras, mensagens, fila e cliques sem contato com serviços externos | Transporte padrão de desenvolvimento e testes |

Não implemente SMS, WhatsApp, e-mail ou mensageria paga. Não solicite localização contínua. Use os pontos já cadastrados. Não publique a aplicação, abra portas, altere firewall, configure túneis ou dispare mensagens reais por iniciativa própria. Uma mensagem real de teste deve depender de ação explícita da pessoa no próprio dispositivo já inscrito. Não avance para a etapa 09 de previsões climáticas de longo prazo.

**Distinção obrigatória** — avisos oficiais pertencem ao órgão emissor. As regras locais são lembretes personalizados do Buri Tempo. A projeção de deslocamento da etapa 07 é experimental. Não simule comunicação da Defesa Civil, não use selo oficial para previsão local e não prometa entrega garantida. A aplicação complementa os canais oficiais.

## 2. Inspeção e arquitetura

1. Leia AGENTS.md aplicáveis, README, estado do Git, migrations, testes e documentação das etapas 01 a 07. Confira especialmente docs/contrato-etapa-08.md, docs/nowcasting.md, docs/ml-operacao.md e docs/estacoes-qualidade.md. Identifique a implementação real do service worker. Preserve alterações do usuário.
2. Rode a suíte anterior, registre falhas preexistentes e faça backup verificável antes da migração. Use cópia isolada para o piloto. Não apague previsões, medições, resultados, modelos ou recortes.
3. Reutilize FastAPI, banco existente, fila persistente, agendador, CLI, PWA e mecanismos de autenticação e auditoria. Se houver lacuna, implemente a menor interface compatível. Não invente fontes nem registros para completar a estrutura.
4. Separe ingestão, normalização, decisão meteorológica, ciclo de vida do episódio, política por dispositivo, caixa de saída, entrega e confirmação da interação. A indisponibilidade do push nunca deve interromper a coleta, a IA ou o mapa.
5. Use o backend para avaliar eventos mesmo sem abas abertas. Reaja a novas publicações e observações após a confirmação no banco. Tenha reconciliação periódica para expirações, falhas e reinício. Não dependa de temporizador da PWA ou de service worker sempre ativo.
6. Use bibliotecas mantidas para Web Push e VAPID, por exemplo pywebpush se compatível com o backend. Fixe as dependências. Não implemente protocolos criptográficos manualmente. Não exija conta paga ou intermediário comercial para funcionar.
7. Defina configurações separadas para desenvolvimento, piloto e operação. Em ambiente novo use ALERT_TRANSPORT=dry_run, PUSH_ENABLED=false e automação externa desativada. Não habilite entrega real apenas porque as chaves existem.

### Referências a conferir durante a implementação

- [WebKit — Web Push no iOS e iPadOS](https://webkit.org/blog/13878/)
- [MDN — Push API](https://developer.mozilla.org/en-US/docs/Web/API/Push_API), [PushManager.subscribe](https://developer.mozilla.org/en-US/docs/Web/API/PushManager/subscribe) e [showNotification](https://developer.mozilla.org/en-US/docs/Web/API/ServiceWorkerRegistration/showNotification)
- [RFC 8030 — entrega e validade do Web Push](https://www.rfc-editor.org/rfc/rfc8030), [RFC 8292 — VAPID](https://www.rfc-editor.org/rfc/rfc8292)
- [INMET — avisos meteorológicos](https://alertas2.inmet.gov.br/), [IBGE — Buri/SP](https://www.ibge.gov.br/cidades-e-estados/sp/buri.html) e [OASIS — CAP 1.2](https://docs.oasis-open.org/emergency/cap/v1.2/CAP-v1.2-os.html)

Registre versão, data de consulta, restrições e capacidades realmente testadas. Não presuma que todo navegador que exiba a PWA aceite notificações em segundo plano.

## 3. Origem e contrato dos eventos

| Entrada | Uso permitido | Quando bloquear ou separar |
|---|---|---|
| Etapas 01–02 | Condições previstas para um ponto e intervalo, com publicação, participantes e fonte | Previsão vencida, janela incompleta, ausência de unidade ou hora |
| Etapa 03 | Reprodução de cenários históricos em simulação | Nunca emitir push operacional a partir de importação ou replay |
| Etapa 04 | Medição elegível de instrumento identificado, com janela e cobertura | Medição inválida, regional apresentada como local, importação antiga ou intervalo desconhecido |
| Etapa 05 | Evidência de qualidade e cobertura de um produto | Não converter taxa de acerto passada em chance atual |
| Etapa 06 | Produto local ativo para ponto, alvo e horizonte aprovados, ou referência efetivamente publicada em contingência | Não enviar resultados de treino, sombra, teste ou versão suspensa como previsão operacional |
| Etapa 07 | Eco de radar ou precipitação estimada por satélite com trajetória e qualidade válidas | Nuvem fria isolada, imagem sem contrato numérico, movimento indeterminado, sinal tardio ou corredor sem cobertura |
| Entidade oficial | Reprodução identificada de comunicado público aplicável à área e dentro da validade | Identidade, área, vigência ou autorização de uso não confirmadas |

Use os identificadores buri-sede (−23,80000, −48,58333) e aracacu (−23,71667, −48,48333). O código IBGE do município de Buri/SP é 3508009. Mantenha separados o ponto, o entorno de um ponto e o município inteiro. Um aviso municipal pode ser relevante aos dois pontos e deve gerar uma única notificação por dispositivo.

### Contrato canônico mínimo

- Identidade estável da fonte, ID original, revisão, família, ID do episódio, evento antecedente, referências a atualizações e cancelamentos.
- Natureza da evidência: comunicado oficial, medição, previsão operacional, estimativa por satélite, projeção experimental ou simulação.
- Ponto, abrangência, geometria ou código municipal quando aplicável, raio em km, estação e distância.
- Tempos UTC de aquisição, fim de varredura, publicação, disponibilidade local, emissão, início, fim, expiração e recebimento. Conserve valores desconhecidos como null. Exiba America/Sao_Paulo.
- Variável, valor, unidade, intervalo, operador, limiar, produto, versão do modelo, contagem de participantes, qualidade, cobertura, motivo de abstenção e proveniência.
- Estado, versão da regra, evidências usadas, texto renderizado e link interno estável. Registre a URL oficial separadamente, com origem validada.

Rejeite datas incoerentes, coordenadas impossíveis e mensagens sem validade operacional suficiente. Diferencie prazo de validade do fenômeno, idade da informação e prazo máximo para entregar uma notificação útil. Não renove informações antigas ao reler cache.

## 4. Comunicados oficiais

1. Investigue canais públicos documentados do INMET e, se disponíveis, da Defesa Civil. Confirme licença, formato, atualização e acesso automatizado antes de ativar a coleta. Não deduza uma API a partir do nome do portal. Se a consulta automática não puder ser validada, ofereça link identificado e situação “Consulta automática indisponível”. Não exiba “Nenhum aviso” quando a consulta falhou.
2. Implemente adaptador para documentos CAP 1.2 públicos e autorizados quando disponíveis. Inclua importação local de amostra para testes sem disparo real. Use parser seguro com tamanho limitado, sem entidades externas. Não classifique arquivo manual ou sintético como aviso oficial operacional.
3. Para CAP, preserve sender, identifier, sent, status, msgType, scope, references, effective, onset, expires, severity, urgency, certainty, area, headline, description, instruction e web quando presentes. Selecione a versão em português quando disponível. Mensagens Test, Exercise, Draft e outras não operacionais não entram no fluxo real. Aceite somente distribuição pública e emissor confirmado.
4. Determine aplicabilidade por código geográfico em esquema reconhecido ou geometria válida. Não usar simples ocorrência do termo “Buri” no texto. Observe que CAP pode usar latitude,longitude e GeoJSON usa longitude,latitude. Valide polígonos, círculos, bordas, áreas múltiplas e eventuais exclusões. Com abrangência ambígua, retenha para revisão. Não afirme incidência sobre uma rua.
5. Processe Update e Cancel pelas referências do emissor. Preserve versões e mensagens fora de ordem. Cancelamento recebido antes do original deve impedir reativação posterior do registro antigo. Não invente encerramento oficial pela simples ausência do item na próxima consulta.
6. Mostre o emissor, o título, a classificação original, a área, a vigência e o link da fonte. Diferencie resumo do aplicativo do texto oficial. Não crie instruções de emergência ou aumente a gravidade. Se o prazo oficial for desconhecido, não inventar data de término. Bloqueie push automático sem política de validade verificável.

## 5. Regras de interesse pessoal

Implemente regras independentes e configuráveis. Os valores abaixo são exemplos para simulação e configuração inicial. Não são limites oficiais, critérios de segurança nem permissões automáticas de envio. Permita visualizar o efeito da regra antes de habilitá-la.

| Regra | Exemplo de condição | Informação indispensável |
|---|---|---|
| Aproximação de chuva | Trajetória elegível cruza o entorno de 5 km nos próximos 30 minutos | Fonte, intervalo de chegada, hora da aquisição, qualidade e caráter experimental |
| Chance horária | Probabilidade ≥ 70% para uma hora completa nas próximas 3 h | Evento documentado, início e fim da hora, produto da chance |
| Volume previsto | Acumulado ≥ 10 mm nas próximas 3 h completas | Mesma decisão, intervalos contíguos, mediana dos totais compatíveis e cobertura |
| Chuva medida | Posto selecionado registra ≥ 5 mm em 60 minutos completos | Estação, localização, hora final e controle de qualidade |
| Temperatura | Máxima horária prevista ≥ 32 °C ou mínima ≤ 8 °C no período escolhido | Intervalo, valor previsto e local |
| Rajadas | Rajada prevista ≥ 50 km/h em uma hora selecionada | Grandeza, unidade, hora e modelo de origem |
| Aviso oficial | Comunicado válido e aplicável a Buri ou ao ponto acompanhado | Emissor, ID, vigência, área e situação original |
| Falha de coleta | Fonte com atraso além da tolerância configurada | Diagnóstico administrativo, restrito à central por padrão |

### 5.1 Regras de cálculo

- Preserve o evento da probabilidade horária. Para o produto automático tratado nas etapas anteriores, confirme se o evento continua sendo chuva acima de 0,1 mm na hora anterior ao horário de validade. Não some percentuais, não use fração de modelos chuvosos e não apresente o máximo de três chances como chance acumulada de três horas.
- Não confunda taxa em mm/h, total em mm, refletividade em dBZ e temperatura de brilho. Não converta eco em chuva medida. Janelas móveis, dias civis e intervalos horários são distintos.
- Para probabilidade e volume, recuse janela parcial quando a regra exigir período completo. Eventos futuros não podem ser notificados como condições já observadas. Uma medição histórica corrigida não inicia uma notificação retroativa.
- Para a etapa 07, respeite limites e abstenções do produto original. Use a validade absoluta da chegada, e não uma contagem reiniciada ao processar a fila. Se a aquisição foi às 14h48 e a chegada prevista às 15h15, às 15h10 restam cinco minutos. Após a janela, não diga “está chegando”.
- Se o eco já estiver no raio, mude o estado para “Sinal no entorno”. Não diga “Está chovendo na sua casa”. Se houver apenas infravermelho, desabilite o alerta de chegada. Projeções experimentais exigem adesão específica e identificação no título ou primeira linha.
- Se várias fontes apontarem o mesmo episódio, preserve evidências individuais. Agrupe lembretes locais compatíveis sem inventar consenso. Uma previsão local não cancela nem reduz um comunicado oficial.
- A elegibilidade deve ser determinística e auditável. Não dependa de LLM, geração livre de texto ou serviço pago. Registre decisão, valores, regra e motivo de supressão.

## 6. Episódios, repetição e expiração

Implemente uma máquina de estados com candidato, ativo, atualizado, encerrado, cancelado e expirado. Registre perda de cobertura como situação de informação insuficiente. Não transforme desaparecimento da fonte em fim confirmado do fenômeno.

1. Identifique um episódio local por ponto, família, janela ou trajetória e regra compatível. Use o ID estável da etapa 07 quando existir. A troca de horário da coleta não cria um novo evento. Para fonte oficial, use a identidade do emissor e cadeia de referências.
2. Evite repetição por oscilação do indicador. Exemplo configurável: iniciar com chance ≥ 70%, rearmar depois de duas publicações independentes abaixo de 60%. Duas leituras do mesmo registro não contam. Não aplique essa espera a um comunicado oficial válido.
3. Agrupe horas consecutivas elegíveis e emita resumo com o período e o maior valor horário rotulado corretamente. Atualize a central a cada mudança relevante. Não notifique cada quadro de radar.
4. Política inicial local: intervalo mínimo de 30 minutos entre mensagens equivalentes e até três notificações locais por hora por dispositivo. Revisão material de chegada, por exemplo antecipação de pelo menos 15 minutos, ou mudança de estado pode justificar atualização dentro do intervalo conforme preferência. Preserve regras próprias para atualizações e cancelamentos oficiais. Não suprima avisos oficiais distintos por causa de um limite local.
5. Expire uma regra de chegada pelo menor prazo entre validade da fonte, validade da projeção e utilidade da mensagem. Para outras regras, defina prazo por tipo e grave-o na decisão. Se houver cancelamento, invalide imediatamente trabalhos pendentes das versões anteriores.
6. Mantenha uma chave de entrega lógica por instalação, episódio, revisão notificável e tipo de mensagem. Combine índice único, reivindicação transacional, versão monotônica, tag estável e revalidação imediatamente antes do envio. Uma resposta tardia não pode reativar um episódio cancelado.
7. Documente que a aplicação pode evitar muitos duplicados, mas não garantir entrega exatamente uma vez sobre a rede. Em resultado ambíguo, registre “confirmação desconhecida” e evite novas tentativas cegas.

## 7. Preferências por dispositivo e experiência no celular

Crie uma instalação identificada por ID opaco, vinculada ao usuário ou sessão autorizada. Não use impressão digital do navegador. Em instalação pessoal sem contas, ofereça pareamento local explícito do aparelho por código curto de uso único, com expiração, limite de tentativas e aprovação no dispositivo administrador. Não permita que outra pessoa na rede gerencie inscrições alheias.

- Permita escolher sede, Aracaçu ou ambos, categorias, limiares, antecedências, raio quando suportado, aviso inicial, atualizações, cancelamentos e exibição de detalhes na tela bloqueada. Padrão de privacidade: resumo curto sem localização precisa.
- Ofereça horário silencioso opcional, por exemplo das 22h às 7h no fuso de Buri, inclusive quando cruza a meia-noite. Durante o silêncio, registre na central e não acumule uma fila de notificações vencidas. Ao terminar, reavalie eventos ainda ativos. Uma exceção para avisos oficiais exige escolha explícita e não deve tentar contornar o modo Foco ou Não Perturbe do aparelho.
- A adesão ao push não equivale a adesão a todas as regras. Permita pausar, retomar, desativar o aparelho atual e revogar outro aparelho por ação autorizada. Desabilitar uma categoria invalida seus envios pendentes.
- Antes do pedido nativo, explique finalidade e exemplos. Só solicite permissão em resposta a clique ou toque direto em “Ativar notificações neste dispositivo”. Nunca solicitar na primeira visita. Trate estados não suportado, contexto inseguro, não solicitado, permitido sem inscrição, inscrito, negado, expirado e suspenso.
- **iPhone e iPad** — orientar a adicionar o Buri Tempo à Tela de Início e abrir pelo ícone. Detectar recursos efetivos. Explicar que o suporte foi introduzido no iOS/iPadOS 16.4 para aplicações adicionadas à Tela de Início. Quando a instalação for necessária, mostrar instruções antes do pedido de permissão.
- **Android e desktop** — verificar isSecureContext, serviceWorker, PushManager e Notification. Não exigir instalação quando o navegador já oferecer Web Push sem ela. Tratar perda de permissão, mudança de navegador e reinstalação.
- Com permissão negada, não repetir o pedido automaticamente. Explique como revisar as configurações e mantenha o histórico interno acessível.
- Após consentimento, ofereça “Enviar teste a este dispositivo”. No ambiente de simulação, usar “Simular notificação” e identificar que nada saiu do sistema. Um teste real exige canal habilitado e toque explícito, texto “Teste do Buri Tempo” e destino limitado ao aparelho atual.

### 7.1 HTTPS e infraestrutura local

O backend anterior pode estar vinculado a 127.0.0.1. Um celular não acessa o computador usando o próprio localhost. Uma página HTTP no IP da rede doméstica normalmente não satisfaz o contexto seguro exigido para Web Push.

Entregue dois modos documentados:

1. **Local** — aplicação e central no computador, simulações e desenvolvimento em localhost. Não anunciar recebimento remoto por estar funcionando no desktop.
2. **Dispositivo conectado** — fornecer exemplo de configuração, sem ativá-la, para uma origem HTTPS estável e confiável no celular, com proxy reverso para a PWA e API na mesma origem, controle de acesso e certificados adequados. Distinguir uso em rede privada e acesso fora de casa. Não exigir exposição pública do banco, painel administrativo ou porta do FastAPI. Não recomendar desabilitar validação TLS.

O envio Web Push usa conexão de saída do servidor para o serviço do navegador. Acesso à tela de detalhes fora da rede doméstica depende de uma rota autorizada até a aplicação ou cache disponível. Esclareça que um computador desligado, suspenso ou sem internet não processa novos eventos. O serviço de push, o navegador e o sistema operacional podem atrasar ou impedir a apresentação. A abertura do aplicativo não é condição para cada envio, mas inscrição, permissões e infraestrutura precisam continuar válidas.

## 8. Implementação de Web Push e proteção de dados

### 8.1 Inscrição

1. Integre o fluxo ao service worker atual. Não registre dois workers concorrentes no mesmo escopo. Se o build usa geração automática, estenda-o com mecanismo compatível, preservando precache, atualização de versão e funcionamento offline. Teste na build de produção.
2. Gere as chaves VAPID localmente através de biblioteca mantida e comando administrativo separado. Não regenere em cada reinício. Sirva somente a chave pública. Guarde a privada em armazenamento restrito fora do Git, da PWA, dos relatórios e dos logs. Documente rotação e necessidade de renovar inscrições.
3. Consulte a inscrição existente antes de criar outra. Use subscribe com userVisibleOnly: true e applicationServerKey compatível. Vincule endpoint, chaves do cliente e metadados mínimos ao aparelho autorizado. Reconcile a inscrição ao reabrir o aplicativo, inclusive quando não houver evento de mudança de inscrição.
4. Trate endpoint e material de inscrição como dados confidenciais. Não inclua URLs de entrega completas no log, no histórico exportado ou em respostas de listagem. Proteja armazenamento e backups. Limite tamanho, formato, esquemas e destinos aceitos. Não permita que o servidor seja usado como encaminhador de URLs arbitrárias. Rejeite destinos locais, privados ou incompatíveis com o provedor de push configurado.
5. Proteja escritas com autenticação, vínculo de propriedade, validação de origem, proteção contra CSRF adequada à sessão e limitação de taxa. Não confie no ID de instalação enviado pelo cliente. Ao revogar, bloqueie novas entregas no servidor, tente cancelar a inscrição no navegador e remova os dados de roteamento sem apagar a auditoria mínima.
6. Sem rede, permita silenciar a apresentação interna e tentar cancelar a inscrição localmente. Marque a revogação remota como pendente até confirmação do servidor. Não prometa bloqueio remoto instantâneo sem conectividade.

### 8.2 Fila e tentativas

- Use caixa de saída persistente gravada junto com a decisão. O worker deve adquirir o item com prazo e proprietário, liberar a transação antes da chamada externa e registrar resultado depois. Revalide consentimento, regra, revisão, estado do episódio, frescor, silêncio e validade antes de cada tentativa.
- Calcule TTL em segundos inteiros pelo tempo útil restante, limitado pelo máximo da categoria. Se restar menos de um segundo, não enviar. Use prioridade de transporte de forma conservadora. Evite texto alarmista ou promessa de urgência garantida.
- Resposta 2xx do serviço significa “Aceita pelo serviço de push”. Não confundir com recebida, exibida, lida ou clicada. Registre separadamente os eventos realmente observados. Se não houver confirmação, mantenha estado desconhecido.
- Em 404 ou 410 de inscrição inválida, desative o destino e solicite nova adesão na próxima abertura. Em 401 ou 403, diagnostique configuração do remetente sem revogar inscrições em massa. Em 413, reduza para modelo mínimo uma única vez se ainda válido. Em 429 respeite Retry-After. Em falhas transitórias use espera crescente com variação aleatória, no máximo três tentativas totais e nunca depois do vencimento. Diferencie falha antes do envio de resultado ambíguo após transmissão.
- Não reenfileire o histórico ao restaurar backup ou ligar um computador após horas desligado. Reavalie apenas eventos presentes e úteis. Não gere notificações retroativas depois de nova inscrição.
- Mantenha payload pequeno e autocontido. Inclua versão, ID opaco, revisão, tipo, título, resumo, emissão, expiração, tag de episódio e rota interna validada. Não inclua coordenadas pessoais, tokens, chaves ou URLs externas de clique.

### 8.3 Service worker

No evento push, use event.waitUntil e showNotification. Não dependa de uma requisição ao servidor antes de mostrar a mensagem, pois a API local pode estar inacessível no celular. Não use push silencioso como mecanismo de consulta. Atenda à exigência de notificações visíveis das plataformas.

- Valide formato, versão, expiração e revisão conhecida. O bloqueio principal de notificações vencidas ocorre antes do envio e pelo TTL. Se uma mensagem chegar vencida ou superada, nunca reapresente a condição como atual. Quando a plataforma exigir notificação visível, use mensagem neutra de atualização sem urgência, reaproveitando a tag, com orientação para consultar a situação atual.
- Use tag estável por episódio para substituição quando suportada, sem depender exclusivamente dela. Mantenha a última revisão conhecida no IndexedDB e não deixe revisão antiga substituir informação mais recente. Não suponha suporte universal a ações, sons, vibração ou badge.
- Em notificationclick, abra ou focalize a janela correta e navegue para /avisos/{id} ou rota equivalente da mesma origem. Sem rede, mostre a cópia local com data e status de atualização. Não abra URL arbitrária do payload. Não marque como lido apenas porque o serviço aceitou o envio.
- Ao retomar o aplicativo, sincronize a situação dos episódios e encerre notificações obsoletas onde houver suporte. Não prometa remoção de mensagens já apresentadas em outro aparelho.

## 9. Banco, API, CLI e painel

### Persistência sugerida

| Entidade | Campos essenciais |
|---|---|
| alert_sources | Emissor, tipo, contrato, última consulta válida, erro, atraso e cobertura |
| alert_events | ID de origem, revisão, natureza, evidência, abrangência, validade e conteúdo permitido |
| alert_episodes | Chave estável, família, ponto, início, estado, última revisão e encerramento |
| alert_rules | Versão, parâmetros, unidade, operador, fontes, qualidade e intervalo de repetição |
| alert_decisions | Evidências, instante, resultado, regra, motivo de bloqueio e mensagem produzida |
| devices e push_subscriptions | Proprietário, instalação, consentimento, chave pública usada, dados restritos e revogação |
| notification_preferences | Localidades, categorias, limiares, fuso, silêncio e privacidade |
| notification_outbox | Chave idempotente, destino, estado, próxima tentativa, trava, expiração e revisão |
| delivery_attempts | Tentativa, resultado sanitizado, tempo e confirmação efetivamente disponível |
| inbox_state | Estado de leitura, arquivamento e interação por proprietário |

Crie índices de vencimento, próxima tentativa, ponto e episódio. Separe leitura da mensagem, cancelamento do evento e revogação do aparelho. Defina política documentada de minimização e retenção. Não apagar histórico do usuário em migração. Em restauração, iniciar com entrega suspensa e conferir revogações antes de reativar.

### Rotas locais sugeridas

| Método e rota | Resultado |
|---|---|
| GET /api/v1/alerts | Central paginada e filtros por local, tipo, origem, estado e tempo |
| GET /api/v1/alerts/{id} | Evidências, cronologia, atualização e link oficial |
| POST /api/v1/alerts/{id}/read | Marcar leitura do usuário atual |
| GET e PUT /api/v1/alert-preferences | Consultar e validar preferências próprias |
| POST /api/v1/alert-rules/preview | Simulação sem criar avisos reais ou envios |
| GET /api/v1/push/public-key | Chave pública VAPID e versão |
| POST /api/v1/push/subscriptions | Criar ou reconciliar inscrição autenticada |
| DELETE /api/v1/push/subscriptions/{id} | Revogar destino autorizado |
| POST /api/v1/push/test | Teste explícito e limitado ao dispositivo atual, com controle de taxa |
| GET /api/v1/alerts/status | Estado das fontes, fila, transporte e limitações sem segredos |

Crie comandos equivalentes aos seguintes e forneça perfis de simulação no repositório. Eles não devem enviar mensagens reais.

```powershell
python -m buri_tempo alerts doctor
python -m buri_tempo alerts sources
python -m buri_tempo alerts simulate --fixture examples/alerts/aproximacao.json
python -m buri_tempo alerts simulate --fixture examples/alerts/cancelamento.json
python -m buri_tempo alerts replay --scenario madrugada --dry-run
python -m buri_tempo alerts worker --once --dry-run
python -m buri_tempo alerts audit --episode ID
```

Separe filas simuladas das reais. Um worker em dry-run não consome trabalhos de produção. Documente geração e gestão de chaves sem imprimir a chave privada, inicialização do serviço, pausa global, diagnóstico e recuperação.

### Interface em português

- Ícone de sino com contador de itens não lidos. Centro de avisos com “Ativos”, “Histórico” e “Preferências”. Diferencie comunicado oficial, previsão, medição e projeção experimental por texto e ícone.
- Em cada cartão, mostre local, janela, fonte, horário, validade, situação e ação “Por que recebi?”. No detalhe, exiba regra acionada, evidência, limitações e cronologia.
- Inclua prévia da notificação, ajustes por dispositivo, período silencioso, demonstração e diagnóstico separado de navegador, inscrição, backend, fila e fontes.
- Mensagens exemplificativas para testes: “Aracaçu • Chance de 75% de chuva entre 16h e 17h.” e “Experimental • Um eco pode alcançar o entorno de Buri entre 15h20 e 15h40, se mantiver o movimento.” Não usar textos de teste como dados reais.
- Sem rede, indique hora da última sincronização. Não use cor como única distinção. Teste teclado, leitor de tela, zoom de 200%, movimento reduzido e larguras de 390, 768 e 1440 px.

## 10. Testes obrigatórios

Use relógio controlado, banco temporário, transporte em memória, documentos oficiais simulados identificados e navegador de teste. Bloqueie chamadas reais de entrega na suíte automatizada. Registre separadamente validação em hardware físico.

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

## 11. Piloto, documentação e aceite

1. Faça o piloto em cópia isolada com transporte falso. Use registros locais quando disponíveis, congelando o relógio e preservando proveniência. Reproduza pelo menos um evento de previsão, uma aproximação experimental, um comunicado oficial de teste, uma atualização e um cancelamento. Identifique claramente os cenários sintéticos.
2. Verifique ponta a ponta a passagem da entrada pela regra, episódio, preferência, fila, payload e abertura da central. Demonstre uma decisão positiva, uma suprimida, uma vencida e uma revogada antes da entrega. Confira que nenhum serviço real recebeu tráfego de notificação.
3. Inspecione a build de produção em navegador compatível. Teste permissão simulada, atualização do worker, cache, histórico e rota de clique. Emulação de viewport não comprova Web Push em iPhone ou Android. Não confunda teste local do worker com entrega em aparelho real.
4. Entregue roteiro de teste voluntário em iPhone/iPad, Android e desktop, com HTTPS, instalação, gesto de adesão, teste solicitado no aparelho, aplicativo fechado, verificação do clique, pausa, revogação e conferência do estado. Diferencie “implementado”, “simulado”, “testado no navegador” e “confirmado em dispositivo físico”. Não dispare mensagens reais para completar o roteiro.
5. Rode lint, tipos, testes, build, migração, restauração e regressão. Registre comandos, versões, códigos de saída, capturas quando possíveis e impedimentos. Corrija falhas reproduzíveis antes de concluir.

### Documentos e arquivos a entregar

- README em português com instruções para Windows PowerShell e Linux/macOS, requisitos do celular e diferença entre operação local e remota.
- docs/alertas-regras.md com regras, estados, exemplos, política de repetição, fontes e controles de qualidade.
- docs/web-push.md com HTTPS, arquitetura, consentimento, chaves, inscrições, diagnóstico, revogação e limitações de entrega.
- docs/alertas-operacao.md com inicialização, parada, falhas, monitoramento, recuperação e procedimento para suspender todos os envios.
- docs/validacao-etapa-08.md com E08-01 a E08-52 e situação de cada cenário: aprovado, falhou ou não executado. Identifique evidência real e simulada.
- .env.example sem segredos, exemplos de regras e cenários isolados de simulação.
- docs/contrato-etapa-09.md reservando uma categoria independente de boletins de tendência climática. Não transformar tendências sazonais em alerta imediato nem implementar a etapa seguinte.

### Critérios finais

- [ ] Central funcional mesmo sem inscrição Web Push.
- [ ] Comunicados oficiais separados de previsões e projeções experimentais.
- [ ] Sem repetição por quadro, notificações antigas na retomada ou mensagens sem consentimento.
- [ ] Cada decisão é rastreável até a fonte, a regra e a revisão aplicadas.
- [ ] Chaves, endpoints e preferências estão protegidos e a revogação foi testada.
- [ ] Automação, dispositivos e fontes são descritos conforme o que foi efetivamente verificado.
- [ ] Nenhuma mensagem real foi enviada durante os testes automáticos.

Na resposta final, informe o que funciona localmente, quais fontes oficiais foram validadas, o estado real do Web Push, como habilitá-lo no próprio aparelho e o que ainda exige teste físico ou infraestrutura. Não afirme que o usuário receberá notificações no celular apenas porque a aplicação compilou. Não avance para a etapa 09.
