## Fotos temporárias do garimpo automático

O armazenamento local cheio impedia gravar fotos das ofertas recém-encontradas. A publicação automática continua exigindo mídia válida. Após o aceite do WhatsApp, a tarefa marca a foto para limpeza durável. O trabalhador remove apenas a foto de origem automática que passou pela verificação de referências, com baixa transacional de bytes. O histórico conserva produto, preço, link, texto e estado.

Fotos compartilhadas com tarefas em andamento ou incertas, artes, modelos, ofertas manuais ou favoritas ficam protegidas. O teste no Docker isolado verificou o bloqueio enquanto existe uma referência protegida, a liberação de espaço e a preservação do registro do envio.

## Cobertura das automações, SmartFlow e design compartilhado

As rotinas agora usam ofertas prontas e slots possíveis para estimar cobertura por grupo. O limiar anterior usava a contagem de tarefas pendentes e em andamento, incluindo tarefas que podiam estar vencidas ou sem mídia utilizável. Com intervalo de 10 min, a nova política parte de meta de 120 min, atenção em 60 min e estado crítico em 30 min. A média persistida até a reposição ajusta a política dentro da capacidade existente. Pesquisa e publicação continuam independentes. O código Shopee 10000 mantém o cursor e tem espera progressiva se a varredura toda falhar. O motivo interno do evento original segue sem comprovação.

O SmartFlow exibe a cobertura, o momento da reposição, a capacidade local de consulta e a origem da composição de mensagens por tarefa. A auditoria local conferiu a configuração cifrada, a separação entre os controles de mensagens e nichos e a existência de medições históricas. A revisão automática bloqueou o teste externo desta execução com a operação real. As validações de envio ficaram no transporte simulado.

`premium.css` compartilha tokens da Central de IA. `PageHeading` padroniza ícone, título, descrição e ações. Landing, login, cadastro, onboarding, conta e administração mantêm a própria composição. Consulte o [guia de cobertura e SmartFlow](FILIAUTO_COBERTURA_SMARTFLOW.md).

Os testes isolados cobriram três ciclos com 16 publicações simuladas, remoção por grupo, prioridade independente, filtros, validade, ausência de foto, 10000 e 429 simulados e evento de IA associado à tarefa. A amostra do emulador após a rodada dirigida foi de 0,12% de CPU e 447,9 MiB de RAM. Trata-se de leitura pontual de teste. O worker operacional não foi reiniciado.

O build TypeScript/Vite e 16 rotas no Chrome passaram com dados controlados em 360, 390, 768, 1.024, 1.440 e 1.920 px. A aceitação incluiu cobertura no SmartFlow, menu recolhido e modal de ajuda da Central de IA.

## Recuperação de sessões do WhatsApp no Docker

Na inicialização, o worker usa o mesmo perfil privado em `whatsapp-state`, indica **Reconectando** e aguarda a confirmação de prontidão do gateway. A parada fecha o navegador sem logout. A recuperação faz até duas novas tentativas após falhas transitórias, com 5 e 20 segundos de espera. Sessões desconectadas pelo usuário ou esquecidas continuam inativas.

**Integrações → WhatsApp → Minhas conexões → Reconectar** tenta reutilizar a sessão sem pedir telefone. Quando o gateway detecta a exigência de nova vinculação, o painel oferece **Vincular novamente** por telefone ou QR. A recuperação preserva a autorização individual dos grupos e não executa comandos de publicação.

Passaram 10 testes de conexão no Docker isolado, dois testes do gateway, o build do frontend e o fluxo no Chrome a 390 px com respostas simuladas. O worker da operação não foi reiniciado para esta validação.

## Estilos de mensagem na Central de IA

A Central apresenta cinco estilos prontos, com prévia imediata do fone ilustrativo e **Desperta interesse** recomendado até o primeiro salvamento. O estilo é revisionado por operação ou grupo, separado do texto Pro existente. **Personalizar sem IA** abre o editor de Configurações. **Testar com minha IA** usa um produto fictício sob autorização explícita e as cotas existentes.

Novos snapshots automáticos recebem o estilo efetivo sem depender da IA de nichos. A IA pode escolher trechos comprovados do título. Sem resposta válida, o motor nativo compõe a mensagem. Preço, foto e URL de afiliado continuam vindo da oferta validada. Mensagens individuais salvas e tarefas existentes mantêm seu conteúdo.

Build TypeScript/Vite e aceitação no Chrome com respostas controladas passaram. A verificação cobriu prévia com fotografia local, seleção sem requisição de geração, recarga, confirmação do teste de IA e navegação para o editor existente em 360, 390 e 1.440 px.

Três testes dirigidos passaram no Docker isolado. Cobriram persistência e concorrência por revisão, regras Pro, isolamento, consentimento para o teste Groq com resposta controlada, retorno ao estilo nativo e publicação automática simulada sem IA de nichos. Os quatro serviços de desenvolvimento responderam saudáveis e a foto retornou HTTP 200. O worker em uso não foi reiniciado. A operação adota a mudança no próximo reinício do worker.

