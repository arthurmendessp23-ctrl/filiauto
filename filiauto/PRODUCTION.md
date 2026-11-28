# F6 — preparação de produção e piloto

Esta é uma configuração candidata, **bloqueada no código** por `require_homologation()`. Nenhuma variável, certificado ou pacote de migração libera produção. Faltam homologação externa e autorização específica; F7 técnica está autorizada e implementada em sandbox; abertura comercial continua bloqueada. Não execute contratos, cobranças, importações reais ou envios por este roteiro.

## Arquitetura e configuração

Development continua com quatro serviços em 8769. Staging usa projeto/volumes distintos em 8770 e deve permanecer desligado fora de ensaios. `compose.production.yaml` é independente: frontend estático Caddy, backend sem reload e worker; Auth/Firestore reais serão externos, portanto não há emulador em produção nem novo serviço pesado. `maintenance` só existe no profile tools.

O candidato limita backend e worker a 640 MiB/1 CPU cada e frontend a 128 MiB/0,5 CPU. São tetos iniciais, não medição ou garantia de capacidade em VPS 4 GB. O volume local `app-state` é compartilhado entre backend/worker por SQLite/WAL, arquivos e chave; não executar múltiplas VPS com esta projeção local. Firestore continua canônico. Índices, IAM, latência, custo e limites devem ser medidos na homologação. Migração trabalha em lotes de 10 e o restante mantém as cotas/cache/backoff existentes por cliente.

| Variável | Uso |
|---|---|
| FILIAUTO_RELEASE | Tag imutável da versão aprovada; padrão `production-candidate` |
| FILIAUTO_DOMAIN | Host público ASCII sem protocolo, porta ou caminho |
| FILIAUTO_FIREBASE_PROJECT | Projeto real explicitamente homologado, diferente de `demo-*` |
| FILIAUTO_FIREBASE_WEB_API_KEY | Identificador público do projeto Firebase; não concede privilégios administrativos |
| FILIAUTO_FIREBASE_CREDENTIAL_FILE | Caminho local para segredo ADC dedicado ao projeto, fora do build/Git |
| FILIAUTO_TLS_CERT_FILE / FILIAUTO_TLS_KEY_FILE | Certificado e chave fornecidos por canal autorizado |
| FILIAUTO_PUBLIC_BIND | Loopback por padrão; qualquer exposição pública exige revisão/autorização |
| FILIAUTO_DATA | `/data/app`, fixado no Compose |

Veja `docker/production.example.env`, sem segredos. Os mounts de secrets são somente leitura. No Linux, os arquivos privados devem ser legíveis apenas pelo operador autorizado e pelo UID/GID 10001 necessário ao container (por exemplo root:10001, modo 0440), nunca graváveis pelo runtime. Docker Compose local não é um cofre de segredos: restrinja também acesso ao host/daemon. Não colocar credenciais em argumentos, logs, imagem ou repositório. `.dockerignore` exclui segredos, backups e arquivos pessoais. Variáveis de emulador contaminando production são rejeitadas.

Caddy prepara HTTPS explícito, redirecionamento HTTP, compressão, cache de assets, SPA e proxy de mesma origem. ACME automático está desativado: não há contratação, pedido de certificado ou validação de domínio automática. As portas candidatas 8080/8443 ficam em loopback; o mapeamento público 80/443 e a rede externa são parte da homologação futura. O backend não confia em forwarded headers arbitrários. Headers do proxy preservam o Host do domínio. Certificados e acesso externo **não foram ensaiados**.

Firebase real foi preparado com ADC no Firestore, verificação de token/audience/issuer e lookup administrativo OAuth, separado do adaptador de emulador. O guard bloqueia **antes** de ADC, chave, OAuth ou conexão. O PSP continua somente simulado; escolher/homologar um PSP externo é outro gate obrigatório. Não basta remover o guard para considerar produção pronta.

## Verificações sem ativação

Execute na raiz do repositório:

```sh
docker compose -f filiauto/compose.production.yaml config --no-interpolate --quiet
docker build --target production-frontend -t filiauto-frontend:production-candidate filiauto
docker run --rm --network none --read-only --user 10001:10001 -e FILIAUTO_DOMAIN=filiauto.invalid --entrypoint caddy filiauto-frontend:production-candidate adapt --config /etc/caddy/Caddyfile --adapter caddyfile
docker compose -f filiauto/compose.yaml exec -T backend python -m unittest tests.test_launch.ProductionTest -v
```

`adapt` verifica configuração; não provisiona certificados ou prova HTTPS real. Não iniciar `compose.production.yaml up` nesta fase. `docker/production/operate.sh check` faz a verificação sintática. `update`, `rollback` e `backup` passam primeiro pelo guard e atualmente falham antes de tocar o ambiente. Na futura ativação, imagens devem ser construídas/tagueadas antes da atualização; rollback escolhe a tag anterior e exige compatibilidade de esquema, não apaga dados. Migração de esquema irreversível requer backup e plano específico, nunca downgrade cego.

## Operação preparada

Healthchecks verificam API, heartbeat <90 s e frontend. Reinício está desativado no candidato bloqueado para evitar um ciclo de falhas; definir `unless-stopped` é item da homologação antes de ativar. Logs operacionais JSON/stdout são coletados pelo daemon, com rotação de 10 MiB × 3 por serviço e consulta central `docker compose -f filiauto/compose.production.yaml logs --tail 100 backend worker frontend`. Access log HTTP de produção está desativado; não registrar corpos, tokens, telefones ou chaves. Auditoria funcional/financeira fica no banco privado. Rotação não substitui política de retenção/auditoria externa.

