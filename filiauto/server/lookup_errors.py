"""Allowlisted diagnostics only; never expose provider responses or credentials."""
class LookupError(ValueError):
    MESSAGES={
        'credentials':'Conecte a Shopee em Integrações com seu App ID e App Secret de afiliado, depois tente novamente.',
        'redirect':'O link não retornou um endereço de produto pelos redirecionamentos oficiais. Cole o link completo da Shopee ou informe os dados.',
        'provider':'A API Shopee não confirmou este produto. Teste a conexão em Integrações e confira se sua conta possui acesso ao produto.',
        'photo':'O produto foi localizado, mas a fotografia não pôde ser carregada da CDN autorizada. Tente novamente ou adicione uma foto manualmente.',
    }
    def __init__(self,code):
        self.code=code
        super().__init__(self.MESSAGES[code])
