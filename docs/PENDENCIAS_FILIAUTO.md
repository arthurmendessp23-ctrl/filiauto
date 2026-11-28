## Estado atual da homologação

- QR, sessão e envio local via WhatsApp Web têm implementação experimental. Validação de entrega ponta a ponta, estabilidade, elegibilidade e autorização comercial de grupos com o fornecedor permanecem pendentes. O bot privado externo está pendente; o fluxo atual é simulado. Sub ID precisa ser incluído na geração do link pela Shopee.
- Shopee e IA precisam de credenciais autorizadas do cliente para ensaio externo. O catálogo, os relatórios e as respostas de limitação testados com fixtures demonstram contrato local. Preço anual, cotas comerciais definitivas, PSP, piloto, jurídico e infraestrutura de produção estão pendentes.
- A branch padrão remota `main` continua sendo a do Achadinhos JR. Para o Filiauto, abra [codex/filiauto](https://github.com/arthurmendessp23-ctrl/achadinhos-jr-bot/tree/codex/filiauto). As seções abaixo preservam o histórico.

## Limites de validação da especificação definitiva

- Publicação autorizada, foto e reconexão de uma conta real no WhatsApp, consulta Shopee com credencial própria e disponibilidade de metadados exigem homologação externa. Bot privado externo permanece dependente de transporte autorizado. Google OAuth depende de configuração oficial.
- Promoções dedicadas e preço anterior no Garimpo dependem de campos confirmados pelo catálogo. O desconto informado pela fonte não permite inferir preço anterior. A alegação comparativa da landing aguarda revisão comercial antes de publicação.
- Rotinas antigas já ativas com aprovação exigem pausa e novo início explícito para adotar a modalidade independente. As tarefas antigas conservam seu histórico.

## Ofertas em duas abas e três modos por grupo (20/11/2026)

O filtro de ofertas relâmpago depende de o catálogo Shopee retornar um indicador específico. O filtro implementado usa somente o desconto informado pela fonte. A validação do canal real depende de autorização e vínculo válidos do grupo.

## Limites da entrega local de integrações

Pendentes de ensaio externo controlado: parear o número do usuário, listar seus grupos reais, comprovar retorno após reiniciar a sessão pareada; validar App ID/App Secret Shopee em conta com API habilitada, consulta de produto e CDN; autorizar destinatário e conteúdo de teste antes de publicar externamente. Nenhum segredo deve ser enviado no chat. Não há ACK de entrega/leitura nem bot privado externo neste incremento. Texto/PNG e automação local foram implementados com testes de contrato, não homologados por fornecedor. Descrição detalhada só aparece quando fornecida pela fonte ou pelo usuário; não é extraída por contorno/scraping. Interface Meta removida conforme pedido.

## Atualização WhatsApp Web local

QR real já observado por whatsapp-web.js; não é mais bloqueio de App Meta/Cloud obrigatório para conexão local. Falta proprietário escanear para comprovar número, inventário e reconexão/restauração de sessão pareada. Código dessas ações e seleção de grupo está implementado, sem envio habilitado. Biblioteca não oficial segue risco concreto de quebra/bloqueio e não é homologação comercial WhatsApp. Cloud permanece alternativa, com seus requisitos próprios. Integrações é nova área explicitamente autorizada; marca/mensagens/segurança ficam em Configurações. Shopee/IA dependem de credenciais próprias e autorização de ensaio no painel; nenhuma fonte real foi ensaiada com segredos do usuário. Ver PROGRESSO vigente; bloqueios antigos que tornavam Cloud obrigatória estão superados.

## Pendências vigentes — reconstrução operacional

Núcleo local e demonstração funcional implementados; não equivalem à homologação dos fornecedores. Prioridades: cadastrar credenciais de teste próprias no painel e autorizar consulta; integrar autorização/recebimento WhatsApp oficial conforme elegibilidade, sem reutilizar sessão Achadinhos. Grupos convencionais continuam requisito CENTRAL em aberto. Fontes Meta consultadas: Groups API exige OBA e máximo oito participantes; Coexistence exige integração autorizada e não resolve os grupos convencionais.

Cadastro ainda escolhe plano antes da conta; sequência aprovada conta → plano → Shopee → WhatsApp → grupo permanece pendente. Landing premium/animada ainda não reconstruída (só removidas alegações antigas); refinamento das páginas e limpeza adicional pertencem à continuação da fase de experiência. Descrição/preço anterior/promoções Shopee não são inventados quando o contrato não os retorna. Bot privado/transporte externo precisam de webhook HTTPS e homologação; nenhum envio real implementado/ativado por este incremento. Gates comerciais anteriores continuam onde não contraditos. Progresso/checkpoint descrevem o que foi realmente validado.

## Pendências vigentes — especificação definitiva (19/11/2026)

A nova especificação substitui catálogo de três planos, tema claro, dez etapas e editor de cinco modelos. A simplificação técnica local está implementada, sem apagar dados ou redefinir owner/MFA. Estado/evidências no CHECKPOINT_FILIAUTO.md.

- **Requisito central bloqueado:** conexão/QR/lista de grupos e publicação automática real em grupos convencionais WhatsApp exigem capacidade oficial, elegibilidade, custos/provedor, homologação e autorização. Não foram substituídos unilateralmente por outro canal. Simulador identificado não é entrega real.
- **Google:** configuração e integração OAuth oficial ainda pendentes. A UI informa a ausência; não há botão decorativo ou autenticação real simulada. Cadastro e login com e-mail funcionam; identidade de produção continua bloqueada.
- **Shopee/IA/conversões:** homologar contratos com contas/credenciais de teste próprias autorizadas; feed dedicado de promoções não está comprovado. Teste de conexão Shopee foi implementado com consentimento explícito e validado por mock; nenhum acesso externo foi usado como prova. CSV é fonte parcial, não confirmação de recebimento por API.
- **Decisões do proprietário:** preço anual; cotas comerciais finais além do um grupo/uma conexão do Gratuito; bot privado por plano; limiar quantitativo de alteração relevante (já configurável por grupo, vazio bloqueia repetição); estratégia comercial se grupos convencionais não puderem ser homologados; comportamentos legados que devem ser literais. Não presumir respostas.
- **Contato:** cadastrar WhatsApp de suporte no admin; nenhum número inventado. Bot privado nos novos seeds está desligado até decisão/concessão de teste individual.
- **Lançamento:** PSP, jurídico, infraestrutura/identidade/TLS/IAM/índices/backup cloud, capacidade/custo e piloto real com dois clientes. Google/canais e estes gates não são comprovados por fixtures locais. Nenhuma despesa, cobrança, envio ou publicação foi autorizada.
- **Limites técnicos explícitos:** comandos manuais examinam até 500 tarefas por lote; histórico de publicações é projetado por 50 antes da execução; admin ainda trabalha lote de até 200 clientes e métricas limitadas. SQLite exige volume local compartilhado; snapshots de emuladores não garantem RPO zero. Esses limites não são cotas comerciais finais nem prova de escala.

Histórico anterior abaixo preservado; itens incompatíveis ou já resolvidos não são requisitos ativos.

## Retomada integral 2.0 — pendências atuais (19/11/2026)

Owner global já observado ativado: a antiga pendência de bootstrap foi superada; usar TOTP/MFA e não substituir a identidade. Preferências do bot/perfil/composição e filtros de revisão foram implementados nesta retomada. Estado técnico A–I, limites e próximos passos no topo de CHECKPOINT_FILIAUTO.md.

Permanecem gates de envio oficial em grupos convencionais (requisito central), Shopee/conversões/IA homologados, PSP, jurídico, infraestrutura/identidade/recuperação cloud e piloto real. Não há autorização de despesas, cobrança, envio ou produção. Backlog técnico de escala: índice global para administração acima de 200 clientes, filtros/ranking globais onde o contrato permitir, métricas globais/contagens não amostrais e medição de carga/custos. Limitações atuais estão rotuladas; não equivalem a escala comercial comprovada. Avaliação do proprietário e homologação externa não foram presumidas como concluídas.
## Pendências vigentes após referência oficial 2.0

Ativação manual do owner pelo destinatário verificado/TOTP, revisão do proprietário e homologação de serviços permanecem necessárias. A automação real de grupos convencionais é gate comercial central, não uma pendência estética. PSP, APIs/canais autorizados, produção, domínio/VPS/TLS/identidade/backup cloud, capacidade/custo, jurídico e piloto real dependem de autorização/homologação específica. Limites técnicos de busca/páginas e amostragem de métricas estão explicitados em CHECKPOINT_FILIAUTO.md; não os apresentar como escala comercial comprovada. Identidade roxa/preta e agrupamento oficial vigentes substituem a navegação histórica abaixo. Sem novas despesas, envios, cobrança ou publicação autorizados.

## Atualização F5/F6 — gates atuais

O núcleo F5 sandbox e a preparação técnica F6 foram implementados; estado/testes e próxima tarefa estão no resumo atual de PROGRESSO_FILIAUTO.md. As menções históricas a F5 não iniciada abaixo foram superadas. Permanecem pendentes PSP externo, valores comerciais, integrações/credenciais autorizadas, homologação da infraestrutura/recuperação cloud, autorização de produção/piloto real e segundo cliente. Preparação técnica F7 autorizada e implementada conforme PROGRESSO; abertura comercial não autorizada. Procedimentos e limitações técnicas da preparação estão em filiauto/PRODUCTION.md.

# Pendências do Filiauto

## Estado confirmado — 19/11/2026

A–H implementados e testados tecnicamente em sandbox; revisão local I executada. F2/F3/F4 totais, piloto real, F5 e produção não estão concluídos. O histórico abaixo registra estados anteriores; itens já entregues não voltam a ser pendências por aparecerem nele.

### Dependências externas e decisões de Mendes

- WhatsApp: comprovar capacidades oficiais, elegibilidade, custos/provedor e autorizar qualquer envio real. Grupos convencionais permanecem requisito comercial preservado; Cloud/grupos estão bloqueados. Ação humana/simulação não é automação real.
- Shopee/IA: contas e credenciais exclusivamente de teste autorizadas, ensaio dos contratos/capacidades reais. Conversões por API ainda desativadas; CSV é origem parcial, sem selo de API e sem inferir comissão confirmada por pedido concluído.
- Conta pessoal administrativa: Mendes realizar/revisar bootstrap email-bound + TOTP. Proprietário de staging era fixture temporária removida, não substitui sua identidade.
- Preços/benefícios comerciais, pagamentos e infraestrutura definitiva: decidir pelo fluxo de aprovação correspondente. Configurações técnicas já são alteráveis no painel, sem código; nenhum preço foi inventado nem cobrança executada.
- Piloto: operação real de dois clientes, incluindo Achadinhos JR, após os gates necessários. Duas fixtures isoladas não constituem piloto comercial aprovado.

### Antes de produção/escala comercial

- Homologar identidade/MFA fora dos emuladores, recuperação do autenticador, HTTPS, gestão/rotação de chaves, índices Firestore em nuvem, observabilidade e retenção externa de backups.
- Medir carga sustentada/custos/SLA, inclusive projeção de notificações por tenant e pesquisa textual dos resultados. SQL paginado não significa FTS em todos os módulos. SQLite local exige mesmo host/volume entre backend e worker.
- Definir retenção/limpeza dos arquivos CSV/históricos e das fixtures identificadas; não houve exclusão indiscriminada de contas/dados. Export periódico do emulador não garante RPO zero.
- Segmentar fundos por modelo local: recorte branco atual é opcional e conservador. Compatibilidade/licenças dos pesos/RAM/CPU ainda exigem ensaio antes de adicionar dependência pesada.
- CI remoto e disponibilidade operacional do legado não foram comprovados. O legado não foi alterado/reiniciado; 18 testes isolados passaram.

Não há bloqueio técnico conhecido impedindo experimentar as funcionalidades sandbox entregues. Consulte PROGRESSO para escopo/evidências e ../filiauto/README.md para iniciar, testar e recuperar.

## Histórico de planejamento e execução

Atualização: 18/11/2026. O recorte aprovado de redesign e Vitrine Moderna foi implementado; F2 integral e o pedido ampliado F2/F3 continuam abertos.

## Entregue no recorte atual

Dashboard real e entrada rápida; lateral recolhível/mobile; biblioteca pesquisável com filtros, ordenação, paginação e lista/cards; marca/logomarca persistentes por tenant; compositor com três proporções e quinze peças demonstrativas. Cancelamento/idempotência anteriores preservados. Consulte PROGRESSO e TESTES para evidências.

## F1 e operação

- Mendes ativar/revisar sua conta administrativa de teste pelo bootstrap e TOTP. Fixture temporária de staging anterior não substitui a conta pessoal.
- Identidade/MFA fora dos emuladores, recuperação de autenticador, HTTPS público, gestão/rotação de chaves, observabilidade e retenção externa antes de produção.
- CI remoto não executado. Snapshots de emulador podem perder dados posteriores ao último export em falha abrupta.
- Container legado observado Exited (1) inicialmente e Exited (143) na retomada; causa não investigada neste incremento. Nenhum comando de start/stop/update no legado foi executado. Testes isolados passaram, mas não comprovam disponibilidade operacional.

## F2 — operação e escala

- Validar contrato, schema e capacidades Shopee com App ID/Secret de teste autorizados. Transportes simulados não comprovam acesso real.
- Jornada real de API/foto/texto/arte/lote misto, indisponibilidade e alteração comercial relevante. Preservação/resolução segura de links curtos ainda pendente; usar link completo nesta versão.
- Piloto com Achadinhos JR e segundo operador real. Contas de laboratório não equivalem ao piloto comercial.
- Biblioteca: seleção múltipla, ações em lote, duplicação, arquivamento e exportação de histórico do pedido ampliado.
- Busca/agregações indexadas: endpoint atual pagina a resposta, mas varre a coleção do tenant no servidor. Teste com 1.001 registros não autoriza escalabilidade irrestrita nem prova de custo Firestore. Projetar índice antes de volume comercial.
- Cotas de armazenamento, retenção e limpeza de mídias órfãs. Cancelamento/idempotência de artes já entregues; não relistar como ausentes.
- IA BYOK funcional com fornecedor/modelo autorizado, timeout, limites, custos e fallback. Chave cifrada pode ser cadastrada; geração atual é determinística, sem inferência paga.
- Marca básica já salva nome/cores/logo; faltam preferências avançadas de composição e modelos por destino quando esses módulos existirem.
- Segmentação geral e revisão extensa de produtos claros/translúcidos. Remoção atual de fundo branco é opcional; original preservado e fallback disponível. Rever halos e fotos cortadas na origem.
- Revisão completa com teclado/leitor de tela e auditoria de contraste, ensaio de carga/prolongado. Sete larguras/dois temas e rótulos acessíveis não substituem auditoria WCAG.

## Fases seguintes preservadas

F3: garimpo autorizado, destinos/regras, elegibilidade e filas por destino, whitelist individual e bot privado (link antes ou depois de escolher arte/mensagem), calendários e transportes de teste. Não implementados nesta execução por restrição expressa do usuário.

WhatsApp: grupos convencionais continuam requisito comercial importante pendente de viabilidade oficial, capacidades/eligibilidade/custos e aprovação. Não eliminar nem apresentar compartilhamento humano como automático.

F4 e seguintes: quatro famílias adicionais de templates, personalização ampliada, CSV Shopee, relatórios/exportações, notificações e suporte conforme matriz/roadmap. Cobrança somente após fornecedor/condições aprovados, primeiro em sandbox. Migração/piloto real e abertura pública exigem aceites próprios.

## Decisões que precisam de aprovação de Mendes

- Canal/provedor WhatsApp, suas consequências comerciais e eventual redução do requisito de grupos.
- Segundo participante, metas e duração do piloto.
- Preços/benefícios vendidos/limites comerciais/trials e fornecedor de pagamentos.
- Infraestrutura paga, domínio, identidade real, retenção/contratos e uso externo.
- Alteração/migração de produção, despesas, envios ou cobranças reais.

Não há nova aprovação necessária para executar as funcionalidades locais entregues nem para pequenas correções reversíveis.

## Continuidade autorizada — quadro atual

A está entregue tecnicamente em sandbox: índice reconstruível/busca sem scan ordinário de ofertas Firestore, lote/duplicação/arquivo, histórico, redirects restritos, revisão comercial, BYOK/limites/fallback, armazenamento e GC protegido. Não equivale a homologação de fornecedores. Permanecem: credenciais de teste e contratos Shopee/IA ao vivo; teste de links curtos reais; aceite de dois operadores; retenção comercial, operação pública e índice para múltiplos hosts.

B–I do novo pedido ainda precisam de implementação/evidência: garimpo; destinos/nichos; automações/transporte autorizado/bot/filas; calendário; cinco famílias/editor/modelos de mensagem; relatórios/CSV; notificações/suporte; revisão integrada. A autorização vigente permite continuar essas frentes em sequência, independentemente da antiga restrição visual. Envio e custos reais seguem bloqueados sem autorização específica. F5 permanece fora do escopo.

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
