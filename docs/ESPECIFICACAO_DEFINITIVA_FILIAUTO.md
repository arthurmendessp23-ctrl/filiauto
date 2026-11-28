> Registro histórico de planejamento ou referência. Para o estado atual, consulte [Checkpoint](CHECKPOINT_FILIAUTO.md) e o [README do Filiauto](../filiauto/README.md).

# FILIAUTO — ESPECIFICAÇÃO DEFINITIVA DO PRODUTO

## 1. MUDANÇA DEFINITIVA DE DIREÇÃO

Após uma avaliação completa do produto e um questionário de 45 perguntas respondido pelo proprietário, foi definida a nova direção do Filiauto.

O projeto está excessivamente complexo para sua proposta comercial.

Quero recuperar a simplicidade do Achadinhos JR original, transformando-o em uma plataforma SaaS moderna, bonita, multicliente e altamente automatizada.

Não quero um ERP, CRM, sistema de gestão empresarial ou plataforma cheia de ferramentas que não contribuem diretamente para a operação de afiliados.

O maior diferencial comercial do Filiauto deverá ser a automação completa da operação, conforme as capacidades autorizadas das integrações.

Este documento substitui requisitos anteriores de produto incompatíveis com esta direção.

Preserve a engenharia necessária, a segurança e os dados existentes, mas simplifique profundamente a experiência e elimine funcionalidades desnecessárias.

Não reinicie o projeto do zero.

## 2. PROPOSTA COMERCIAL

O Filiauto é uma plataforma de automação para afiliados da Shopee que possuem grupos de ofertas.

O modelo de negócio do cliente é:

1. Criar grupos de promoções.
2. Atrair membros interessados, inclusive por tráfego pago.
3. Divulgar produtos da Shopee.
4. Utilizar seus próprios links de afiliado.
5. Receber comissões por compras elegíveis.

O Filiauto deverá automatizar e simplificar as etapas de pesquisa, preparação e divulgação de ofertas.

O público-alvo inclui:

- Afiliados iniciantes.
- Proprietários de grupos de promoções.
- Afiliados experientes.
- Operadores com vários grupos e nichos.

As funcionalidades indispensáveis são:

- Envio manual de ofertas.
- Envio automático de ofertas por canais autorizados.
- Garimpo automático de produtos.
- Criação de artes promocionais.
- Bot privado no WhatsApp.
- Relatórios de vendas e comissões.

Não desenvolva funcionalidades adicionais sem relação direta com esses objetivos.

## 3. REFERÊNCIA AO ACHADINHOS JR

Analise o projeto Achadinhos JR original como referência operacional.

Estude principalmente:

- Entrada de links.
- Preparação de mensagens promocionais.
- Configuração do WhatsApp.
- Organização dos grupos.
- Garimpo.
- Fila de publicação.
- Criação de artes.
- Atendimento privado.

Reaproveite conceitos e implementações tecnicamente adequados.

Não altere o projeto legado.

Não copie credenciais, sessões, bancos ou informações privadas entre clientes.

Não utilize mecanismos incompatíveis com as políticas dos fornecedores.

O proprietário não especificou funcionalidades que devam ser reproduzidas literalmente. Portanto, não presuma que todos os comportamentos antigos precisam ser copiados.

O objetivo é recuperar sua simplicidade, não reproduzir integralmente seu código.

## 4. IDENTIDADE VISUAL DEFINITIVA

O Filiauto deverá utilizar exclusivamente uma identidade escura, roxa e preta.

Paleta de referência:

- Fundo principal: #09090F.
- Sidebar: #0C0B13.
- Cards: #171722.
- Roxo principal: #7C3AED.
- Roxo secundário: #8B5CF6.
- Destaques: #A78BFA.
- Texto principal: #F5F3FF.
- Texto secundário: #A09AB3.
- Bordas: #292536.
- Item de navegação ativo: #281943.

Preserve o logotipo filiauto. com símbolo de raio branco dentro de um quadrado roxo arredondado.

Utilize:

- Inter ou tipografia equivalente.
- Ícones SVG consistentes.
- Cards modernos.
- Bordas discretas.
- Espaçamento confortável.
- Animações moderadas.
- Transições suaves entre páginas.
- Animações de entrada de cards.
- Feedback visual de carregamento.
- Estados vazios explicativos.

