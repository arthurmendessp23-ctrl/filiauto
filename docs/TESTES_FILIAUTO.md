## Vinculação por telefone

- Oito testes de API em Docker isolado cobriram QR, código cifrado e temporário, isolamento por operação, retomada e rejeição de um número diferente. Treze testes Node cobriram o contrato do adaptador e a regressão de envio. O painel compilou. Nenhum código ou notificação foi solicitado a um aparelho real durante a validação.

## Fotografia obrigatória

- Testes de mídia cobriram URL expirada com alternativa do mesmo anúncio, erro temporário e retomada, URL não autorizada, arquivo inválido e mídia acima do limite. Na fila simulada, uma oferta sem foto ficou pendente, a oferta seguinte foi publicada e uma tarefa antiga teve fotografia recuperada sem alterar o link nem a mensagem. Após duas recusas antes do envio, a tarefa sem foto terminou com falha.
- O gateway simulado recusou ausência de anexo, preservou a legenda curta e vinculou a legenda longa à fotografia por resposta. Uma falha do SDK deixou o envio incerto, sem mensagem avulsa nem repetição automática.
- No Laboratório, a amostra Shopee simulada exibiu a miniatura e a mensagem do produto com imagem válida, com a trilha de validação. O anúncio sem mídia ficou fora da seleção. Nenhum envio externo foi solicitado.

## Motor de ofertas e Laboratório

- O cenário com os nove títulos selecionou oito candidatos em cinco famílias, sem repetir uma família consecutivamente. A terceira panela ficou fora do limite da execução. Os preços do cenário são sintéticos e o motor informou histórico insuficiente para todos.
- Os testes cobriram evidência de preço, variantes, oportunidade excepcional, qualidade insuficiente, isolamento do histórico, MFA, orçamento, espera 429 e três ciclos de automação simulada. Na comparação simulada, dois modelos receberam o mesmo conjunto de dados e retornaram uso e decisões estruturadas. Também foram validados os contratos de resposta de Gemini, Groq, OpenAI e Ollama.
- Nenhum modelo externo real, catálogo real ou grupo comercial foi acionado durante os testes. O build TypeScript/Vite passou.

## Latência da publicação

- Docker isolado: três testes passaram. O ciclo independente iniciou a segunda consulta enquanto a primeira estava ocupada. A regressão de seis automações em três ciclos registrou 16 publicações simuladas e preservou os intervalos e a deduplicação. O teste separado de resultado incerto confirmou que o envio não é repetido.
- O worker de desenvolvimento foi reiniciado para carregar a alteração. Os quatro serviços permaneceram saudáveis. A validação não enfileirou nem antecipou envios reais.
- Na primeira publicação já programada observada após a atualização, o horário previsto era 18:52:09 (America/Sao_Paulo). A reserva ocorreu 57,4 segundos depois e o WhatsApp aceitou a oferta 60,5 segundos após a previsão. A amostra anterior mediu de 110 a 162 segundos entre previsão e aceite. Uma medição após a mudança não estabelece capacidade para múltiplos clientes.

## Permissão de publicação no WhatsApp Web

- A sondagem somente leitura, executando a verificação do gateway contra a sessão local, retornou `ready` para JR Fashion e JR Casa & Cozinha. Ambos restringem o envio aos administradores, e ambos reconheceram a conta vinculada como administradora. O modelo nativo informou que as duas conversas estavam graváveis.
- Oito testes Node passaram, incluindo administrador, participante sem permissão, conversa realmente bloqueada e permissão desconhecida. Três testes Python passaram em um projeto Docker isolado, sem worker, após a execução no ambiente compartilhado apresentar duas falhas. Os casos cobriram a fila pendente, o descarte da sondagem antiga e a prevenção de repetição em resultados incertos. Build do frontend aprovado.
- Após autorização, somente o worker local foi reiniciado. O WhatsApp reconectou e a sondagem v2 do grupo reportado retornou `ready` às 17:52 (America/Sao_Paulo). O grupo permaneceu parado com 23 ofertas pendentes. A verificação não solicitou envio.

## Publicação e logs operacionais

- Docker local: 24 testes de automação, distribuição e fila passaram na mesma execução. O teste de regressão de destino somente leitura também passou isoladamente. A fila permaneceu pendente sem chamar o envio e voltou a ser elegível após a liberação do destino. Os seis testes Node do transporte passaram.
- Chrome em desktop e mobile verificou navegação, filas separadas, eventos de fila na interface, filtro por erro e persistência após recarregar. Build TypeScript/Vite aprovado.
- No GRUPO TESTE, a primeira oferta foi barrada pela deduplicação antes do transporte. Uma oferta inédita, consultada na Shopee real e com foto, preço e link de afiliado, foi aceita pelo WhatsApp em uma tentativa. O histórico tem um registro e os logs mostram entrada, reserva, solicitação e aceite. O usuário confirmou que a oferta apareceu completa no grupo. O transporte não apresentou ACK de entrega.
- Após reiniciar somente o backend local, o histórico e os quatro eventos do envio de teste continuaram disponíveis. O grupo de teste voltou ao estado parado e os quatro serviços Docker estavam saudáveis na verificação.

## Janelas de publicação e fuso

- Relógio controlado em todas as bordas solicitadas, incluindo virada da meia-noite. A janela 09:00–21:00 aceitou 16:49. Editar a janela ativa manteve a fila, permitiu a primeira publicação simulada às 16:49 e preservou a cadência para 16:59. Foram verificados recuperação de espera antiga, vencimento dentro da janela, espera do fornecedor e opção explícita de 24 horas.
- Chrome confirmou a janela configurada e a opção 24 horas, com persistência depois de reiniciar o backend. O navegador identificou `America/Sao_Paulo` e exibiu 16:58 para o instante 19:58 UTC. Os grupos reais pausados permaneceram pausados. Nenhum envio real de teste foi solicitado.
- A regressão dirigida passou com 26 testes. O worker publicou em simulação antes e depois da meia-noite, às 23:45 e 00:15, com intervalo de 30 minutos. O cenário de seis automações e três ciclos continuou aprovado. Build TypeScript/Vite aprovado.

## Auditoria operacional do Garimpo

- Regressão dirigida e reexecuções cobriram 36 casos distintos. Seis automações com respostas controladas completaram três ciclos e 16 publicações simuladas. Também foram verificados reabastecimento, deduplicação, limites do fornecedor, remoção em lote, envio concorrente isolado e continuação após GraphQL 10000.
- No catálogo real, os retornos de primeira página bem-sucedidos trouxeram 20 itens por nicho. Foram classificados 12 em Casa e cozinha, 20 em Tecnologia, 8 em Beleza, 20 em Moda, 18 em Pets e 20 em Variedades, usando termos específicos. Esses números são por amostra e não representam a fila. Uma oferta manual real e três ofertas automáticas reais foram preparadas para um destino demonstrativo.
- O Chrome verificou três rotinas de teste, recarga e reinicialização do backend, navegação, fila e remoção. Uma execução adicional abriu o Garimpo, selecionou o nicho, exibiu uma resposta de catálogo controlada e adicionou a oferta pela rota local de Ofertas manuais. O teste separado de texto no GRUPO TESTE foi autorizado, executado uma vez, registrado no histórico e confirmado no grupo pelo usuário.
- Os hashes do código de automação no workspace, no backend e no worker coincidiram. Os quatro serviços Docker voltaram saudáveis após reiniciar os processos afetados.

## Execução simultânea e remoção em lote

- 26 casos distintos de regressão passaram entre a execução inicial e as reexecuções dirigidas. Cinco automações, em nichos e intervalos diferentes, participaram de três ciclos com relógio controlado. Dois agendamentos executaram em paralelo. O cenário confirmou 13 publicações simuladas, pausa independente, recuperação de agenda ausente, abastecimento, remoções de uma, várias e todas as pendências e ausência de reinserção imediata ou duplicidade. O cenário roda sem navegador.
- O cenário manual confirmou proteção da oferta em processamento, conservação da oferta não selecionada e saneamento de reserva vencida com trabalho pendente. A API rejeitou operações fora do cliente e do grupo. Build TypeScript/Vite aprovado.
- Chrome verificou o diálogo em desktop e celular, busca, seleção individual e de resultados, remoção de duas entre três ofertas, conservação após recarga e persistência de três automações após reiniciar o backend. A API Shopee usou respostas controladas e nenhuma publicação real foi iniciada para validar a entrega.

## Revalidação e embaralhamento automático

- 23 testes dirigidos passaram em Docker com transporte simulado. O cenário altera as regras após preencher a fila, embaralha duas ofertas e confirma que a mais bem posicionada é selecionada pelo worker. A revisão, o horário, o intervalo, a autorização e a separação entre clientes foram verificados.
- Build TypeScript/Vite passou. A jornada do Chrome confirmou o botão na fila automática, com estado desabilitado quando vazia. Nenhum envio foi realizado no grupo real.

## Central de automações Pro

- Cenário de integração no emulador com Cozinha, Tecnologia e Moda em 5, 15 e 10 minutos. As três rotinas abasteceram suas próprias filas com catálogo controlado, mensagens específicas e entrega simulada. O cenário também exerce pausa e edição isoladas, cadência de uma rodada adicional, expiração de trial, duplicidade por grupo, isolamento, limite administrativo e remoção sem excluir o destino.
- A regressão direcionada em Docker terminou com 42 execuções de testes aprovadas, incluindo os controles de consentimento, duplicação, cadência, troca de modo e retomada da fila.
- Build TypeScript/Vite e verificação em Chrome (1.440 e 390 px) concluídos. O script `python filiauto/tools/check_automations_center.py --restart-backend` verificou o bloqueio Gratuito, criação e início de três rotinas, persistência de estado e intervalo após reiniciar só o backend, navegação para fila e histórico e ausência de overflow horizontal. Usou conta sintética desativada ao final. Sem credenciais ou envios externos.

