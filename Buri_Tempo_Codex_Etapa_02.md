# Buri Tempo — Etapa 02 de 10
## Banco de dados, coleta automática 24 horas e histórico de previsões

**Instrução ao Codex** — Implemente esta etapa no repositório aberto. Entregue o serviço de coleta, o banco migrável, a API local, a integração com a interface, o histórico consultável, a instalação automática opcional, os testes e o manual de operação. Execute a aplicação e verifique o resultado. Não encerre a tarefa apenas com o planejamento.

## 1. O que deve funcionar ao final

Com o computador ligado, conectado e com o serviço instalado, o Buri Tempo deve consultar os dois pontos de Buri a cada hora, mesmo sem navegador aberto ou usuário conectado. A abertura da interface deve ler a última coleta local sem disparar dez requisições externas. A consulta de uma previsão antiga deve continuar reproduzível depois que novas previsões chegarem.

Exemplo de aceite — às 8h o GFS previa 2 mm para a hora encerrada às 16h. Às 11h passou a prever 7 mm. Ao consultar o que estava disponível às 9h, o usuário deve encontrar 2 mm. O histórico de revisões deve mostrar as duas previsões, com seus horários de coleta. Nenhuma das duas representa chuva observada.

**Limites** — iniciar o arquivo prospectivo a partir da instalação. A etapa 03 importará séries históricas. A etapa 04 integrará estações. Nesta entrega, não treinar modelos, calcular taxas de acerto, baixar arquivos históricos em massa, simular medições, enviar alertas ou implementar radar. A coleta depende do computador acordado, da internet e da disponibilidade da fonte. Registre períodos perdidos com transparência.

## 2. Inspeção inicial e escolhas técnicas

1. Leia AGENTS.md aplicáveis, README, estado do Git, documentação, contratos, testes e versões instaladas. Localize Buri_Tempo_Codex_Etapa_01.md, Buri_Tempo_Plano.md e o cliente existente quando disponíveis. Preserve alterações do usuário. Não sobrescreva o protótipo nem recrie uma PWA já implementada.
2. Faça um diagnóstico breve do que realmente existe. Execute a suíte anterior antes das mudanças e separe falhas preexistentes das regressões. Se houver apenas HTML, conecte uma cópia funcional ao serviço. Se não houver cliente, entregue uma interface mínima para consultar e comparar as coletas, identificando o que falta da etapa 01.
3. Em projeto novo de backend use Python 3.12 ou versão compatível disponível, FastAPI, Uvicorn, HTTPX, Pydantic, SQLAlchemy 2, Alembic, SQLite e pytest. Inclua tzdata para Windows. Fixe dependências reproduzíveis. Reaproveite componentes equivalentes existentes.
4. Adote SQLite local como no plano técnico, com arquivo em disco local persistente, WAL, chaves estrangeiras em cada conexão, busy_timeout e transações curtas. Não grave em pasta temporária, compartilhamento de rede ou diretório servido como estático. Se PostgreSQL já estiver em uso, preserve o banco, adapte bloqueios, migrações e backup e documente a escolha. Não exija dois bancos ou TimescaleDB.
5. Separe o processo da API do coletor. Prefira o agendador do sistema chamando um comando de execução única. Não inicie tarefas em cada worker HTTP nem use o service worker do navegador como relógio. Não torne Docker, serviços de nuvem, tokens ou assinaturas obrigatórios.
6. Sirva a build de produção e a API pela mesma origem local. Em desenvolvimento use proxy do Vite para /api. Por padrão escute apenas 127.0.0.1. Não exponha a rede local ou a internet, altere firewall, publique código ou instale serviços privilegiados sem autorização.

Organização sugerida em backend/ com pacote buri_tempo, módulos config, providers, domain, storage, collector, api e cli, além de migrations/, tests/, scripts/ e docs/. Mantenha os caminhos configuráveis. Inclua .env.example e ignore dados locais, backups, ambientes virtuais e logs no Git.

## 3. Reutilizar a fonte da etapa 01

