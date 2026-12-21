# Buri Tempo — Etapa 07 de 10
## Radar, satélite e previsão de deslocamento da chuva nas próximas duas horas

**Instrução para o Codex** — Implemente esta etapa no repositório aberto. Entregue conectores funcionais, processamento geográfico, animação temporal, estimativas experimentais para 0–120 minutos, integração com as etapas anteriores, testes, documentação e piloto real. Execute o código, confira visualmente o mapa e corrija os problemas encontrados. Não encerre com uma proposta, uma imagem estática ou links externos.

## 1. Resultado esperado

Na área **Radar e satélite**, o usuário seleciona Buri ou Aracaçu e consegue responder:

1. Existe precipitação detectada ou estimada sobre o ponto e seus arredores? Qual é a fonte e a idade do dado?
2. Onde estão as áreas de precipitação mais próximas? Elas se aproximam ou se afastam?
3. Em qual intervalo uma área já detectada poderá atingir o entorno selecionado, se o movimento persistir?
4. O que reduz a confiança nessa projeção? Faltam dados em alguma direção?
5. Nas mesmas ocasiões, projetar o deslocamento trouxe melhora sobre manter a última imagem parada?

Diferencie observação de radar, estimativa de chuva por satélite, imagem de nuvens, medição de pluviômetro e projeção futura. Mostre **“Sem cobertura”**, **“Dados antigos”**, **“Sem sinal acima do limiar”** e **“Movimento indeterminado”** como situações distintas.

Use somente fontes públicas e gratuitas, respeitando termos e limites. Não exija conta paga, GPU, cartão, API comercial ou infraestrutura dedicada. Não publique externamente. A etapa 08 cuidará de alertas e notificações. Não envie mensagens, não solicite permissão de push e não produza avisos oficiais.

## 2. Integração com as seis etapas

1. Leia AGENTS.md, README, estado do Git, migrations, documentação e testes. Procure docs/contrato-etapa-07.md, docs/ml-dados.md, docs/metodologia-verificacao.md e docs/estacoes-qualidade.md. Confira o código real e preserve alterações do usuário.
2. Rode os testes anteriores e registre a situação inicial. Faça backup antes da migração e valide em cópia isolada. Não recrie o projeto, não descarte o histórico e não mude versões de modelos em produção.
3. Reutilize API, fila persistente, controle de acesso, agendamento, cache, banco, logger, CLI e PWA existentes. Preserve SQLite em WAL ou PostgreSQL já instalado. Mantenha processamento geográfico fora do processo HTTP e do ciclo crítico da coleta horária.
4. Em módulos Python novos, prefira NumPy, xarray com netCDF4 ou h5netcdf, pyproj, rasterio, SciPy e, se necessário, OpenCV headless. Considere wradlib ou Py-ART apenas se o formato de radar exigir. Fixe versões compatíveis com o ambiente. No cliente, reutilize o mapa existente ou adote Leaflet ou MapLibre com recursos locais.
5. Planeje execução em CPU, 16 GB de RAM, um processamento de imagem por vez inicialmente e limites configuráveis de rede, memória e armazenamento. Não carregue o disco terrestre inteiro na PWA. Não instale serviços permanentes ou altere firewall sem autorização.
6. Integre a projeção em **modo experimental paralelo**. Não substitua a previsão convencional, não retreine a IA da etapa 06 e não altere publicações anteriores. Se o módulo falhar, o restante do Buri Tempo continua funcional.

## 3. Fontes e validação de acesso

Confira, na implementação, cobertura efetiva, arquivos históricos, licença, uso automatizado, atribuição, formatos, resolução, frequência, atrasos, limites e custo. Registre evidências em docs/fontes-sensoriamento.md. Trate como capacidades independentes a visualização, acesso numérico, histórico, projeção experimental e uso operacional.