## Instalação documentada

- Verificação em Docker Engine 29.9.3 e Compose v5.7.0. `config --quiet` passou. Projeto isolado `filiauto-docs-check`, com volumes próprios, subiu os quatro serviços usando as imagens locais e portas alternativas. A API respondeu no host e todos os serviços informaram healthcheck saudável.
- `pip check`, seis testes Node dos emuladores e build TypeScript/Vite passaram. O projeto de verificação foi encerrado preservando volumes. Nenhuma publicação externa, chamada comercial ou checkout foi realizado nesta revisão de documentação.

## Classificação por finalidade e controles da fila manual

- 44 casos distintos passaram entre a regressão e as reexecuções dirigidas. O classificador anterior aceitou o título relatado de depilação. O novo rejeitou esse título no nicho Cozinha, brinquedos e itens de alimentação infantil. Panela de uso culinário e teclado foram aceitos. Tênis, xampu e colchão continuaram fora de Tecnologia. As respostas de categoria, atributos e IA foram simuladas.
- Garimpo manual e Automação usaram o mesmo termo específico, descartaram o aquecedor e itens ambíguos e mantiveram o abastecimento preventivo. O cenário Cozinha confirmou três publicações simuladas. A IA opcional foi testada em lote, com cache e isolamento.
- O backend confirmou ordem original, embaralhamento explícito, nova oferta ao final, antecipação de um item do meio, bloqueio de concorrência, recálculo da cadência após confirmação e ausência de duplicatas. Chrome confirmou três botões de envio para três tarefas, estado indisponível até a liberação, ordem embaralhada após recarga e disponibilidade dos dois botões restantes após a primeira publicação simulada. Build TypeScript/Vite aprovado. Sem envios externos.

## Estabilidade de Ofertas manuais

- 17 testes de leitura e fila passaram em Docker, incluindo espera da Shopee seguida de preenchimento manual com o link original, revalidação de sessão, isolamento, pausa e deduplicação.
- TypeScript/Vite e Chrome local passaram. A jornada atrasou a primeira atualização da lista em 3,4 s e confirmou ausência de sobreposição. Também executou lote com linha inválida, correção manual, entrada na fila do grupo demonstrativo, publicação simulada e recarga. Nenhum disparo real durante a verificação.

## Correção dos limites do Garimpo

- Regressão direcionada em Docker com Garimpo, entrega local simulada, fila, leitura de links, adaptadores, planos e administração. Busca manual com histórico acima dos tetos antigos consultou Cozinha e Tecnologia. Cache preservou o timestamp e não consumiu nova chamada. Uma cota explícita continuou negando consulta nova e aceitando cache.
- Comparação no mesmo grupo e integração sintética (Cozinha, R$ 5–150, relevância, cinco minutos). Busca manual e automática selecionaram os mesmos dois produtos de quatro; a automação reutilizou o catálogo, avançou termos/páginas, repôs uma terceira oferta e concluiu três publicações simuladas. Cotas legadas de perfil e operação não interromperam o cenário.
- HTTP 429 com `Retry-After: 47` e GraphQL `extensions.code: 10030` foram respostas controladas. A pausa foi compartilhada pelos fluxos da mesma operação e mantida isolada das demais. O backend reiniciou no Docker e a mesma fixture conservou o cache, o horário original e a espera sem acessar o provedor. Build TypeScript/Vite passou. Sem chamadas Shopee com credenciais reais ou publicações externas durante os testes.

## Boas-vindas e continuidade da automação (20/11/2026)

- 36 testes passaram em Docker: boas-vindas, entrega local com adaptador controlado, distribuição, fila e planos. O cenário de Cozinha (R$ 5–150, relevância, cinco minutos) recebeu quatro resultados, enfileirou os dois elegíveis, repôs uma terceira oferta antes do primeiro envio e concluiu três ciclos simulados com relógio controlado, apesar do teto legado de dois. Verificou links na mensagem, duplicação, intervalo e recuperação de uma espera legada, preservando o adiamento por cota de consultas.
- As verificações de janela, pausa, deduplicação e separação entre clientes passaram. O backend bloqueou a personalização no Gratuito, autorizou o trial Pro, aplicou o modelo às novas ofertas, preservou o modelo após expiração e restringiu os agregados administrativos ao dono com MFA.
- Build TypeScript/Vite e Chrome local passaram. `python filiauto/tools/check_operating.py --welcome-only` percorreu as cinco etapas e a conclusão a 1440 e 390 px, incluindo recarga intermediária, escolha múltipla de nichos, prévia e salvamento pelo editor compartilhado. Não houve envio externo, cobrança ou consulta comercial adicional.

## Modelo de mensagem Pro e reserva preventiva (20/11/2026)

- 38 testes de modelos, leitura, bot privado, fila, Garimpo e limites de IA passaram. Na rodada final, quatro verificações passaram, incluindo trial Pro com retorno ao Gratuito preservando a configuração. Total de 39 casos distintos.
- O cenário de Garimpo passou por duas páginas com repetidos e itens excluídos, preencheu a fila usando o modelo do grupo e repôs a reserva enquanto ainda havia uma tarefa pendente. A segunda publicação permaneceu bloqueada pelo intervalo. O teste de 429 comprovou cache de espera e texto local sem nova chamada.
- Build TypeScript/Vite e jornada no Chrome aprovados. A jornada confirmou bloqueio no Gratuito, teste Pro no sandbox, formatação da prévia, persistência após recarga e layout móvel. Catálogo, bot e transporte foram simulados. Nenhuma cobrança ou publicação externa foi realizada.

## Garimpo automático por nicho (20/11/2026)

- 33 testes dirigidos em Docker passaram. Dois foram reexecutados após ampliar as verificações de cota, fila abastecida e pausa. O teste do motor usa primeira página com produto já publicado, calçado incompatível e produto acima do preço. A segunda página prepara duas ofertas de cozinha sem aprovação individual, com ordem por vendas e preservação das tarefas legadas. Cobre retomada com nova instância, falha temporária, preço revalidado, confirmação simulada, cota e pausa.
- A classificação distingue eletrônicos de roupas e cosméticos com a palavra tecnologia. Verificações também cobrem cozinha, beleza, pets e tipos incertos.
- Build TypeScript e jornada Chrome desktop/mobile passaram. Os quatro serviços estão saudáveis. Nenhuma chamada comercial ou publicação externa adicional foi usada na validação.

## Correções definitivas do Filiauto (20/11/2026)

- 35 testes de distribuição, automação gerenciada, Garimpo e políticas passaram. Verificado que reativar explicitamente uma rotina antiga cria tarefas pendentes sem liberar registros anteriores em revisão.
- Sete verificações locais executadas na sequência, incluindo reconexão durante a preparação de lote, isolamento da demonstração e geração de PNG. Dois testes da demonstração foram reexecutados após mudar a preparação para pacotes de até dez links e passaram.
- Build TypeScript/Vite aprovado com o PNG da landing. As consultas e os transportes dos testes foram simulados.
- Jornada completa no Chrome aprovada. Incluiu demonstração isolada, leitura após recarga, publicação simulada, geração e download de PNG, imagem da landing decodificada em 1080 × 1080, operações empilhadas, login, ofertas e Resultados em desktop e celular.

## Operação vertical, lote e alinhamento da landing (20/11/2026)

- 28 testes de fila, transporte local simulado, automações e segurança passaram em Docker. As verificações finais cobriram lote persistente com uma oferta removida, pausa antes do despacho, retomada, Enviar agora, ativação com critérios salvos e previsão após meia-noite em uma janela noturna. Total de 29 testes distintos.
- Chrome em 1440 e 390 px conferiu a centralização e a largura da landing, o empilhamento da operação e a jornada de leitura, edição, preparação e envio simulado. Build TypeScript/Vite aprovado e quatro serviços saudáveis.
- Catálogo e transporte usaram dados de teste. Nenhuma publicação externa foi realizada.

## Navegação interna, previsão e identidade de grupos (20/11/2026)

- Docker e emuladores: 41 testes dirigidos na primeira rodada. Revalidação passou para transporte local simulado, exclusividade entre modos, reaproveitamento dos candidatos, preço vencido, antecipação sob concorrência e recálculo do intervalo após o aceite. Os seis testes de WhatsApp Web tiveram resultado aprovado após reexecução direcionada para alinhar asserções às respostas de privacidade da aplicação (`no-store` e 404 entre operações).
- Chrome em 1440 e 390 px: três cards de Ofertas com alternância e seleção acessível, landing com navegação demonstrativa, leitura em lote, edição, manutenção do link original, recarga, publicação simulada e Resultados.
- Build TypeScript/Vite e `node --check` do gateway aprovados. Backend, frontend, worker e emuladores saudáveis após a restauração do worker.
- Os 13 testes de regressão da especificação definitiva e dos adaptadores também passaram, incluindo permissões, preservação de links e semântica de preços da mensagem padrão.
- Fotos, catálogo e transporte verificados com dados sintéticos. Nenhum envio externo realizado.

## Controles simplificados e landing (20/11/2026)

