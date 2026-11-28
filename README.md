<div align="center">
  <img src="filiauto/web/src/favicon.svg" alt="Marca Filiauto" width="56" height="56">
  <h1>Filiauto</h1>
  <p>Encontre ofertas da Shopee, organize suas filas e prepare mensagens e artes promocionais.</p>
</div>

## Início rápido

Com Docker e Compose instalados, execute na raiz:

    docker compose -f filiauto/compose.yaml up -d --build

Abra [Filiauto no navegador](http://127.0.0.1:8769/). O ambiente padrão utiliza emuladores locais e pagamentos simulados. Consulte o guia antes de conectar as suas próprias integrações.

- [Funcionalidades e arquitetura](filiauto/README.md)
- [Instalação, configuração e testes](filiauto/INSTALL.md)
- [Estado atual e validações](docs/CHECKPOINT_FILIAUTO.md)
- [Preparação técnica para produção](filiauto/PRODUCTION.md)

## Origem

Publicação inicial do Filiauto baseada no estado versionado em e08a760f49e6baed6d09d64516edb53cf8e65465. O histórico deste repositório começa com a publicação independente.
