# Instalação e operação local

Execute os comandos no diretório `filiauto/`. Para executar a partir da raiz do repositório, substitua `-f compose.yaml` por `-f filiauto/compose.yaml`. Use `--env-file filiauto/.env` se precisar carregar dali um arquivo .env personalizado.

## Instalar ou atualizar

```sh
git switch codex/filiauto
git pull --ff-only
cd filiauto
docker compose version
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml up -d --build --wait
docker compose -f compose.yaml ps
```

O build instala dependências Python de `requirements.lock` e Node dos lockfiles do frontend e gateway. O frontend e o backend recarregam alterações de fonte montada. Para código Python do worker ou JavaScript do gateway sem mudança de dependências, execute `docker compose -f compose.yaml restart worker`. Se mudar uma dependência, reconstrua o serviço correspondente. Para encerrar, use `docker compose -f compose.yaml stop`, que preserva volumes.

### Ambientes

| Ambiente | Projeto Compose | Aplicação | Auth | Firestore | Console |
| --- | --- | --- | --- | --- | --- |
| Desenvolvimento | `filiauto-development` | 8769 | 19099 | 18089 | 14000 |
| Homologação | `filiauto-staging` | 8770 | 29099 | 28089 | 24000 |

As portas são publicadas apenas em `127.0.0.1`. Em caso de conflito, ajuste as portas do [exemplo de configuração](.env.example) e mantenha a origem igual à URL acessada no navegador. Para homologação, use:

```sh
docker compose -p filiauto-staging --env-file docker/staging.env -f compose.yaml up -d --build --wait
docker compose -p filiauto-staging --env-file docker/staging.env -f compose.yaml stop
```

Staging usa emuladores e volumes próprios, sem transporte WhatsApp Web do ambiente de desenvolvimento. [Produção](PRODUCTION.md) permanece bloqueada.

## Administração local

Crie e verifique a conta de teste. No sandbox, os links gerados pelo Firebase Auth aparecem na saída local do serviço `emulators`. Consulte-a privadamente, usando a conta de teste destinada a esse ambiente. Os links de verificação e redefinição têm códigos sensíveis.

```sh
docker compose -f compose.yaml exec -T backend python -m server.manage status
```

Se o proprietário global ainda estiver desativado, somente o operador autorizado e titular da conta de sandbox preparada pode fazer o bootstrap de uso único:

```sh
docker compose -f compose.yaml exec backend python -m server.manage bootstrap
```

O terminal mostra um código sensível. Entre com a conta verificada já vinculada ao ambiente, abra **Configurações → Segurança**, conclua a ativação com o aplicativo autenticador e abra [Administração](http://127.0.0.1:8769/admin). Com proprietário já ativado, revalide o TOTP em Segurança. Apenas possuir o endereço de e-mail não autoriza a administração.

## Verificação

Use projeto de desenvolvimento descartável para a suíte completa, pois ela cria fixtures em Auth e Firestore. Em um sandbox exclusivo de testes, mantenha os emuladores ligados e pause o worker durante a suíte para evitar disputa pelas tarefas das fixtures. Retome o worker depois, mesmo se um teste falhar.

```sh
docker compose -f compose.yaml stop worker
docker compose -f compose.yaml exec -T backend python -m unittest discover -s tests -v
docker compose -f compose.yaml start worker
docker compose -f compose.yaml exec -T backend pip check
docker compose -f compose.yaml exec -T emulators node --test test-console-links.cjs test-state-health.cjs
docker compose -f compose.yaml exec -T frontend npm run build
```

A jornada opcional `python tools/check_operating.py --app-only` requer Chrome e Playwright no host, com o Filiauto de desenvolvimento padrão na porta 8769. Consulte o [registro de testes](../docs/TESTES_FILIAUTO.md) para saber quais cenários foram simulados.

## Backup e recuperação

O profile `tools` roda sob demanda. O arquivo fica em `filiauto/backups/development/` e contém Auth, Firestore, mídia e a chave local. Trate o arquivo como sensível. O volume `whatsapp-state` fica fora desse backup, portanto pode ser necessário vincular novamente o aparelho.

No Linux, se a pasta de backup estiver sem permissão de escrita para o usuário do container, use `docker compose -f compose.yaml --profile tools run --rm --no-deps --user 0 --cap-add CHOWN --entrypoint chown maintenance 10001:10001 /backups`.

Crie um backup com nome novo mantendo os emuladores ligados e pausando os serviços que gravam:

```sh
docker compose -f compose.yaml stop frontend backend worker
docker compose -f compose.yaml --profile tools run --rm --no-deps maintenance backup MEU_BACKUP
docker compose -f compose.yaml up -d --wait
```

Para uma restauração autorizada, use um backup do mesmo ambiente e pare todos os serviços do projeto:

```sh
docker compose -f compose.yaml stop
docker compose -f compose.yaml --profile tools run --rm --no-deps maintenance restore MEU_BACKUP
docker compose -f compose.yaml up -d --wait
```

O restore verifica o manifesto e preserva o estado anterior dentro dos volumes. Reserve espaço para arquivo, extração e estado anterior. Em caso de falha, confira o diagnóstico antes de retomar. Evite `down -v` e `prune` com dados de trabalho.

Se um snapshot importado manualmente ficou pertencendo a root, pare o ambiente afetado e ajuste somente seu volume com `docker compose -f compose.yaml run --rm --no-deps --user 0 --cap-add CHOWN --entrypoint chown emulators -R 10001:10001 /state`. Aplique também `-p filiauto-staging --env-file docker/staging.env` antes de `-f` se o ambiente for staging. Em caso de snapshot incompleto, use um backup válido.

Se o emulador registrar `Java heap space` junto de falhas de snapshot, pare primeiro o worker para reduzir novas escritas. Confira a idade do último snapshot e o marcador `/state/snapshot.failed` antes de reiniciar o emulador. Se o snapshot estiver desatualizado, suspenda o container com `docker pause` para aliviar a CPU e preservar o estado em memória até decidir como recuperá-lo. Evite desligar o Docker Desktop enquanto esse estado for necessário.

O Compose limita o paralelismo da JVM do Firestore a dois processadores e configura heap inicial de 256 MiB e máximo de 2,5 GiB. `FILIAUTO_FIRESTORE_JAVA_OPTIONS` permite ajustar esses valores com base na memória disponível. O snapshot periódico mantém a cadência de 30 segundos após sucesso. Falhas consecutivas aumentam a espera até cinco minutos e mantêm o healthcheck em falha.
