# Catálogo e cotas de IA

Referências verificadas em 27/11/2026. Uma conta autenticada precisa listar o modelo para ele participar da análise. O catálogo informa disponibilidade na consulta. Uma avaliação autorizada verifica a saída estruturada em casos fictícios. A qualidade em português, a latência e a estabilidade ficam sem classificação quando faltam medições.

| Provedor | Fonte oficial | Uso no Filiauto |
| --- | --- | --- |
| Groq | [Modelos](https://console.groq.com/docs/models), [cotas](https://console.groq.com/docs/rate-limits), [saída estruturada](https://console.groq.com/docs/structured-outputs) | Catálogo autenticado e referência datada para `openai/gpt-oss-20b`, `openai/gpt-oss-120b` e `qwen/qwen3.8-27b`. Os cabeçalhos informam requisições por dia e tokens por minuto. O plano comercial da chave permanece desconhecido. |
| Google Gemini | [Modelos](https://ai.google.dev/api/models), [preços](https://ai.google.dev/gemini-api/docs/pricing) | Catálogo paginado com limites de entrada e saída quando publicados. A tarifa de texto documentada para `gemini-3.5-flash-lite` serve como referência paga. Elegibilidade à cota gratuita da chave continua desconhecida. |
| OpenAI | [Modelos e preços](https://developers.openai.com/api/docs/pricing), [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini) | Descoberta autenticada e contrato estruturado pelo adaptador Responses. Há referência para `gpt-4.1-mini`. |
| Anthropic | [Catálogo](https://platform.claude.com/docs/en/api/typescript/models/list), [preços](https://platform.claude.com/docs/en/about-claude/pricing) | Descoberta paginada e contrato estruturado. A ativação automática paga espera tarifa verificável no catálogo do Filiauto. |
| DeepSeek | [Catálogo](https://api-docs.deepseek.com/api/list-models/) | Descoberta autenticada e adaptador JSON. A tarifa automática fica desconhecida sem fonte compatível na versão instalada. |
| Mistral | [Preços](https://docs.mistral.ai/inference/pricing) | Catálogo autenticado e adaptador JSON. Identificadores e variantes são validados antes de incluir tarifas no registro versionado. |
| OpenRouter | [Catálogo da conta](https://openrouter.ai/docs/api/api-reference/models/list-models-filtered-by-user-provider-preferences-privacy-settings-and-guardrails), [variantes gratuitas](https://openrouter.ai/collections/free-models/), [roteamento](https://openrouter.ai/docs/guides/routing/provider-selection) | Usa as variantes e os parâmetros suportados que o catálogo retorna. `:free` usa teto zero no roteamento. A referência inicial é de 50 chamadas/dia, com possíveis limites maiores conforme a conta. |
| xAI | [Catálogo e unidade de tarifas](https://docs.x.ai/developers/rest-api-reference/inference/models), [saída estruturada](https://docs.x.ai/developers/model-capabilities/text/structured-outputs) | Adaptador Responses com descoberta autenticada e tarifas retornadas para texto. `grok-4.7` é referência documentada de saída estruturada. |
| Ollama | [Modelos instalados](https://docs.ollama.com/api/tags), [saída estruturada](https://docs.ollama.com/capabilities/structured-outputs) | Configuração local administrada. A lista resulta dos modelos instalados e exclui IDs de nuvem. Consumo de hardware depende do modelo e da máquina. |

## Alternativas pesquisadas

Os serviços abaixo continuam candidatos a integração direta. Cada um exige validação do contrato, da autenticação e da cobrança antes de entrar na recomendação. O adaptador HTTPS compatível é configurado pelo administrador e só usa o contrato JSON existente.

| Provedor | Fonte oficial | Ponto a validar |
| --- | --- | --- |
| Cerebras | [Inferência e limites](https://inference-docs.cerebras.ai/) | Acesso do projeto, tier e disponibilidade dos modelos. |
| Together AI | [Catálogo serverless](https://docs.together.ai/docs/serverless/models) | Capacidade de saída estruturada por versão e tarifa serverless. |
| Fireworks AI | [Modelos de texto](https://docs.fireworks.ai/guides/querying-text-models) | Modelo serverless ou deployment dedicado e preço da rota. |
| Cohere | [Modelos](https://docs.cohere.com/docs/models) | Contrato e cotas de Command ou Aya para texto em português. |
| Hugging Face | [Cobrança de Inference Providers](https://huggingface.co/docs/inference-providers/pricing) | Roteamento, saldo e preço do provedor escolhido. |
| Cloudflare Workers AI | [Preços e medição](https://developers.cloudflare.com/workers-ai/platform/pricing/) | Autenticação da conta e limites na unidade de cobrança do provedor. |

## Atualização e uso

- **Testar IA** atualiza o catálogo com a chave selecionada. **Analisar minha operação** reaproveita a consulta por até seis horas e lê grupos, janelas, fusos e histórico. Abrir a tela usa apenas os metadados em cache. Modelos retirados deixam de aparecer após a próxima atualização bem-sucedida.
- A previsão separa horários de publicação e uso da IA. Ela lê dias completos dos últimos 30 dias e calcula mínimo, média e pico observados para as tarefas ativadas. Sem dados por tarefa, informa que faltam observações. O armazenamento agrega consumo por modelo e tarefa e conserva o detalhe da última chamada por dia. O indicador de custo é uma estimativa. O saldo do fornecedor e o uso feito fora do Filiauto continuam desconhecidos.
- A recomendação compara opções que a conta listou, com formato documentado ou avaliado, e filtra pelo teto autorizado. Respostas válidas, custo e velocidade observada ajudam a ordenar as opções. Os casos do Filiauto verificam nicho, repetição e falta de evidência comercial. A prévia verifica o texto seguro em português com um produto fictício.
- A opção padrão usa teto de US$ 0. O Filiauto restringe a combinação gratuita no OpenRouter e pode usar Ollama local. Uma conta Groq ou Gemini pode ter cota gratuita, mas o catálogo atual não comprova o tier dessa chave. Para autorizar uma rota tarifada, o proprietário precisa definir um teto positivo. A renovação dos contadores locais usa UTC. HTTP 429 aciona espera do fornecedor e fallback nativo.