36 testes direcionados em Docker (entrega local, fila, automação, garimpo e leitura); 3 reexecutados após o ajuste de origem. A troca concorrente com revisão desatualizada foi recusada e a troca com tarefa em curso foi bloqueada. As filas foram preservadas. Build TypeScript/Vite e check_operating.py --app-only passaram com grupo demonstrativo, desktop/mobile e preferência de movimento reduzido. Nenhum disparo externo foi iniciado pela validação.

## Operação manual e garimpo automático separados (20/11/2026)

39 testes de regressão em links, entrega local, fila, automações, garimpo e adaptadores. Mais dois focados em preços, mensagem padrão e preservação da automação ao habilitar a fila manual. Build TypeScript/Vite e jornada DOM com grupo demonstrativo passaram. Nenhum envio para WhatsApp real.

## Ofertas em duas abas e três modos por grupo (20/11/2026)

Suites dirigidas em Docker: tests.test_link_ingestion, tests.test_local_delivery, tests.test_queue_definitive e tests.test_automations (26); tests.test_scout e teste focado do modo de garimpo (9). npm run build passou. python filiauto/tools/check_operating.py --app-only passou com conta sintética e fila demonstrativa. Nenhum fornecedor externo chamado.

## Sessão, telas de referência e Shopee (20/11/2026)

19 testes dirigidos em Docker para short links, adaptadores, ingestão/PNG e resultados da Shopee. DOM local confirmou sessão após recarga da landing, redirecionamento ao painel, ausência de Primeiros passos, Ofertas e Resultados.

## Validação dirigida — links, transporte e Resultados

A jornada completa com demonstração passou no navegador local, com download de PNG verificado, sessão isolada e telas operacionais em desktop/mobile.

Comandos (na raiz):

```powershell
docker compose -f filiauto/compose.yaml exec -T backend python -m unittest tests.test_link_ingestion tests.test_local_delivery tests.test_automations tests.test_imports -v
docker compose -f filiauto/compose.yaml exec -T worker node --test /app/whatsapp/sender.test.cjs
docker compose -f filiauto/compose.yaml exec -T frontend npm run build
python filiauto/tools/check_operating.py --app-only
```

Parar somente worker durante testes de backend e retomá-lo em finally, conforme README. Última suíte dirigida: 24/24 em 49,899 s. Transporte Node: 4/4; nenhum cliente real. TypeScript/Vite aprovado. Testes adicionais de fila/segurança/QR existentes passaram; expectativa antiga de texto de erro corrigida e reexecutada com sucesso. Pipeline de lookup simulado → persistência → mensagem → compositor produziu PNG 1080×1920. Isso não comprova API externa. DOM app-only passou no navegador local. O teste posterior de pausa durante envio passou em 2,229 s; primeira tentativa com demo não passou (navegação retornou ao início durante HMR), sem screenshots.

## WhatsApp Web local — validação dirigida

Node --check passou. Imagem só worker com Node 24.22.3/whatsapp-web.js 1.34.8/Chromium construída; quatro serviços preservados. 23 testes iniciais passaram; lote final 28 OK em 43,871 s (web_whatsapp/adapters/short_links/review/group_modes) e uma guarda final de substituição indevida OK em 1,642 s. Build frontend passou. QR real foi obtido e PNG privado conferido por check_whatsapp_web.py, sem aparelho pareado, impressão do QR ou mensagem externa. Demais provas de lifecycle/grupos usam contratos sintéticos e não comprovam conta real conectada. DOM ampliado corrigiu seletor ambíguo e retenção indevida de aba ao navegar; resultado final no PROGRESSO. Não repetir suítes sem mudança/falha nova. Estado anterior permanece histórico.

## Reconstrução operacional — evidências atuais

Regressão de referência: 178 Python OK (260,446 s), antes dos acréscimos finais. Após mudanças específicas: ingestão/pendências/nicho (sete OK), modos/automação/planos/fila (29 OK), integração/bot/CAS de credencial (13 OK); demais detalhes no PROGRESSO. Não somar lotes sobrepostos como testes distintos nem alegar execução completa da contagem ampliada.

check_operating.py passou em Chrome: reload durante processamento, isolamento entre demos, fila e publicação simulada por grupo, PNG binário real, mobile, lote parcial e correção inline. Conta Auth sintética desativada; zero screenshots/galerias. Provedores ensaiados com mocks, nunca com credenciais reais. Novos contratos cobrem GET fixo Meta sem seguir next externo, consentimento, CAS, quota de conexão, replay e isolamento; demo não troca cookie autenticado e rejeita CSRF. A falha inicial de query Firestore da fixture foi corrigida e revalidada. Builds e saúde no fechamento de PROGRESSO. Não executar automaticamente harnesses visuais antigos.

## Conferência final adicional

A liberação manual explícita agora identifica como manual também a tarefa antiga de origem desconhecida; não libera execução automática após downgrade. O teste dedicado passou em 1,784 s. Worker retomado no finally. A aceitação DOM ampliada com oferta → escolha do grupo → fila passou; resultado e limites do fechamento abaixo permanecem vigentes.

## Aceitação da especificação definitiva — 19/11/2026

- Regressão final: **167 testes Python OK em 285,000 s**, incluindo segurança/MFA/CSRF/isolamento, preços/snapshots/assinaturas/cupom/HMAC, concorrência, filas, recuperação e fidelidade do compositor histórico. Worker pausado para determinismo e retomado no finally.
- Após o ajuste final de origem antiga e Decimal: dois testes dirigidos OK (2,988 s). Tarefa antiga sem origem identificada após downgrade exige revisão manual; preços não se comparam com float financeiro.
- Lotes intermediários de 29 e 49 passaram. A primeira regressão teve 2/159 falhas: contrato antigo de 10 etapas e disputa entre schedules de fixtures. Expectativa atualizada para 3 passos sem retirar autorização; Scout ganhou escopo opcional por tenant+ator nos testes. Ambas corrigidas e incluídas no fechamento verde.
- tests/test_definitive.py e test_queue_definitive.py verificam Gratuito permanente sem fatura, três dias Pro, fallback/dados preservados, seed idempotente, renovação de plano histórico sem nova contratação, conexão gratuita sem bot e cota, grupo atômico/CAS/concorrência/isolamento, links pendentes/conclusão, teste Shopee com consentimento e MockTransport/provider mock, fila manual idempotente, edição/fence/link preservado, preços verificados, reserva concorrente, histórico anterior, Pro expirado e resultados incertos.
- Build TS/Vite aprovado, sem dependências novas. CSV secundário agora tem chunk próprio; não houve rebuild geral do Docker. CSS/DOM e últimas medidas estão no CHECKPOINT.
- check_definitive.py: jornada DOM local com sete áreas/dark, Gratuito sem pagamento, conexão única, grupo explicitamente simulado, PNG real Vitrine Stories gerado no worker e download binário, trial Pro, desktop/mobile 1440/390, negação administrativa. Conta sintética desativada no finally. Nenhum screenshot/galeria/API externa. Primeira execução revelou seletores sem nomes acessíveis; corrigidos. URL relativa/indentação no harness foram corrigidas, sem mascarar erros de runtime.
- Não foram repetidos ensaios de backup/restore, testes legados, Node sem mudança, CI remoto ou homologações externas. Source do legado foi apenas consultado por símbolos; nenhum runtime/credencial/banco operacional importado.

Resultado da aceitação ampliada com o seletor de grupos no editor e saúde final: consulte o topo do CHECKPOINT, sem reutilizar harnesses 2.0 antigos como prova desta direção. Histórico abaixo preservado.

## Verificação da retomada integral 2.0 — 19/11/2026

- 17 testes dirigidos iniciais OK (30,928 s): novos contratos, revisão, Storage e biblioteca/índice.
- 31 críticos OK (35,287 s): pagamentos/checkout/HMAC/cupom/assinatura/expiração/isolamento, aquisição, CSV e replay MFA.
- Verificações focadas posteriores passaram: admin MFA/allowlist, upgrade SQLite com lock, owner-only com operador ativo; cinco de perfil/metadados Auth/provisionamento/aquisição OK (3,471 s).
- Última integração: 21 testes OK (71,202 s), tests.test_v2_continuity + test_templates + test_private_bot. Oito novos testes cobrem pausa/saudação/modelos/formato/worker, CAS/CSRF, perfil, composição herdada sem reescrita, migração paginada e isolamento. Sem regressão completa repetida; resultados históricos de 145 não são apresentados como nova execução.
- DOM check_v2_continuity.py passou com a composição: dados reais no backend local para perfil/bot/composição/biblioteca; relatório financeiro é HTTP simulado para sinais/zero/ausentes. Duas larguras (390/1440), dois temas, persistência/reload, herança no editor, sem overflow/erros JS/chamadas externas. Fixture desativada; sem screenshots/galerias.
- Build TS/Vite passou, sem dependências novas. Sem ensaios reais de Shopee/WhatsApp/PSP, CI remoto, backup/restore ou reconstrução geral repetidos. Evidências, problemas corrigidos e saúde atual no CHECKPOINT.
## Verificação Filiauto 2.0 — referência oficial

Resultados e limites detalhados no checkpoint atual. Observado: regressão única 145/145 Python em 181,427 s; oito focados pós-ajustes em 5,844 s; dois focados de métrica por ator/catálogo em 1,439 s. Build TypeScript/Vite e check_v2.py DOM aprovados, sem screenshots ou APIs externas. O DOM conferiu sidebar 270 px/9 entradas, dois temas/390–1440, oferta/destino persistidos, checkout sandbox, assistentes, integração e fotos com HTTP simulado. Imagens/SSRF/quota mensal/bootstrap/consentimento têm testes backend separados. Nenhum teste legado, CI remoto, recuperação cloud ou integração real foi alegado neste incremento. Worker retomado ao encerrar; registros históricos abaixo não substituem o checkpoint.

