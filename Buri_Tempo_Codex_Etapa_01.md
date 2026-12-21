# Buri Tempo — Etapa 01 de 10
## Aplicação web instalável e comparação de previsões para Buri/SP

**Instrução para o Codex** — Implemente esta etapa no repositório aberto. Entregue código funcional, testes executados e documentação de operação. Faça as alterações, execute a aplicação, inspecione o resultado e corrija os problemas encontrados. Um plano ou uma tela estática isolada não concluem a tarefa.

## 1. Resultado esperado

Em um celular, o usuário deve conseguir escolher a sede de Buri ou Aracaçu, descobrir em quais horas a chuva é mais provável, verificar quanto cada modelo prevê e identificar rapidamente se os dados estão atualizados. No computador, deve conseguir comparar todas as variáveis e exportar a consulta para conferência.

Adote o roteiro de dez etapas. Esta etapa corresponde à interface e comparação. O documento Buri_Tempo_Plano.md, se presente, tem outra numeração. Aproveite o levantamento de estações dele na seção 9. O HTML original é uma referência funcional. Preserve-o se estiver no repositório. Este documento contém o necessário para começar mesmo sem os dois arquivos.

**Restrições de produto**

- Usar somente dados públicos disponíveis gratuitamente para o uso pretendido. Assumir uso pessoal não comercial. Sem chave paga, cartão, assinatura, rastreamento ou cadastro obrigatório. Revisar os termos antes de monetização ou ampliação de tráfego.
- Rodar localmente em Windows, Linux e macOS com ferramentas gratuitas. A consulta aos provedores exige internet. Com a rede indisponível, permitir consultar a última previsão salva, identificando sua idade.
- Exibir em português brasileiro, unidades métricas e horário de Buri. Priorizar chuva, temperatura e confiabilidade da informação.
- Nunca inventar leituras, acurácia, horários de rodada ou avisos. Dados de teste só podem aparecer nos testes ou em um modo de demonstração explicitamente identificado e separado do ambiente normal.
- Adiar banco histórico, coleta contínua com a tela fechada, treinamento, pesos aprendidos, radar, satélite, alertas push, mapas e previsão sazonal. Não criar menus inativos para essas entregas. Preparar interfaces para receber esses dados depois.

## 2. Começo da execução

1. Leia AGENTS.md aplicáveis, README, manifests, arquivos de configuração e estado do Git. Identifique a raiz correta. Preserve alterações do usuário. Não reinicialize um projeto existente, não remova arquivos pessoais e não publique externamente.
2. Se houver implementação, aproveite componentes e convenções compatíveis. Se houver apenas o protótipo ou o diretório estiver vazio, crie a aplicação na raiz sem sobrescrever os documentos. Evite uma pasta de projeto duplicada.
3. Para projeto novo, use React, TypeScript estrito, Vite, CSS responsivo, vite-plugin-pwa com Workbox, IndexedDB, Vitest, Testing Library e Playwright. Use SVG acessível ou biblioteca gráfica gratuita com licença compatível. Escolha versões estáveis compatíveis com o Node LTS disponível e registre a versão testada. Preserve o gerenciador existente ou use npm e versione o lockfile.
4. Implemente primeiro uma consulta vertical completa para Buri, com normalização, horário e exibição. Em seguida acrescente os outros modelos, Aracaçu, comparações, persistência, PWA, exportação e testes. Não interrompa ao terminar o primeiro fluxo.
5. A arquitetura inicial pode ser inteiramente estática, com fetch direto. Verifique em navegador se a origem permite leitura. Se necessário e permitido pelo provedor, use um intermediário local mínimo com lista fixa de parâmetros e destino, documentando sua execução. Não use proxies públicos de terceiros.

### Organização sugerida

| Módulo | Responsabilidade |
|---|---|
| src/config | Pontos, modelos, variáveis, unidades e limites |
| src/providers/openMeteo | Montagem de URL, HTTP, validação do contrato e adaptação |
| src/domain | Horários, intervalos, medianas, divergências e resumos |
| src/storage | Persistência versionada, recuperação, expiração e migração |
| src/features/forecast | Cartões, seletor, gráficos, tabela e exportação |
| src/features/sources | Origem, termos, pontos e situação das consultas |
| public | Ícones locais e recursos estáticos |
| tests | Amostras, testes de domínio, integração e navegação |
| docs | Contrato de dados, inventário e relatório de validação |