`docker/production/operate.sh monitor` consulta `docker stats --no-stream` somente dos três containers candidatos. O cockpit mostra saúde e RSS do processo API, não RAM total do host. Alertas externos, disco livre, disponibilidade, TLS e capacidade continuam pendentes de ensaio; não há Docker socket exposto à aplicação.

O backup preparado exige parar frontend/backend/worker e um **export Firestore concluído do mesmo projeto**, cujo identificador `gs://...` deve acompanhar o arquivo local. O helper inclui assets, SQLite/WAL e chave de recuperação, SHA-256/manifesto, modo 0600 e recusa sobrescrita/links. `operate.sh backup NOME GS_REF` pode futuramente ser agendado por timer externo após autorização; o guard impede execução agora. Export/import cloud não são chamados automaticamente. A referência informada não comprova que o export existe: isso precisa ser conferido na homologação com IAM autorizado.

Para recuperação futura: parar gravadores; conferir projeto/manifesto/checksums; importar o export Firestore correspondente por procedimento autorizado; só então executar `server.production_ops restore --name NOME --writers-stopped --firestore-import-confirmed`. O estado local anterior é preservado em diretório datado. Não misturar Firestore de um instante com chave/arquivos de outro. Como o arquivo inclui a chave de cifra, tratá-lo como segredo: armazenamento criptografado externo, acesso restrito, retenção e cópia fora da VPS devem ser homologados. Os testes deste incremento usam apenas diretórios temporários com chave falsa; **restore cloud e desastre real não foram validados**. Os procedimentos sandbox anteriores continuam no README; nunca usar `down -v`/prune.

## Migração de teste e onboarding

Em **Migração de teste**, enviar `tests/fixtures/migration-v1.json`: esquema v1, `fixture: true`, origem, data aware e rows `{kind,source_id,data}`. Suporta ofertas/histórico/destinos com regras/nichos/configurações/marca/whitelist/modelos/comissões/garimpo/automações. Até 500 registros, limite configurável por cliente, até 600 KB de conteúdo validado por pacote. Referências entre registros usam source_id do pacote. Não é um importador de dump bruto do banco legado; esse adaptador só poderá ser preparado com esquema saneado autorizado.

Prévia valida tudo antes da execução; manifestos ficam cifrados e privados. Importação usa worker/lease/fence, recibos transacionais e deduplicação; não sobrescreve registros nativos existentes. Ofertas são rascunhos manuais; destinos pausados; coleta e automações desativadas; fotos/logo/credenciais/conexões devem ser recadastrados. Histórico é separado e não confirma entrega; comissões importadas são explicitamente fonte de teste, financeiro desconhecido continua null. Whitelist mantém telefone cifrado e nunca envia.

Reversão usa os recibos e recusa edição ou referência posterior; ofertas ficam arquivadas e histórico permanece. Pode resultar em reversão parcial com conflitos explícitos. Evite ativar/referenciar esses dados antes de terminar o ensaio. Não enviar dados reais nem abrir arquivos do Achadinhos. **Primeiros passos** acompanha dez etapas a partir dos registros efetivos e permite adiar IA/canais/automações; configuração salva não é confirmação de integração externa.

## Roteiro do piloto pendente

Preparar duas contas distintas com e-mails de teste verificados, cada uma owner do próprio tenant. Primeiro cliente futuro: Achadinhos JR; segundo ainda será definido. Nenhuma conta comercial foi presumida/criada como Mendes.

1. Cadastrar operação e configurar acesso/MFA administrativo; verificar isolamento de API/mídia/jobs entre as duas contas.
2. Criar plano explicitamente de teste no painel, experimentar checkout/recusa/renovação/refund e confirmar benefícios no backend.
3. Concluir onboarding com identidades diferentes, rascunhos/favoritos, edição/arte voluntária e migração somente de fixture.
4. Garimpo/API/IA: inicialmente usar contratos simulados; ensaios externos só com credenciais autorizadas e sem chamada paga automática.
5. Destinos/automações/atendimento: somente simulação. Conferir whitelist, pausa, revisão, calendário e ausência de entrega real.
6. Importar CSV financeiro fictício, conferir situações/null/atribuição, exportar e abrir chamado; admin responde com MFA sem acessar vault.
7. Antes do piloto real, homologar PSP, Auth/MFA/recuperação, índices/IAM, HTTPS, capacidade/custo/disco, backup/restore cloud e direitos/capacidades oficiais de cada canal. Validar cadastros reais, consentimentos e operações permitidas sob aprovação específica.

Grupos convencionais permanecem requisito comercial pendente. Simulação e lembrete humano não são automação de envio. Preparação deste roteiro não conclui piloto comercial nem autoriza produção/F7.

Referências oficiais usadas na preparação: [Caddy HTTPS](https://caddyserver.com/docs/quick-starts/https), [reverse proxy](https://caddyserver.com/docs/quick-starts/reverse-proxy), [Firestore com ADC](https://firebase.google.com/docs/firestore/quickstart-server), [gestão de usuários Firebase](https://firebase.google.com/docs/auth/admin/manage-users).