> Metodologia vigente F5/F6 (19/11/2026): AGENTS.md e o resumo atual de PROGRESSO orientam a continuidade. Sem geração visual automática, releitura integral de histórico ou validações repetidas sem mudança. F5 sandbox e preparação F6 autorizadas; limites externos e F7 preservados. O restante deste documento conserva o planejamento/histórico.
# Testes e execução do Filiauto

## Estado confirmado — 19/11/2026

| Verificação local | Resultado observado |
|---|---|
| Backend Docker | 106 testes, todos aprovados em 258,676 s. Inclui isolamento, papéis/MFA, revogação, concorrência/fence, CSV, comissões, templates, notificações/suporte e relógio de commit. |
| Parser focado após ajuste de URL | Um teste aprovado em 0,008 s; erro fixo sem ecoar entrada malformada. |
| Emuladores Linux não root | Seis testes Node aprovados; URLs locais e guardas de snapshot/gravação. |
| Dependências/build | pip check aprovado; build TS/Vite aprovado, JS 382,39 kB / 109,98 gzip. Build Docker final e quatro healthchecks aprovados. |
| Chrome A–F | Jornada ampla aprovada após recuperação, com dois tenants, biblioteca, arte/cancelamento, destinos, fila/bot simulados, calendário e modelos; sete larguras e dois temas. A mensagem antiga do harness dizia nove telas, contagem que não deve ser usada como evidência. |
| Chrome G | CSV de produtos/conversões, erro por linha, dois rascunhos, exportação e relatório parcial; desktop/mobile claro/escuro aprovados. |
| Chrome H | Chamado, resposta administrativa com MFA, proibição de ler credenciais do cliente, aviso interno, leitura confirmada na API e após mudança de tema/largura, link direto; staging sintético. Proprietário temporário conferido/removido/revogado. |
| Restart final / dois clientes | Probes confirmaram 27 ofertas + marca/logo em um cliente e dois rascunhos/dois CSVs/duas conversões em outro. Worker retomado; volumes preservados. |
| Backup/restore F/G/H | incremento-fghi-20261119-restore criado com gravadores parados. Após mutação explícita da fixture, verify comprovou Auth, modelo/identidade/versão, hashes de PNG/CSV cifrado e decriptação, chamado/mensagem, leitura e comissão/projeção. Estado anterior preservado. |
| Achadinhos JR isolado | 18 testes, zero falhas, 19,269 s; JS/CJS válido. Fontes/testes/regras em temp, emulador descartável, sem .env e sem ação no container operacional. Não é teste de disponibilidade do legado. |
| Parser de volume | 5.000 linhas / 233.915 bytes em 0,035 s. Somente parser: não mede Firestore, API nem capacidade comercial. |

Avisos não bloqueantes observados: depreciações de Starlette/TestClient-httpx e Pillow getdata no teste de pixels. Dependências não foram atualizadas sem necessidade; a suíte passa. CI remoto não foi executado. MockTransport/fixtures não comprovam contrato/autorização Shopee, IA ou Meta; não houve chamada paga/envio real. Produção, carga sustentada, índices remotos e piloto real continuam pendentes. Galeria: EVIDENCIAS_FILIAUTO.md. Comandos: ../filiauto/README.md.

## Histórico de planejamento e execução

Registro local de 18/11/2026, branch codex/filiauto. Sem cobranças, publicações ou credenciais de produção.

## Baseline histórico de F1/F2

Os resultados desta tabela são de incrementos anteriores; a rodada atual está na seção seguinte. Saúde anterior do legado não deve ser interpretada como estado operacional atual.

### Resultados anteriores

| Verificação | Evidência e limite |
|---|---|
| Achadinhos JR | 18 testes passaram, zero skip, 11,506 s. validate_legacy.py copiou só fontes/testes/regras para temp e usou Firestore descartável em porta livre/projeto demo. Sintaxe CJS/JS também passou. Container operacional não foi reiniciado. |
| Filiauto Python | 26 testes passaram, zero skip, 19,268 s na rodada final, incluindo preservação dos pixels e ativação administrativa visível só ao e-mail autorizado. |
| Node | Seis testes passaram dentro do container: endereço público, portas inválidas, chunks divididos, volume novo gravável, snapshot incompleto e snapshot importado sem gravação. |
| Links reais | Contas sintéticas em development e staging receberam link de console na porta externa correta; GET do link confirmou o e-mail e login retornou 200. Os logs não foram impressos ou gravados pelo teste. |
| Frontend | TypeScript strict + Vite passaram dentro do container. Último bundle observado ~231,42 kB JS / 71,47 kB gzip e CSS ~12,46 kB; fonte local ~48,26 kB. Não é benchmark de desempenho. |
| Dependências | pip check: No broken requirements found. Há avisos de depreciação TestClient/httpx e Pillow getdata. Não são falhas nem foram ocultados. |
| Docker | Builds de frontend/backend+worker/emulators passaram; quatro healthchecks em ambos os ambientes. Host Windows respondeu HTTP 200 para /api/v1/health via proxy em 8769/8770 com environment correto. Backend/worker sem porta no host. |
| Chrome | check_journey.py --environment staging --admin passou: cadastro, OOB aplicado uma vez, login, nome persistido após reload, bootstrap e cadastro MFA pela UI, suspensão/reativação da própria operação sintética, painel e plano salvo, falta de credencial sinalizada, oferta manual/editável/favorito, PNG real pelo worker, logout e demo. Fixture administrativa removida no finally. Jornada comum em development também passou. |
| Isolamento staging | Segundo cliente independente, tenant próprio e tentativas de ler tenant/ofertas/mídia do primeiro retornaram 404. Testes adicionais de API/repositório/job usam development. |
| Layout | Cinco telas × sete larguras (360/390/430/768/1024/1440/1920) × dois temas sem overflow horizontal. Capturas desktop/mobile e arts inspecionadas. Não substitui auditoria WCAG/leitor de tela. |
| Persistência/restore | Backup v1 acceptance-v1-20261118 criado com gravadores parados; fixture mutada; stop total; restore; up; verificação OK de Firestore, identidade, arquivo e segredo cifrado/chave. Estado anterior preservado. |
| Persistência staging | Primeiro ensaio falhou por snapshot importado com owner root, impedindo export. Depois de CHOWN restrito ao volume correto e inclusão de guardas/healthcheck, dois tenants novos e suas identidades/documentos/arquivos/cifras sobreviveram a stop/up. Contagem 2 antes e 2 depois. Fixtures dos ensaios sem export válido não foram recuperadas; não eram dados de produção. |
| Falha abrupta | Fixture nova criada; renovação periódica do snapshot observada; SIGKILL apenas no emulador Filiauto; up --wait; quatro serviços recuperados e fixture verificada. Não foi simulado desligamento de máquina/daemon nem perda de disco. |
| Artes | Nove PNGs gerados pelo compositor real: três produtos × três proporções. Outra arte gerada por fila/API/UI e baixada autenticada. Não são resultados de consulta Shopee. Preços das fixtures são ilustrativos identificados. |
| Recursos | Snapshot de docker stats: development ~671 MiB somando quatro serviços, sem carga contínua. Não representa dimensionamento garantido de VPS nem custo mensal. |
| GitHub | Workflow adaptado; execução remota não realizada. |

## Cobertura automatizada

- Identidade: cadastro, confirmação, recuperação, recusa de não verificado, cookie, logout, versão de senha, revogação global e limite persistente.
- Boundary: Host/Origin/CSRF, campos desconhecidos/payload, redaction e recusa de production ou endpoints conflitantes.
- Tenants: API/repositório cruzados negados, provisionamento idempotente, rename persistido/auditado, papel, suspensão, revogação e override expirado.
- Administração: bootstrap vinculado a e-mail/uso único, UID único, MFA recente/replay, plano versionado, override por cliente, teste expirado, preservação de prazos na edição e convite de proprietário sem membership implícito do admin.
- Equipe: e-mail de convite, consumo, leitor sem escrita, revogação e limite ao reativar membro.
- Credenciais: conteúdo cifrado, sem readback, contexto AES-GCM cruzado negado e integração cruzada negada.
- Operação: mídia/oferta/job/favorito segregados, concorrência/idempotência de retry e cota, falsa origem Shopee rejeitada, falta de credencial explícita.
- Worker: lease vencida recuperada, saída PNG válida, cota diária e mídia indisponível após suspensão.
- Backup: manifesto impede restaurar entre ambientes; estrutura/cifra/arquivos ensaiados em Docker.
- Adaptador: assinatura e preço exato em resposta simulada, erros de provedor redigidos, URLs privadas/falsas/curtas e imagens fora da CDN bloqueadas.
- Arte: três dimensões, original mantido no recorte e pixels da fotografia preservados na região central da extensão de cenário.

Não há testes de envio, pagamento, CSV, cache, webhook ou provedor real de MFA: esses módulos/ambientes ainda não existem. A suíte não comprova autorização/capacidade real da Shopee ou WhatsApp.

## Reproduzir com Docker

Na raiz:

```powershell
docker compose -f filiauto/compose.yaml up -d --build --wait
docker compose -f filiauto/compose.yaml exec -T backend python -m unittest discover -s tests -v
docker compose -f filiauto/compose.yaml exec -T emulators node --test test-console-links.cjs test-state-health.cjs
docker compose -f filiauto/compose.yaml exec -T backend pip check
docker compose -f filiauto/compose.yaml exec -T frontend npm run build
```

