# Cobertura das automações e evidências do SmartFlow

## Reposição

A cobertura é calculada separadamente para cada grupo, a partir da fila automática persistida. Uma tarefa conta quando está disponível antes do vencimento e tem mensagem, fotografia, preço e URL no snapshot de produto Shopee. Tarefas com tentativa de envio registrada ficam fora da conta. A previsão considera a janela local e o intervalo desde o último aceite. O despacho revalida as regras, a fotografia e o acesso no momento do envio.

Cada oferta pronta representa um intervalo de publicação em minutos de cobertura. Com intervalo de 10 minutos e sem histórico de reposição, a meta parte de 120 minutos, com atenção em 60 e estado crítico em 30. Grupos com frequência diferente têm cobertura própria. O tempo observado até uma rodada repor produtos ajusta a referência de atenção e a meta dentro da capacidade técnica existente. A quantidade-alvo é limitada pelo horizonte das tarefas. A cobertura é estimativa de estoque ao ritmo do grupo.

O agendador persiste o cursor, a média de reposição e o controle de execução. Quando a cobertura cai até o nível de atenção, ele abre um novo ciclo de reposição. Enquanto restam páginas ou candidatos que possam abastecer a fila, as passagens podem continuar a partir do cursor. Ao completar a varredura, o worker mantém a espera definida pelo resultado. Pesquisa e publicação continuam em ciclos e threads separados. A pausa do grupo, as cotas definidas, o rate limit da Shopee e a janela de envio permanecem válidos.

## Catálogo Shopee

O adaptador usa a operação GraphQL `productOfferV2` por POST no domínio oficial de Afiliados Brasil e assina o corpo com SHA-256. O código 10000 é registrado como erro GraphQL do catálogo. Se a resposta o descrever explicitamente como erro interno em um dos rótulos reconhecidos, o sistema guarda só a categoria `system_error`. Sem essa informação, mantém o código e a causa indeterminada. Uma consulta rejeitada faz o cursor avançar para outro termo elegível. Uma varredura encerrada com 10000 e sem consulta bem-sucedida amplia a espera de 30 segundos até o teto de 10 minutos. HTTP 429 e GraphQL 10030 mantêm a espera indicada pelo fornecedor.

## SmartFlow e IA

O SmartFlow mostra ofertas prontas, cobertura, última tentativa de reposição, próxima pesquisa, previsão de publicação e capacidade local de consulta. Separe a contagem da rodada das ofertas atualmente preparadas. Os horários e o número de consultas disponíveis podem mudar entre a leitura e a próxima operação.

`ai_requested` aparece quando a integração tenta chamar o modelo. `scout_ai` registra o resultado da avaliação de nichos e `message_ai` registra a origem do texto realmente usado na tarefa. A interface distingue aplicação, cache, fallback e motor nativo. Provedor, modelo, tokens informados, latência e código HTTP aparecem quando a integração os obteve. A correlação usa o grupo, a rodada, a oferta e o ID da tarefa. Prompts, respostas brutas, credenciais e links de afiliado ficam fora desses eventos.

As duas opções de IA continuam independentes e a configuração é lida da operação durante a preparação. **Testar com minha IA** exige confirmação e usa o mesmo orçamento salvo. Ausência de candidatos que precisem de IA no modo econômico é registrada separadamente de falha do provedor.

## Interface

`premium.css` centraliza superfícies, tipografia, bordas, foco, botões e iluminação. O componente `PageHeading` é compartilhado entre a página de IA e o painel. Em telas pequenas, ícone e título mantêm prioridade de leitura. Estúdio, onboarding, conta, administração e landing mantêm suas estruturas e usam os mesmos tokens onde se aplicam. Os efeitos usam CSS e respeitam a preferência por movimento reduzido.