Remova o seletor de tema claro e os componentes exclusivamente relacionados a esse tema, quando não houver dependências necessárias.

Preserve acessibilidade, contraste e prefers-reduced-motion.

Não utilize efeitos neon exagerados, visual gamer ou excesso de elementos decorativos.

A experiência deverá ser igualmente boa no computador e no celular.

Utilize a referência visual anteriormente aprovada pelo proprietário.

## 5. NAVEGAÇÃO DEFINITIVA

O painel operacional deverá possuir exatamente estas sete páginas principais:

1. Início.
2. Meus grupos.
3. Garimpo.
4. Ofertas.
5. Criar arte.
6. Resultados.
7. Configurações.

Na parte inferior da sidebar:

- Minha conta.
- Plano atual.
- Gerenciar assinatura.
- Suporte.
- Sair.

Não adicione módulos extras à navegação.

No computador, utilize sidebar fixa e recolhível.

No celular, utilize navegação adaptada, sem comprometer a área útil.

O painel administrativo global deverá permanecer separado.

## 6. LANDING PAGE

Reformule, quando necessário, a landing page para refletir o novo escopo.

Quero uma página premium, animada e moderna, mostrando visualmente o funcionamento do Filiauto.

Título de referência:

"Automatize seu grupo de ofertas."

Subtítulo de referência:

"Encontre produtos da Shopee, prepare ofertas com seus links de afiliado e automatize sua operação em uma única plataforma."

Demonstre visualmente:

Produto da Shopee → Mensagem promocional → Grupo de WhatsApp → Oportunidade de comissão.

Inclua:

- Hero visualmente atrativo.
- Demonstração animada do funcionamento.
- Prévia do painel.
- Garimpo de produtos.
- Automação de grupos.
- Criação de artes.
- Resultados.
- Comparação entre Gratuito e Pro.
- FAQ objetiva.
- Botões para criar conta e entrar.
- Contato e informações legais.

Não transforme a landing page em uma documentação técnica.

Não invente usuários, vendas, depoimentos ou comissões.

Demonstrações fictícias devem estar identificadas.

Não anuncie integrações bloqueadas como capacidades comprovadas.

## 7. CADASTRO E AUTENTICAÇÃO

Disponibilize duas formas de cadastro e login:

- Nome, e-mail e senha.
- Conta Google.

Reaproveite Firebase Auth e a infraestrutura de identidade existente.

O login Google deverá utilizar integração oficial.

Caso alguma configuração OAuth externa ainda esteja pendente, identifique isso claramente e não simule autenticação real.

Preserve:

- Verificação de e-mail.
- Recuperação de senha.
- Sessões seguras.
- Proteções contra abuso.
- Isolamento multicliente.
- Aceite dos termos aplicáveis.
- MFA administrativo.

Não exija pagamento para criar uma conta gratuita.

## 8. PLANOS COMERCIAIS

Substitua o catálogo comercial atual por somente dois planos para novas contratações.

### GRATUITO

- Acesso gratuito permanente, não limitado a um período de teste.
- Um grupo.
- Uma conexão WhatsApp.
- Criação manual de ofertas.
- Geração automática de mensagens.
- Envio iniciado manualmente pelos canais autorizados.
- Garimpo manual limitado.
- Quantidade mensal limitada de artes.
- Histórico de ofertas.
- Relatórios básicos.

Garimpo manual continua exigindo credenciais Shopee autorizadas.

O usuário poderá pesquisar e preparar produtos, mas não ativar uma rotina contínua de garimpo e publicação automática.

### FILIAUTO PRO

Preço mensal provisório de R$ 29,90.

Disponibilizar assinatura mensal e anual.

Teste gratuito do Pro de três dias.

Funcionalidades:

- Múltiplos grupos.
- Múltiplas conexões WhatsApp.
- Garimpo automático.
- Publicações automáticas por canais elegíveis.
- Mais ofertas.
- Mais gerações de artes.
- Personalização de mensagens por grupo.
- Resultados completos dentro do escopo simplificado.

### REGRAS FINANCEIRAS

Os preços e limites deverão ser configuráveis pelo administrador.

Não definir preço anual definitivo sem decisão do proprietário.

Não inventar limites numéricos finais de grupos, conexões, artes, ofertas e consultas.

Utilize configurações explicitamente demonstrativas quando necessárias aos testes locais e identifique-as como tal.

A disponibilidade do bot privado por plano também permanece pendente de decisão.