Os comandos de instalação, homologação, bootstrap, backup e restauração estão em [filiauto/README.md](../filiauto/README.md). Não há necessidade de Python/Node/Java instalados para executar o aplicativo ou essa suíte. Execute um comando por vez e confira os resultados.

## Automação visual complementar

Com staging ligado, na estação que já tem Python/Playwright de testes:

```powershell
.venv/Scripts/python.exe filiauto/tools/check_journey.py --environment staging --admin
```

A conta/admin de prova é sintética, exclusiva de staging e desativada como owner ao terminar. O script recusa substituir owner existente. Não use contra a conta pessoal de Mendes. check_browser.py encaminha à jornada atual.

tools/check_action_links.py --environment staging (ou development), executado pelo mesmo Python de testes, valida o link real emitido no console para uma conta sintética, preservando tokens em memória sem imprimir logs. A confirmação na jornada visual é aplicada uma única vez pela API do ambiente escolhido, evitando consumir o código duas vezes ou usar a porta interna embutida na API bruta de staging.

Para validar a operação de development sem bootstrap temporário, use --environment development, sem --admin. Os screenshots ficam em filiauto/test-output, ignorados pelo Git. A opção admin não é um mecanismo de administração do produto.

## Reproduzir o ensaio de recuperação

tests/recovery_probe.py cria somente conta/documento/arquivo sintéticos identificados, com comando prepare e identificador recovery- seguido de 32 caracteres hexadecimais. Execute por exec -T backend python -m tests.recovery_probe. Depois siga os comandos de backup, mutate, stop, restore, up e verify do README.

No ensaio real usamos recovery-9438295da8a547709974c4ad56a8cc10 (restore) e recovery-08f2a5bf95764e4eabdc5f3110c08373 (snapshot/SIGKILL). Não rode mutate em outros documentos nem remova volumes. Backups são sensíveis e não fazem parte das capturas públicas.

## Falhas durante desenvolvimento

MFA na virada do intervalo, compartilhamento de rate limit nos testes, preservação de datas e publicação loopback em rede internal foram corrigidos e revalidados. Algumas primeiras execuções de navegador falharam por seletores/confirmacão OOB e URL relativa no script; os controles do produto e o harness foram corrigidos antes da jornada aprovada. Uma asserção do teste de membros foi inicialmente inserida no cenário errado, corrigida e a suíte voltou a passar. Não contabilizamos tentativas com falha como resultado aprovado.

O restart adicional de staging revelou perda das fixtures por EACCES ao exportar snapshot root-owned. Corrigimos a propriedade do volume com capability CHOWN explícita; a primeira tentativa antiga de chown sem esse capability não tinha alterado a propriedade. A nova guarda recusa iniciar sem acesso de gravação, e uma falha periódica de export torna o healthcheck unhealthy. O ensaio posterior com dois tenants passou. A automação visual também espera o término completo do save antes de abrir outro cliente, para não capturar uma transição pendente.

## Teste de idempotência/cancelamento de arte

27 testes Python passaram em 13,935 s. Novo cenário cobre dois pedidos concorrentes, cota única, cancelamento cruzado negado, invalidação de fence, cancelamento repetido e nova geração após cancelamento. Teste anterior de cota agora solicita outro formato: retry idêntico deve retornar a tarefa existente, não erro de cota. TypeScript/Vite e seis testes Node passaram. Cancelamento durante render e novas capturas precisam de aceitação visual complementar.

Aceitação complementar: 18 testes legados passaram em 9,564 s; Chrome development passou com cancelamento de tarefa pendente, nova geração concluída pelo worker e isolamento A/B. Capturas do controle em desktop/mobile, claro/escuro. Teste de revogação reorganizado também passou individualmente. Build Docker concluído e quatro serviços saudáveis.

## Incremento visual e Vitrine Moderna v3 — resultados atuais

| Verificação | Resultado observado |
|---|---|
| Python Filiauto | 31 testes, zero skip, 22,303 s na retomada. Novos cenários de marca/logo cruzado, pesquisa/filtros/ordenação/paginação, 1.001 ofertas e preservação/invalidação de origem verificada. |
| Emuladores Node | Seis testes passaram em Linux, sem root, incluindo links públicos e integridade/gravação de snapshot. |
| Build/dependências | TS strict/Vite e pip check passaram. Bundle observado ~243,33 kB JS / 74,74 kB gzip; CSS ~25,44 kB / 6,33 kB gzip; Inter local ~48,26 kB. Não é benchmark. |
| Legado isolado | 18 testes, zero skip, 14,106 s na rodada final; JS/CJS passou. Fonte/testes/regras copiados para temp, sem .env, banco descartável em porta livre. |
| Chrome development | Cadastro/confirmacão/login, nome/marca/logo após reload, entrada rápida com link preservado, falta de credencial sinalizada, produto manual/título/nicho, edição, favorito, busca por celular, filtro de favorito/nicho, ordenação, lista/cards e páginas 1/2 de 3. |
| Worker/UI | Worker pausado somente no teste, cancelamento confirmado, retomada e nova geração. Alterar título oculta PNG/download antigo; nova geração conclui e baixa PNG real. |
| Isolamento | Conta B tem tenant próprio e recebe 404 ao acessar tenant/ofertas/mídia de A; testes de API incluem marca/logo cruzados e biblioteca independente. |
| Layout | Seis telas × sete larguras (360,390,430,768,1024,1440,1920) × dois temas, sem overflow horizontal. Capturas novas de dashboard/biblioteca/marca/Estúdio desktop/mobile nos dois temas. |
| Biblioteca de volume | 1.001 registros sintéticos em tenant exclusivo: página 84 retorna cinco itens, total correto. Rodadas ~0,494–0,924 s no emulador local. Servidor varre coleção; não prova índice, custo ou escala de produção. |
| Arte | Quinze PNGs reais em Linux: celular/eletrodoméstico/calçado/cosmético/fundo branco × três formatos; saída adicional obtida por UI/worker. Preços demonstrativos, sem consulta real. Original preservado pelo ensaio de pixels e inspeção visual. |
| Docker | Build/start --wait dos quatro serviços passou. Stop/up completo preservou marca, PNG da logo e exatamente 26 ofertas da fixture sintética; probe passou antes/depois. Nenhuma mudança de Compose ou serviço adicional neste recorte. |
| Recursos | Medição pontual após partida e testes: backend ~99,69 MiB, frontend ~80,25 MiB, worker ~46,16 MiB, emulators ~696 MiB (total ~922 MiB). CPU ainda em aquecimento; não representa carga estável ou dimensionamento. |
| Staging/produção | Staging ficou parado nesta execução; provas anteriores continuam históricas. Sem execução de produção, envio ou cobrança. CI remoto não observado. |
| Legado operacional | Primeira inspeção: Exited (1), seis reinícios, término 22:44:14 UTC de 18/11. Retomada: Exited (143). Nenhum comando deste incremento iniciou/parou/atualizou o container legado. Causa não investigada. Testes isolados não comprovam sua disponibilidade. |

### Falhas encontradas na rodada e correções

- Primeira repetição do legado encontrou contenção concorrente de Firestore (cinco tentativas de transação). Repetições em emulador novo passaram, inclusive a rodada final acima; não alteramos o legado para mascarar essa falha.
- Automação visual inicialmente falhou em seletores de rótulos dos selects; foram adicionados nomes acessíveis explícitos. O fluxo final completo passou.
- Capturas identificaram thumbs cortados e métricas antigas após mudar de tela. Contenção das fotos, atualização de totais e espera pelos dados corrigidas; capturas refeitas.
- Verificação de persistência inicialmente rejeitou tenant ID por usar validador de mídia de 32 caracteres. O probe foi corrigido para validar o hash de tenant de 64 caracteres; não foi alterada a autorização do produto.
- Halos/arestas de cenários motivaram a revisão de transição externa do compositor. Branco conectado às bordas continua limitado e exige revisão; não declaramos segmentação universal.
- Mantidos avisos de depreciação TestClient/httpx e Pillow getdata. Não há auditoria externa WCAG, carga prolongada nem prova de APIs reais.

### Reproduzir o incremento

Use os comandos de inicialização/suíte/build do README. Para screenshots: .venv/Scripts/python.exe filiauto/tools/check_journey.py --environment development. O script usa contas novas, não toma owner e só pausa o worker daquele projeto durante o ensaio.

Para recuperação de marca: envie filiauto/test-output/visual-state.json ao módulo tests.brand_recovery pelo stdin, antes/depois de stop e up --wait do mesmo Compose. Passos completos em filiauto/README.md. JSON sem credenciais; não anexar logs de Auth ou backups.

Escopo não ensaiado: IA externa, Shopee autorizada ao vivo, WhatsApp, destinos, agendamento, storage/GC, pagamentos e piloto real. Nenhuma dessas funções foi apresentada como entregue.

### Conferência final após interrupção

A jornada inteira passou novamente. Biblioteca só é capturada após decode das imagens; a medição registrou loaded=true, height=190 e object-fit=contain. A regressão de arte exige um src/ID de mídia diferente depois de editar o título, além de ocultar preview/download enquanto a versão nova não termina.

Contrato de lote: duas respostas de consulta/gravação simuladas no navegador verificam que marca, cor principal/secundária e logo do payload são os da identidade persistida, sobrepondo a marca de demonstração do adaptador. Não há chamada externa nem ofertas extras gravadas; esse teste não valida API Shopee.

