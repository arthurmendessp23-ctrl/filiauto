> Registro histórico de planejamento ou referência. Para o estado atual, consulte [Checkpoint](CHECKPOINT_FILIAUTO.md) e o [README do Filiauto](../filiauto/README.md).

# Matriz de funcionalidades do Filiauto

## Estado confirmado — 19/11/2026

| Área aprovada | Estado técnico observado | Limite preservado |
|---|---|---|
| F1 / Docker / administração | Fundação em sandbox, quatro serviços, owner único/boot/MFA, clientes/papéis/planos/trials/exceções/cotas e sessões. Restart e restore testados. | Conta pessoal de Mendes, identidade externa, produção e pagamentos não homologados. |
| A — ofertas / IA / armazenamento | Biblioteca FTS/outbox, links curtos seguros, lote/favoritos/versões, revisão comercial, BYOK e GC transacional. | Provedores por contrato simulado, sem chamada paga; imagem/condições não inventadas. |
| B — garimpo | Perfis/filtros/cache/ranking da página, histórico/favoritos, aprovação idempotente e coleta opt-in. | API real de teste ainda pendente; SubID cadastrado não significa aplicado ao link. |
| C — destinos/nichos | Regras por destino, janelas/fuso, limites, compatibilidade explicável, marca/modelos e versões. | Capacidade do canal é separada de compatibilidade de conteúdo. |
| D — fila / automações / privado | Filas duráveis e isoladas, consentimento, revisão/pausa/retry seguro, webhook HMAC simulado, whitelist/conversa persistente e menu 1 arte/2 mensagem antes/depois do link. | Somente simulador executa; real_delivery=false. Cloud e grupos convencionais preservados/bloqueados até prova oficial e autorização. |
| E — calendário | Dia/semana/mês, filtros, conflitos, reagendamento/revisão e lembrete assistido. | Concluir lembrete não confirma envio ou entrega. |
| F — Estúdio/modelos | Cinco famílias, três formatos, editor, identidade, prévia/PNG, versões/restore, padrões por nicho/destino e modelos de texto opcionais. 75 PNGs reais. | Vitrine padrão preservada; recorte branco conservador, sem modificar o produto nem inventar desconto/cupom. |
| G — CSV/relatórios | Dois fluxos, cifra/quota/referências, mapeamento/validação, lotes/cancelamento/histórico, dedup/asOf, rascunhos, relatórios SQL/filtros/comparação e exportação segura. | Origem CSV parcial; pedido e comissão distintos. Reconciliação Shopee por API bloqueada. |
| H — avisos/ajuda/suporte | Notificações por membro/visibilidade, filtros/links, FAQ/diagnóstico salvo, chamados e respostas administrativas com MFA. | Sem envio externo e sem acesso administrativo às credenciais privadas. |
| I — verificação local | 106 Python + seis Node + 18 legados isolados, builds/Chrome/restart e restore integrado aprovados. | Não comprova produção, carga comercial, nuvem, contratos reais ou piloto. |

Fontes atuais: PROGRESSO_FILIAUTO.md, TESTES_FILIAUTO.md, EVIDENCIAS_FILIAUTO.md e PENDENCIAS_FILIAUTO.md. A tabela de planejamento/legado abaixo foi preservada como histórico de requisitos, não como declaração de testes atuais.

## Histórico de planejamento e execução

Revisão de 18/11/2026. “Atual” significa observado no código local. Nenhum cenário da coluna de aceite foi executado nesta revisão. As fases correspondem ao [roadmap](ROADMAP_FILIAUTO.md). Os recortes comerciais do WhatsApp aguardam Mendes.