Arquive os planos anteriores para novas contratações sem excluir histórico, assinaturas, direitos adquiridos ou snapshots.

Ao terminar o trial Pro, preserve dados do cliente e permita continuar no Gratuito, respeitando os limites aplicáveis.

Não permita que automações exclusivas do Pro continuem sendo executadas sem acesso válido.

Não realize cobranças reais.

Preserve o sistema financeiro sandbox existente.

## 9. ONBOARDING DE TRÊS ETAPAS

Após cadastro e confirmação de identidade, disponibilize somente três etapas de configuração inicial.

### Etapa 1 — WhatsApp

- Conectar uma conta por modalidade autorizada.
- Mostrar situação da conexão.

### Etapa 2 — Shopee

- Informar App ID.
- Informar App Secret.
- Testar conexão.
- Possibilidade de continuar no modo manual sem API.

### Etapa 3 — Primeiro grupo

- Selecionar grupo elegível.
- Escolher nicho.
- Configurar preferências básicas.

Permita pular configurações que não sejam necessárias à funcionalidade desejada.

Não bloqueie a criação manual de ofertas ou artes apenas porque o WhatsApp ou a Shopee ainda não foram conectados.

Não exija cadastro de entidades técnicas intermediárias.

## 10. INÍCIO — DASHBOARD

O dashboard deverá ser simples e visualmente semelhante à referência aprovada.

Indicadores principais:

- Comissões.
- Vendas.
- Ofertas enviadas.
- Ofertas na fila.

Exiba também:

- Lista das automações.
- Botão para ativar ou pausar cada automação.
- Status das conexões WhatsApp e Shopee.

Preserve atalhos rápidos quando forem úteis, sem transformar o dashboard em uma central cheia de opções.

Não utilize indicadores de infraestrutura como principais informações para afiliados.

Não invente valores.

Diferencie claramente:

- Comissão estimada.
- Comissão confirmada.
- Valores efetivamente recebidos, quando comprovados.
- Publicações simuladas.
- Publicações reais.

Ausência de dados não deverá ser apresentada como resultado confirmado de zero.

## 11. WHATSAPP — EXPERIÊNCIA DE CONEXÃO

O cliente deverá conseguir configurar e gerenciar o WhatsApp pela interface.

A experiência desejada é semelhante à simplicidade de conectar o WhatsApp Web.

Disponibilize, quando oficialmente suportados e autorizados:

- QR Code real.
- Link ou fluxo oficial de autorização.

Analise a implementação existente no Achadinhos JR e os contratos oficiais aplicáveis.

Não presuma que uma sessão do WhatsApp Web autoriza automação comercial em qualquer grupo.

Não implemente QR Code falso, conexão fictícia ou técnicas para contornar restrições.

A configuração deverá permitir:

- Conectar.
- Desconectar.
- Reconectar, quando suportado.
- Consultar status.
- Identificar o número conectado.
- Listar grupos elegíveis.
- Selecionar grupos da lista.

O Gratuito possui uma conexão WhatsApp.

O Pro permite múltiplas conexões, com limite configurável.

Cada cliente deverá possuir sessões independentes e protegidas.

Não compartilhe sessões ou destinos entre tenants.

A automação real de grupos convencionais continua sendo requisito comercial central.

O proprietário ainda não decidiu como proceder comercialmente caso essa capacidade não possa ser homologada.

Portanto:

- Não elimine esse requisito.
- Não decida unilateralmente substituir grupos por outro canal.
- Não apresente compartilhamento manual como automação.
- Preserve os bloqueios atuais enquanto não houver autorização e homologação.
- Registre as capacidades realmente disponíveis e as decisões pendentes.

## 12. MEUS GRUPOS

Esta será uma das principais áreas do sistema.

Ao acessar a página, o cliente deverá visualizar os grupos cadastrados em cards ou lista.

Cada grupo mostra:

- Nome.
- Nicho.
- Número WhatsApp associado.
- Situação da conexão.
- Automação ativa ou pausada.
- Próxima publicação, quando disponível.
- Botão para configurar.

O cadastro de grupo deverá ocorrer selecionando um grupo da lista de destinos elegíveis retornados pela conexão autorizada.

Não invente grupos vinculados à conta do cliente.

### CONFIGURAÇÃO DO GRUPO

Reúna em uma única página:

- Nicho.
- Horário inicial.
- Horário final.
- Intervalo entre publicações.
- Limite diário.
- Comissão mínima.
- Faixa de preço.
- Modelo de mensagem.
- Imagem junto da mensagem.
- Aprovação prévia.
- Ativação ou pausa.

O padrão de publicação deverá ser somente texto com link de afiliado.

A imagem será opcional.

A automação deverá publicar sem aprovação individual após a configuração válida das regras e a homologação do canal.

Permita habilitar aprovação prévia individual como opção.

No Gratuito, utilize o modelo padrão de mensagem.

No Pro, permita personalização por grupo.

Reutilize internamente os modelos de destino, perfil de garimpo, nicho e automação existentes.

Não obrigue o usuário a criar ou configurar essas entidades separadamente.

A gravação deve ser consistente e protegida contra estados parciais, conflitos e duplicação.

## 13. INTEGRAÇÃO SHOPEE

A configuração deverá possuir somente os campos e ações necessários:

- App ID.
- App Secret.
- Salvar.
- Testar conexão.
- Status.

App Secret não corresponde à senha pessoal da conta Shopee.

Utilize exclusivamente credenciais próprias e autorizadas do cliente.

### COM API

Possibilitar, conforme contrato oficial disponível:

- Consulta de produtos.
- Garimpo por nicho.
- Consulta de promoções.
- Informações de preço.
- Fotografias.
- Comissões.
- Vendas.
- Descontos confirmados.
- Links de afiliado.

### SEM API

Permitir que o cliente utilize seus próprios links de afiliado para preparar ofertas manualmente.

Dados do produto podem ser carregados de fontes autorizadas quando disponíveis.

Quando não for possível obter os dados, permitir preenchimento manual ou salvar como pendente.

Não invente resultados nem dependa de scraping incompatível com os fornecedores.

Preserve criptografia, segregação e tratamento seguro das credenciais.

Não mostre novamente App Secret salvo nem o registre em logs.

## 14. GARIMPO INTELIGENTE

O garimpo deve ser uma interface simples para encontrar produtos da Shopee.

As duas formas principais de pesquisa são:

- Por nicho.
- Por promoções efetivamente disponíveis através da API.

No Gratuito, permitir pesquisa manual com limite configurável.

No Pro, permitir pesquisa manual e automática.

### CARDS DE PRODUTOS

Exiba prioritariamente:

- Fotografia do produto.
- Nome.
- Preço.
- Desconto confirmado.

Não sobrecarregue os cards com informações.

O backend poderá utilizar dados adicionais necessários à classificação, mesmo que não apareçam como indicadores principais do card.

Ações:

- Criar oferta.
- Adicionar à fila de um grupo elegível.
- Criar arte.

Utilize filtros simples e relacionados à operação.

Não obrigue o cliente a cadastrar um perfil independente para pesquisar.

### SELEÇÃO AUTOMÁTICA

Priorize equilíbrio entre:

- Relevância para o nicho.
- Comissão.
- Quantidade de vendas.

Não selecione produtos exclusivamente pela maior comissão.

Não invente probabilidades de conversão.

Respeite as regras do grupo.

### REPETIÇÃO DE PRODUTOS

Um produto somente poderá ser divulgado novamente no mesmo grupo quando existir alteração relevante e comprovada no preço.

Não utilize repetição automática baseada exclusivamente no número de dias decorridos.

Compare com o preço verificado na última divulgação correspondente.

O limite que define alteração relevante deverá ser configurável, pois o proprietário ainda não definiu o percentual ou valor.

Não invente esse limite como decisão comercial definitiva.

Preserve histórico e deduplicação por produto e grupo.

## 15. OFERTAS MANUAIS

A criação manual deverá funcionar tanto com um link quanto com vários links simultaneamente.

Fluxo:

1. Colar links de afiliado.
2. Identificar os produtos.
3. Obter os dados comerciais disponíveis.
4. Gerar automaticamente as mensagens.
5. Permitir edição.
6. Selecionar grupos.
7. Revisar.
8. Distribuir pelos canais autorizados.

Caso a leitura falhe, ofereça duas opções:

- Informar manualmente os dados do produto.
- Salvar a oferta como pendente para completar posteriormente.

Cada link de um lote deverá possuir tratamento e status próprios.

A falha de um produto não deverá impedir o processamento dos outros.

Não altere nem substitua links de afiliado informados manualmente.