Uma repetição anterior recebeu ERR_CONNECTION_REFUSED enquanto frontend/worker estavam parados e backend/emulators iniciavam; causa não determinada. O Compose exclusivo Filiauto foi reexecutado com --build --wait. Na retomada, o Chrome também encerrou uma tentativa antes de navegar; a repetição seguinte e a rodada final passaram. Nenhum desses episódios é apresentado como ensaio controlado ou prova da causa do estado do legado.

## Continuidade A — resultados de 18/11/2026

Suíte completa: 51 testes Python, zero skip, 54,059 s. Inclui outbox de busca, migração paginada, ausência de stream Firestore nas consultas ordinárias da biblioteca, arquivo/restore/dup e isolamento, links curtos/DNS/IP TLS, cinco cenários IA (incluindo OpenAI/Gemini simulados, 429, timeout, orçamento/cache/vocabulário), quatro de revisão e quatro de armazenamento. Um teste antigo revelou revisão redundante ao apenas adicionar foto a oferta manual: corrigido para preservar esse fluxo; mudanças de preço/link exigem revisão.

Seis testes Node, pip check, TS/Vite e build/start Docker passaram. Browser passou com operações de lote reais no sandbox, arquivo/restore e sete telas × sete larguras × dois temas. Simulação HTTP do lote verifica a identidade sem chamar provedor. Prévia de arte comparada por ID após editar título; fotos aguardam decode. Asserções de recuperação do índice/cota adicionadas a recovery_probe mantendo compatibilidade com fixtures antigas.

Backup/restore real do ambiente de teste: prepare recovery-72894494921e4725b304c6fe9145bc1c; stop frontend/backend/worker; backup incremento-a-20261118-2320; mutação somente da fixture por maintenance com tests montados em leitura; stop emulators; restore; up --wait; verify passou. Firestore/identidade/cifra/arquivo/PNG/índice/favorito/cota recuperados. Backup e estado anterior são privados e não entram no Git. Não foi realizado corte/restore do legado nem desligamento da máquina.

Biblioteca pós-migração: 1.001 registros, página final com cinco, rodadas ~0,052–0,097 s. Migração inicial ~13 s em um ensaio. SQL/FTS é projeção derivada no mesmo volume local; não prova latência/custo de produção nem arquitetura horizontal. Memória pontual ~920 MiB, sem carga contínua. CI remoto não executado.

Validação externa pendente: redirects reais e contrato/conta Shopee, chaves/modelos IA autorizados, produção/MFA, WhatsApp e todos os módulos B–I ainda não entregues. IA dos testes só usa MockTransport; nenhum consumo pago foi executado.

## Incremento B — garimpo implementado em sandbox

Perfis persistentes com nicho/termos ou busca geral; filtros de preço, comissão estimada em centavos e percentual, avaliação, vendas e desconto. Campos ausentes permanecem desconhecidos e não atendem filtros mínimos. Ranking explícito da página: equilíbrio logarítmico de vendas/comissão, comissão e vendas/popularidade por vendas. Não representa ranking global do catálogo.

Cache de 15 minutos por cliente/termo/página/versão cifrada da credencial, single-flight, orçamento diário transacional por cliente e perfil, até 20 produtos por chamada e navegação sem carregar catálogo inteiro. Histórico/candidatos/favoritos paginados por cursor; deduplicação por perfil+produto. Aprovação individual/lote consulta produto novamente, exige filtros atuais, evita sobrescrever rascunhos existentes e não publica. Estado de coleta automática opt-in com agenda durável, ator, revisão, lease/fence e pausa; apenas coleta candidatos, aprovação permanece manual. Destino por perfil será conectado na etapa C.

Arquivos: server/scout.py, shopee.py, models.py, operations.py, platform.py, app.py, worker.py; web/src/scout.tsx, main.tsx, api.ts, operational.tsx, admin.tsx, visual.css; tests/test_scout.py; tools/check_journey.py; README. Nenhum runtime legado importado.

Evidências: sete testes específicos passaram em 9,412 s. Suíte completa com 58 testes passou em 63,322 s; build TS/Vite passou (267,45 kB JS, 81,45 gzip). Contratos Shopee exclusivamente simulados. A documentação pública do Explorer oficial não pôde ser acessada neste ensaio: a busca reutiliza o contrato já conhecido no código legado, sem assumir novas capacidades ou novos sortType. Validação real ainda depende de credencial de teste autorizada. Não há dados inventados quando falta integração.

Jornada Chrome ampliada para criar/recarregar perfil e comprovar ausência de resultados fictícios está em execução; não declarar capturas novas antes de observar seu resultado. Próximo incremento C: destinos/nichos, horários e motor explicável, preservando o bloqueio comercial de grupos convencionais. D–I não iniciados. Cinco famílias de artes continuam pendentes.

## Incrementos B e C — evidências de execução

Jornada Chrome passou após correção dos nomes acessíveis dos seletores. Criou e recarregou perfil, consultou sem credencial e comprovou zero produtos fictícios; criou nicho/destino e conferiu uma oferta salva. Capturas scout-*, destinations-*, compatibility-* e ai-* (desktop/mobile, claro/escuro) foram geradas em test-output. Inspeção visual de desktop e mobile realizada; o recorte focado da compatibilidade mobile foi ajustado no harness para a próxima execução.

C implementa destinos paginados, cadastro/edição/status ativo-pausado-arquivado, nichos sem duplicação por acentos, associação de perfis, horários semanais inclusive meia-noite, fuso IANA, intervalo/cota diária, filtros comerciais, origem, palavras obrigatórias/bloqueadas, modelo de mensagem editável e identidade própria versionada. SubID fica registrado e explicitamente NÃO aplicado ao link. Modelo de arte disponível continua Vitrine Moderna; famílias adicionais pertencem a F. Configuração de automações pertence a D, ainda não entregue neste checkpoint.

Motor separa regras de conteúdo, bloqueios de horário e capacidade do canal. Campo ready não indica envio real: somente simulation pode ficar pronto automaticamente; manual é humano; Cloud privado e grupos convencionais permanecem bloqueados. Oferta com revisão comercial, nicho inativo e métricas ausentes são rejeitados com motivos. Identidades/versionamento de destino registram referências de logomarca para impedir GC indevido. Garimpo pode usar as regras de um destino próprio e revalida-as na aprovação.

13 testes específicos B/C passaram em 9,741 s. Build atualizado passou: 285,52 kB JS (85,49 kB gzip). Última suíte completa antes de C tinha 58 testes aprovados; não declarar 64 até executar. Worker foi reiniciado somente no projeto Filiauto para carregar B/C. Próxima tarefa: ampliar testes da associação garimpo/destino, rodar suíte completa e iniciar D simulado com filas e cancelamento, sem transporte real.

## 19/11/2026 — D implementado em sandbox, aceitação visual em andamento

C passou na suíte ampliada de 65 testes em 61,523 s. D adicionou server/distribution.py, private_bot.py, automations.py e interfaces correspondentes; models/platform/app/worker e Compose foram integrados. Nenhum serviço adicional foi criado. O worker tem uma única tarefa de fundo para preparação de automações; artes, garimpo e atendimento seguem no serviço existente. O watchdog aceita 90 s para a sequência de I/O limitado, em vez dos antigos 30 s. Este ajuste não altera retries, autorização ou capacidades de canais.

Fila persistente por tenant/destino com revisão, agendamento com timezone explícito, prioridade por minuto de prontidão, snapshots, idempotência, pausa geral, limites do destino, leases/fencing e cancelamento. Resultado incerto não é repetido, nem por cancelar/reaprovar. Recibos têm real_delivery=false e estado simulated; não são entrega WhatsApp. Consultas Shopee com mais de 15 minutos exigem revalidação no editor. Arte reutiliza worker/assinatura e preferências visuais do destino; mídias ficam privadas e referenciadas para GC.

Atendimento privado implementa whitelist cifrada por cliente, normalização E.164, opção antes/depois do link, conversas persistentes, expiração de 20 min, dedup, um pedido simultâneo por remetente/conexão e revalidação de contato/conexão/ator. Não autorizado não recebe resposta nem cria conversa. Consulta, rascunho e arte para story usam os mesmos serviços do painel. Eventos de teste usam HMAC-SHA256 sobre bytes originais. Exceção CSRF se restringe ao POST /api/v1/webhooks/simulation/{id hexadecimal de 32}; assinatura obrigatória, demais rotas mantêm Origin. Não existe assinatura/meta subscription real comprovada. Conexões Cloud aceitam somente configuração declarada de teste, cifrada, sem readback nem chamada externa; ficam awaiting_validation.

Automações exigem owner, consentimento e ativação; origem biblioteca/perfil, nichos/filtros, frequência, destinos, arte, prioridade, revisão final manual/automática somente no simulador, cota diária e cursor com deslocamento entre destinos. Pausa geral controla preparação/execução de distribuição. Coleta independente do garimpo e pedidos privados têm controles próprios, identificados na UI. Não descrever isso como desligamento de todos os canais. Reserva por tentativa é conservadora e inclui erros/duplicidades, não representa despesa em reais.

Seis testes de fila passaram em 6,437 s, seis de atendimento em 4,804 s e quatro de automações em 3,549 s. Suíte final integrada com 81 testes passou em 73,479 s; seis testes Node e pip check passaram. Build TS/Vite aprovado: 316,34 kB JS, 92,60 gzip. Testes de concorrência executados com o worker Filiauto pausado; retomada via Compose em andamento. compileall tentou escrever bytecode no bind mount read-only e falhou; AST validou 26 fontes sem gravação. Não relaxamos montagem/permissões por isso.