A regressão de modelos de mensagem e da central de automações passou em 24 testes no Docker isolado. Foram executados os módulos `tests.test_templates` e `tests.test_automation_center`, com emuladores descartáveis, respostas de fornecedor controladas e publicações simuladas. O [PR #1](https://github.com/arthurmendessp23-ctrl/achadinhos-jr-bot/pull/1) reúne a mudança e as evidências para revisão.

## Título curto nas ofertas automáticas

A aba **Inteligência artificial** permite optar por resumir títulos nas novas ofertas automáticas dentro do orçamento salvo. O worker solicita um título baseado no anúncio validado, sem depender da opção Nichos. A variável de nome usa esse título no texto preservando o nome canônico, a imagem, o preço e o link. Sem sugestão válida o texto usa o nome original. Itens já preparados ficam intactos.

## Configuração e cotas automáticas de IA

A aba mantém o layout aprovado. **Analisar minha operação** usa o catálogo autenticado em cache, os grupos ativos, as janelas e fusos e o histórico de uso por tarefa. Há seleção **Automático**, alternativas conectadas, limites informados ou documentados e uma previsão que separa horários de publicações de chamadas de IA. Tarifas e cotas disponíveis são calculadas no backend. O teto de US$ 0 funciona com rota gratuita verificável ou modelo local. O limite mensal manual de 1.000 saiu do fluxo automático. Os ajustes opcionais continuam no painel avançado.

O catálogo atualiza por ação explícita ou ao analisar com cache vencido. A escolha considera disponibilidade, formato, custo, demanda e avaliação autorizada quando disponível. A pesquisa com fontes e escopo dos adaptadores está em [Catálogo e cotas de IA](CATALOGO_IA_FILIAUTO.md). O adaptador de xAI usa descoberta e tarifas de texto. A operação fica no motor nativo durante 429, tarifa expirada ou cota atingida. Métricas são agregadas por tarefa, provedor, modelo e dia. O detalhe preservado é o da última chamada do dia por combinação.

A regressão isolada passou em 24 testes e a rodada final em 11 verificações dirigidas. O Chrome passou a 390 e 1.440 px com respostas HTTP de teste, incluindo **Automático**, 6.480 horários em 30 dias e ajuste opcional de 7.000 chamadas. O emulador descartável teve amostras de 386,5 MiB na prontidão e 491,5 MiB após os testes, com 0,17% de CPU na última leitura. Isso mede a sessão isolada de teste. O worker da operação não foi reiniciado. Nenhuma inferência externa, cobrança ou mensagem foi executada nesta validação.

## Aba dedicada de inteligência artificial

A aba lateral **Inteligência artificial** concentra provedor, modelo, chave, catálogo, dois controles de uso e a prévia de mensagem. A interface tem dois painéis no desktop e uma coluna no celular. O endereço anterior em Configurações continua abrindo a nova tela. **Testar IA** consulta o catálogo, aceita uma chave temporária e exibe os rótulos de tarifa conhecidos. Inferência da prévia usa o modelo salvo, produto fictício e confirmação explícita. Tarifas e orçamento ficam em **Opções avançadas**.

A configuração unificada é cifrada, transacional e revisionada. Geração no editor de ofertas e sugestões no Garimpo respeitam os controles independentes. Avaliação nativa, preços, links e elegibilidade continuam sob controle do Filiauto. Configurações anteriores são reaproveitadas até salvar a aba. O worker local não foi reiniciado e lerá o código novo na próxima inicialização.

O Chrome validou a rota antiga, a nova navegação, as larguras de 360 a 1.536 px e o fluxo da tela com respostas de teste. A regressão de IA passou em 15 testes com emuladores isolados e provedores simulados. Nenhuma chave de cliente foi usada.

## SmartFlow, landing pública e Central de IA

O SmartFlow fica no Início e nos detalhes da automação. Usa atividade, diagnósticos, previsões do agendador, fila e eventos correlacionados do backend. Consulta um grupo por vez, sob as permissões existentes e sem polling próprio. As novas rodadas registram ofertas preparadas, decisão após validação, notas de diversidade e variações observadas quando comparáveis. Rejeições e falhas de inclusão ficam distintas dos candidatos elegíveis. A validação canônica confere identidade Shopee, link original, confirmação comercial e foto. O catálogo de afiliados não comprova estoque. Registros anteriores podem não conter detalhes de seleção.

A landing tem navegação por seções, demonstração interativa local, diferenciais, SmartFlow, quatro etapas de configuração, planos vigentes, dez perguntas frequentes e CTA. Cadastro, login, planos, termos, privacidade e demo mantêm suas rotas. O catálogo da Central de IA lista modelos do provedor e rótulos de custo verificáveis. **Testar API** aceita a chave configurada ou uma temporária, sem rodar inferência nem guardar a chave temporária. Ajustes avançados, testes de modelo, recomendações e orçamento ficam recolhidos.

A regressão isolada passou em 42 testes. Os 10 testes dirigidos finais cobriram catálogo, chave temporária, busca, foto, fila e transporte indisponível. O Chrome verificou 360, 390, 768, 1.024, 1.440 e 1.920 px sem overflow horizontal, além de navegação, FAQ, fotos e troca de nicho na demo. O painel móvel foi verificado com fixtures HTTP. O build público gerou cerca de 74,7 kB de JavaScript e 24,8 kB de CSS compactados, sem incluir fontes ou imagens. Uma amostra de CPU com testes concorrentes não serve de comparação antes e depois. O worker local não foi reiniciado, não houve novas publicações reais e não se usaram chaves de clientes nos testes.

## Central de inteligência artificial

Configurações ganhou uma central para a seleção de ofertas. Ela reaproveita credenciais, lista modelos, testa o contrato estruturado com autorização, mostra consumo e calcula projeções com horários dos grupos e uso medido. Aplicação explícita com revisão, orçamento local e opção de provedor reserva. O motor nativo permanece disponível. O Laboratório reaproveita os adaptadores com MFA e credenciais separadas. O editor de mensagens e a classificação legada continuam com configuração própria.

No cenário de dois grupos entre 09h e 21h com dez minutos de intervalo, a capacidade é de 144 horários por dia e 4.320 em um mês de 30 dias, independente da demanda de IA. A operação consultada tinha três grupos ativos, 216 horários por dia e Groq `openai/gpt-oss-20b` salvo. Não havia contadores mensais de seleção nessa verificação e não foi efetuada inferência com as chaves do cliente. A cota real, o saldo e a melhor opção para a conta do cliente dependem de dados do provedor e de amostras autorizadas.

A regressão isolada sem rede externa passou em 19 testes. O Chrome móvel confirmou a recomendação sem escrita, o teste bloqueado até autorização e a confirmação antes da aplicação. A rota da central respondeu com autenticação obrigatória no ambiente local. O worker em operação não foi reiniciado para esta verificação.

## Resultados por intervalo de datas

Resultados aceita data inicial e final inclusivas no fuso do dispositivo, em intervalos de até 30 dias. A fonte Shopee mostra a estimativa dos pedidos concluídos, as comissões pendentes e a soma dos valores informados na consulta. O CSV apresenta comissões confirmadas e valor de vendas quando os campos estão presentes. O gráfico agrupa os dados por dia UTC.

## Indicador da conexão Shopee

Integrações relê o status após uma consulta de validação bem-sucedida. O painel inicial diferencia credencial salva aguardando validação de acesso verificado. O diagnóstico local encontrou a credencial verificada e uma rodada recente do Garimpo registrada no ambiente recuperado.

## Incidente local de CPU e prontidão do WhatsApp

Em 24/11, o emulador Firestore atingiu 405% de CPU e 2,45 GiB de RAM mesmo com o worker parado. Os logs registraram `OutOfMemoryError: Java heap space` em consultas e falhas repetidas de exportação. O snapshot de 147 MiB indicava 22/11 às 22:28 (São Paulo), com marcador de exportação falha. O worker teve picos de 170% na inicialização e apresentou um único processo navegador Chromium, seus filhos e um gateway Node. Não houve reinícios automáticos detectados nos containers de emulador ou worker. O emulador foi suspenso preservando memória e volumes. Após a suspensão, a CPU dele caiu a 0%.

O Compose configura memória e paralelismo da JVM. O emulador, worker e gateway aumentam o intervalo de recuperação em caso de falha. A publicação e a leitura do painel distinguem sessão autenticada, transporte pronto, inventário indisponível e permissão por grupo. A atualização do inventário não impede o heartbeat, conserva a lista anterior por até dois minutos e não reutiliza dados expirados. Somente recusas comprovadamente anteriores ao envio podem voltar à fila. O painel evita sobrepor requisições de conexão e suspende essas consultas em abas ocultas.

O build web e a configuração do Compose passaram. Passaram 14 testes Node do gateway, pareamento e envio simulado e três de saúde de volume no Linux. A regressão isolada em Firestore vazio teve 36 de 37 testes aprovados, incluindo o novo caso de espera por transporte ou inventário. O teste de prioridade do Garimpo encontrou um `StopIteration` na fixture de consulta, reproduzido também no commit anterior. Em repouso, esse emulador temporário mediu 0,17% de CPU e 537,5 MiB.

Em 25/11, o container voltou a iniciar e repetiu a falha de heap. Foi suspenso de novo, com o worker parado. Uma cópia isolada do snapshot não ficou saudável com o heap padrão de 2,5 GiB. Com 3,5 GiB e dois processadores para a JVM, a cópia respondeu a uma consulta Firestore e gerou uma nova exportação. Na amostra após a exportação, o container usava 0,41% de CPU e 4,10 GiB de RAM. Esses valores não medem a carga de automações em uso.

A retomada local a partir do snapshot de 22/11 às 22:28 depende de autorização devido ao risco de perder alterações posteriores. Sessão e volumes originais não foram removidos. Não houve envio de teste real.

## Mini tutoriais no painel

Integrações e Automações têm guias contextuais de três passos para conectar a Shopee, vincular o WhatsApp e configurar a automação de um grupo. Minha conta → Mini tutoriais reúne os guias na área de ajuda. As ilustrações são locais. Abrir ou navegar pelo tutorial não ativa integrações, consultas ou publicações.

Build web validado no Docker. Chrome com conta sintética confirmou os nove passos, as ilustrações, Voltar, Concluir, Escape, retorno de foco e acesso pelo menu em desktop e celular.

## Estúdio de artes com prévia ao vivo

Criar arte ganhou os modelos Oferta Imperdível, Premium, Promo Relâmpago e Moderno, oito cores editáveis, enquadramento de fotos, campos comerciais, marca, CTA e três formatos de publicação. O painel desktop mantém a prévia ao lado do editor. No celular, os botões **Editar** e **Ver prévia** alternam as áreas.

Prévia e fila de exportação usam o mesmo compositor Pillow. O pacote `qrcode` é usado localmente para o PNG. A URL de afiliado é preservada e a prévia informa quando ela excede a área visual. Paletas são salvas com revisão por operação e os modelos reutilizam a biblioteca privativa. O Estúdio usa o upload validado e o lookup Shopee existente.

A revisão visual cobriu 20 PNGs de panelas, fones, cosméticos, air fryer e moda. O decodificador independente leu oito QR Codes e confirmou o endereço original. Os testes dirigidos cobrem os três formatos, textos e preços longos, persistência e isolamento. A comparação em Docker confirmou que a prévia e o arquivo do worker têm os mesmos bytes.

O build web passou. A aceitação no Chrome com `python filiauto/tools/check_studio_editor.py` confirmou edição desktop e celular, persistência, prévia e exportação byte a byte. Backend e worker usam o mesmo motor tipográfico explicitamente, inclusive quando a imagem Docker do worker disponibiliza RAQM.

## Ações em lote na Central de Automações

Marque automações individualmente ou selecione todas para iniciar, pausar ou excluir as rotinas escolhidas. **Pausar todas** atua nas automações em andamento. Cada alteração usa a revisão do grupo e passa pelas verificações do mesmo endpoint usado nas ações individuais. Se uma rotina falhar, as demais continuam e a interface identifica a falha. A exclusão preserva o grupo, as ofertas e o histórico.

A coluna da Central e a identificação dos grupos nos cards ficam centralizadas. Os controles em lote ficam disponíveis para o proprietário da operação.

Build web e `python filiauto/tools/check_automations_center.py --batch-only` passaram. A aceitação usou três grupos simulados e verificou seleção por teclado, alinhamento em desktop e celular, conflito parcial, pausa geral e confirmação de exclusão.

## Rodapé das mensagens promocionais

O modelo padrão e o renderizador de modelos personalizados deixam de acrescentar “Link de afiliado.” automaticamente. A URL original e as regras de edição permanecem. Uma cópia exata do padrão antigo passa a usar o rodapé atual ao abrir o editor ou renderizar uma nova mensagem. Textos individuais e identificações publicitárias escritas pelo cliente são preservados.

Na operação local, a correção pontual da fila só se aplica ao rodapé automático de tarefas pendentes e sem tentativa registrada. O restante da mensagem, o link e o agendamento são preservados. Três testes de geração, prévia, fila e mídia passaram no Docker isolado, e o TypeScript passou.

## Catálogo de nichos

Garimpo, grupos, automações, ofertas, Estúdio e Laboratório usam opções prontas. Casa e cozinha, Tecnologia, Pets, Moda, Beleza, Decoração e Variedades têm termos Shopee, critérios de finalidade e orientação para a IA opcional. As Boas-vindas usam as mesmas opções para novas escolhas. Os registros anteriores e suas preferências continuam preservados. Palavra-chave específica continua disponível na pesquisa manual.

Os termos sugeridos são lidos do catálogo ao buscar. O cursor aceita todos os termos da seleção, incluindo o 11º de Casa e cozinha. A validação interna dos perfis ainda limita a lista de palavras-chave personalizada a dez itens.

O build web e os testes dirigidos de classificação, cache, paginação, regras de grupos e publicação simulada passaram. O teste de aprovação concorrente passou isoladamente após um timeout de lock no emulador durante a suíte.
O Chrome confirmou as sete opções, a descrição associada e o nicho enviado pelo Garimpo em desktop e celular. O roteiro geral da Central criou as rotinas com os seletores, mas excedeu a espera ao verificar o botão de pausa da terceira rotina.

## Continuidade do Garimpo automático

A agenda local mostrou rodadas sem abastecimento, com respostas GraphQL 10000, anúncios sem foto utilizável e bloqueios de repetição. O código também limitava cada termo a cinco páginas e adiava três minutos a próxima rodada sem ofertas. A automação agora segue a indicação de próxima página da Shopee e guarda o cursor entre lotes. Sem abastecimento, retoma em dois segundos enquanto há trabalho pendente e aguarda 30 segundos após esgotar a varredura. Produtos já analisados com falha aguardam antes de nova confirmação. Cache, limites comerciais, pausas da Shopee, validação de imagem, nicho, deduplicação e regras de publicação continuam ativos.

O teste isolado em Docker confirmou a retomada na página 4, a espera registrada pela limitação simulada da Shopee e a publicação simulada da oferta com foto encontrada na página 6 do mesmo termo. A regressão de seis agendas em três ciclos também passou.

A operação local tem uma restrição adicional comprovada. Das fotos validadas na amostra operacional, 20 falharam ao serem gravadas. O uso registrado era de 249,88 MiB de uma cota de 250 MiB, apesar de o volume Docker ter espaço. O diagnóstico agora diferencia cota de armazenamento de uma foto inválida. Seis testes de mídia e cota passaram, incluindo a recusa de gravar uma foto válida com a cota cheia. Os testes de pesquisa manual por nicho de cozinha falharam também no código anterior porque o perfil gerado tem 11 termos e a validação permite 10.

## Vinculação do WhatsApp no mesmo celular

O painel agora permite vinculação por telefone com código de oito caracteres e QR Code. O proprietário informa DDI e DDD, recebe o código na interface e confirma no próprio WhatsApp. O telefone solicitado e o código ficam cifrados, com expiração e proteção pela revisão da sessão. O worker consome cada pedido uma única vez.

## Limite mensal da IA para seleção de ofertas

O teto configurável de tokens reserváveis passou a 24 milhões por mês. O formulário mostra os limites por análise, por chamadas e por mês. A reserva só é registrada conforme o uso autorizado e segue sujeita aos outros limites da configuração.

## Fotografia obrigatória na publicação automática

No histórico local, 103 de 156 envios automáticos aceitos na amostra haviam sido encaminhados sem mídia. A preparação tolerava falha de download e o transporte permitia texto sozinho. O Garimpo agora exige fotografia válida do próprio anúncio. A distribuição confere novamente o arquivo e a sessão antes do IPC, inclusive em tarefas antigas. Veja os critérios e os limites de recuperação no README.

## Motor nativo de ofertas e Laboratório de IA

O Garimpo automático canônico usava ordenação comercial e deduplicação por anúncio. Anúncios diferentes da mesma família podiam ocupar a fila. A seleção nativa agora usa o contexto recente do grupo, famílias, similaridade, preço observado e critérios de qualidade antes da preparação. A verificação dos dados comerciais continua antes do enfileiramento. Consulte o README para configuração e interpretação.

O Laboratório administrativo com MFA simula a seleção e pode comparar o motor nativo com Google Gemini, Groq, OpenAI e Ollama local. As consultas e os históricos do Laboratório ficam isolados da operação comercial. Os contratos dos provedores são exercitados com respostas simuladas. A consulta real depende de credenciais próprias e autorização.

## Latência do disparo de ofertas

Uma amostra local anterior à alteração registrou de 110 a 162 segundos entre o horário previsto e o aceite em seis envios, enquanto o transporte levou de 1,4 a 3,5 segundos em oito envios. O ciclo de publicação passou a consultar a fila a cada dois segundos em uma thread própria, independente de importações, relatórios e manutenção, com até dois despachos e a alternância de prioridade existente. A reserva registra `queue_delay_seconds` para medir a espera após `dueAt`. As regras de publicação e o controle de concorrência por grupo continuam na transação.

## Permissão de postagem do administrador no WhatsApp Web

A sondagem da sessão vinculada encontrou `announce=true`, `iAmAdmin()=true` e `isReadOnly=false` no modelo nativo de JR Fashion e JR Casa & Cozinha. O whatsapp-web.js 1.34.8 copia `announce` para o campo público `isReadOnly`. A leitura anterior desse campo como permissão individual era incorreta.

Sondagem da fila e despacho compartilham a verificação no gateway. O resultado antigo da sondagem é descartado por versão. Uma recusa real ou permissão ainda não verificada mantém o trabalho pendente. A checagem corrigida passou nos dois grupos usando somente leitura, sem publicar para validar. Filas, consentimentos, cadência e histórico foram preservados.

Após autorização para reiniciar o worker local, a sessão reconectou e a sondagem v2 do grupo reportado registrou `group_ready`. O grupo permaneceu parado com a fila de 23 ofertas.

## Diagnóstico de publicação e logs operacionais

O histórico de JR Fashion mostrou uma oferta antecipada e reservada pelo worker, seguida de recusa antes de chamar o envio. A sondagem somente leitura do mesmo gateway confirmou `read_only` em JR Fashion e JR Casa & Cozinha, enquanto o GRUPO TESTE estava disponível. A interface agora mostra a restrição e preserva as próximas ofertas pendentes, sem repetir tentativas incertas.

`operational_logs.py` registra eventos sanitizados por operação, grupo, automação e tarefa, incluindo correlação do garimpo, janelas, reserva, envio e histórico. A visão por cliente exige membership e a visão global exige MFA. A consulta paginada recebe novos eventos a cada cinco segundos. Retenção padrão de sete dias, administrável entre um e 30 dias, com limpeza separada do histórico comercial. Diagnóstico usa heartbeats de execução e estados observados.

Enviar agora grava uma reserva por fluxo e devolve o horário previsto pelas regras do grupo. O resultado de publicação só aparece após a conclusão do worker.

O teste externo autorizado no GRUPO TESTE teve um único aceite do WhatsApp. A oferta usou foto, preço e link de afiliado consultados na Shopee. Histórico e eventos permaneceram após reiniciar o backend. Os resultados da regressão e a confirmação de entrega estão em `docs/TESTES_FILIAUTO.md`.

## Janela e cadência de publicação

Em 20/11/2026, Windows mostrou 16:53 no fuso de São Paulo; Docker, backend, worker, frontend e emulador mostraram 19:53 UTC. O timestamp de leitura do Firestore coincidiu com o backend, que converteu para 16:53. Os grupos observados com janela 09:00–21:00 estavam pausados e a janela estava aberta. A previsão anterior confundia “sem horário antes de vencer” com “fora da janela”. O worker usava adiamentos de dez segundos em vez do próximo horário permitido.

Previsão, worker e verificação antes do transporte usam a mesma lógica IANA. Alterações de horário ou intervalo reavaliam esperas temporais da fila automática existente e reagendam o garimpo sem reduzir bloqueios legítimos. O worker reconcilia esperas inconsistentes de grupos ativos no início. Horários noturnos atravessam o dia e a seleção explícita de 24 horas mantém as outras regras. Nenhuma automação pausada foi reativada para testar.

## Auditoria operacional do Garimpo e do WhatsApp

Na rodada relatada, quatro produtos passaram pelos filtros, três já estavam na fila na hora da seleção e um tinha repetição bloqueada. Outro termo retornava HTTP 200 com erro GraphQL 10000. A varredura deixava o cursor parado nesse termo e o painel tratava o erro genérico como indisponibilidade. As buscas manual por nicho e automática agora tentam os próximos termos nesse caso, preservando as esperas do fornecedor. O painel distingue falha de catálogo de descartes e conta elegibilidade após deduplicação.

Com a integração real, a auditoria encontrou dados de catálogo nos seis nichos. No Garimpo manual, Casa e cozinha retornou 20 produtos e 12 compatíveis; Moda retornou 20 e 20. Uma oferta manual preservou preço, comissão, foto e link na fila de teste. O Garimpo automático encontrou 20, confirmou três após os filtros e inseriu as três na fila simulada, cada uma com foto, link e horário previsto.

O único texto real autorizado foi aceito pelo aparelho, gerou um registro no histórico e teve recebimento confirmado pelo usuário no GRUPO TESTE. Envio real com foto e ciclos automáticos completos no WhatsApp continuam sem validação externa.

## Execução das automações e remoção em lote

O worker usava uma thread de pesquisa que executava apenas uma agenda por passagem, no máximo a cada dez segundos. A publicação ou revalidação também bloqueava o ciclo principal. A inspeção do ambiente encontrou o worker saudável, três grupos vinculados sem automações ativas e nenhuma agenda ativa de WhatsApp nesse momento. O histórico do cliente registrava quatro aceitações pelo aparelho e três tentativas incertas.

`worker.py` e `Automations.due/tick` passaram a distribuir agendas vencidas por duas vagas, com despacho separado. O bootstrap recupera agendas ausentes somente de grupos canônicos já ativados. A fila encerra reservas expiradas mesmo quando há outras ofertas vencidas, registrando resultado incerto. As esperas da Shopee, consentimento, intervalos e separação por grupo continuam valendo. O painel informa fases, horários disponíveis e a última aceitação pelo aparelho.

**Remover ofertas** atende às filas manual e automática. A seleção pesquisável cancela tarefas pendentes e mantém a ordem e o histórico. Tentativas em andamento são devolvidas como impedimentos. A automação evita recolocar o produto removido no mesmo grupo por 30 minutos e continua abastecendo com outros produtos.

## Revisão e ordem da fila automática

A inspeção local encontrou 17 tarefas pendentes, ainda ligadas ao grupo original, com revisão de regras anterior. A automação estava pausada durante a inspeção. Ao retomar, o worker reconfirma regras, oferta, nicho, preço quando necessário e vínculo. Ele só atualiza a revisão de destino de uma tarefa pendente canônica que ainda não teve tentativa. Histórico e reservas incertas são preservados.

**Embaralhar** e **Priorizar** na fila automática gravam posição independente do horário. A lista, a previsão e o worker usam a mesma ordem entre ofertas disponíveis. Agendamentos explícitos, tentativas iniciadas, antecipações, intervalos e esperas da Shopee continuam protegidos. A previsão distingue ofertas fora das regras e nova consulta de preço.

## Reserva de envio após recusa do WhatsApp

O diagnóstico local encontrou três tentativas com foto sem confirmação, com cerca de um segundo entre a reserva e a falha. A versão anterior descartava o motivo retornado pelo adaptador e mantinha a reserva mesmo para recusas anteriores ao envio. O histórico antigo não informa em que etapa essas três falhas ocorreram.

O adaptador diferencia recusas comprovadas antes da chamada de publicação e resultados ambíguos. Recusas comprovadas liberam a reserva e deixam a oferta em revisão com o motivo. A fila informa até quando a reserva está ativa e sinaliza resultado incerto. Ofertas incertas continuam bloqueadas para repetição automática. Validação com transporte simulado.

## Automações independentes do Pro

A central reúne rotinas por grupo, com indicadores, preferências, previsão e links para fila e histórico. Cadastre o grupo em Meus grupos e use **Automações → Adicionar automação**. A rotina nasce pausada. A cota é administrativa e uma rotina por grupo é validada no backend. Pausar ou remover conserva as ofertas e o histórico. A perda do Pro bloqueia despachos e pausa as rotinas preservadas quando o agendador as processa.

A entrega usa a mesma infraestrutura de desenvolvimento. Validação de catálogo e publicação usa fixtures e transporte simulado. Os limites e autorizações de operação continuam registrados nas pendências do produto.

## Sincronização e documentação

O repositório remoto usa `main` como branch padrão. O Filiauto reside em `codex/filiauto`; antes da revisão, o commit de código local já coincidia com a branch remota. A documentação e referências locais foram reconciliadas e versionadas com o [README atual](../filiauto/README.md), o [guia de instalação](../filiauto/INSTALL.md) e um .env de exemplo sem credenciais. `main` e os arquivos de trabalho do Achadinhos JR ficam fora desta entrega.

## Classificação por finalidade e controles da fila manual

A regra anterior aceitava o aquecedor de cera pelo termo “panela”. O classificador compartilhado prioriza finalidade específica, processa os metadados disponíveis e mantém itens incertos fora da Automação. A IA opcional só sugere o tipo em casos ambíguos.

A fila manual tem ordem persistente por grupo, botão Embaralhar e Enviar agora por oferta, com motivo quando indisponível. A antecipação reserva só o item escolhido e mantém a ordem dos outros. O intervalo continua baseado na confirmação do transporte.

## Estabilidade de Ofertas manuais

A atualização das listas aguarda a resposta antes de consultar novamente. O backend lê produtos em lote e o worker separa a leitura de links do ciclo da fila. A espera da Shopee tem horário de nova tentativa e alternativa de preenchimento manual com o link original. A mudança preserva grupo, cadência, consentimento e isolamento.

## Garimpo manual e automático sem tetos demonstrativos

O Firestore de desenvolvimento confirmou um perfil manual em 20 de 20 consultas, sem resposta Shopee que comprovasse restrição externa do incidente. Removidos os tetos demonstrativos de perfil e operação. Orçamentos explicitamente configurados e proteções de frequência e concorrência permanecem. A automação retoma adiamentos legados quando elegível. Bloqueios informados pelo fornecedor ficam persistidos entre serviços e reinícios. Sem alteração ao Achadinhos JR.

## Boas-vindas e continuidade da automação (20/11/2026)

Apresentação em tela cheia com cinco etapas, confirmação, retomada e edição posterior em Configurações. A etapa de personalização reutiliza o editor de modelos Pro. Perfil dos afiliados em Administração agrega as respostas sob MFA. Garimpo e cadastro de novos grupos usam o nicho escolhido como sugestão.

O limite diário de publicação por grupo deixou de controlar a fila e o preparo automático. A compatibilidade mantém as tarefas e os históricos de grupos existentes. No ambiente de desenvolvimento, a única rotina ativa registrada em estado de cota apontava o orçamento local de consultas Shopee. Veja PROGRESSO e TESTES para a validação simulada.

## Modelo de mensagem Pro e reserva preventiva (20/11/2026)

Editor em Configurações com modelo por operação e grupo, variáveis, prévia WhatsApp, restauração e validação do benefício no backend. Novas mensagens usam a preferência quando elegíveis. Fila automática reabastece preventivamente entre rodadas. IA opcional aguarda após 429 e mantém o texto local disponível. Consulte PROGRESSO e TESTES.

## Motor de Garimpo automático (20/11/2026)

Classificação determinística por tipo e varredura persistente por termos e páginas para grupos em automação gerenciada. O worker separa abastecimento do intervalo de publicação e continua após páginas repetidas. A telemetria distingue busca, preparação, fila abastecida, disponibilidade e limite diário. Veja PROGRESSO para diagnóstico e TESTES para evidências.

## Correções definitivas do Filiauto (20/11/2026)

Especificação vigente em `FILIAUTO_CORRECOES_DEFINITIVAS.md`. Novo início explícito da automação gerenciada prepara produtos sem aprovação individual e preserva o histórico antigo. A fila manual retoma a preparação ao reconectar e usa as próprias preferências. Operação vertical com atividade, fila e histórico distintos. Landing agora tem prévias por função, fotografias variadas e PNG produzido pelo compositor. Consulte PROGRESSO, PENDENCIAS e TESTES.

## Landing centralizada e operação em fluxo vertical (20/11/2026)

Landing usa a mesma largura e alinhamento para cabeçalho, demonstração, funcionalidades e planos. Automação e Ofertas manuais empilham controles e fila. O início manual registra um lote durável e o worker prepara em etapas, com pausa, retomada e previsão para até 500 tarefas. A atividade automática indica os produtos da rodada, fila e bloqueios. O diagnóstico do grupo com 140 candidatos está em PROGRESSO. Veja TESTES para a validação em emuladores.

## Navegação interna e acompanhamento da fila (20/11/2026)

Cards responsivos nas três áreas de Ofertas manuais e nas navegações equivalentes de Configurações e Integrações. Fila com previsão do servidor, contagem regressiva e antecipação via worker nos dois fluxos. Garimpo em linhas, Meus grupos com identidade privada e landing com demonstração integrada. Consulte PROGRESSO para o diagnóstico dos 140 candidatos e TESTES para as evidências. A validação local não comprova envio real nem consulta de foto em conta pareada.

## Controles simplificados e landing (20/11/2026)

Modo único por grupo, lote finito ou contínuo em Ofertas manuais, preferências recolhidas na Automação e landing reconstruída. 36 testes, 3 reexecutados, build e navegador passaram com emuladores e grupo demonstrativo. A alegação de superioridade no título requer validação antes de uma publicação comercial.

## Operação manual e garimpo automático separados (20/11/2026)

Ofertas manuais, Garimpo e Automação agora têm destinos claros no menu. A fila persistente registra origem e fluxo. Consultas, comandos e agendamentos mantêm o recorte por grupo. Integrações passou para Configurações. Mensagem padrão distingue preço único, preço anterior verificado e faixa confirmada. Build, navegador e 41 testes de backend passaram. Sem disparos externos.

## Ofertas em duas abas e três modos por grupo (20/11/2026)

Ofertas em duas abas, modos por grupo, filtros compartilhados e fila unificada implementados. O Garimpo automático foi testado com catálogo sintético, inclusive ranking efetivo. A validação no navegador usou publicação simulada. Consulte PROGRESSO para detalhes.

## Sessão, telas de referência e Shopee (20/11/2026)

Sessão da landing, remoção de Primeiros passos, ajustes visuais e consulta direta de conversões entregues. Testes locais passaram. A chamada real à Shopee depende de credencial habilitada. Veja PROGRESSO.

## Incremento links, Resultados e transporte local — validado localmente (20/11/2026)

A jornada completa no navegador passou, incluindo download de PNG na demonstração isolada.

Implementados nesta execução: identificador canônico na lista de ofertas; leitura de short/universal links via redirects GET; remoção Meta da UI; retomada do QR existente; transporte local de texto/PNG com consentimento por grupo, reserva durável e bloqueio de repetição; Resultados seguindo referência. Testes dirigidos de backend, Node, build e aceitação DOM da operação passaram. Pausa durante envio com resultado incerto também passou em teste dedicado. A validação externa segue pendente. Nenhuma conta pareada/envio externo realizado pelo agente. As evidências estão no PROGRESSO. Não tocar Achadinhos, owner, volumes de sessão ou produção.

## WhatsApp Web local e Integrações — estado vigente

Implementação local do QR real entregue: web_whatsapp.py + gateway Node no worker, volume exclusivo, lifecycle/estado/número/inventário e seleção de grupo com autorização por tenant. Sidebar Integrações independente de Configurações, autorizando oito áreas. Referências em REFERENCIAS_DEFINITIVAS.md e referencias-visuais/. QR real observado sem escaneamento; 28 testes dirigidos + guarda final e build passaram. Número/grupos/restauração de aparelho pareado aguardam o usuário escanear, não declarados homologados. Envios/bot externo/transporte continuam desativados. Cloud alternativa. Leia fechamento de PROGRESSO para DOM/saúde e README para uso. Não repetir bootstrap, capturas, suites amplas ou leitura de sessões. Worker ativo; quatro serviços development, staging parado.

## WhatsApp Web local — em execução

O proprietário esclareceu: whatsapp-web.js é a modalidade principal solicitada no desenvolvimento; Cloud é alternativa. Referências novas em REFERENCIAS_DEFINITIVAS.md e docs/referencias-visuais/. Nova área Integrações autorizada na sidebar, independente de Configurações (oito áreas para owner com permissões). Implementação em andamento em web_whatsapp.py, whatsapp/gateway.cjs, imagem worker com Node/Chromium, volume privado e UI de vinculação. Ainda não declarar conexão real, QR observado ou homologação: build/testes e ensaio sem parear estão pendentes. Sem envios. Não tocar sessão/arquivos Achadinhos. Worker deve terminar ativo.

## Reconstrução operacional — checkpoint vigente (19/11/2026)

Incremento funcional local entregue e validado; detalhes e evidências no topo de PROGRESSO_FILIAUTO.md. Fonte: PEDIDO_RECONSTRUCAO_OPERACIONAL.md. Ofertas persistentes/inline, fila por grupo, modos contínuos separados, testes oficiais GET no painel, Garimpo com ações distintas e demo persistente com PNG real estão implementados. Nenhum fornecedor foi ensaiado com credencial real; WhatsApp completo/grupos convencionais continuam bloqueados externamente, não eliminados. Produção/envios/cobranças bloqueados. Cadastro após conta, landing premium e refinamento restante ainda pendentes, sem alegação de término integral.

Próximo: ensaio autorizado via campos seguros de Configurações; seguir fase de experiência independente sem refazer o núcleo. Não repetir bootstrap/regressão ampla/capturas. check_operating.py é a aceitação DOM atual (sem screenshots); harnesses antigos têm seletores anteriores. Worker deve permanecer ativo, quatro serviços dev; staging desligado. Ver fechamento final de build/saúde no PROGRESSO.

## Reconstrução operacional aprovada — checkpoint atual

Fonte: PEDIDO_RECONSTRUCAO_OPERACIONAL.md. Nova prioridade operacional sobre refinamento. Implementação em andamento: ingestão durável, Ofertas integrada, fila por grupo, diagnósticos oficiais sem envio e demo em namespace separado. Cinco testes iniciais passaram; build intermediário passou. Demo/canais/testes finais ainda em andamento. Worker pausado para testes, retomar antes da entrega. Não repetir bootstrap, não tocar Achadinhos ou dados de produção. Progresso atual no topo de PROGRESSO_FILIAUTO.md.

## Conferência final adicional

A liberação manual explícita agora identifica como manual também a tarefa antiga de origem desconhecida; não libera execução automática após downgrade. O teste dedicado passou em 1,784 s. Worker retomado no finally. A aceitação DOM ampliada com oferta → escolha do grupo → fila passou; resultado e limites do fechamento abaixo permanecem vigentes.

## Especificação definitiva — fechamento local confirmado (19/11/2026)

Esta é a seção vigente. Pedido integral em ESPECIFICACAO_DEFINITIVA_FILIAUTO.md; orientações anteriores incompatíveis são históricas. Branch codex/filiauto, Achadinhos JR operacional/credenciais/dados intocados; owner e MFA existentes preservados, sem novo bootstrap.

### Última tarefa / atual / próxima
- Última concluída: aceitação DOM ampliada com seleção de grupo no editor, mensagem preparada na fila e download binário de PNG real Vitrine; finalizou sem falhas.
- Atual: sistema local disponível para avaliação. Preparação técnica A–G entregue no sandbox, sem declarar OAuth, integrações reais, piloto ou lançamento completos.
- Próxima: proprietário experimentar a operação simplificada e decidir os gates comerciais; Google OAuth oficial e homologação dos canais exigem continuação específica, sem login/conexão fictícios.

### Inventário e resultado por etapa
| Etapa | Resultado verificado |
|---|---|
| A — Fundação | Sete páginas: Início, Meus grupos, Garimpo, Ofertas, Criar arte, Resultados, Configurações. Dark-only roxo/preto, sidebar recolhível, mobile adaptado, perfil inferior com plano atual e suporte. Segurança/roles/membership continuam no backend. |
| B — Cadastro/planos | Gratuito permanente sem pagamento; Pro 2990 centavos/mês provisórios, trial 3 dias e anual null. Demais cotas são demonstrativas/editáveis. Novas contas e adesões ao novo Pro têm fallback gratuito; expiração rebaixa benefícios sem apagar registros. Planos anteriores arquivados para novas aquisições, snapshots/direitos/renovação adquirida preservados. Onboarding de três passos opcionais; etapa Shopee abre sua configuração diretamente. Google real explicitamente pendente. |
| C — Painel/grupos | Dashboard simples com valores disponíveis/importados, desconhecidos sem zero presumido, tarefas simuladas separadas e controles de grupo. Configuração unificada grava destino/nicho/perfil/automação/schedules numa transação com CAS/cotas/binding. Lista de grupos vem da conexão autorizada; somente simulador retorna grupo fictício identificado. Configurações centralizadas com Shopee/WhatsApp/IA/marca/mensagem/segurança. |
| D — Operação | Garimpo por nicho/termo, sem perfil visível; catálogo/fotos apenas autorizados. Oferta individual/lote, falha independente e link pendente sem produto/preço falso; concluir pendência e salvar são transacionais. Editor escolhe grupos e conserva texto revisado/link. Fila manual tem comandos idempotentes próxima/quantidade/lote até 500, edição CAS/ordem/prioridade/agendamento e exclusão sem apagar histórico; worker respeita regras e serialização. Comando manual não reativa automações pausadas. Automação exige Pro/consentimento/pausa válidos inclusive no commit; tarefa antiga de origem incerta após downgrade exige revisão humana. Repetição por produto/grupo exige dois preços verificados + limiar configurado, em Decimal; unknown/running e limiar vazio bloqueiam. Histórico anterior projetado por lotes de 50 antes da execução. |
| E — Complementos | StudioSimple com Vitrine única em 1080×1920/1080×1080/1080×1350, recorte branco opcional, marca, geração worker, download e link separado. Novas gerações no editor usam Vitrine; artes/referências antigas preservadas. Bot: 1 oferta / 2 arte, whitelist/silêncio, PNG e link separado; nenhum envio a grupos. Resultados simples, resumo básico e detalhe Pro; CSV secundário preservado/cifrado/lazy. Suporte WhatsApp depende do contato administrativo, sem número inventado. |
| F — Administração/site | Administração separada com MFA, clientes/assinaturas/benefícios/cotas/cupons/receita simulada/saúde e metadados allowlist. Tipo gratuito configurável e flags novas editáveis. Site e demo coerentes com dois planos/sete áreas; fluxo Shopee → mensagem → grupo elegível → oportunidade. Gratuito continua selecionável ao alternar anual; Pro anual indisponível até configuração de preço. |
| G — Integração | Regra de segurança e domínio sandbox preservadas; quatro serviços healthy, worker ativo; staging desligado. Build e testes finais descritos abaixo. Sem screenshots/galerias, rebuild geral, contratação, publicação externa, envio, cobrança ou migração real. |

### Mantido / simplificado / retirado
- Mantidos dados, assinaturas/snapshots, mídias/PNGs, fontes financeiras, auditoria, isolamento, MFA, sessões, vault, quotas, leases/fencing, worker, backups/procedimentos Docker e contratos históricos necessários. Consulta de símbolos do legado foi somente leitura, sem import/configuração operacional.
- Simplificados grupos e automação em um formulário; garimpo sem cadastro de perfil; arte de um estilo; relatórios e configurações; menu e onboarding; catálogo público de dois planos.
- Retirados da experiência básica: calendário independente, gestão de equipe, chamados/notificações, migração, tema claro, biblioteca/editor de cinco modelos e relatórios técnicos. Grafo de dependências confirmou oito TSX mortos removidos: automations/calendar/destinations/integrations2/notificationBell/scout/storage/brand_composition. Exports mortos de Integrations/Team/TemplatesPanel/StyleFields/MigrationPanel/NotificationsPanel/ThemeToggle e versões públicas antigas foram removidos/reduzidos. Backends usados por compatibilidade/histórico/worker/admin permaneceram; não houve exclusão de dados.

### Evidências observadas
- Regressão final: **167 testes Python OK em 285,000 s**. Lotes intermediários: 29 OK (46,914 s), 49 OK (56,946 s). As duas falhas da primeira regressão (10 passos e concorrência de fixtures) foram corrigidas e passaram na regressão final. Não mascaradas falhas de segurança.
- Após guardas finais de origem antiga/Decimal: dois testes dirigidos OK em 2,988 s. Total da suíte cresceu em mais um teste depois da execução ampla; não afirmar que houve nova execução completa de 168.
- Build final TS/Vite: 69 módulos; público 240,75 kB / 75,32 gzip; aplicação 170,25 / 45,19; CSV lazy 20,84 / 6,76; CSS 97,95 / 20,13. Sem dependências novas.
- DOM check_definitive.py passou: sete nomes/tema, Gratuito sem fatura, limite de uma conexão, cadastro de grupo simulado, geração/download de um PNG Story verdadeiro do compositor, oferta manual → seleção do grupo → fila conservando texto, trial Pro de três dias, sete áreas em 390/1440 px sem overflow e negação de admin. Conta sintética desativada no finally; sem screenshot/galeria/chamada externa. Três formatos e fidelidade cobertos pelos testes do renderer, não alegar três artes DOM. Falhas prévias de nomes acessíveis e URL relativa do harness corrigidas e revalidadas.
- Última conferência: backend/frontend/worker/emulators running healthy; worker retomado com os fontes; staging sem serviços em execução. Health API development/sandbox; catálogo público observado Gratuito 0/sem expiração e Pro 2990/trial 3/anual null. CI remoto, produção, capacidade VPS e APIs reais não foram ensaiados. Procedimentos de backup/restore preservados, sem restauração demonstrativa repetida.

### Arquivos principais alterados
server: product_policy.py, groups.py, pending_offers.py, models.py, app.py, repository.py, platform.py, billing.py, commercial.py, scout.py, automations.py, distribution.py, destinations.py, templates.py, operations.py, onboarding.py, overview.py, presentation.py, results.py, private_bot.py. Front: application/navigation/ui/main; definitive.css; settings_simple/groups_simple/scout_simple/dashboard_simple/studio_simple/results_simple; pending_links/offer_targets; operational/presentation/access/billing2/admin/commercial/marketing/demo2/private_bot/private_settings/setup/support. Testes: test_definitive.py/test_queue_definitive.py e atualização de contratos substituídos em launch/scout/private_bot/v2_continuity. Harness check_definitive.py; README, AGENTS e registros/referências solicitados atualizados.

### Limites e decisões ainda pendentes
Google OAuth oficial; QR/lista de grupos/transporte WhatsApp homologados (grupos convencionais permanecem requisito comercial CENTRAL); conta/contrato Shopee/promoções/conversões e IA; PSP/jurídico/VPS/TLS/backup cloud e piloto real. Definir preço anual, cotas finais, bot por plano e limiar de preço, além da estratégia caso grupos convencionais não sejam viáveis. O limiar já é configurável por grupo, sem valor presumido; bot desligado nos novos seeds até decisão/override de teste. Administrador deve informar WhatsApp de suporte. Não há comprovação de número conectado, grupo real, entrega real ou comissão recebida.

Comandos e uso no início de filiauto/README.md. Endereços locais: http://127.0.0.1:8769/ , /demo , /app , /admin. Não reiniciar nem recriar o projeto; não repetir bootstrap ou suítes sem novo impacto. Os checkpoints seguintes são histórico preservado.

## Continuidade da especificação definitiva — validação final em curso

Última entrega no código: fila manual com comandos idempotentes (próxima/quantidade/lote até 500), edição CAS de mensagem/prioridade/agendamento, cancelamento sem apagar histórico, comandos manuais sem reativar automações pausadas. Produto/grupo agora têm reserva transacional e histórico de último preço: repetição exige preço anterior e atual verificados + critérios configurados; indefinidos bloqueiam repetição, unknown/running nunca repetem. Histórico antigo é projetado em lotes de 50 antes de executar. Automação revalida Pro/consentimento/pausa antes do transporte simulado e no commit. Gratuito conserva criação manual, sem coleta contínua.

Resultados simplificados, CSV secundário lazy, importações/pagamentos/históricos preservados; removidos 8 TSX antigos sem dependências após análise do grafo e exports mortos de equipe/migração/notificações/modelos avançados/tema. APIs internas necessárias e renderer histórico preservados. Landing/demonstração atualizados para dois planos/sete áreas, sem números fictícios como prova. Google OAuth real continua pendente de configuração/integração oficial; a UI informa isso e não simula login.

Evidência: regressão ampla executou 159 testes: 157 passaram e 2 falharam por expectativa antiga de 10 etapas e disputa entre agendamentos de fixtures. Corrigidos onboarding (3 etapas, opcionais) e tick de Scout com escopo opcional tenant+ator para testes; guardas do worker mantidas. Lote dirigido subsequente de 29 testes passou (46,914 s). Outro lote final de 49 passou (56,946 s), incluindo oito contratos definitivos + quatro de fila, billing/commercial/imports/bot. Build passou e CSV agora é chunk próprio sob demanda. Worker retomado; DOM check_definitive em andamento para sete áreas, Gratuito/Pro, grupo simulado e um PNG real; não afirmar conclusão DOM ainda. Primeiro DOM parou na jornada de grupo (etapa sendo isolada); uma edição de harness teve erro de indentação já corrigido, sem impacto no runtime.

Próxima tarefa: corrigir/observar DOM, conferir saúde e atualizar fechamento. Não repetir bootstrap ou modificar legado. Os registros seguintes são checkpoints históricos, não pendências atuais.
## Especificação definitiva — implementação em andamento (19/11/2026)

Fonte integral: ESPECIFICACAO_DEFINITIVA_FILIAUTO.md, superior às direções anteriores incompatíveis. Não repetir A–I antigo como aceitação desta direção. Proprietário/MFA preservados, worker pausado para testes e deve ser retomado ao entregar; quatro serviços/volumes mantidos, legado intocado.

A: navegação de sete áreas e dark-only implantados; removidas importações operacionais de calendário/equipe/chamados/notificações/migração/editor de cinco modelos. APIs/históricos necessários à compatibilidade/auditoria permanecem até revisão de dependências. Dashboard novo simplificado.
B: catálogo sandbox versionado Gratuito permanente/Filiauto Pro 2990 centavos provisórios, anual null, trial 3 dias; anterior arquivado somente para novos clientes, snapshots/direitos anteriores preservados. Novas contas têm fallback gratuito autorizado no backend; trial/assinatura expirados retiram automations/scout_automatic. Demais cotas são explicitamente demonstrativas; bot privado desativado nos dois novos seeds até decisão, com override administrativo possível. Onboarding agora três passos opcionais. Google OAuth real pendente de configuração, sem login fictício.
C: Groups.save grava destino/nicho/perfil/automação/agendamentos numa transação, com seleção de grupo elegível, CAS, cotas, dedup e isolamento. Somente conexão simulada retorna grupo demonstrativo explicitamente identificado. Grupos reais/QR permanecem bloqueados. Configurações centralizadas e suporte WhatsApp administrativo implementados; sem número inventado.
D/E: pesquisa simples por nicho sem perfil visível, links pendentes (sem preço falso) e lote preservado com status individual; estúdio único Vitrine em três formatos usa worker existente. Bot novo: 1 oferta / 2 arte. Em desenvolvimento: dedup por alteração de preço comprovada, controles de fila e resultados simplificados. Não marcar esta direção concluída.

Evidência parcial: cinco testes novos test_definitive passaram (6,526 s), cobrindo acesso gratuito, três dias, fallback sem exclusão, seed idempotente, conexão sem bot, configuração atômica/concorrência/isolamento. Build intermediário passou com 66 módulos (antes dos últimos módulos). Próximo: finalizar fila/repetição e UI restante, regressão proporcional às mudanças financeiras/worker, DOM sem imagens e reiniciar worker. Testes antigos precisam atualizar expectativas substituídas (menu bot/onboarding), mantendo asserts de segurança.
## Direção vigente — especificação definitiva (19/11/2026)

Leia docs/ESPECIFICACAO_DEFINITIVA_FILIAUTO.md (integral e prioritária para produto). Sete páginas: Início, Meus grupos, Garimpo, Ofertas, Criar arte, Resultados, Configurações. Somente tema escuro; Gratuito permanente e Filiauto Pro demonstrativo 29,90/mês, trial 3 dias, anual a definir. Bot privado: 1 oferta / 2 arte. Preservar proprietário/MFA, históricos/snapshots/dados e engenharia interna necessária. Trechos anteriores incompatíveis abaixo são históricos/superados, não requisitos ativos. Sem screenshots, subagentes, envios reais, cobranças ou produção.

## Retomada integral 2.0 — fechamento local atualizado (19/11/2026)

Esta seção é o estado vigente; os checkpoints seguintes são histórico preservado. Pedido integral da retomada: PEDIDO_RETOMADA_FILIAUTO_2.0.md. Branch codex/filiauto; legado, volumes e bloqueios de produção preservados.

### Última tarefa, tarefa atual e próxima tarefa
- Última concluída: revisão dirigida H/I, incluindo composição padrão persistida, herdada pelo editor e validada no navegador.
- Atual: entrega local para avaliação; A–I possuem a base técnica sandbox revisada conforme a matriz abaixo. Isso não é homologação comercial, auditoria absoluta do produto ou piloto real aprovado.
- Próxima: proprietário experimentar os fluxos locais; homologar adaptadores somente com contas/credenciais/autorização de teste próprias. Melhorias de escala listadas abaixo não devem ser confundidas com capacidade já medida.

### Conferência A–I e entregas desta retomada
| Incremento | Estado técnico conferido |
|---|---|
| A — Fundação | Identidade/tokens roxo e preto, sidebar oficial, responsividade e componentes existentes preservados. Sincronizado tema entre Preferências e botão; badge atualiza ao ler um aviso. |
| B — Site | Landing, FAQ, demo fictícia local e catálogo dinâmico existentes preservados. Catálogo público observado com Starter/Pro/Business e sete dias; sem alteração dos preços/configuração do usuário. |
| C — Aquisição | Cadastro/consentimento, confirmação, checkout/trial, cancelamento/recuperação e backend financeiro preservados; testes críticos passaram. Preços continuam demonstrativos. |
| D — Administração | Owner global observado já ativado, sem emitir/redefinir bootstrap. Acrescentados detalhes de cliente com MFA também no serviço, metadados allowlist, consumo, datas e histórico; e-mail vem do Auth provisionado/membership, sem membership implícita. Prévia local do plano em edição, sem publicação automática. |
| E — Cliente | Dashboard/onboarding/navegação existentes preservados. Dados pessoais agora têm endpoint e formulário próprios, CAS, e-mail somente leitura e recuperação pelo emulador; nome pessoal separado da operação. |
| F — Integrações | Configuração pela UI existente preservada. Credenciais salvas não representam homologação. Nenhum transporte real habilitado, consulta paga ou envio executado. |
| G — Operação | Biblioteca ganhou Todas/Rascunhos/Aguardando revisão/Arquivadas, limpeza de filtros e status fiel. Revisão filtrada por índice no servidor, com upgrade SQLite protegido por lock e rebuild paginado; 503 durante preparação, sem alteração canônica. Garimpo seleciona somente resultados visíveis após pesquisa. Bot ganhou pausa própria, saudação, modelos privados e formato persistidos com CAS; whitelist/HMAC/silêncio/idempotência/guardas do worker preservados. Modelos privados revalidados por tenant/versão; pausa impede eventos e resultados pendentes. |
| H — Estúdio/resultados | Minha marca ganhou composição padrão (família/fundo/posição/tamanho), usando StyleFields existente. Editor novo e cadastros sem composição explícita herdam, preservando ofertas antigas, modelos escolhidos, preço, produto, link e marca. Compositor/fingerprint visual mantidos. Comparação de períodos usa dados existentes; não calcula percentual em base zero ou com valores ausentes. Gráfico representa negativos abaixo de zero, desconhecidos sem barra, com tabela acessível. CSV, suporte e modelos anteriores preservados. |
| I — Integração | Testes dirigidos, segurança/pagamentos/isolation, build e DOM local concluídos; sem screenshots, galeria ou rebuild de containers. |

### Evidência desta execução
- Lote inicial: 17 testes de novos contratos/revisão/armazenamento/índice OK (30,928 s).
- Críticos: 31 testes de billing/commercial/imports/MFA OK (35,287 s).
- Ajustes pontuais: MFA/allowlist, upgrade com lock e operador ativo passaram; cinco de metadados Auth/perfil/provisionamento/aquisição OK (3,471 s).
- Último lote integrado: **21 testes de continuidade/modelos/bot OK (71,202 s)**, incluindo oito testes da retomada, worker, segurança e fidelidade dos contratos do compositor. Não foi executada uma nova regressão completa; os 145 do incremento anterior permanecem evidência histórica.
- DOM check_v2_continuity.py passou após composição: perfil, bot e composição persistidos no backend; editor herda composição; pausa própria; filtro de revisão; gráfico com positivos/negativos/base zero/ausentes (somente este relatório usa HTTP simulado); 390/1440 claro/escuro, sem overflow/erro JS/chamadas externas. Conta sintética desativada ao terminar. Nenhuma captura/galeria gerada.
- Build final TS/Vite aprovado (68 módulos); sem dependências novas. Startup/reload preservados. Build final: entrada pública 239,42 kB (74,91 gzip), aplicação lazy 256,81 kB (66,54 gzip), CSS 95,73 kB (19,63 gzip). Saúde final: backend/frontend/worker/emulators running healthy, worker ativo nos fontes atuais; staging sem serviços em execução. API health confirmou development/sandbox; catálogo público confirmou três seeds/sete dias. Nenhuma ação no legado.
- Problemas corrigidos: seleção oculta em lote, sinal do gráfico, telas pessoais sem edição real, preferências do bot/composição ausentes. Primeiro lote teve uma asserção da fixture apontando para format em vez de request.format; corrigida e retestada. Removida coleta duplicada da classe helper e fechado SQLite temporário da fixture. Avisos de depreciação existentes de TestClient/Pillow não são falhas ou prova de serviços externos.

### Arquivos do incremento
- server: account.py, app.py, cockpit.py, models.py, operations.py, presentation.py, private_bot.py, repository.py, search_index.py.
- web/src: account_profile.tsx, admin.tsx, analytics.tsx, brand_composition.tsx, operational.tsx, operating2.css, presentation.tsx, private_bot.tsx, private_settings.tsx, results.tsx, scout.tsx, security.tsx, support.tsx, ui.tsx.
- tests/test_v2_continuity.py; tools/check_v2_continuity.py; README; AGENTS; pedido de retomada e quatro registros de acompanhamento.

### Limites e requisitos restantes
- Grupos convencionais WhatsApp continuam requisito comercial CENTRAL: capacidade oficial, elegibilidade, custos/provedor e homologação/autorização não comprovados. Cloud, atendimento e fila permanecem simulados/bloqueados para transporte real.
- Shopee/conversões/IA externos, PSP, jurídico final, domínio/VPS/TLS/IAM/índices/backup cloud e piloto de dois clientes exigem gates próprios. Não houve produção, cobrança, envio, migração real ou publicação.
- Admin busca/ordena um lote de até 200 clientes; filtros extras da fila e pesquisa/ordem do garimpo são locais à página e estão rotulados. MRR é estimativa limitada, badge cobre 20 recentes; não são índices/contagens globais nem escala medida. E-mail antigo pode depender do próximo login canônico; atividade registrada não significa usuário online.
- Composição padrão não é segmentação universal e não substitui modelos específicos/nicho/destino. Recorte branco continua conservador. Nenhuma capacidade de imagem/API foi inventada.
- Para experimentar: /, /demo, /app, /app?area=private_bot, /app?area=brand, /app?area=security e /admin em http://127.0.0.1:8769. Owner já ativado: usar TOTP/MFA, não repetir bootstrap. Comandos de testes/uso no README.
## Atualização da retomada — fechamento H/I em validação (19/11/2026)

Concluídos no código: preferências reais do bot com CAS/modelos/formato/pausa; perfil pessoal; detalhes administrativos allowlist com MFA/consumo/histórico/e-mail vindo do Auth; biblioteca com abas e índice de revisão; seleção somente de achados visíveis; comparação de períodos e gráfico com negativos; prévia local do plano; sincronização de tema e badge ao ler aviso. Verificados: 17 testes dirigidos, 31 críticos financeiros/aquisição/CSV/MFA, verificações pontuais e DOM (perfil/bot/biblioteca/gráfico). Owner global observado ativado; não repetir bootstrap. Nenhum segredo consultado/emitido.

Última lacuna H encontrada na conferência: composição padrão por operação. Implementada em brand/composition + BrandComposition, reutilizando StyleFields; editor novo herda, cadastros sem composição explícita herdam transacionalmente, ofertas antigas/modelos explícitos preservados. Lote tests.test_v2_continuity/test_templates/test_private_bot e build em execução; não afirmar resultado final. Worker pausado para determinismo, retomar antes da entrega. Próximo: observar testes, DOM só do fluxo ampliado, health e atualização final. Não repetir tarefas A–F concluídas ou habilitar serviços externos.
## Retomada integral 2.0 — em execução (19/11/2026)

Pedido preservado em PEDIDO_RETOMADA_FILIAUTO_2.0.md. A–E e base F–H já existem e foram conferidos nos fontes; não reconstruídos. Quatro serviços observados healthy na entrada. Lacunas concretas em implementação: preferências do bot (pausa própria, saudação, modelos privados, formato, CAS), perfil pessoal separado do nome da operação e revisão de filtros/ações complementares. Novos módulos account.py/account_profile.tsx/private_settings.tsx; private_bot.py/models.py/app.py/security.tsx alterados. Testes novos ainda não executados. Próxima tarefa: validar preferências no worker e autorização/concorrência, conferir biblioteca e finalizar revisão I dirigida. Sem owner/token emitido, transporte externo ou alterações no legado. Histórico abaixo preservado.
## Estado confirmado — Filiauto 2.0 + referência oficial (19/11/2026)

### Entregas atuais
- Referências integrais preservadas em PEDIDO_FILIAUTO_2.0.md, VISAO_PRODUTO_FILIAUTO.md e REFERENCIA_VISUAL_FILIAUTO.md. AGENTS obriga visão/ref antes de mudanças relevantes. O pedido 2.0 anterior permanece como cópia histórica; em conflito de navegação prevalece a referência oficial.
- Fundação/identidade: tokens roxo/preto com dark de referência e light consistente; Inter local; componentes SVG/inputs/estados/FieldFlow; marca filiauto. com raio branco; favicon; microinterações com reduced-motion. Sidebar fixa 270/76, seis áreas MINHA OPERAÇÃO e três PREFERÊNCIAS, seletor somente de memberships autorizadas, perfil inferior. Grupos e automações reúne destinos/nichos/regras/rotinas/fila/calendário; bot/whitelist em Integrações. Nenhuma funcionalidade anterior foi retirada do backend.
- Site/aquisição: nova landing bento com previews HTML, fotos de fixtures, demo de sete contextos e copy voltada a afiliados/links próprios; comparação mensal/anual, destaque administrativo, FAQ/contato/links configuráveis. Login/cadastro com mostrar senha, nome, confirmação e aceite versionado no servidor; checkout2 em duas colunas, resumo e estados financeiros; cancelamento/recuperação/faturas/consumo em abas. Produção, SEO público e integrações reais permanecem bloqueados.
- Seeds sandbox create-only: Starter 2990/29900; Pro 5990/59900; Business 9990/99900 centavos mensal/anual, sete dias configuráveis. Cotas de arte por mês UTC são reais e transacionais (100/500/1500 solicitações); cancelamento/falha não devolve cota. Não alteram a identidade nem templates comerciais do cliente. Conferência final encontrou três planos públicos porque não havia configuração comercial anterior no momento do seed; configurações existentes são preservadas. Um bug da primeira fixture de seed foi corrigido, incluindo restauração exclusiva do ajuste sintético Starter 888/2 para 2990/7; testes agora têm namespace próprio, sem tocar o catálogo da aplicação.
- Administrador: destinatário explicitamente autorizado preparado sem gerar código, senha ou TOTP. Status observado: owner global NÃO ativado, bootstrapRecipient preparado. Bootstrap exige conta verificada, token local, TOTP e vincula um UID único; não foi substituído owner nem criada membership de cliente. Painel separado, métricas sandbox/MRR com ressalvas, planos editáveis/duplicáveis, configurações comerciais/FAQ/destaque e controles anteriores preservados.
- Operação: dashboard com contagens reais/destinos/rotinas/tarefas próprias, ação de link, fotos recentes, atalhos e status de credenciais sem fingir validação; onboarding sequencial retomável. IntegrationHub reúne Shopee/IA e WhatsApp via módulos existentes. Oferta e automação em etapas; automação começa por destinos e mantém consentimento/revisão. Destinos têm etapas de público/horários/regras/modelos. Templates com cinco famílias e variáveis inseríveis, sem novo renderer. Link afiliado copiável ao lado da arte, com aviso de que PNG não é clicável. CSV drag/drop, resultados com gráfico apenas de valores existentes, filtros locais da fila/fotos, calendário com legenda, notificações/read-all por membro e contador explicitamente das 20 recentes.
- Garimpo: candidato conserva image_url somente de CDN allowlist; rota privada verifica tenant antes/depois, fixa DNS/IP público e TLS do hostname, sem redirects, limite 5 MB/16 MP, thumbnail/cache segregado (16 MiB/32 itens, duas operações simultâneas). Front com lazy/fallback, destaque da foto, cards/lista, busca e ordenação locais da página, detalhes/regras/loja ID/estimativas e ações existentes de favoritos/aprovação. Fotos da UI foram ensaiadas com HTTP simulado; não houve consulta Shopee real ou scraping.

### Verificação observada
- 30 testes dirigidos iniciais passaram (30,342 s).
- Regressão completa única: **145/145 testes Python passaram em 181,427 s**, incluindo segurança, MFA, assinatura, isolamento, concorrência, renderer anterior, cotas, CSV, fontes e contratos simulados.
- Após ajustes: oito testes focados de seed/avisos/suporte/preço passaram em 5,844 s; dois de contagem por ator/catálogo limitado passaram em 1,439 s. Não repetida a suíte completa depois de ajustes locais.
- DOM check_v2.py passou: landing/demo, checkout backend sandbox, oferta e destino salvos, assistentes, integração, sidebar 270px/9 entradas, imagem com HTTP simulado, light/dark em 390 e 1440, sem overflow, negação admin. Corrigiu um erro real de etapa vazia que escondia Salvar rascunho; harness também foi ajustado ao primeiro passo por grupo. Sem screenshots, galerias, chamadas externas ou geração de artes demonstrativas. Contas sintéticas do harness foram desativadas ao terminar.
- Build final TypeScript/Vite passou: entrada pública 239,19 kB/74,88 gzip; aplicação lazy 242,98 kB/62,76 gzip; CSS 94,44 kB/19,40 gzip. Nenhuma dependência nova ou rebuild dos quatro serviços. Conferência final: quatro serviços development running/healthy, worker ativo com os novos fontes; staging desligado.

### Limites honestos / próximos passos
- Validar uso pelo proprietário na UI com sua conta verificada e ativação manual segura; não afirmar avaliação visual do usuário ou piloto concluído. Detalhes de ativação no README, nunca registrar token/TOTP nos relatórios.
- Busca/ordem do garimpo e filtros extras de fila operam sobre a página carregada, explicitamente rotulados; regras de seleção de perfil continuam no backend. Admin atual busca/pagina localmente um lote de até 200; não é índice global escalável. MRR é estimativa pelos snapshots ativos, não receita recebida. Badge de avisos cobre 20 recentes, não contagem global.
- O contrato atual não fornece nome de loja/preço anterior verificado universal/disponibilidade de estoque confirmada; UI usa ID/não informado e não inventa. Modelos conservam dados comerciais. Configurações opcionais não suportadas pelo contrato não são anunciadas como conexões reais.
- Requisito comercial CENTRAL dos grupos convencionais não foi removido: faltam capacidade oficial, elegibilidade, custos e homologação/autorizações para envio. Shopee/conversões/IA com conta real, PSP, domínio/VPS/TLS/IAM/índices/backup cloud, documentos jurídicos e piloto com dois clientes continuam gates específicos.
- Próxima tarefa: revisão do fluxo central por grupo com o proprietário, seguida da homologação dirigida dos adaptadores somente com credenciais/autorização próprias. Não reiniciar projeto ou repetir suites/capturas automaticamente; preservar checklist histórico abaixo como histórico.
## Direção de produto e referência oficial — aplicação em curso

Novas instruções integrais salvas em VISAO_PRODUTO_FILIAUTO.md e REFERENCIA_VISUAL_FILIAUTO.md, referenciadas em AGENTS e nos pedidos. A referência oficial substitui o desenho das nove áreas antigas: sidebar 270/76, raio/filiauto., seis áreas MINHA OPERAÇÃO + três PREFERÊNCIAS; Grupos e automações unificados; bot/whitelist em Integrações; perfil inferior. Marcas dos clientes preservadas. Copy da landing e dashboard orientados à operação de afiliados e links próprios, sem promessa de envio real ou comissão garantida.

Lote dirigido tests.test_v2/test_commercial/test_billing: 30 testes aprovados em 30,342 s. Regressão completa única 75315 em execução; até o checkpoint sem falhas observadas, não afirmar OK final ainda. Aceitação DOM sem imagens em check_v2.py, sessão 42379; build sessão 12426. Não executar harness F7 antigo com cadastro sem aceite. Worker está pausado; retomada obrigatória ao entregar.

Adicionados: marca/ícones oficiais, seletor só de operações autorizadas, sidebar-reference.css, operating2.css; contador real das 20 notificações recentes explicitamente rotulado e mark-all por membro com watermark; projectedAt protege avisos projetados após o mark-all; relatório gráfico apenas de dados importados existentes; filtros locais da fila e fotos; métricas admin/MRR com limites e ressalvas. Cota mensal, seed, imagens e cadastro mantêm autorização backend. Pendentes: observar/corrigir regressão e DOM, revisar eventuais inconsistências de assistentes/destinos/relatórios e atualizar docs finais. Não marcar A–I integralmente sem validação.
## Retomada 2.0 — em execução

Pedido foi restaurado no nome solicitado PEDIDO_FILIAUTO_2.0.md a partir do arquivo idêntico PEDIDO_FILIAUTO_2.md; checkpoint anterior abaixo preservado. Branch codex/filiauto, legado intocado.

Build inicial retomado passou. Integrados fotos privadas/lazy/fallback, lista/cards, busca/ordem local da página e diálogo acessível no Scout. IntegrationHub com Shopee/IA/WhatsApp reutiliza contratos. Onboarding sequencial, FieldFlow para oferta/automação/destino, templates com seletor das cinco famílias e variáveis inseríveis, CSV drag/drop adicionados. Novos testes tests/test_v2.py cobrem seed/bootstrap/aceite/cota concorrente/fotos/SSRF/overview. Lote financeiro ainda em execução (sessão 45116); não afirmar conclusão até observar. Worker pausado, retomar antes de entregar.

Encontrado e corrigido isolamento da fixture de seed: IDs em namespaces testPlatform agora distintos dos seeds da aplicação. O teste inicial havia ajustado Starter demo para 888/2; essa alteração sintética específica foi corrigida para os valores demonstrativos autorizados 2990/7. Nenhum plano comercial ou owner foi substituído. Não repetir fixture sem namespace.

Próximo: finalizar topbar/notificações, métricas admin e filtros da fila/resultados; validar FieldFlow no DOM, corrigir testes/harness antigo para cadastro com aceite. Depois regressão proporcional, health e atualização final sem screenshots.
## CHECKPOINT — Filiauto 2.0 interrompido em execução (19/11/2026)

Pedido vigente completo em docs/PEDIDO_FILIAUTO_2.md (50 seções, ordem A–I). NÃO considerar redesign concluído nem reutilizar a aprovação visual F7 anterior. Preservar marcas/cores dos clientes e renderer; marca do aplicativo passa a roxo/preto. Sem subagentes, screenshots, galerias, despesas ou produção.

Implementação parcial: ui.tsx/v2.css com tokens/componentes/marca; marketing.tsx/marketing2.css/demo2.tsx com landing e demo de sete contextos/fotos de fixtures; billing2.tsx com abas, checkout/resumo e estados; novo favicon; main importa site novo e aplicação lazy. Seeds create-only filiauto2-v1 (Starter 29,90/299; Pro 59,90/599; Business 99,90/999; sete dias), sem sobrescrever catálogo/configurações existentes. Cota arts_per_month adicionada transacionalmente ao queue_art e portal; ainda SEM testes da cota/seeds. BootstrapRecipient preparado somente se não há owner/recipient, com hash do e-mail explicitamente autorizado e-mail autorizado da administração local; nenhum código/senha/TOTP foi emitido ou impresso, nenhum owner foi substituído. manage status é leitura de booleans, bootstrap manual continua UID verificado+TOTP.

Cadastro 2.0 agora exige display_name/password_confirmation/terms_accepted no backend; Access foi atualizado. Helper test_platform.call e fixture de registro em test_foundation foram adaptados sem remover asserts; conferir os dois trechos alterados antes de rodar. Outros scripts (especialmente check_f7.py) ainda precisam atualizar os payloads; não rodar com contrato antigo nem tomar falha do harness como teste de cadastro. plan.description e configurações comerciais (destaque/FAQ/links/aviso legal) adicionados ao modelo/admin; validar persistência/limites. Cockpit ganhou contagens e MRR explicitamente estimado e limitado; UI correspondente ainda pendente. Admin recebeu busca/ordenação/páginas locais do lote de até 200 clientes, duplicação de plano e descrição; não declarar índice global escalável.

Fotografias: candidate agora conserva image_url validada na allowlist; rota privada scout/candidates/{cid}/image gera thumbnail sob autorização antes/depois, cache por tenant limitado a 16 MiB/32 entradas e duas operações simultâneas. fetch_image fixa DNS/IP público com TLS no hostname, sem redirects, máximo 5 MB; testes Mock necessários (mudança do transporte anterior httpx). Nenhuma consulta ou download Shopee real foi feito. Fotos públicas de demo vêm APENAS de cinco fixtures allowlist, nunca de mídia de cliente. Frontend Scout ainda NÃO foi integrado à rota — próxima prioridade.

Última ação interrompida foi conferida: dashboard2.tsx existe e application.tsx importa/renderiza Dashboard2 e Brand/ThemeToggle. Overview backend retorna contagens autorizadas e null para finanças/publicações desconhecidas. Dashboard estrutural integrado, CSS específico e validação ainda pendentes. Formulários/drawers/assistentes G/H, integração central, onboarding sequencial, notificações/topbar e consistência final ainda pendentes.

Verificação observada: build intermediário passou (59 módulos) ANTES das últimas alterações de admin/dashboard. NÃO há build final nem testes novos aprovados deste redesign; o resultado anterior F7 não comprova 2.0. Nenhum screenshot/galeria/arte demonstrativa/backup/restore ou suíte completa executados. Worker estava pausado e foi RETOMADO após a interrupção; confirmar health ao retomar. Backend/frontend usam reload/HMR; sem rebuild dos quatro serviços, staging não foi iniciado, legado intocado.

Próxima tarefa concreta: (1) build dos fontes atuais e correção de tipos; (2) completar D/E e integrar fotos, filtros/drawer/table no Scout prioritário; (3) central de integrações e assistentes/reorganização dos módulos F–H reutilizando contratos; (4) testes dirigidos seeds/consentimento/bootstrap/cota concorrente/imagens+SSRF/acesso cruzado, depois regressão proporcional ao impacto e DOM sem imagens; (5) fechar I/documentos somente com evidência. Não parar em troca de CSS. Atualizar AGENTS para preservar identidade roxa e escopo 2.0 ao fechar incremento; texto histórico verde não deve orientar UI nova.