Utilize um modelo de mensagem semelhante ao Achadinhos JR.

Exemplo ilustrativo:

🔥 OFERTA IMPERDÍVEL!

Nome do produto

De: preço anterior, quando confirmado
Por: preço atual

🛒 Confira a oferta:
Link de afiliado

⚠️ Preços e disponibilidade sujeitos a alterações.

Inclua identificação publicitária ou de afiliado quando aplicável.

Não invente preço anterior, desconto, cupom ou disponibilidade.

O fluxo padrão deve resultar em texto com link.

## 16. FILA DE OFERTAS

A página Ofertas deverá reunir:

- Nova oferta.
- Fila.
- Pendências.
- Histórico.

Não crie uma página independente de calendário.

A fila deverá possuir as seguintes ações:

- Enviar próxima oferta.
- Enviar uma quantidade específica.
- Enviar todas as ofertas elegíveis.
- Pausar fila.
- Reordenar ofertas.
- Editar mensagem pendente.
- Excluir oferta pendente.
- Programar horário.

Enviar todas não significa disparar todas simultaneamente.

Respeite:

- Limites de cada grupo.
- Intervalos.
- Horários.
- Consentimento e autorização.
- Situação da conexão.
- Limites do plano.
- Deduplicação.
- Pausa.
- Resultados incertos e idempotência.

O envio manual corresponde à ação iniciada pelo operador, não à publicação automática.

Não permita distribuição real por transportes não homologados.

A interface deve mostrar motivos claros quando uma publicação estiver bloqueada.

## 17. AUTOMAÇÃO COMPLETA

A automação será o principal diferencial do Filiauto Pro.

Depois que o cliente configurar seu grupo, a rotina deverá:

1. Procurar produtos compatíveis com o nicho.
2. Consultar promoções disponíveis.
3. Aplicar regras comerciais.
4. Classificar oportunidades.
5. Verificar preço e informações relevantes.
6. Comparar com o histórico de divulgações.
7. Preparar texto.
8. Preservar o link de afiliado.
9. Adicionar à fila.
10. Publicar pelos canais autorizados no horário correto.
11. Registrar o resultado.

A aprovação individual deverá ser desativada por padrão no fluxo automático, podendo ser ativada na configuração do grupo.

A ativação exige que o operador confirme a automação e possua acesso válido aos recursos utilizados.

Não permita que uma automação execute quando:

- Estiver pausada.
- A assinatura não permitir.
- O canal estiver inelegível.
- A credencial estiver inválida.
- O grupo estiver desautorizado.
- Os limites estiverem esgotados.

Reaproveite os mecanismos existentes de worker, leases, fencing, filas, agendamento e segurança.

Não introduza um construtor visual de automações complexo.

Não exponha o funcionamento interno ao cliente.

## 18. GERAÇÃO DE TEXTO E INTELIGÊNCIA ARTIFICIAL

O sistema deverá gerar mensagens automaticamente sem depender obrigatoriamente de IA.

Utilize um modelo de mensagem determinístico como base.

O cliente poderá configurar sua própria chave de IA, utilizando provedores suportados.

A IA será opcional e utilizada principalmente para criar chamadas promocionais variadas.

A IA não poderá inventar ou alterar:

- Preço.
- Desconto.
- Cupom.
- Comissão.
- Nome do produto.
- Link de afiliado.
- Características não confirmadas.

A interface básica não deverá exigir configuração de prompts, temperatura, tokens ou parâmetros técnicos complexos.

Preserve tratamento de falhas, limites e fallback sem IA.

## 19. CRIAR ARTE

Esta será uma ferramenta complementar simples.

Quero exclusivamente um modelo visual muito bonito e profissional.

Não quero cinco modelos, dezenas de opções ou editor avançado.

Fluxo:

1. Colar link.
2. Obter ou preencher dados do produto.
3. Selecionar a apresentação disponível do modelo.
4. Escolher formato.
5. Gerar arte.
6. Visualizar.
7. Baixar.
8. Copiar link de afiliado.

Como haverá somente um estilo de arte, não crie um seletor complexo ou uma grande biblioteca.

### FORMATOS OBRIGATÓRIOS

- Stories e Status: 1080 × 1920.
- Feed quadrado: 1080 × 1080.
- Feed vertical: 1080 × 1350.

O mesmo conceito visual deverá ser adaptado corretamente para cada resolução.