Pendente neste checkpoint: observar build/up --wait, jornada Chrome D, capturas, persistência/recovery B/C/D e registro final em todos os documentos. E–I ainda não iniciados. As 15 artes existentes permanecem Vitrine Moderna; cinco famílias não entregues. Não há validação externa Shopee/IA/Meta nem envio real. Próxima tarefa concreta: corrigir qualquer falha da jornada D e avançar E calendário quando D estiver validado tecnicamente.

## Fechamento técnico A–D e início E — 19/11/2026

Backup incremento-d-20261119-0025 criado com gravadores parados. A fixture conhecida da jornada teve perfil, destino, autorização, conexão, automação e tarefa alterados deliberadamente pelo probe de teste. Todos os serviços Filiauto foram parados, backup restaurado e quatro healthchecks aprovados. tests.continuity_recovery verify confirmou Auth ativo, cifra da conexão, whitelist/conversa, perfil/nicho/destino, automação pausada, fila, índice SQLite e bytes de armazenamento. Estado anterior preservado nos volumes. Não houve intervenção no Achadinhos JR ou leitura de credenciais de produção.

Suite: 83 testes em 83,924 s, jornada Chrome A–D aprovada, Node/pip/build aprovados. Capturas novas estão em EVIDENCIAS. Consumo pontual logo após restaurar: backend 102 MiB, frontend 82,16 MiB, worker 62,67 MiB e emulators 1,065 GiB; CPU do emulador 122,99% durante recuperação. Não é carga sustentada nem dimensionamento de VPS. O volume acumula fixtures de ensaios; avaliar custo/limpeza estritamente identificada em I, sem apagar contas do usuário.

Atual: início E — calendário. A implementação deve integrar a fila, oferecer dia/semana/mês, filtros, conflitos, reagendamento/cancelamento e lembretes assistidos separados de automação elegível. F/G/H/I permanecem pendentes; D está tecnicamente validado apenas com adaptador simulado, sem contratação/envio/validação externa. Manter gates externos específicos.

## E validado tecnicamente em sandbox — 19/11/2026

87 testes passaram em 94,227 s. Os quatro específicos do calendário haviam passado em 4,795 s; jornada Chrome passou com lembrete criado, reagendado e concluído explicitamente pelo usuário, três vistas, sete larguras e capturas claro/escuro desktop/mobile. Inspeção visual levou a reduzir densidade das células do mês e nomear o período; build novo aprovado (329,54 kB JS, 96,03 gzip). O recorte desktop focado do calendário foi corrigido no harness para não deslocar a lateral sticky na captura full-page; a próxima jornada deve renovar esses arquivos.

Migração calendarAt é única e limitada, não um scan por consulta. Read de período combina até 51 registros por fonte, com cursor global; detalhe usa contagem agregada e busca limitada de vizinhos para conflitos. Lembretes ficam planejados/concluídos assistidos sem real_delivery. Reagendamento da fila exige revisão. O worker foi retomado depois dos testes. Próxima entrega F: famílias/estúdio/modelos; G/H/I continuam pendentes. Sem consultas pagas ou envios reais.

### F — checkpoint do editor

Modelos de arte/mensagem têm CRUD e arquivo, versões, restauração por nova versão, CAS, prévia real do worker sem alterar a oferta de origem e preview textual com linhas opcionais omitidas. Editor da oferta integra família/tamanho/posições/fundo e aplicação explícita; padrões por nicho/destino persistem. A assinatura do preview usa somente conteúdo visual, evitando invalidá-lo ao renomear. Template e mídia são sempre escopados ao tenant; cores/logo/headline podem mudar, nunca produto/preço no preview. Configurações comerciais adicionais exigem conferência manual e não recebem selo de API.

23 testes combinados de templates/destinos/fila/revisão passaram em 25,413 s. Dois ensaios anteriores falharam porque consumiam jobs de outras fixtures; o executor ganhou escopo opcional tenant+ator (ambos obrigatórios e autorizados), sem endpoint público ou mudança da ACL. Os testes de worker agora usam o próprio escopo. O worker global segue índice de trabalho com revalidação antes de executar. Não apagamos fixtures para esconder a falha.

A revisão das PNGs ainda refinou o fallback opaco: campo de luz elíptico suave, contendo a fotografia inteira sem alfa reduzido sobre o produto. Renderer families-v4; renderVersion é gravado no job e worker recusa versão incompatível, evitando cache gerado por worker antigo. Novas 75 PNGs em geração; as versões v1/v2 não são prova final. Browser F iniciado; suíte completa e inspeção final ainda pendentes.

Build final deste checkpoint: 348,24 kB JS (100,57 gzip). Worker retomado após testes. Não há bloqueio atual de aprovação automática: a verificação interrompida por limite de uso voltou a funcionar normalmente.

## F validado e G em desenvolvimento — 19/11/2026

F: suíte completa com 93 testes passou em 211,607 s. Aceitação Chrome focada tools/check_templates.py passou, com identidade, versões/restore, PNG do worker/mesma exportação, omissão de cupom ausente e aplicação preservando produto/preço/foto. 75 PNGs families-v4 (cinco famílias × cinco produtos × três formatos) e capturas template-preview desktop/mobile claro/escuro estão em test-output. A Vitrine padrão continua byte a byte preservada no teste; recorte branco é conservador, sem segmentação universal. Não atribuir aprovação à jornada ampla F que não concluiu seu ensaio. Node (seis), pip check e build passaram; build atual já inclui a interface G em desenvolvimento (364,52 kB JS / 105,06 gzip).

G em desenvolvimento: novos server/csv_data.py, imports.py, results.py, tests/test_imports.py e web/src/results.tsx. CSV separado por produtos/conversões, até 5 MiB, detecção de codificação/separador, mapeamento/prévia, arquivo cifrado privado contabilizado/referenciado no storage, lotes de 20, fence/lease, cancelamento, progresso e histórico. Reconciliação por pedido/item/linha com asOf impede atualização antiga; situação do pedido e comissão são independentes. Nenhum filtro global Mendes foi importado. Projeção SQLite/outbox de resultados, migração limitada, filtros/exportação com proteção de fórmulas e colunas fixas sem dados pessoais. Novas permissões/cotas podem ser alteradas pelo administrador. Cinco testes específicos passaram em 10,244 s após corrigir estado local da transação; isso ainda não prova aceitação G integral.

Pendentes G: testes adicionais de concorrência/lotes/reinício/quotas, aceitação visual desktop/mobile, completar métricas e filtros úteis, validar build final e suíte integrada. Contrato/conta Shopee para reconciliação de conversões não validados; capacidade correspondente explicitamente bloqueada, sem consulta real. H/I ainda não iniciados. Não marcar F2/F3/F4 completas, piloto ou publicação aprovados. Worker deve ser retomado ao finalizar os ensaios determinísticos; ainda parado neste checkpoint de testes.

## G validado tecnicamente em sandbox — 19/11/2026

Suíte integrada: 100 testes em 227,433 s, todos aprovados. Após correções finais de retry de fonte CSV e agrupamento por item, 11 testes de importação/armazenamento passaram em 36,161 s; teste financeiro adicional de filtro por item, ausência parcial e exportação de histórico passou em 11,744 s. Build final: 366,61 kB JS / 105,62 gzip. Seis Node e pip check já aprovados neste incremento. Parser de 5.000 linhas sintéticas / 233.915 bytes: 0,035 s; esse número mede somente decodificação, não Firestore, API ou carga comercial.

Jornada Chrome G passou duas vezes: upload/mapeamento/prévia de produtos e conversões, erro por linha, dois rascunhos, exportação real, situações financeiras separadas. A inspeção corrigiu rótulo de comissão pendente que aparecia como processamento do import e tabelas mobile; capturas results-desktop/mobile-light/dark.png, csv-products-desktop.png e csv-conversions-desktop.png foram renovadas. Filtro adicional por Item ID foi incluído e compilado após essas capturas; revisão integrada I deve renová-las. CSV não confere selo API; completed no pedido não confirma comissão. Valores conhecidos parciais e ausência permanecem distintos.

Stop/up dos quatro serviços passou e tests.results_recovery confirmou Auth, duas fontes cifradas/referenciadas, histórico com erro, dois rascunhos e projeções de dois produtos/duas conversões com pending/confirmed preservados. Worker retomado e quatro serviços saudáveis. Recuperação de lease/cancelamento parcial foi testada; backup/restore do estado G ainda será incluído no ensaio integrado I. O backup/restauração A–D anterior continua válido para aquele checkpoint, não comprova G. Reconciliação API de conversões permanece bloqueada por contrato/conta de teste, sem chamada externa ou resultado inventado.

Arquivos G: server/csv_data.py, imports.py, results.py, storage.py, models.py, platform.py, operations.py, worker.py, app.py; web/src/results.tsx, main.tsx, admin.tsx, visual.css; tests/test_imports.py, results_recovery.py; tools/check_results.py e registros/README. Papéis financeiros/importação restritos a owner no backend; limites imports/import_rows e flags imports/reports ajustáveis pelo administrador. Fonte original retida cifrada e ocupando quota; limpeza nunca remove referência ativa. Retry após quota recusada reutiliza somente reserva CSV já eliminada e sem referências; imagens mantêm IDs não reutilizáveis.

Próxima tarefa: H — notificações internas e ajuda/suporte com resposta administrativa sem acesso a credenciais. I — revisão integrada, backup/restore atualizado, testes legados isolados, desempenho e capturas finais. Não marcar F2/F3/F4 ou piloto completos. Operação WhatsApp real, grupos convencionais, preços comerciais e infraestrutura definitiva continuam gates externos/comerciais específicos.