| Fonte oficial ou catálogo | Uso previsto | Verificação obrigatória |
|---|---|---|
| [IPMet/UNESP — radar animado](https://www.ipmetradar.com.br/2animRadar.php) | Investigar radares de Bauru e Presidente Prudente e composição regional | Confirmar produto, cobertura útil, acesso numérico georreferenciado e condições de uso |
| [INPE/CPTEC — acesso gratuito a produtos de radar e satélite](https://www.gov.br/pt-br/servicos/acessar-gratuitamente-dados-e-produtos-derivados-de-satelites-radares-e-instrumentos-meteorologicos-correlatos) | Buscar mosaicos, dados quantitativos e acervo para a região | Confirmar formato, hora, unidade, máscara e direito de coleta para cada produto |
| [NOAA GOES — dados abertos](https://registry.opendata.aws/noaa-goes/) | GOES-East, imagens ABI e estimativa de precipitação | Consultar plataforma, prefixo, metadados, cobertura do recorte e qualidade do pixel |
| [NOAA GOES-R](https://www.goes-r.gov/) | Documentação de produtos, qualidade, projeção e mudanças de plataforma | Conferir a definição vigente e arquivar a referência por versão |

O portal do IPMet permite observar imagens de radar. Isto não comprova a disponibilidade de uma API numérica gratuita nem que cada pixel sobre Buri seja válido. Não invente URLs de dados, não remova marca d’água, não contorne controles de acesso e não extraia dBZ de captura de tela, legenda, JPEG ou imagem colorida sem contrato quantitativo documentado.

### 3.1 Plano de execução por disponibilidade

- **Radar numérico confirmado** — implementar pelo menos um adaptador do produto acessível, decodificar metadados e qualidade, validar georreferenciamento, medir cobertura e testar deslocamento.
- **Radar com visualização autorizada apenas** — integrar a camada visual se os termos permitirem. Caso contrário, oferecer link oficial identificado. Manter desativado o cálculo por radar. Implementar importador local de grade numérica com metadados obrigatórios e amostra de teste, sem chamar isso de radar ao vivo.
- **Satélite quantitativo** — implementar a leitura real dos arquivos NOAA descritos abaixo, incluindo listagem, seleção, download, recorte e exibição. Havendo qualidade adequada, avaliar deslocamento da precipitação estimada em trilha independente.
- **Apenas infravermelho válido** — permitir animação e deslocamento de nuvens como informação atmosférica. Não estimar chuva em superfície ou chegada de chuva pelo tom ou temperatura de um pixel.
- Se faltar histórico, licença de automação, latência aceitável ou prova de cobertura, classificar a fonte como experimental, somente visual ou indisponível, conforme o caso. Entregar os demais componentes. Não declarar integração operacional de radar sem teste real.

### 3.2 Amostra real para começar

Em 21/12/2026 foram localizados, por listagem pública no bucket noaa-goes19, objetos das duas famílias abaixo para 01/06/2026, dia 152 do ano, às 12 UTC. Um arquivo RRQPEF foi baixado e seu contêiner HDF5 e referências de projeção foram identificados. Os valores sobre Buri, a qualidade e o processamento geográfico ainda precisam ser validados. Um arquivo existente não prova que choveu.

```text
https://noaa-goes19.s3.amazonaws.com/?list-type=2&prefix=ABI-L2-RRQPEF/2026/152/12/
https://noaa-goes19.s3.amazonaws.com/?list-type=2&prefix=ABI-L2-CMIPF/2026/152/12/
https://noaa-goes19.s3.amazonaws.com/ABI-L2-RRQPEF/2026/152/12/OR_ABI-L2-RRQPEF-M6_G19_s20261521200211_e20261521209519_c20261521210004.nc
https://noaa-goes19.s3.amazonaws.com/ABI-L2-CMIPF/2026/152/12/OR_ABI-L2-CMIPF-M6C13_G19_s20261521200211_e20261521209531_c20261521209593.nc
```

- Use listagem paginada por prefixo, ano, dia ordinal com três dígitos e hora UTC com dois dígitos. Trate virada de ano e anos bissextos. Confira a plataforma GOES-East efetiva para cada data. Não presumir GOES-19 em todo o arquivo histórico.
- Em ABI-L2-CMIPF, selecione explicitamente o canal C13. Leia CMI, DQF, unidades e metadados. Para temperatura de brilho em kelvin, converta para °C subtraindo 273,15. A imagem mostra radiação infravermelha, sem equivalência direta com temperatura do ar a 2 m.
- Em ABI-L2-RRQPEF, confirme a variável RRQPE, a unidade da taxa, a qualidade e a semântica temporal no arquivo e na documentação vigente. Exiba “Precipitação estimada por satélite”. Não rotule o produto como radar. Não trate mm/h como mm acumulados.
- A chave inclui horários de início, fim e criação. Priorize os metadados do arquivo e registre conflitos. Não monte chaves futuras por suposição de cadência. Liste o horário anterior quando necessário.
- Faça piloto limitado. Não baixe todos os canais, o arquivo de anos inteiros ou produtos redundantes. A amostra de C13 listada tinha cerca de 23,7 MB e a de RRQPEF cerca de 1,34 MB. Calcule tráfego diário com os tamanhos e frequências efetivamente medidos antes de ativar coleta contínua.

## 4. Área de interesse e processamento geográfico

| Local | ID | Latitude | Longitude |
|---|---|---:|---:|
| Buri • Sede | buri-sede | -23.80000 | -48.58333 |
| Aracaçu | aracacu | -23.71667 | -48.48333 |

1. Use WGS84 para coordenadas de entrada e saída. Respeite a ordem de eixos das bibliotecas. Em GeoJSON use longitude e latitude. Para distâncias, área e deslocamento use grade métrica local, por exemplo projeção azimutal equidistante centrada na região. Não converta pixels em km usando um valor fixo em graus.
2. Comece com um recorte regional compartilhado contendo os dois pontos e margem inicial de 200 km ao redor de ambos. Ajuste pela velocidade máxima investigada, horizonte, suporte do algoritmo e cobertura disponível. Se a origem possível do movimento estiver fora da grade, marque a previsão como limitada na borda.
3. Disponibilize análises de vizinhança em 5, 10, 25, 50 e 100 km, com 5 km como opção inicial de entorno. São decisões de interface, sem garantia de precisão territorial. Informe resolução nativa, tamanho da célula projetada, número de pixels úteis e percentual de cobertura. Não afirme precisão de rua ou bairro.
4. Para grades GOES, leia x, y, goes_imager_projection, altura de perspectiva, longitude de origem, elipsoide e eixo de varredura. Quando os eixos forem ângulos em radianos, faça a conversão de acordo com a biblioteca escolhida. Não aplique escala, offset ou transformação duas vezes. Recorte na grade de origem com margem antes de reprojetar. Verifique orientação norte/sul e leste/oeste.
5. Aplique _FillValue, valid_range, scale_factor, add_offset e DQF conforme o contrato de cada produto. Interprete flag_values e flag_meanings por versão. Distinga céu sem precipitação documentado, dado ausente, pixel fora da visão, falha de algoritmo e qualidade degradada. Nunca converta área mascarada em precipitação zero.
6. Para radar, identifique produto e geometria, por exemplo PPI, CAPPI ou máximo da coluna. Se houver volume polar, usar posição, altura, azimute, alcance, elevação e geometria documentada do feixe. Se o produto já vier em grade, respeitar projeção e máscara. Registrar interferência, bloqueio, atenuação e limitações com distância quando documentados.
7. Preserve refletividade em dBZ. Não transforme automaticamente dBZ em mm/h. Só habilite uma relação Z–R em cálculo separado se a formulação e validação local estiverem documentadas. Não faça média física de refletividade logarítmica como se fosse linear.
8. Para máscara e classes, use vizinho mais próximo. Para campos contínuos, escolha reamostragem coerente com a grandeza, sem criar chuva fora da faixa válida. Mantenha a grade de cálculo distinta dos tiles de apresentação. Renderize escala e unidade por produto e versão.
9. Verifique pontos de controle e transformação de ida e volta. Confirme posição de ambos os alvos com coordenadas independentes ou leitura direta na projeção original. A tolerância inicial é de até um pixel de origem para o alinhamento amostrado. Documente paralaxe de nuvens altas e limites do feixe sem fingir que o teste geométrico elimina essas incertezas.

## 5. Coleta, armazenamento e disponibilidade real

Implemente adaptadores com operações de descoberta, listagem, download, inspeção, decodificação, recorte, qualidade e atribuição. Use destinos permitidos em configuração local, timeout, limite de bytes, retentativas com espera progressiva, Retry-After, ETag quando disponível e deduplicação por conteúdo. Recuse respostas HTML disfarçadas de dados, contêiner truncado e dimensões incompatíveis. Não aceite URLs ou caminhos de servidor arbitrários na interface.

| Estrutura sugerida | Conteúdo mínimo |
|---|---|
| remote_sources | Entidade, produto, plataforma, termos, capacidades, versão do leitor e estado |
| remote_frames | Identidade, canal, início/fim da varredura, criação, disponibilidade conhecida, recebimento, instante pronto para uso, hash e revisão |
| remote_grids | Projeção, extensão, resolução, unidade, máscara, caminho privado, tamanho e versão do recorte |
| remote_samples | Ponto, raio, intervalo, estatísticas físicas, pixels válidos, fração coberta e motivos de exclusão |
| motion_runs | Quadros de entrada, algoritmo, parâmetros, grade, tempo de decisão, vetores, diagnóstico e versão |
| nowcast_outputs | Produto, emissão efetiva, validade, horizonte, máscara, estimativa, motivo de abstenção e revisão |
| nowcast_scores | Protocolo, amostra, referência, desempenho, cobertura e limitações |

- Armazene instantes em UTC e apresente America/Sao_Paulo. Diferencie aquisição, criação, disponibilidade externa comprovada, primeiro recebimento local e liberação após processamento. A data de criação do arquivo não comprova que a aplicação o recebeu naquele momento.
- Para decisão D, só use quadros completos com fim de aquisição e liberação local até D. Um arquivo histórico baixado agora serve para simulação retrospectiva identificada. Não fabrique uma emissão ao vivo no passado. Preserve revisões sem substituir as projeções originais.
- Faça gravação atômica de arquivos em diretório privado e vincule-os ao banco. Indexe por produto, validade, ponto e versão. Evite duplicar o disco completo para cada local. Reprocessar a mesma chave não deve multiplicar quadros ou previsões.
- Separe cache de visualização, originais, recortes científicos, máscaras e projeções emitidas. Proponha limite inicial configurável de 2 GB para cache descartável. Não apague automaticamente evidências, arquivos do usuário, entradas de avaliação ou recortes necessários à reprodução. Se faltar espaço, suspenda novas cargas, informe a causa e preserve o restante da aplicação.
- Estime rede, CPU, RAM e armazenamento por dia e mês com medição real. Faça download uma vez por produto e instante, independentemente do número de abas. Não use o navegador como agendador. Execute a coleta em baixa prioridade sem atrasar os trabalhos das etapas 02, 04 e 06.
- Atualize backup e restauração para incluir metadados e arquivos necessários à reprodução. Declare o que é regenerável e o que não pode ser recomposto sem novo acesso à fonte.

## 6. Previsão de curtíssimo prazo de 0 a 120 minutos

Implemente primeiro um método simples verificável. Compare depois uma técnica de movimento local, se houver dados e recursos. Não exija treinamento de rede neural nesta etapa. Separe radar, chuva estimada por satélite e movimento de nuvens em trilhas distintas.

### 6.1 Janela e qualidade

- Selecione inicialmente três a seis quadros consecutivos do mesmo produto, projeção, unidade e versão compatível. Ordene por tempo representativo de aquisição e use o intervalo real entre quadros. Não estime velocidade por número de imagens.
- Registre o instante representativo do recorte conforme a fonte. Quando usar o ponto médio da varredura por falta de tempo por pixel, informe a aproximação. Para elegibilidade, aguarde o fim da varredura e o processamento.
- Padrões iniciais configuráveis para experimentação: pelo menos três quadros úteis, cobertura mínima de 80% na vizinhança e corredor de movimento, intervalo entre quadros no máximo duas vezes a cadência nominal documentada e idade máxima do último quadro igual ao menor valor entre duas cadências e 30 minutos. Se a cadência for desconhecida, manter projeção desativada até configurar e verificar. Não trate essas escolhas como normas oficiais.
- Separe cobertura geométrica e validade do pixel. Calcule idade pela aquisição, sem renovar a idade ao reler cache. Não extrapole sobre buracos de dados. Se a região válida for uniforme, não houver textura ou ocorrer ruptura temporal, abstenha-se do cálculo de movimento.

### 6.2 Métodos e comparação

1. **Persistência** — mantenha o último campo válido parado para cada horizonte. Use a mesma máscara e os mesmos cortes do candidato. Esta é a referência obrigatória.
2. **Translação regional** — estime deslocamento entre quadros com correlação de fase ou correlação espacial normalizada em região válida. Remova fundo estático e controle artefatos de borda. Converta o vetor de grade em metros por segundo e km/h com sinais verificados. Rejeite correlações ambíguas e vetores incoerentes.
3. **Movimento local** — implemente uma alternativa por blocos ou fluxo óptico em CPU, quando viável. Preserve unidades físicas no campo que será transportado. Não calcule movimento sobre a paleta colorida do mapa. Teste consistência entre pares sucessivos e entre movimento de ida e volta.
4. **Projeção** — transporte o campo pelo vetor estimado usando amostragem reversa ou método equivalente. Nunca permita que chuva deslocada para fora de uma borda reapareça no lado oposto. Transporte máscaras e indique origem fora da grade como desconhecida. Documente que crescimento, dissipação, formação local e mudança de direção limitam o método.
5. Gere mapas para +15, +30, +45, +60, +90 e +120 minutos em relação à decisão D. Trate o quadro mais recente como passado observado. Se criar uma estimativa para D, rotule-a como projeção para o presente.
6. Para validade V = D + horizonte, use tempo de transporte V − instante do último quadro. Exemplo: aquisição representativa às 14h48, decisão às 15h e validade às 15h15 implicam 27 minutos de transporte. Atraso de processamento também conta. Se o tempo total exceder o limite validado, abstenha-se naquele horizonte. Use 120 minutos como limite inicial de transporte, deixando indisponíveis os horizontes que o excedam até validação adicional.
7. Registre direção **para onde** a área se desloca, em vez da direção meteorológica de origem do vento. Diferencie deslocamento de eco, movimento de nuvens e vento a 10 m.
8. Compare métodos em dados separados dos usados para ajustar parâmetros. Não faça média direta de dBZ, temperatura de brilho e mm/h. Se as fontes discordarem, exiba as duas com a respectiva idade. A fusão quantitativa fica desabilitada sem teste independente.

### 6.3 Proximidade e chegada

- Defina o sinal de interesse separadamente por produto, com unidade, limiar, operador, área mínima e versão do critério. Documente a escolha no protocolo antes do teste. Para dBZ, fale em eco acima do limiar. Para RRQPE, fale em precipitação estimada. Não deduza chuva no solo pela simples presença de nuvem fria.
- Identifique regiões contíguas acima do limiar somente em pixels válidos. Descarte ruído pelo critério de área física documentado. Calcule a menor distância até o contorno, sem usar apenas o centroide. Diferencie o eco mais próximo daquele cuja trajetória cruza o alvo.
- Ache a primeira interseção prevista com o entorno selecionado. Use passos internos documentados e não ofereça precisão temporal superior ao suporte da série. Mostre uma janela de chegada, o raio, a fonte, a hora da última aquisição e a ressalva de que o deslocamento pode mudar. Exemplo de redação: “O eco pode alcançar o entorno de 5 km entre 15h20 e 15h40, se mantiver o movimento.”
- Se o sinal já estiver no raio, informe “Sinal presente no entorno”. Se o alvo estiver fora da trajetória, informe “Sem cruzamento projetado no período analisado”. Isso não garante tempo seco. Se houver falhas, prefira “Não foi possível estimar a chegada”.
- Estime estabilidade com variação entre pares de imagens e métodos. Uma faixa de cenários não equivale a probabilidade calibrada. Não exiba percentuais de confiança sem validação probabilística própria.
- Não integre taxa instantânea como acumulado sem regra temporal documentada e cobertura completa. Quando permitido, uma taxa média de 6 mm/h sustentada por dez minutos representa 1 mm. Uma amostra instantânea isolada não comprova esse acumulado.

## 7. Validação e vínculo com a IA

Reutilize o motor da etapa 05 e os critérios temporais da etapa 06. Não confunda boa reprodução de um campo de satélite com acerto de chuva em superfície.

1. **Verificação do campo** — compare cada projeção com o quadro posterior válido do mesmo produto, sem usá-lo na previsão. Defina tolerância de alinhamento antes do teste, inicialmente até metade da cadência da fonte. Registre validade pretendida e realizada. Evite duplicar o mesmo alvo como evidência independente.
2. **Verificação em solo** — use pluviômetros elegíveis da etapa 04 apenas com evento, localização, granularidade e janela compatíveis. Se houver apenas totais diários, a chegada em minutos fica sem validação instrumental. Mantenha resultados regionais separados dos locais.
3. **Métricas** — use H, F, M, C, POD, FAR e CSI da etapa 05 para eventos compatíveis. Para campos contínuos homogêneos, use MAE com unidade. Para chegada, relate erro absoluto em minutos e viés apenas em eventos pareados, além de perdas, falsos alarmes e abstenções. Defina separação entre episódios e regra de pareamento um para um antes de calcular.
4. **Escala espacial** — quando houver grade útil, implemente Fractions Skill Score por limiar e vizinhanças predefinidas. Calcule frações previstas f e observadas o com uma mesma máscara válida. FSS = 1 − soma((f−o)²) / soma(f²+o²). Se o denominador for zero, retorne null com explicação. Identifique resolução, escala e pixels avaliados.
5. **Comparação justa** — persistência e candidato recebem o mesmo último quadro, área, datas e horizontes. Mostre cobertura individual, casos comuns e ocasiões sem projeção. Compare separadamente por fonte, horizonte e intensidade. Reamostre por dias ou episódios, nunca por milhões de pixels tratados como independentes.
6. Separe cronologicamente desenvolvimento e confirmação. Registre parâmetros, versões, períodos, episódios, latência, cobertura, incerteza e tamanho de efeito. Não reutilize o mesmo temporal para afinar o método e confirmar ganho. Sem amostra suficiente, informe “Resultado inconclusivo”. Não proclame superioridade a partir de um piloto.
7. Exponha atributos opcionais para a etapa 06 por contrato versionado: idade, distância do sinal, fração de área válida, intensidade, direção, velocidade, variação e chegada projetada. Inclua origem, unidade, raio, disponibilidade e qualidade. Na ausência de dados use null e motivo. Não altere o esquema ou os pesos dos modelos ativos.
8. Preserve teste de causalidade: adicionar imagem futura ou revisão posterior não pode alterar atributos e projeções congelados. Diferencie previsão efetivamente emitida, reprodução de previsão e simulação retrospectiva.

## 8. Interface, API e ferramentas de operação

### PWA

- Mapa centrado no ponto selecionado, com sede, Aracaçu, estações confirmadas, escala, norte, coordenadas e círculos de distância. Contorno municipal somente com geometria autorizada e atribuição. Não desenhe um limite aproximado como se fosse oficial.
- Camadas separadas para radar, precipitação estimada por satélite, infravermelho, estações e projeção. Cada camada apresenta fonte, unidade, legenda, máscara, aquisição, idade, horário local e situação. Evite saturar o mapa com todas simultaneamente.
- Linha do tempo com duas horas anteriores quando disponíveis e até duas horas projetadas. Separe passado e futuro com divisor, textos e estilos distintos. Inclua reproduzir, pausar, avançar quadro, recuar, mudar velocidade, voltar ao mais recente e comparar com persistência. Não fabricar quadros intermediários para preencher falhas.
- Ofereça cartão acessível com distância, direção, velocidade, raio, possível chegada e limitações. Clique ou toque para consultar valor e qualidade do pixel original. Não substitua a amostra física pela cor renderizada.
- Respeite movimento reduzido, teclado, contraste, zoom de 200% e larguras de 390, 768 e 1440 px. Inclua alternativa textual. Sem internet, exiba a data das camadas salvas. Expire projeções antigas e não simule acompanhamento ao vivo.
- Use base cartográfica com licença compatível. Não faça download em massa de tiles públicos. Se a base externa falhar, mantenha grade, coordenadas, referências locais e camadas meteorológicas legíveis. Preserve créditos na tela e nas exportações.

### API local

Prefixo sugerido /api/v1/remote. Reutilize políticas locais de acesso e proteção de escritas. GET consulta dados armazenados. A abertura do mapa não pode disparar uma carga histórica. Limite área, período, zoom e parâmetros.

| Método e rota | Resultado |
|---|---|
| GET /sources | Capacidades, termos, disponibilidade, cadência e atrasos |
| GET /frames | Quadros por fonte, produto, período e revisão |
| GET /frames/{id}/tiles/{z}/{x}/{y} | Tile com máscara e cache por versão |
| GET /sample | Consulta física do pixel e vizinhança, com coordenadas e unidade |
| GET /timeline | Sequência, lacunas e separação entre observado e projetado |
| GET /nowcasts | Projeções por emissão, método, validade e ponto |
| GET /arrival | Estado, entorno, janela estimada e justificativa |
| GET /verification | Comparação com persistência e validação por estação |
| GET /status | Última coleta, qualidade, uso de disco, falhas e fila |
| POST /jobs/preview e POST /jobs | Simular ou iniciar carga autorizada e idempotente |

### CLI

Crie comandos equivalentes aos exemplos. Documente ambiente virtual, banco piloto, configuração, execução do worker e inspeção da saída em Windows PowerShell e Linux/macOS. Os horários finais dos intervalos abaixo são exclusivos.

```powershell
python -m buri_tempo remote sources
python -m buri_tempo remote probe --source goes19 --product ABI-L2-RRQPEF --from 2026-06-01T12:00Z --to 2026-06-01T13:00Z
python -m buri_tempo remote plan --profile piloto --dry-run
python -m buri_tempo remote import --profile piloto
python -m buri_tempo remote inspect --frame ID
python -m buri_tempo remote replay --profile piloto --point buri-sede
python -m buri_tempo remote verify --run ID
python -m buri_tempo remote doctor
```

Inclua perfil piloto no repositório. A simulação não grava dados ou baixa objetos. A sondagem de rede deve ser explícita e limitada. Documente como habilitar apenas fontes autorizadas e como desativar a coleta sem perder o arquivo.

## 9. Testes obrigatórios

Use amostras pequenas, sintéticas e identificadas, relógio controlado, servidor HTTP de teste e banco temporário. Mantenha consultas externas separadas. Para movimento, prefira campos de teste com objetos de forma conhecida e compare contra resultado calculado independentemente.

| ID | Cenário | Resultado exigido |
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

## 10. Piloto, documentação e aceite

1. Trabalhe em banco e diretório de teste isolados. Liste a hora de exemplo e obtenha inicialmente um C13 e três ou mais RRQPEF consecutivos, respeitando o limite de rede. Valide formato, unidades, qualidade e projeção. Registre o valor ou a ausência de valor sobre cada ponto. Não force chuva em uma amostra seca.
2. Tente obter um produto quantitativo de radar para os dois pontos e registre o resultado. Se indisponível, valide o adaptador com fixture identificada e complete o piloto real de satélite. Separe claramente as capacidades demonstradas.
3. Para o teste de deslocamento, selecione um episódio com sinal documentado e quadros posteriores reservados. Se a amostra inicial for insuficiente, procure outro período delimitado usando medições da etapa 04. Registre o critério de seleção e não use episódios escolhidos manualmente para afirmar desempenho geral.
4. Confira manualmente o recorte, orientação, coordenadas, conversão de unidade e um cálculo de velocidade. Rode persistência e translação sobre o mesmo período. Registre horizontes avaliáveis e os excluídos. Se não houver evidência suficiente, conclua apenas sobre a execução técnica.
5. Meça tráfego, uso máximo de memória, disco e tempo por quadro. Reproduza uma execução congelada sem buscar dados futuros. Teste backup e restauração. Execute lint, tipos, build, testes do backend e navegador. Documente comandos e códigos de saída.
6. Entregue README atualizado, docs/fontes-sensoriamento.md, docs/georreferenciamento.md, docs/nowcasting.md, docs/operacao-etapa-07.md, docs/validacao-etapa-07.md e docs/contrato-etapa-08.md. Relacione cada teste E07-01 a E07-48 a aprovado, falhou ou não executado. Inclua evidências visuais de desktop e celular quando disponíveis.
7. No contrato da próxima etapa, defina ID, fonte, horário de aquisição, emissão, validade, expiração, raio, limiar, qualidade, cobertura, motivo de abstenção e identificador de episódio. Diferencie projeção experimental de aviso oficial. Não envie notificações nesta entrega.

### Checklist de conclusão

- [ ] Cada camada informa origem, horário, resolução, unidade e estado de qualidade.
- [ ] O mapa distingue chuva estimada, eco de radar, nuvens, medição e projeção.
- [ ] Cobertura e disponibilidade foram verificadas separadamente para os dois pontos.
- [ ] A chegada só aparece quando o campo e o movimento a sustentam.
- [ ] Há comparação reproduzível contra persistência, ou limitação documentada com diagnóstico.
- [ ] O restante do Buri Tempo continua disponível quando faltam imagens.
- [ ] O usuário consegue identificar o que funciona ao vivo, o que foi apenas testado com arquivo e o que permanece pendente.

Na resposta final, informe as fontes testadas, cobertura de cada ponto, estado real da automação, horários e produtos da amostra, desempenho medido quando disponível e limitações. Corrija falhas reproduzíveis. Não declare funcionamento contínuo com base em um arquivo histórico. Não avance para a etapa 08.