| Funcionalidade | Evidência no Achadinhos JR | Destino no Filiauto | Aceite previsto |
|---|---|---|---|
| Painel local e conta mestre | `painel_admin.py`, `painel_web.py`, `painel/administracao.js` | Reconstruir conta por cliente, papéis, MFA de plataforma, sessões e diagnóstico. Ações de QR e recuperação de chaves da extensão pertencem ao fluxo legado. F1/F3. | Dois clientes isolados e Mendes administra sem ler segredos. |
| Cadastro, cobrança e autosserviço | SaaS ausente; há ativação local de mestre. | Adicionar cadastro verificado, checkout, assinatura, cancelamento e passagem de teste para plano. F1/F5. | Pagamento sandbox mensal e anual concede escopo após confirmação, sem efeito em outro cliente. |
| Planos, benefícios e exceções | Limites e controles locais em `fila_firestore.py` e `regras_grupos.py`. | Adicionar gestão sem deploy, versões e exceções individuais com vigência. F1/F5. | Acesso especial funciona apenas no tenant concedido e respeita suspensão, papéis, cotas duras e capacidade. |
| Grupos convencionais e conexão QR | `grupos-web.cjs`, `WhatsAppControl`: LocalAuth, inventário, seleção, convite/saída e envio direto pelo navegador. | Lacuna oficial. Automação dos grupos atuais, descoberta, entrada/saída e status automatizado ficam sem equivalente confirmado. Kit assistido é alternativa condicional. Continuidade/corte depende da decisão comercial. F0/F3. | Registrar diferença por operação. Nenhum destino convencional apresentado como automático ou entregue por API sem prova. |
| Grupos oficiais e 1:1 | `whatsapp_cloud.py`/CLI: teste individual, texto/mídia/template. | Preservar 1:1 com onboarding oficial, opt-in e webhooks. Adicionar grupos oficiais por convite para conexão elegível, se aprovados. F3. | Testar vínculos reais autorizados, inclusão/remoção de capacidade, erros, recibos e coexistência quando aplicável. |
| Atendimento privado de oferta | `whatsapp-privado.cjs`: manda link, escolhe 1 Story/2 texto, ou escolhe antes e envia link. `arte-whatsapp.cjs`: fila, resposta texto/PNG, alternativa de extensão. | Preservar via canal 1:1 oficial disponível, com bot de finalidade específica, menu de dois botões ou 1/2, janela e tratamento de atraso. Equivalente no mobile via mesmo gerador. F2/F3. | Link antes/depois da escolha, texto/arte certos, edição no painel, expirado/revogado/duplicado, usuário sem autorização e prova de resposta correta por conexão. |
| Whitelist individual | `fila_firestore.contacts/authorized`, `painel_web`, `whatsapp-privado.cjs` e revalidação em `arte-whatsapp.cjs`. | Preservar por cliente e conexão, telefone normalizado, cadastro/revogação/auditoria e proteção de metadados. Whitelist habilita pedidos privados. Opt-in promocional tem registro próprio. F3. | Mesmo telefone em tenants distintos sem vazamento; revogação após enfileirar bloqueia entrega futura. |
| Captura/cadastro manual e lote | `painel_web.py:/painel/adicionar`, `fila_firestore.enqueue`, `links.py`; extensão lê DOM e popup copia. | Preservar link único e lista colada, validar/deduplicar por linha, retornar erros e prévia, registrar rascunhos sem publicar. Priorizar API Shopee e dados manuais permitidos. F2. | Lote misto com erros, duplicados e retry idempotente; cada link válido cria só um rascunho no escopo. |
| Importação CSV Shopee | Exportação do Portal Shopee é documentada; importador de CSV Shopee não identificado. `migrar_firestore.py` importa SQLite e importação remota opcional está em `fila_grupos.py`. | Adicionar fluxo para relatório de vendas/conversão em CSV quando o export for desse formato. Prévia e mapeamento de cabeçalhos com amostra autorizada, linhas inválidas, reconciliação e origem. Lote de produtos/links usa coluna reconhecida e validação separada. F4. | Arquivo real sanitizado, duplicado/API sobreposta, separadores/codificação aceitos e estornos. Desconhecido gera diagnóstico. |
| Edição e prévia de oferta/mensagem | `painel_web.py:/painel/previa,/painel/manual` permitem conferir/revisar dados. Extensões compõem texto para copiar; `automatico.prepare` monta a copy. | Preservar prévia e adicionar edição contextual do texto, versão congelada e templates por destino. Limites de template oficial aplicados. F2. | Texto editado aparece na arte quando escolhido e no destino certo. Alterações comerciais exigem verificação/revisão. |
| Favoritos e histórico | `fila_firestore`, `historico_firestore`, histórico no painel; favoritos persistidos não identificados. | Preservar histórico de produto/oferta/tentativas. Adicionar favoritos salvos por usuário no cliente, filtráveis no garimpo e reutilizáveis com revalidação. F2/F4. | Favorito isolado por usuário/tenant. Reusar gera nova versão sem reescrever histórico. |
| Garimpo, ranking, filtros e paginação | `catalogo_shopee.py`, `garimpo_painel.py`, `garimpo.py`; feeds/offset, buffer, aprovação, reposição e cooldown. | Preservar modos, busca manual e automática, incluir nichos personalizados e filtros por fonte. F2/F3. | Cursor retomável e falha parcial com resultados disponíveis; preço maior retorna à revisão. |
| Filas, regras por grupo, agendamento e envio imediato | `fila_firestore.py`, `fila_grupos.publish`, `regras_grupos.py`; regras por grupo e publicador com um destino ativo. | Preservar lanes, ritmo, pausa, dedup e dúvida de entrega; habilitar vários destinos elegíveis e calendário. Destino manual gera lembrete e preparo, sem job de envio. F2/F3. | Semana/fuso/limites verificados; corrida e timeout sem reenvio indevido; calendário distingue modos. |
| Artes e formatos | `artes-jr/montagem.js`, Canvas 9:16 e 4:5; `shopee_afiliados.render_story` com Chromium. | Reconstruir Estúdio com cinco famílias, 9:16/1:1/4:5, logo/cores/brand kit por cliente, composição e máscara opcionais. F2/F4. | Preço é prioridade visual, fidelidade e equivalência prévia/export; imagem extrema e promo sem evidência cobertas. |
| IA opcional | `automatico.headline` e chave global de servidor. | Preservar ajuda para copy e ampliar de forma modular BYOK. Queda deixa template determinístico. F2/F4. | Sem chave e sem provedor há fluxo utilizável. Campos comerciais rastreáveis e nenhum segredo refletido. |
| Conversões, comissões, exportação e SubIDs | `relatorio_shopee.py`, `painel/operacao.js`: visualização de 7/14/30 dias. `painel/administracao.js`: exporta logs JSON. Exportação de relatórios Filiauto é nova. | Preservar métricas e links legados. CSV de relatórios/operacional com filtros, cobertura, fonte e estado, proteção contra fórmula e PII. F4. | Filtro/colunas/total do export coincidem com janela; CSV seguro e downloads isolados. |
| Diagnóstico, eventos e operação | `painel_eventos.py`, `/saude`, Compose, logs e modo prévia. | Preservar diagnóstico e prévia. Adicionar alertas, notificações internas, suporte, monitoramento e demo isolada. F1–F5. | Erro real gera ação ou status adequado; demo não envia, não cobra e não entra em métricas reais. |
| Extensões, Playwright e OCR | `extensao-chrome/`, `artes-jr/`, `shopee_web.py`, `instalar-arte.py`; fallback de captura/arte. | Substituir no caminho padrão por API autorizada, modo manual e compositor. Extensão fora do caminho crítico, sujeita a autorização de uso e escopo mínimo. F2/F4. | Jornada mobile completa sem extensão; exceções de fonte explicitadas. |
| CLI, mural, Telegram e Supabase opcional | `automatico.*`, `bot.py`, `garimpo.py`, `fila_grupos.configured_remote`; módulo Supabase ausente no inventário. | Operação legada isolada, inventário de consumidores, histórico preservado. Reavaliar migração de cada canal com uso confirmado. F0/F6. | Item em uso não é aposentado sem destino, evidência e aprovação quando reduz o escopo. |