Não apenas estique a mesma imagem.

### ELEMENTOS DA ARTE

- Fotografia do produto.
- Nome do produto.
- Preço atual.
- Desconto, quando confirmado.
- Indicação visual para acessar o link.

Utilize identidade padrão profissional, com personalização opcional.

Mantenha somente ajustes de identidade visual realmente necessários.

Não presuma que todos os elementos adicionais dos modelos antigos precisam continuar.

### QUALIDADE VISUAL

A fotografia deve estar integrada à composição.

Evite aparência de uma imagem retangular simplesmente colada sobre o fundo.

Preserve:

- Fidelidade ao produto.
- Legibilidade.
- Hierarquia visual.
- Resolução.
- Contraste.
- Proporções.
- Identidade do cliente, quando configurada.

Reutilize o compositor existente.

Não apresente links escritos dentro de imagens PNG como clicáveis.

Disponibilize o link separadamente para publicação.

Descontinue os modelos antigos da nova experiência, preservando artes e referências históricas.

## 20. BOT PRIVADO NO WHATSAPP

Mantenha a proposta original do atendimento privado do Achadinhos JR.

Um operador autorizado poderá enviar um link de afiliado pelo WhatsApp.

O bot apresenta duas opções:

1 — Criar oferta.
2 — Criar arte.

Caso escolha criar oferta:

- Identificar o produto.
- Preparar mensagem.
- Retornar o texto com link de afiliado.

Caso escolha criar arte:

- Identificar o produto.
- Gerar a arte.
- Retornar a imagem e o link correspondente, quando suportado pelo canal autorizado.

Não crie CRM, funil de atendimento, campanhas privadas ou sistema complexo de conversas.

Preserve whitelist de operadores autorizados.

Mensagens de contatos não autorizados não devem iniciar processamento ou receber respostas do bot.

A criação privada de uma oferta não deverá iniciar distribuição em grupos sem autorização e fluxo apropriados.

A disponibilidade desse recurso no Gratuito ou no Pro ainda não foi definida.

Preserve o controle configurável por plano sem inventar a divisão comercial definitiva.

Somente habilite o atendimento real após homologação do canal.

## 21. RESULTADOS

Mantenha apenas uma área simples de resultados.

Informações principais:

- Vendas.
- Comissões.
- Produtos mais vendidos.

O plano gratuito deverá possuir resultados básicos.

O Pro deverá oferecer informações mais completas dentro dessas mesmas áreas, sem transformar a página em um sistema contábil.

Utilize filtros de período quando forem úteis.

Não desenvolver:

- Relatórios financeiros empresariais.
- Dashboards técnicos.
- Previsões fictícias de rendimento.
- Análises excessivamente detalhadas.
- Indicadores sem relação com a operação de afiliados.

Importação CSV não foi definida como funcionalidade indispensável nem autorizada para exclusão definitiva.

Preserve sua capacidade existente quando necessária para alimentar resultados, podendo simplificar seu acesso.

Classifique-a como recurso secundário.

Não atribua vendas a um grupo sem evidência suficiente.

Diferencie dados importados, estimativas e resultados confirmados.

## 22. CONFIGURAÇÕES

Centralize as configurações em uma única página.

Organize em cards ou seções simples:

### WhatsApp

Conectar, desconectar, números, status e operadores autorizados do bot privado.

### Shopee

App ID, App Secret e status da integração.

### Inteligência artificial

Chave própria opcional e provedor suportado.

### Minha marca

Personalização opcional da identidade utilizada nas artes.

### Mensagens

Modelo padrão e personalização conforme plano.

### Segurança

Senha, sessões e demais controles necessários.

Não coloque equipe, chamados, migração ou infraestrutura na experiência operacional básica.

Nenhuma configuração rotineira deverá exigir acesso ao terminal.

## 23. SUPORTE

Remova a central complexa de chamados da experiência do cliente.

Utilize um botão de contato pelo WhatsApp.

O número deverá ser configurado pelo administrador.

Não invente número de suporte.

Preserve os dados históricos de chamados existentes.

Não remova mensagens de erro, explicações essenciais ou mecanismos internos de diagnóstico.

## 24. FUNCIONALIDADES A REMOVER

Retire da experiência normal do Filiauto:

- Calendário independente.
- Gerenciamento de equipe.
- Central de chamados.
- Central de notificações.
- Editor avançado de artes.
- Relatórios avançados.
- Tema claro.
- Biblioteca de cinco modelos de arte.
- Onboarding de dez etapas.
- Três planos pagos.
- Telas técnicas redundantes.
- Configuração separada de entidades necessárias a uma única automação.

Faça uma revisão de dependências antes de remover componentes e rotas.

Não mantenha código morto apenas porque já foi desenvolvido.

Remova componentes, rotas, estilos e dependências exclusivamente associados às funcionalidades descontinuadas, quando isso for comprovadamente seguro.

Não apague dados existentes.

Preserve mecanismos internos que continuem necessários para:

- Segurança.
- Controle de acesso.
- Isolamento.
- Auditoria.
- Integridade financeira.
- Automação.
- Histórico.
- Fila.
- Recuperação.
- Compatibilidade com registros anteriores.

Não confunda simplificação visual com enfraquecimento técnico.

## 25. PAINEL ADMINISTRATIVO GLOBAL

O administrador deverá utilizar uma interface independente.

Preserve o proprietário global já ativado.

Não repita o bootstrap.

Não redefina a identidade ou o MFA existentes.

O painel deverá permitir:

- Visualizar clientes cadastrados.
- Consultar assinaturas.
- Editar preços.
- Configurar planos.
- Alterar limites individuais.
- Criar e gerenciar cupons.
- Suspender clientes.
- Reativar clientes.
- Conceder acesso gratuito.
- Consultar consumo de recursos.
- Consultar status das conexões.
- Consultar receita da plataforma.
- Consultar saúde do servidor.

Permita configurar comercialmente o Gratuito e o Pro sem alterar código.

Não exponha segredos, mensagens privadas, sessões ou credenciais dos clientes.

Diferencie receita simulada de receita real.

Não misture administração global com a operação cotidiana do afiliado.

## 26. DESEMPENHO E INFRAESTRUTURA

O Filiauto deverá continuar adequado a uma infraestrutura econômica.

Reaproveite a arquitetura existente.

Evite:

- Dependências desnecessárias.
- Serviços adicionais sem justificativa.
- Processos repetidos por cliente.
- Consumo excessivo de memória.
- Consultas redundantes.
- Carregamento desnecessário de páginas.
- Processamento de arte fora da fila quando isso prejudicar a operação.

Utilize carregamento sob demanda e cache apropriado.

Não comprometa a segregação entre clientes.

Não declare capacidade para determinado número de clientes ou VPS sem medição.

Preserve Docker, volumes, banco e configurações existentes.

Não contrate infraestrutura.

## 27. DECISÕES AINDA PENDENTES

O proprietário não respondeu:

- Como proceder comercialmente caso a automação autorizada de grupos convencionais não seja viável.
- Quais comportamentos específicos do Achadinhos JR devem ser reproduzidos literalmente.
- Quais outras funcionalidades ou alterações adicionais deseja.

Também permanecem sem definição:

- Preço anual definitivo.
- Limites numéricos finais do Gratuito e Pro.
- Disponibilidade do bot privado por plano.
- Critério quantitativo de alteração relevante no preço.

Não transforme essas lacunas em decisões definitivas.

Mantenha-as documentadas e configuráveis quando possível.

Não interrompa as demais tarefas independentes dessas decisões.

## 28. ORDEM DE IMPLEMENTAÇÃO

Execute em sequência:

### Etapa A — Limpeza e fundação

- Inventariar funcionalidades atuais.
- Identificar dependências.
- Definir o que manter, integrar, remover ou arquivar.
- Consolidar identidade visual escura.
- Implementar a navegação de sete páginas.

### Etapa B — Cadastro e planos

- Gratuito permanente.
- Pro mensal e anual.
- Preço mensal demonstrativo de R$ 29,90.
- Trial de três dias.
- Cadastro por e-mail e Google conforme configuração autorizada.
- Onboarding de três etapas.

### Etapa C — Painel e grupos

- Dashboard simplificado.
- Configuração unificada de grupos.
- Controles de automação.
- Configurações centralizadas.

### Etapa D — Operação principal

- Garimpo simplificado.
- Ofertas individuais e em lote.
- Geração de mensagens.
- Fila.
- Automação.
- Repetição condicionada à alteração relevante de preço.
- Limites por plano.

### Etapa E — Funcionalidades complementares

