# Desenvolvimento do Filiauto

Leia o guia de instalação, o README em filiauto/ e docs/CHECKPOINT_FILIAUTO.md antes de alterar o projeto.

- Trabalhe em branch separada e use os emuladores de desenvolvimento para validar mudanças.
- Preserve permissões por operação, isolamento de fila e mídia, MFA administrativo e o consentimento de publicação. Use transportes simulados em testes.
- Mantenha integrações opcionais e configurações seguras. Credenciais, sessões, bancos, dados pessoais e backups ficam fora do Git.
- Execute os testes relacionados, atualize o checkpoint e abra um pull request sem reescrever o histórico.
- Na inicialização, restaure apenas sessões ativas do WhatsApp. Use até duas novas tentativas para falhas transitórias. Reconectar reaproveita o perfil do volume privado. Nova vinculação exige confirmação explícita no painel.
- Preserve a cobertura por grupo, o fence, o cursor e as esperas dos fornecedores. O guia de cobertura e SmartFlow documenta os estados, as evidências de IA e os tokens visuais compartilhados.
- Preserve imagens de tarefas ativas, incertas ou compartilhadas. Fotos temporárias do garimpo automático podem ser removidas depois do aceite do envio, preservando o histórico e a contabilização de bytes.