Confira a [Forecast API](https://open-meteo.com/en/docs), [termos de uso](https://open-meteo.com/en/terms) e [atualização dos modelos](https://open-meteo.com/en/docs/model-updates) na implementação. Registre a data da verificação. Uso pessoal não comercial e gratuito. Preserve atribuição ao Open-Meteo e provedores e indique transformações.

| Ponto | Latitude | Longitude |
|---|---:|---:|
| buri-sede | -23.80000 | -48.58333 |
| aracacu | -23.71667 | -48.48333 |

Use GET https://api.open-meteo.com/v1/forecast com latitude, longitude, timezone=GMT, timeformat=unixtime, forecast_days=8, temperature_unit=celsius, wind_speed_unit=kmh e precipitation_unit=mm. Monte a URL com um único parâmetro hourly. Consulte cada combinação de ponto e produto separadamente.

| Produto | models | hourly |
|---|---|---|
| ECMWF IFS | ecmwf_ifs | Grupo A |
| NOAA GFS | gfs_global | Grupo A |
| DWD ICON | icon_global | Grupo A |
| ECCC GEM | gem_global | Grupo A |
| Automático | omitir | precipitation_probability |

**Grupo A** — temperature_2m, relative_humidity_2m, dew_point_2m, apparent_temperature, precipitation, pressure_msl, cloud_cover, wind_speed_10m, wind_direction_10m, wind_gusts_10m, shortwave_radiation, cape.

- Preserve identificadores, unidades, tipos de agregação e regras de validação da etapa 01. Valide JSON, hourly.time, hourly_units, vetores, conflitos, intervalos e números finitos. Não transforme null em zero. Isole campos inválidos sem perder as demais séries utilizáveis.
- Armazene todos os horários devolvidos, inclusive anteriores à consulta, mas marque sua relação temporal. Para o painel operacional selecione até 168 horas a partir da próxima hora cheia. Não preencha horizontes ausentes.
- Use UTC internamente, ISO 8601 com Z na API e America/Sao_Paulo na interface. Diferencie instantâneos de temperatura, soma horária de chuva, máxima horária de rajada e média horária de radiação. Para chuva encerrada às 00h, o intervalo pertence ao dia local anterior.
- A chance automática permanece separada das quatro séries individuais. A mediana deve usar valores disponíveis na mesma janela, sem arredondamento intermediário. Não calcule mediana de direção angular. Reutilize cálculos do cliente quando possível. Havendo duas implementações, valide ambas com as mesmas amostras.

## 4. Banco de dados e integridade

Crie uma migração inicial e um diagrama em docs/banco.md. A estrutura abaixo descreve responsabilidades mínimas. Adapte nomes às convenções do projeto.

| Entidade | Campos e restrições essenciais |
|---|---|
| points | id estável, nome, coordenadas solicitadas, fuso e versão da configuração |
| cycles | id, slot UTC, origem, início real, fim, estado, versão do coletor e configuração. Unicidade do ciclo horário automático por slot |
| attempts | ciclo, ponto, produto, nº da tentativa, início, fim, HTTP, duração, tipo de erro, próxima tentativa e URL sanitizada |
| payloads | identificador SHA-256 do corpo original, conteúdo gzip em BLOB, tamanho bruto e comprimido, tipo de mídia e data de inclusão |
| snapshots | ciclo, ponto, produto, tentativa aceita, hash bruto, coordenadas solicitadas e retornadas, altitude, unidades, fetched_at, issued_at opcional, versão do adaptador, estado e diagnóstico. Uma resposta aceita por ciclo, ponto e produto |
| forecast_hours | snapshot, valid_at UTC, valores numéricos anuláveis por variável e qualidade por campo. Chave única por snapshot e valid_at |
| publications | id, ciclo, ponto, available_at, estado, lista imutável de snapshots, versão do algoritmo, janela inicial e metadados necessários para reproduzir o painel |
| scheduler_state | trava com proprietário, validade, último sinal de atividade, pausa por cota e última execução |
| gaps | intervalo UTC sem coleta, motivo conhecido ou desconhecido, instante de detecção e situação |

Use uma linha por horário e produto com colunas para o grupo de variáveis ou justifique estrutura de volume equivalente. Não replique o JSON inteiro em cada horário. Mantenha dicionário versionado contendo unidade, duração, agregação e convenção temporal de cada variável. Disponibilize início e fim do intervalo na API. Para instantâneos, ambos coincidem.

Crie índices para publicações por ponto e disponibilidade, snapshots por ponto, produto e coleta, horários por validade e snapshot, tentativas por ciclo e estado. Valide os planos das consultas principais com dados representativos. Inclua testes de unicidade e integridade referencial.

### Regras que protegem o histórico

- Diferencie slot planejado, tentativa real, recebimento do corpo, emissão pelo modelo, validade meteorológica e disponibilização ao usuário. Nunca derive emissão de generationtime_ms, hora agendada ou calendário teórico. Sem dado comprovado, issued_at deve ser null.
- Registre o instante efetivo de publicação depois de validar e persistir os dados. Nunca retrodate disponibilidade. A consulta retrospectiva só pode selecionar publicações finalizadas disponíveis até o corte informado. Uma resposta recebida antes do corte, mas publicada depois, ainda não estava disponível.
- Guarde o corpo original retornado pelo cliente HTTP antes de reserializar o JSON. Calcule SHA-256 sobre esses bytes, compacte e deduplique por conteúdo. Respostas iguais em horários diferentes devem compartilhar o BLOB e manter snapshots distintos. Preserve a proveniência, inclusive quando as células retornadas forem iguais para os dois pontos.
- Grave corpo, snapshot e valores aceitos em uma transação por produto. Faça HTTP fora da transação. Em falha, reverta o conjunto incompleto e registre a tentativa separadamente. Não reescreva publicação finalizada. Se houver correção, crie revisão vinculada e preserve o original.
- Uma previsão recebida depois do instante previsto não pode contar como previsão antecipada. Marque intervalos já iniciados na coleta e na publicação. Para futura avaliação prospectiva de chuva, identifique separadamente previsões disponíveis antes ou no início do intervalo. Não apresente tempo até a validade como antecedência de emissão quando a rodada for desconhecida.
- Para reprodução histórica, salve resumo publicado, participantes, cortes, versão dos cálculos e dados de origem. Se a tela usar relógio móvel, registre a janela da publicação e diferencie-a da janela recalculada na consulta. Não afirme conhecer qual tela uma pessoa efetivamente abriu.
- Não apague histórico automaticamente. Não execute reset destrutivo na inicialização. Teste atualização de banco existente com dados preservados.

## 5. Ciclo de coleta

Defina execução horária em UTC no minuto 10 como padrão configurável. É uma decisão operacional, sem garantia de que todos os modelos terão nova rodada naquele minuto. Em instalação nova execute uma primeira coleta imediata, associada ao último slot devido, com os tempos reais. Garanta que reiniciar o serviço não repita o slot concluído.

1. Obtenha trava exclusiva atômica no banco. Use prazo renovável, identificação da execução e conferência de propriedade antes de gravar. Uma segunda instância deve sair sem chamadas externas. Após queda, retome o ciclo incompleto sem duplicar produtos aceitos.
2. Determine o slot devido, registre intervalos perdidos desde o último ciclo conhecido e faça apenas a coleta atual. Não solicite a previsão de hoje para preencher uma lacuna de ontem.
3. Processe dez combinações com concorrência limitada, por exemplo três requisições simultâneas. Use prazo total por tentativa de 25 segundos, no máximo uma repetição para falha transitória ou 5xx, espera progressiva com variação aleatória e limite global de duração inferior ao intervalo horário.
4. Em 400, registre o parâmetro ou erro sanitizado e não repita automaticamente. Em 429, respeite Retry-After em segundos ou data HTTP, suspenda novas consultas ao provedor e persista o bloqueio entre reinícios. Se faltar o cabeçalho, aplique pausa conservadora configurável. Nunca alterne IPs ou chaves para contornar limites.
5. Registre as tentativas até quando falharem. Diferencie indisponibilidade, falha de contrato, atraso, pausa por cota e ausência de dados. A queda de um produto não deve impedir a coleta dos outros.
6. Finalize por ponto. Publique conjunto completo ou parcial do mesmo ciclo. Se apenas a chance existir, mostre somente esse produto com aviso. Se nenhum produto tiver dados futuros utilizáveis, preserve a última publicação válida com sua data original e indique a falha recente. Não misture snapshots antigos na nova mediana.
7. Registre duração, contagens, erros e bytes. Libere a trava ao terminar. Em interrupção, preserve o que foi confirmado e deixe a recuperação possível.

Em condições normais são 10 requisições por ciclo, 240 por dia e 7.200 em 30 dias. Isso é contagem HTTP. Verifique a ponderação de variáveis e horizonte prevista nos termos. Inclua retentativas, verificações ao vivo e uso manual no orçamento. Implemente teto configurável e persistente com margem. Não prometa gratuidade irrestrita.

## 6. API e integração com a PWA

Disponibilize rotas versionadas. Use validação de ponto, produto, datas UTC, paginação e tamanho máximo de consultas. Não aceite URLs, SQL, arquivos ou comandos arbitrários. Não devolva stack traces, segredos ou caminhos locais. Documente exemplos de resposta e códigos HTTP.

| GET | Resultado |
|---|---|
| /api/v1/health | Processo, banco, migração e situação da coleta em campos distintos |
| /api/v1/points | Pontos configurados |
| /api/v1/forecast/latest?point=buri-sede | Última publicação utilizável e situação da tentativa mais recente |
| /api/v1/forecast/as-of?point=buri-sede&at=2026-12-21T12:00:00Z | Última publicação disponível até o instante indicado |
| /api/v1/history?point=buri-sede&limit=24 | Publicações paginadas da mais recente para a mais antiga |
| /api/v1/publications/{id} | Consulta imutável com origens e consenso publicado |
| /api/v1/revisions?point=buri-sede&product=gfs_global&valid_at=2026-12-21T19:00:00Z | Evolução de uma previsão para o mesmo instante de validade |
| /api/v1/collector/status | Último ciclo, próximo horário, cobertura, lacunas e erros recentes |
| /api/v1/publications/{id}/export | JSON da publicação com originais, metadados e atribuições |

O exemplo de data é ilustrativo. Responda 404 com código legível quando o corte anteceder o arquivo. Nunca use a publicação atual como substituta. Limite as páginas, por exemplo a 100 registros, use cursor estável e carregue os dados brutos apenas sob demanda. Rotas GET não podem iniciar coletas. A coleta operacional manual deve usar CLI local e respeitar a trava e as cotas.

### Alterações visíveis

- No modo conectado ao serviço, desative as consultas automáticas diretas do navegador ao Open-Meteo. “Atualizar” relê a API local. Mostre o horário da coleta e o da leitura separadamente. Revalide quando a aba voltar ao foco e após o horário esperado da publicação. Não multiplique chamadas externas por usuário.
- Preserve a PWA, os dois pontos, gráficos, comparação, exportação e o último conjunto em IndexedDB. Se a API cair, use o cache local identificado. Não altere a data de coleta ao ler o cache. Preserve o modo direto anterior apenas como configuração explícita e separada, sem alternância silenciosa ou gravação no histórico oficial.
- Crie a aba **Histórico** com filtro de ponto, data e hora local, lista paginada, indicação de cobertura e ação “Ver previsão publicada”. Abra uma visão claramente identificada como histórica, com retorno à previsão atual. Para um horário futuro ou passado selecionado, permita comparar as revisões disponíveis do mesmo produto e instante.
- Crie **Estado da coleta** com último sucesso por ponto, produtos recebidos de cinco, horário previsto, idade dos dados, lacunas e erro legível. Diferencie API acessível de coletor em dia. Não sinalize normalidade apenas porque o servidor respondeu.
- Mantenha a compatibilidade com o JSON anterior. Acrescente identificadores de ciclo e publicação, origem e versão. Versione mudanças incompatíveis. Teste o cache do service worker para impedir que uma resposta antiga se passe por latest atual.

## 7. Operação local, instalação e recuperação

Implemente os comandos abaixo ou equivalentes documentados. Para projeto novo, disponibilize backend/requirements.txt com versões fixadas e execução a partir de backend/. No Windows, não dependa da ativação do ambiente virtual. Exemplo de contrato de operação em PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m buri_tempo collect --once
.\.venv\Scripts\python.exe -m buri_tempo status
.\.venv\Scripts\python.exe -m buri_tempo serve --host 127.0.0.1 --port 8000
```

Ajuste as instruções à versão real usada. Inclua a construção da interface e a URL de acesso. Explique como executar em outro terminal os comandos de manutenção. Em Linux e macOS, documente os equivalentes com .venv/bin/python.

- **Windows prioritário** — entregue scripts PowerShell de instalação, consulta e remoção das tarefas nomeadas do Buri Tempo. Uma inicia a API no boot, outra executa o coletor de hora em hora e ao recuperar horário perdido. Configure caminhos absolutos, diretório de trabalho, conta com permissões mínimas, execução sem sessão interativa quando configurada, prevenção de sobreposição, reinício da API após falha e saída redirecionada para log rotativo. Não dependa de unidade de rede mapeada, terminal aberto ou senha em arquivo. Confira que as duas tarefas usam o mesmo banco. Trate caminhos com espaços e acentos.
- **Linux e macOS** — forneça exemplos equivalentes com systemd service/timer e launchd respectivamente. Diferencie inicialização do sistema e login do usuário. Em todos os casos, o cálculo do slot UTC pertence ao coletor. Se o computador acordar fora do horário, registrar lacunas e coletar só o último slot devido.
- Scripts devem permitir inspecionar a configuração antes da instalação, ser idempotentes e remover somente tarefas próprias sem excluir banco, configurações ou backups. Não instale persistência no computador do usuário durante os testes sem autorização. Use ambiente isolado e indique se o teste real de boot ficou pendente.
- Disponibilize comandos status, doctor, backup, verify-backup e restore. Em SQLite use a API de backup consistente, incluindo alterações em WAL. Nunca copie somente o arquivo principal em uso. Em PostgreSQL use ferramentas próprias. Gere manifesto com versão da aplicação, migração, instante e hash. Teste integridade, chaves estrangeiras, contagens e reprodução de uma publicação após restauração em diretório temporário.
- Automatize backup diário local em destino configurável, evitando duas cópias no mesmo dia. Não substitua banco ativo em restauração normal. Exija destino novo e documente troca segura com serviços parados e cópia prévia. Não elimine históricos ou backups existentes por padrão. Oriente a manter cópia em outra unidade.
- Implemente logs estruturados com rotação, identificadores de ciclo, ponto, produto, duração e resultado. Não registrar corpos completos nos logs. Monitore espaço livre e tamanho do banco. Em falta de espaço, preserve os dados anteriores e informe claramente o erro.
- Meça crescimento com dados de teste. Uma consulta completa de oito dias pode gerar 192 horários por produto, até 1.920 linhas por ciclo e 46.080 por dia no desenho largo sem deduplicação de séries. Relate projeção para 30 e 365 dias, incluindo índices, respostas compactadas e backups em separado. Identifique estimativas e amostra utilizada.

## 8. Plano de testes e evidências

Use relógio injetável, servidor HTTP simulado, banco temporário real em disco e processos separados para concorrência. Não dependa da internet nos testes de rotina. Mantenha amostras pequenas sem credenciais. Testes ao vivo são separados e entram no orçamento de chamadas.

| ID | Situação | Aceite |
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

### Verificação final

1. Execute lint, tipos, testes de backend, testes anteriores do frontend, build e testes de navegador. Documente os comandos exatos, versões, códigos de saída e falhas restantes.
2. Faça uma coleta real controlada em banco de teste separado. Verifique os dez resultados, datas, unidades, coordenadas retornadas, número de horários, hash de um corpo e uma mediana calculada independentemente. Repita no mesmo slot e confirme ausência de novos acessos externos.
3. Execute teste acelerado com pelo menos dois disparos independentes pelo mecanismo de agendamento em ambiente isolado, com fonte simulada, sem aba aberta. Reinicie a API e confirme a consulta do primeiro ciclo. Um teste acelerado não comprova 24 horas reais de estabilidade.
4. Forneça roteiro de acompanhamento das primeiras 24 horas reais, com comando que liste slots devidos, completos, parciais, falhos e ausentes, além de cobertura por produto. Diferencie execução, sucesso da coleta e disponibilidade dos modelos. Não declare operação contínua sem evidência.
5. Se a rede ou o sistema operacional impedir uma verificação, conclua as demais, registre o impedimento e os comandos de validação pendentes. Não crie resultados fictícios.

## 9. Entrega obrigatória

- [ ] Backend e CLI funcionais, dependências fixadas, migrações e configuração de exemplo.
- [ ] Coletor executável sem navegador, com trava, retomada, pausas por cota e registro de lacunas.
- [ ] API local, PWA integrada, histórico, comparação de revisões, estado e exportação.
- [ ] Scripts de instalação e remoção, backup e restauração verificada em destino separado.
- [ ] README em português com instalação desde o zero, atualização de instalação existente, comandos de uso diário e solução de falhas.
- [ ] docs/banco.md, docs/api.md, docs/operacao.md e docs/validacao-etapa-02.md com evidências dos testes E02-01 a E02-28, resultados reais e pendências.
- [ ] Registro das limitações do arquivo prospectivo para a futura etapa 03. Reservar a origem prospective_live para esta coleta e diferenciar futuras importações históricas. Não preencher lacunas com dados reconstruídos sem identificação.

Na resposta final, informe o que foi implementado, localização dos dados e backups, como abrir o painel e verificar a próxima execução. Diga explicitamente se o agendamento está instalado e ativo ou se apenas os scripts foram entregues. Separe testes simulados, verificações reais e pendências. Corrija problemas reproduzíveis antes de encerrar. Não avance para a etapa 03.