Mantenha cálculos independentes da interface e do provedor. Exponha uma função de consulta que receba ponto, produto e AbortSignal. Injete relógio e cliente HTTP nos módulos de teste.

## 3. Pontos de previsão

| Identificador estável | Nome exibido | Latitude | Longitude | Referência cadastral |
|---|---|---:|---:|---|
| buri-sede | Buri • Sede | -23.80000 | -48.58333 | E5-051 |
| aracacu | Aracaçu | -23.71667 | -48.48333 | E5-074 |

Comece pela sede e lembre a última escolha no dispositivo. Não solicite GPS. Guarde o ponto solicitado e, separadamente, as coordenadas e a altitude retornadas por cada produto. Mostre esses detalhes em Fontes. Explique que o modelo representa uma área próxima e pode usar a mesma célula para pontos distintos. Não atribua as previsões a medições dos postos.

## 4. Contrato da fonte de previsão

Confira antes da implementação a [documentação da Forecast API](https://open-meteo.com/en/docs), os [termos](https://open-meteo.com/en/terms) e os [horários de atualização](https://open-meteo.com/en/docs/model-updates). Registre data da consulta e eventuais diferenças. Não assuma que todas as variáveis ou todos os horizontes existem em todos os produtos.

**Endpoint** — GET https://api.open-meteo.com/v1/forecast

| Produto | Parâmetro models | Uso |
|---|---|---|
| ECMWF IFS | ecmwf_ifs | Comparação |
| NOAA GFS | gfs_global | Comparação |
| DWD ICON | icon_global | Comparação |
| ECCC GEM | gem_global | Comparação |
| Automático Open-Meteo | omitir o parâmetro | Somente precipitation_probability |

Faça uma chamada por produto para o ponto ativo, com as variáveis agrupadas. O produto automático pode compartilhar fontes com os modelos individuais. Nunca o conte como quinto modelo independente. Construa os parâmetros com URLSearchParams, um único hourly por chamada, valores separados por vírgulas.

Exemplo reproduzível para a sede, em uma linha:

```text
https://api.open-meteo.com/v1/forecast?latitude=-23.8&longitude=-48.58333&timezone=GMT&timeformat=unixtime&forecast_days=8&temperature_unit=celsius&wind_speed_unit=kmh&precipitation_unit=mm&models=ecmwf_ifs&hourly=temperature_2m,relative_humidity_2m,dew_point_2m,apparent_temperature,precipitation,pressure_msl,cloud_cover,wind_speed_10m,wind_direction_10m,wind_gusts_10m,shortwave_radiation,cape
```

Para a chance de chuva use os mesmos parâmetros espaciais e temporais, remova models e substitua hourly por precipitation_probability. Se o provedor rejeitar uma variável, confirme o motivo e ajuste a matriz de suporte. Não substitua um modelo indisponível por outro sob o mesmo nome.

| Campo | Exibição | Significado temporal |
|---|---|---|
| temperature_2m | Temperatura em °C | Instante |
| relative_humidity_2m | Umidade em % | Instante |
| dew_point_2m | Ponto de orvalho em °C | Instante |
| apparent_temperature | Sensação térmica em °C | Instante |
| precipitation | Precipitação em mm | Soma da hora anterior |
| precipitation_probability | Chance de precipitação em % | Evento na hora anterior, conforme definição do provedor |
| pressure_msl | Pressão ao nível do mar em hPa | Instante |
| cloud_cover | Cobertura de nuvens em % | Instante |
| wind_speed_10m | Vento a 10 m em km/h | Instante |
| wind_direction_10m | Direção de origem em graus e setor | Instante |
| wind_gusts_10m | Rajada a 10 m em km/h | Máxima da hora anterior |
| shortwave_radiation | Radiação solar em W/m² | Média da hora anterior |
| cape | Energia potencial convectiva em J/kg | Instante |

Verifique o limiar do evento de precipitação na documentação antes de exibi-lo. CAPE isolado não fundamenta um alerta. Evite chamar a pressão reduzida ao nível do mar de pressão medida no local.

### Validação e estrutura interna

- Verifique HTTP, JSON, mensagens de erro do provedor, hourly.time, hourly_units, comprimento dos vetores e unidades. Converta segundos Unix em milissegundos uma única vez. Trate campos opcionais ausentes como indisponíveis. Rejeite ou isole séries desalinhadas. Não desloque índices para preencher buracos.
- Recuse valores não finitos e percentuais fora de 0–100. Trate chuva e velocidades negativas como inválidas. Preserve zeros. Aceite temperaturas negativas. Ordene pelo instante, elimine duplicatas idênticas e sinalize conflitos sem escolher silenciosamente um valor.
- Não converta null em zero. Mantenha o dado original para auditoria. Separe validação por variável e por produto. Um erro isolado em CAPE não deve inutilizar temperatura e chuva.
- Guarde horário de recuperação de cada produto. O tempo de processamento da API não informa a hora de emissão. Preencha a emissão com null quando desconhecida.

Contrato mínimo sugerido, ajustável com testes e documentação:

```ts
type PointId = 'buri-sede' | 'aracacu'
type Product = 'ecmwf_ifs' | 'gfs_global' | 'icon_global' | 'gem_global' | 'auto'
type Status = 'ok' | 'partial' | 'failed' | 'cached'
interface Series {
  pointId: PointId
  product: Product
  requested: { lat: number, lon: number }
  returned: { lat: number, lon: number, elevationM: number | null } | null
  fetchedAtUtc: string | null
  issuedAtUtc: string | null
  status: Status
  units: Record<string, string>
  hours: Array<{ validAtUtc: string, values: Record<string, number | null> }>
  issues: string[]
}
```

Use ISO 8601 com Z nos campos UTC exportados. Para produtos com falha, registre a tentativa e o motivo sanitizado. Não invente horário de coleta bem-sucedida.

## 5. Regras de cálculo

### Tempo e agrupamento

1. Capture o instante de referência uma vez por atualização. Comece na próxima hora cheia estritamente futura. Gere até 168 horários em UTC de uma em uma hora. Associe todas as séries por instante UTC e ponto. Exiba somente os horizontes reais, com lacunas visíveis.
2. Formate com Intl.DateTimeFormat, locale pt-BR, timeZone America/Sao_Paulo e ciclo de 00 a 23. Não dependa do fuso do computador nem subtraia três horas manualmente. Teste também em navegador configurado em outro país.
3. Às 12h20, o cartão de 13h descreve temperatura às 13h e chuva de 12h a 13h. Informe que a primeira janela já começou. Não apresente o volume da hora inteira como chuva que ainda vai cair.
4. Para os cartões diários, use a data local de início de cada intervalo de chuva. O valor que termina às 00h do dia seguinte fecha o dia anterior. Agrupe temperaturas pela data local do instante. Diferencie esses casos no detalhe da meia-noite. A seleção de uma janela deve apontar para o mesmo instante em todos os componentes.
5. A janela móvel de sete dias pode alcançar oito datas civis. Não descarte horas para caber em sete cartões. Identifique períodos parciais e a quantidade de horas disponíveis por variável. Calcule a duração do dia pelos limites civis no fuso escolhido.

### Consenso e divergência

- Para cada variável escalar no mesmo horário, use a mediana dos valores finitos dos quatro modelos individuais. Com quantidade par, tire a média dos dois centrais. Calcule antes de arredondar. Exiba mínimo, máximo e número de participantes por variável.
- Com apenas um valor, exiba-o como “Modelo único”, sem faixa ou alegação de consenso. Sem valores, exiba “—” e texto acessível “Indisponível”. Com menos de quatro, sinalize cobertura parcial.
- Para direção do vento exiba os modelos separadamente. Não faça mediana aritmética de ângulos. Para vento calmo, não sugira uma direção predominante.
- Mostre a chance horária fornecida pelo produto automático separada do volume mediano. Se faltar, exiba “Chance indisponível”. Nunca estime essa chance pela fração dos modelos que indicam chuva. Quando a mediana for zero e algum modelo indicar precipitação, mostre quantos indicam chuva e a faixa.
- A faixa mínimo–máximo expressa divergência. Não rotule como margem de erro, intervalo de confiança, taxa de acerto ou probabilidade de tempestade.
- Para chuva diária, some os intervalos completos de cada modelo e depois calcule a mediana dos totais comparáveis. Não misture janelas diferentes. Em dia parcial, delimite uma janela comum, informe início e fim e exclua modelos com buracos nessa janela. Sem cobertura suficiente, omita o acumulado e explique. Não extrapole o restante do dia.
- Para mínima e máxima, use extremos horários de cada modelo no período completo indicado e depois mediana dos extremos por tipo. Identifique extremos parciais. Se mostrar o maior percentual horário, escreva “Maior chance em uma hora” e o intervalo. Não some nem multiplique percentuais para gerar chance diária.
- Formate em pt-BR, em geral com uma casa decimal para temperatura, chuva e vento. Exiba valores positivos de chuva menores que 0,1 como “< 0,1 mm”. Percentuais inteiros. Não arredonde o JSON bruto.

## 6. Experiência de uso

A tela inicial deve responder primeiro a “quando pode chover?” e “quanto os modelos divergem?”. Use fundo claro, azul profundo, destaque em verde-petróleo e contraste legível. Preserve o nome Buri Tempo. Evite imagens externas, fontes remotas e decoração que atrase a leitura.

1. **Cabeçalho** — seletor de local, última coleta bem-sucedida, botão Atualizar, indicação de conexão e contagem de modelos disponíveis. Mostre o horário da última tentativa separadamente se falhar.
2. **Resumo da hora** — data, hora, intervalo da precipitação, temperatura, sensação, chance, volume mediano e faixa. Deixe explícito “Previsão”. Mostre umidade, vento, rajadas e nuvens em segundo nível. Inclua ação para voltar à próxima hora.
3. **Próximos dias** — cartões selecionáveis com data, mínima, máxima, acumulado previsto e indicação de período parcial. Navegação por toque e teclado. Preserve seleção válida durante a atualização. Ao mudar de ponto, use o mesmo horário se disponível.
4. **Linha do tempo** — gráfico de barras de chuva em mm e visualização de chance em %, com escalas rotuladas e distintas. Permita alternar para temperatura e comparar curvas individuais. Mostre unidades, legenda, valores ao toque ou foco e lacunas sem interpolação. Forneça tabela equivalente para acessibilidade.
5. **Comparação** — linhas com todas as variáveis, colunas de mediana, faixa e quatro modelos. Indique a origem exclusiva da probabilidade em linha ou bloco separado. No celular, fixe a primeira coluna ou transforme linhas em painéis expansíveis. Mantenha rolagem horizontal restrita ao componente.
6. **Fontes e método** — explique a mediana em linguagem simples, as limitações de grade, os intervalos e a ausência de calibração local. Exiba estado e horário por produto, coordenadas e links. Disponibilize exportação.
7. **Estados** — primeira carga, atualização em segundo plano, sucesso, disponibilidade parcial, apenas probabilidade disponível, falha sem cache, cache recente, cache antigo e previsão vencida. Mostre mensagens acionáveis. Um erro não pode apagar dados válidos.

Validar largura de 360, 390, 768 e 1440 px, zoom de 200%, foco visível, toque confortável, navegação sem mouse e contraste AA. Não dependa exclusivamente da cor. Use controles nativos quando possível, cabeçalhos de tabela, texto alternativo e aviso discreto via aria-live. Respeite redução de movimento.

## 7. Rede, cache e instalação

- Carregue primeiro a última consulta válida do ponto, se houver. Consulte na abertura quando não houver cache ou ele tiver pelo menos 60 minutos. Atualize a cada hora enquanto a página estiver ativa. Ao retomar foco ou conexão, confira a idade e atualize se necessário. Recalcule a janela ao virar a hora mesmo sem nova consulta.
- Um ciclo normal faz até cinco requisições para um ponto. Não dispare por renderização, clique em dia ou troca de variável. Evite chamadas duplicadas concorrentes, inclusive em modo de desenvolvimento. Limite a atualização manual repetida e informe o tempo restante. Respeite cotas ponderadas por variáveis e período.
- Use Promise.allSettled ou equivalente, prazo de 25 segundos por tentativa e no máximo uma repetição automática para erro transitório de rede ou 5xx, com atraso aleatório. Em 429 respeite Retry-After e bloqueie novas tentativas até o prazo. Não repita automaticamente erro de parâmetros. Cancele requisições obsoletas e descarte respostas tardias.
- Salve em IndexedDB a última consulta utilizável por ponto e versão de esquema, com metadados e respostas brutas. Não substitua uma consulta útil por falha total. Guarde a última completa separadamente se necessário. Se houver sucesso parcial, calcule o consenso somente com o ciclo atual. Não complete a mediana com modelos de outro ciclo. Não recupere uma chance antiga como se fosse nova.
- Diferencie “Salvo neste dispositivo”, “Atualização pendente” após 60 minutos e “Dados antigos” após 6 horas. Se não restar horário futuro, exiba “Previsão vencida” e ofereça nova tentativa. Qualquer consulta passada deve aparecer separada como arquivo. Não embuta o retrato de dezembro de 2026 como previsão atual.
- Se o armazenamento falhar, continue em memória e informe que a consulta não será preservada. Mantenha caches dos dois locais separados. Ofereça limpeza explícita dos dados meteorológicos locais.
- Configure manifest com nome, nome curto, idioma, cores, start_url, scope, display standalone e ícones locais próprios de 192 e 512 px, incluindo variante maskable e ícone para iOS. Garanta compatibilidade com a base de implantação.
- Pré-armazene a estrutura da interface e os recursos locais com service worker. A API meteorológica não deve ser interceptada por cache genérico. Controle a validade dos dados na aplicação. Teste a versão de produção em localhost ou HTTPS, informe quando houver nova versão e documente instalação em Android e iOS. O funcionamento offline exige uma primeira carga bem-sucedida.

## 8. Exportação e rastreabilidade

Implemente o botão “Baixar dados JSON” sem chamadas extras. Nome sugerido buri-tempo_buri-sede_20261221T150000Z.json. Use hora real da coleta e identificador do ponto. Exporte em UTF-8:

- schemaVersion, versão do aplicativo, instante de exportação, ponto, fuso, janela, origem e atribuições.
- Produtos solicitados, horários de coleta, emissão se conhecida, coordenadas, unidades, estado e falhas.
- Respostas originais disponíveis e séries normalizadas. Separe a probabilidade automática.
- Consenso por horário com valores, mínimo, máximo, contagem e modelos participantes. Identifique o algoritmo como mediana sem calibração.
- Indicação de cache, lacunas e cobertura dos resumos. Use null para ausências. Não exporte dados de outro ponto, credenciais ou parâmetros particulares.

Inclua em docs/contrato.md um exemplo pequeno, marcado como sintético, e explique como reproduzir uma mediana a partir dos valores exportados.

## 9. Fontes locais e atribuição

Crie docs/inventario-fontes.md. Consulte as fontes públicas disponíveis, registre URL, data de verificação, entidade, código, coordenadas, cobertura temporal encontrada, resolução, unidade, fuso, acesso, termos, lacunas e estado da verificação. Marque como “não verificado” o que não puder confirmar. Registre eventual limitação de acesso e não contorne formulários ou CAPTCHA.

| Fonte | Trabalho desta etapa |
|---|---|
| [SP Águas](https://ph.spaguas.sp.gov.br/Pluviometricos) | Conferir E5-051 e E5-005 na sede, E5-074 e E5-022 em Aracaçu. Verificar se os pares representam séries distintas. |
| [INMET](https://portal.inmet.gov.br/dadoshistoricos/) | Identificar estações regionais candidatas e documentar critérios de distância e altitude. |
| [Cemaden](https://mapainterativo.cemaden.gov.br/) | Investigar cobertura pública e forma de obter os dados. |
| [Open-Meteo](https://open-meteo.com/en/docs) | Documentar modelos, unidades, horizonte real, variáveis ausentes e resultado das consultas dos dois pontos. |

Mostre no rodapé um link visível para [Open-Meteo](https://open-meteo.com/), os créditos dos provedores utilizados, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) quando aplicável e a indicação das transformações realizadas. Reconfirme as atribuições exigidas por produto. Inclua [avisos oficiais do INMET](https://alertas2.inmet.gov.br/). O cadastro de um posto não comprova operação atual. Não afirme que a aplicação já recebe medições locais.

## 10. Testes obrigatórios

Use respostas determinísticas pequenas, relógio controlado e interceptação de rede nos testes automatizados. Uma verificação ao vivo separada deve testar a integração real sem tornar a suíte dependente da internet.

| ID | Cenário | Resultado exigido |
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

Faça testes de componente para seleção, indicadores, estados e acessibilidade. Execute os fluxos críticos em Chromium e, se disponível, WebKit. Inspecione a interface real nas larguras pedidas. Registre capturas de celular e desktop em docs/evidencias quando possível. Confira console, requisições duplicadas, service worker, ícones, instalação e navegação por teclado.

Na verificação ao vivo, consulte os cinco produtos para cada ponto uma vez. Registre data, status, número de horários utilizáveis, primeiro e último horário e campos ausentes. Confira manualmente uma mediana e um horário de chuva. Se a rede ou o navegador estiver indisponível, execute os demais testes e documente precisamente o que ficou sem verificação. Separe os resultados dos testes simulados dos resultados da validação da API real.

## 11. Comandos, entrega e aceite

Para projeto npm, disponibilize os comandos abaixo ou equivalentes documentados. O teste ao vivo deve ser separado dos testes locais.

```bash
npm ci
npm run dev
npm run lint
npm run typecheck
npm run test
npm run build
npm run preview
npm run test:e2e
npm run test:live
```

O primeiro desenvolvimento pode usar npm install para gerar o lockfile. Na validação final, confirme instalação reproduzível com npm ci. Os servidores de desenvolvimento e prévia são processos persistentes. Execute-os em separado e encerre apenas os que iniciar. Configure test:e2e para iniciar a prévia da build ou reutilizar uma instância compatível. Documente como instalar os navegadores de teste.

### Lista de aceite

- [ ] Projeto inicia conforme README em instalação limpa e sem pagamentos.
- [ ] Os dois pontos funcionam com previsões públicas reais, com falhas parciais tratadas.
- [ ] Quatro modelos e produto automático estão identificados e separados.
- [ ] O usuário distingue chance, quantidade, divergência e idade da consulta.
- [ ] A interface permite navegar pelas próximas 168 horas quando disponíveis.
- [ ] Fuso, meia-noite, janelas parciais, ausências e zeros estão cobertos por testes.
- [ ] PWA, atualização, cache isolado e exportação funcionam na build de produção.
- [ ] Há inventário local com incertezas explícitas, atribuições e contrato de dados.
- [ ] Lint, tipos, testes e build passaram. Toda pendência está identificada.
- [ ] Nenhum resultado simulado aparece como previsão real ou acurácia comprovada.

Entregue README.md em português com instalação, comandos para Windows PowerShell e Linux/macOS, uso, atualização, instalação da PWA, limitações, solução de falhas e termos. Em docs/validacao-etapa-01.md, associe T01–T22 aos testes, liste comandos, resultados, versões, verificações reais e pendências. Diferencie aprovado, falhou e não executado.

Ao terminar, responda em português com mudanças realizadas, caminho dos arquivos principais, como iniciar, resultados dos testes e limitações verificáveis. Corrija falhas reproduzíveis antes de encerrar. Não declare a etapa integralmente validada se algum critério obrigatório permanecer sem verificação. Não avance para a etapa 02 sem solicitação.