Referências complementares: [auditoria](AUDITORIA_FILIAUTO.md), [planejamento](PLANEJAMENTO_FILIAUTO.md), [exportação de vendas Shopee](https://help.shopee.com.br/portal/10/article/163053).

## Estado da continuidade A–I

| Incremento | Estado e evidência |
|---|---|
| A: ofertas, IA, consultas | Implementado e testado em sandbox (51 Python, seis Node, browser/build/restore). Links reais, contrato Shopee e IA ao vivo permanecem com validação externa pendente. |
| B: garimpo | Próximo incremento; ainda não entregue. |
| C: destinos e regras | Não iniciado nesta continuidade. |
| D: automações, WhatsApp, privado e filas | Não iniciado; envios reais e grupos convencionais continuam condicionados à prova/autorização. |
| E: calendário | Não iniciado. |
| F: Estúdio completo e mensagens | Não iniciado; Vitrine Moderna v3.3 preservada. |
| G: relatórios/CSV/exportações | Não iniciado. |
| H: notificações/ajuda/suporte | Não iniciado. |
| I: revisão integrada | Pendente dos anteriores. |

Implementação/detalhes de A em PROGRESSO, TESTES e DECISOES_TECNICAS. A matriz original continua como contrato de preservação, não como declaração de que todas as fases já passaram.

## Estado técnico após A–D, 19/11/2026

| Requisito | Estado observado | Limite da evidência |
|---|---|---|
| Ofertas/índice/armazenamento/IA | Implementado e testado em sandbox | Shopee/IA sem ensaio ao vivo; geração IA desativada por padrão |
| Garimpo manual e coleta opt-in | Implementado e testado | Ranking da página, comissão estimada; contrato externo pendente |
| Destinos/nichos/motor de regras | Implementado e testado | SubID não aplicado; apenas Vitrine disponível |
| Fila persistente/agenda/revisão/cancelamento | Implementado em simulador | Sem transporte real; consulta vencida exige editor |
| Automações, filtros e múltiplos destinos | Implementado em simulador | Consentimento, limites, revisão e pausa de distribuição |
| Bot privado/whitelist/estado/menu 1/2 | Implementado e testado com eventos assinados simulados | Cloud sem conexão/envio; remetente não autorizado fica sem resposta |
| Webhook/recibo | HMAC/replay testados para adaptador local | Não comprova webhook, janela ou entrega Meta |
| Grupos convencionais | Requisito comercial preservado e bloqueado para envio automático | Capacidade oficial/custos/elegibilidade/aprovação continuam pendentes |
| Calendário diário/semanal/mensal | Próximo incremento E | Agendamento de fila existente não equivale ao calendário entregue |
| Cinco famílias/editor/template de mensagem | Pendente F | 15 PNG anteriores cobrem somente Vitrine |
| Relatórios/CSV/conciliação/exportação | Pendente G | Sem dados de venda nem comissão confirmada |
| Notificações/ajuda/suporte | Pendente H | Não apresentar como operacional |
| Revisão ampla/carga final | Pendente I | 83 testes não comprovam módulos ainda ausentes |

E passou: calendário dia/semana/mês, filtros, detalhes, reagendamento, cancelamento pela fila/assistido, conflitos e lembrete humano foram implementados e testados. Não há publicações reais, nem notificações automáticas de lembrete até H. F/G/H/I seguem pendentes.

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