- Modelo único de arte.
- Três formatos.
- Bot privado.
- Resultados simplificados.
- Suporte pelo WhatsApp.

### Etapa F — Administração e landing

- Administração compatível com os dois planos.
- Controles administrativos requeridos.
- Landing premium e animada.
- Demonstração coerente com o novo produto.

### Etapa G — Integração final

- Corrigir referências obsoletas.
- Verificar navegação.
- Verificar persistência.
- Verificar desktop e mobile.
- Verificar limites de planos.
- Verificar isolamento e segurança.
- Verificar fluxos centrais.
- Documentar bloqueios reais.

Não refaça tarefas já concluídas corretamente.

## 29. CRITÉRIOS DE ACEITAÇÃO

### Jornada gratuita

O cliente deve conseguir:

- Criar conta.
- Acessar o plano gratuito sem pagar.
- Configurar uma conexão elegível.
- Selecionar um grupo.
- Colar links.
- Gerar mensagens.
- Utilizar garimpo manual dentro dos limites.
- Criar artes dentro dos limites.
- Consultar histórico e resultados básicos.

O backend deverá bloquear recursos exclusivos do Pro.

### Jornada Pro

O cliente deve conseguir:

- Contratar ou iniciar o trial em sandbox.
- Configurar múltiplas conexões conforme os limites.
- Cadastrar grupos.
- Personalizar mensagens.
- Configurar garimpo automático.
- Configurar frequência e horários.
- Ativar ou pausar automações.
- Acompanhar a fila.
- Consultar resultados.
- Criar artes.

Enquanto canais externos não estiverem homologados, valide o fluxo em ambiente de testes sem afirmar publicação real.

### Jornada de arte

Colar link, selecionar formato, gerar, baixar e copiar link.

Sem editor complexo.

### Jornada administrativa

O administrador deverá conseguir gerenciar clientes, planos, limites, cupons, assinaturas e status sem interferir nas credenciais privadas.

## 30. METODOLOGIA DE DESENVOLVIMENTO

Priorize implementação prática.

- Não gere screenshots.
- Não gere galerias.
- Não utilize subagentes desnecessariamente.
- Não produza relatórios extensos.
- Não execute testes repetitivos.
- Não faça rebuild sem necessidade.
- Não releia documentos históricos irrelevantes.
- Não refaça componentes que já atendem à especificação.

Execute testes direcionados aos componentes alterados.

Realize uma regressão proporcional ao impacto das remoções e mudanças financeiras, de autenticação, segurança e automação.

Não sacrifique segurança para economizar tempo.

Não declare testes aprovados sem execução.

Não realize despesas, cobranças, publicações externas ou envios reais sem autorização específica.

Não altere o Achadinhos JR.

Não ative produção.

## 31. CONTINUIDADE DO PROJETO

Salve integralmente este documento em:

docs/ESPECIFICACAO_DEFINITIVA_FILIAUTO.md

Atualize:

- AGENTS.md.
- VISAO_PRODUTO_FILIAUTO.md.
- REFERENCIA_VISUAL_FILIAUTO.md.
- CHECKPOINT_FILIAUTO.md.
- PROGRESSO_FILIAUTO.md.
- PENDENCIAS_FILIAUTO.md.
- TESTES_FILIAUTO.md.

Identifique documentos anteriores incompatíveis como históricos ou superados.

Não deixe orientações contraditórias como requisitos ativos.

Atualize o checkpoint ao concluir cada etapa significativa para permitir continuidade em outra sessão do Codex.

## 32. ENTREGA FINAL

Ao terminar, deixe o Filiauto disponível no ambiente local existente.

Entregue um resumo objetivo contendo:

- Funcionalidades mantidas.
- Funcionalidades removidas.
- Funcionalidades simplificadas.
- Alterações nos planos.
- Estado das integrações.
- Testes realizados.
- Decisões pendentes.
- Próxima tarefa necessária.

O resultado precisa ser uma plataforma simples, profissional e objetiva.

O cliente não deverá sentir que está configurando um sistema empresarial.

Ele deverá sentir que está utilizando um bot de ofertas extremamente completo, mas fácil de operar.

A essência do Filiauto é:

Conectar. Configurar. Automatizar. Divulgar.

A criação de artes e o acompanhamento de resultados complementam essa operação.

Esta é a especificação definitiva do produto.

Não entregue apenas planejamento.

Comece a implementação agora.