## H em desenvolvimento — 19/11/2026

Novos server/notifications.py, support.py, tests/test_support.py e web/src/support.tsx, com rotas/nav/admin, modelos/flags/cotas e hooks de eventos. Quatro testes H passaram em 6,437 s: ACL entre tenants/papéis, leitura individual/dedup/páginas, proteção de texto com padrões de credenciais, cotas, idempotência/CAS e resposta administrativa exigindo MFA sem conceder membership ou acesso ao vault de outro cliente. Build inicial H passou (381,30 kB / 109,61 gzip). Esses resultados são parciais; aceitação visual, suíte final e persistência H ainda pendentes.

Notificações são projeção privada de auditoria com cursor por at/docId, lotes de 50, lease/fence e registro de fontes sob demanda. Worker processa um tenant por turno e aguarda 30 s quando alcança o presente; clientes inativos/feature desabilitada aguardam cinco minutos. Não copia texto/eventos privados ou credenciais para a notificação, somente tipos/frases fixas e recurso. Lidas ficam por membro; filtros/páginas limitados. Limites de armazenamento/artes/fila geram avisos deduplicados ao consultar a central; IA tem evento específico. Tarefa simulated nunca é entrega. Falhas/revisões/artes/imports/conexões e respostas de suporte são derivadas de commits de auditoria.

Chamados persistentes por cliente, até 200 revisões, mensagens paginadas, CAS e chave idempotente, proprietário abre/responde/encerra/reabre. FAQ disponível para equipe; diagnóstico só mostra configuração/status salvo, sem alegar nova chamada de teste. Superadmin responde pela rota administrativa com MFA, sem ler credenciais; pode registrar aviso interno dirigido. Nenhum e-mail, WhatsApp ou envio externo. Texto é escapado no React; detector recusa padrões comuns de segredo, não promete identificar qualquer dado sensível. Suporte não deve servir para transmitir chaves.

Próxima tarefa concreta: executar o lote de regressão H iniciado, corrigir falhas, reiniciar worker, ensaiar navegador ajuda/chamado/notificação/links, gerar capturas desktop/mobile e testar persistência. Depois revisão I com backup/restore atualizado e legado isolado. Worker parado neste checkpoint para testes; retomar ao concluir. Não marcar H ou F2/F3/F4 completas ainda.

## H validado tecnicamente / I em execução — 19/11/2026

Suíte completa H: 104 testes aprovados em 320,487 s. Lote de regressão H/IA/templates/fila: 22 testes em 67,164 s, sem chamada paga. Build 382,19 kB JS / 109,94 gzip; pip check e seis testes Node passaram. Jornada Chrome em staging passou: FAQ, chamado de cliente, resposta de proprietário temporário com MFA, proibição de ler integrações desse cliente, aviso interno, leitura individual e link direto ao chamado. O seletor de cliente inicialmente tinha nome acessível ambíguo; foi corrigido com aria-label e o ensaio completo passou. Proprietário temporário removido/revogado somente se UID era o criado pela fixture; não tocou conta administrativa de development. Staging foi desligado após o ensaio.

18 testes atuais do Achadinhos JR passaram em 19,269 s e sintaxe JS/CJS passou, usando validate_legacy.py, cópia temporária de fontes/testes/regras e emulador descartável. Nenhum .env ou credencial foi copiado e o container operacional não foi modificado/reiniciado. Isso não comprova saúde operacional ou entrega real do legado.

I: backup consistente incremento-fghi-20261119-restore foi criado com gravadores parados; fixture conhecida de CSV foi ampliada com template/identidade, arte e chamado. tests.integrated_recovery mutate alterou somente essa fixture (modelo, chamado, leitura, PNG/fonte cifrada e comissão/projeção). Restore terminou; build/up e verificação após restauração estão em andamento. Não declarar recovery integrado aprovado antes de verify.

Melhorias I em validação: worker mantém migração de calendário pronta em memória, reutiliza Results/Notifications e consulta coleta/notificações/preparadores a cada 10 s, preservando uma única thread de automação. Arte/importação/fila/bot/projeções seguem loop de 2 s. Não é benchmark de carga ou capacidade VPS. Decoder interno agora aceita PNG normalizado até 64 MiB/16 MP, mantendo upload público em 5 MB: um JPEG válido podia expandir e ser recusado pelo próprio worker. Novo teste de regressão test_images.py ainda precisa passar. Compositor/pixels/preços não mudaram, portanto renderVersion visual permanece families-v4.

Capturas H: support-admin-light/dark.png, support-desktop/mobile-light/dark.png, notifications-desktop/mobile-light/dark.png. Novos arquivos I: tests/integrated_recovery.py, test_images.py; worker.py/art.py/operations.py; guarda do harness não captura tela/corpo quando bootstrap está visível. Próxima tarefa: observar up/verify, suíte final, jornadas/capturas atualizadas após recuperação, consumo pontual e fechamento dos registros/README. Não marcar piloto, F2/F3/F4 comerciais ou integrações reais concluídos.

### I — conferência do cursor e da leitura

Jornada ampla A–F passou após recuperação e com worker otimizado, incluindo biblioteca, cancelamento/regeração, calendário e modelos. A mensagem antiga do harness ainda dizia nove telas; o resultado só comprova as etapas/arquivos efetivamente executados, não essa contagem. Novo ensaio H passou em staging com leitura confirmada na API e depois de cada mudança de tema/largura; capturas foram renovadas. Corrigida corrida entre uma resposta GET antiga e marcar lida (geração de requisição invalida resposta ultrapassada), além de referência local indevida que o ensaio adicional encontrou na lista de chamados. Build passou (382,39 kB / 109,98 gzip) antes do novo ensaio H. Staging novamente desligado.

Auditorias que produzem notificações agora usam firestore.SERVER_TIMESTAMP; a projeção filtra somente ações reconhecidas, evitando avançar pelo relógio de evento irrelevante. Cinco testes H passaram em 6,861 s, incluindo relógio atrasado do produtor após cursor confirmado. A suíte ampliada de 106 está em execução; aguardar resultado. Parser CSV também passou teste focado de URL malformada com erro fixo sem ecoar a porta (0,008 s). Nenhuma chamada externa, envio ou cobrança foi usada.

O backup/restauração integrado foi aprovado: verify comprovou retorno da identidade/versão, PNG e CSV cifrado por hash/decriptação, chamado/mensagem, leitura individual e comissão/projeção após mutação explícita da fixture. results_recovery original também passou. Build/up development dos quatro serviços passou; o worker voltou a ser pausado somente para a nova suíte. Retomá-lo ao terminar. Próximas tarefas finais: observar 106 testes, retomar worker, renovar G e verificar consumo/healthchecks, atualizar o resumo dos registros e galerias. Bloqueios externos/comerciais permanecem específicos, sem marcar piloto ou F2/F3/F4 totais completos.



## Fechamento do incremento local — 19/11/2026

Revisão I concluída no recorte técnico autorizado: suíte de 106 testes backend, teste focado de parser, seis Node, dependências/build, jornada A–F, CSV G, suporte/notificações H e restauração integrada passaram. Atendimento administrativo também foi capturado/testado em mobile claro/escuro, sem overflow horizontal. A galeria atual no início de EVIDENCIAS tem 56 links locais conferidos, 75 artes com dimensões validadas e cinco folhas de contato. Os demais requisitos comerciais/externos continuam no resumo atual, sem F5 ou produção.

Último stop/build/up passou. Após ele, results_recovery confirmou um cliente com dois rascunhos, duas fontes cifradas e duas conversões; brand_recovery confirmou outro com 27 ofertas, marca e PNG de logo; integrated_recovery verify confirmou o estado F/G/H restaurado. Os três probes foram somente leitura nessa verificação final. Quatro serviços development saudáveis, worker ativo; staging novamente desligado após o ensaio final. Nenhuma intervenção no legado.

Consumo pontual após encerrar probes/jornadas: backend 103,1 MiB / 4,55% CPU; frontend 85,93 MiB / 0,69%; worker 61,88 MiB / 6,12%; emulators 1,41 GiB / 14,73%. Loops/fixtures/exportação periódica continuavam ativos. A amostra anterior durante recuperação/probes teve backend 196,16% e emulador 86,26% CPU. Não é média de repouso, carga sustentada nem dimensionamento/custo de VPS. Não apagamos fixtures ou backups para produzir números menores e não adicionamos serviços/dependências pesadas.

Arquivos de implementação deste fechamento: filiauto/server/{art,art_families,templates,csv_data,imports,results,notifications,support,models,platform,operations,destinations,distribution,private_bot,ai,worker,app,storage}.py; filiauto/web/src/{templates,results,support,main,admin,operational,presentation,api,destinations,distribution}.tsx/ts conforme extensão existente e visual.css; testes de templates/imports/support/images e probes results_recovery/integrated_recovery; ferramentas check_templates/check_results/check_support/check_journey/render_families; README, AGENTS e registros docs. Alterações antigas do usuário/legado permanecem separadas, sem commit indiscriminado.

Próximos passos: validação externa autorizada de contratos/contas de teste, gates oficiais WhatsApp/grupos, definição de conta pessoal administrativa, condições comerciais/infraestrutura e planejamento do piloto real. A implementação independente desta autorização não precisa de decisão sobre preços ou provedor de pagamento para ser experimentada localmente. Consulte README para um único comando Docker Compose e testes/backup/recuperação. Não há alegação de CI remoto, entrega real, homologação em nuvem ou piloto concluído.
