"""Focused 2.0 DOM/layout journey, no screenshots or external API calls.

Only the Scout UI uses an explicitly mocked HTTP catalogue; image authorization
and provider contracts are covered by test_v2. Never claim live Shopee validation.
"""
import json,sys,traceback,re
from uuid import uuid4
from hashlib import sha256
from urllib.request import Request,build_opener,ProxyHandler
from playwright.sync_api import sync_playwright,expect
BASE='http://127.0.0.1:8769'
AUTH='http://127.0.0.1:19099/identitytoolkit.googleapis.com/v1/accounts:'
opener=build_opener(ProxyHandler({}))
def call(url,data,headers=None):
    with opener.open(Request(url,data=json.dumps(data).encode(),headers={'Content-Type':'application/json',**(headers or {})}),timeout=20) as response:return json.load(response)
def main():
    expect.set_options(timeout=15000);uid=None
    email='v2-dom-'+uuid4().hex+'@example.test';password='Senha de laboratorio Filiauto2'
    try:
        call(BASE+'/api/v1/auth/register',{'email':email,'password':password,'password_confirmation':password,'display_name':'Pessoa sintética V2','terms_accepted':True},{'Origin':BASE})
        account=call(AUTH+'signInWithPassword?key=emulator',{'email':email,'password':password,'returnSecureToken':True});uid=account['localId'];tid=sha256(uid.encode()).hexdigest()
        call(AUTH+'update?key=emulator',{'localId':uid,'emailVerified':True},{'Authorization':'Bearer owner'})
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome');page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];external=[]
            page.on('pageerror',lambda _:errors.append('javascript_error'))
            page.on('request',lambda r:external.append('external_request') if r.url.startswith(('http:','https:')) and not r.url.startswith(BASE+'/') else None)
            page.goto(BASE);expect(page.get_by_role('heading',name=re.compile('Sua operação de afiliados'))).to_be_visible()
            page.goto(BASE+'/demo');page.get_by_role('button',name='Descoberta',exact=True).click();page.get_by_role('button',name='Criar oferta de demonstração').first.click();page.get_by_role('button',name='Preparar mensagem',exact=True).click();page.get_by_role('button',name='Experimentar composição',exact=True).click();page.get_by_role('button',name='Salvar oferta de demonstração').click();expect(page.get_by_role('button',name='Favoritar',exact=True)).to_be_visible()
            page.goto(BASE+'/entrar');page.get_by_label('E-mail',exact=True).fill(email);page.get_by_label('Senha',exact=True).fill(password);page.get_by_role('button',name='Entrar',exact=True).click();page.wait_for_url('**/conta/assinatura')
            expect(page.get_by_role('heading',name='Prepare seu próximo ciclo.')).to_be_visible()
            catalogue=page.request.get(BASE+'/api/v1/workspaces/'+tid+'/billing/catalog').json()
            plan=next(p for p in catalogue['plans'] if p['name']=='Pro' and p.get('monthly_cents')==5990)
            page.get_by_label('Plano da assinatura').select_option(plan['id']);page.get_by_role('button',name='Revisar checkout simulado').click();expect(page.get_by_role('heading',name='Aguardando confirmação')).to_be_visible()
            page.get_by_role('button',name='Simular confirmação do provedor').click();expect(page.get_by_role('heading',name='Confirmado no simulador')).to_be_visible();page.get_by_role('button',name='Conferir acesso e continuar configuração →').first.click();page.wait_for_url('**/app?area=onboarding')
            sidebar=page.locator('aside.sidebar');nav=sidebar.get_by_role('navigation',name='Áreas de trabalho');expect(nav.get_by_role('button')).to_have_count(9)
            expected=['Visão geral','Grupos e automações','Garimpo inteligente','Minhas ofertas','Estúdio de artes','Vendas e comissões','Integrações','Configurações','Ajuda e suporte']
            assert nav.get_by_role('button').all_text_contents()==expected
            assert sidebar.evaluate('e=>Math.round(e.getBoundingClientRect().width)')==270
            nav.get_by_role('button',name='Minhas ofertas',exact=True).click();page.get_by_role('navigation',name='Minhas ofertas').get_by_role('button',name='Nova oferta',exact=True).click()
            page.get_by_label('Nome do produto',exact=True).fill('Produto do ensaio DOM V2');page.get_by_label('Preço em reais',exact=True).fill('19.90');page.get_by_label('Nome da sua marca',exact=True).fill('Vitrine sintética')
            page.get_by_role('button',name='Continuar',exact=True).first.click();page.get_by_role('button',name='Gerar texto',exact=True).click();expect(page.locator('#copy')).to_have_value(re.compile('19,90'));page.get_by_role('button',name='Continuar',exact=True).first.click();page.get_by_role('button',name='Salvar rascunho',exact=True).click();expect(page.get_by_text('Rascunho salvo.',exact=True)).to_be_visible()
            nav.get_by_role('button',name='Grupos e automações',exact=True).click();page.get_by_role('button',name='+ Novo destino',exact=True).click();page.get_by_label('Nome do destino',exact=True).fill('Grupo sintético V2');page.get_by_role('button',name='Continuar',exact=True).click();page.get_by_role('button',name='Continuar',exact=True).click();page.get_by_role('button',name='Salvar destino',exact=True).click();expect(page.get_by_text('Destino salvo. Nenhum envio foi realizado.',exact=True)).to_be_visible()
            page.get_by_role('navigation',name='Grupos e automações').get_by_role('button',name='Configurar automação',exact=True).click();page.get_by_role('button',name='+ Nova automação',exact=True).click();expect(page.get_by_role('heading',name='Grupos e destinos',exact=True)).to_be_visible();page.get_by_role('button',name='Continuar',exact=True).click();expect(page.get_by_label('Nome da automação',exact=True)).to_be_visible()
            nav.get_by_role('button',name='Integrações',exact=True).click();expect(page.get_by_role('button',name=re.compile('Shopee Afiliados'))).to_be_visible();page.get_by_role('button',name=re.compile('WhatsApp Conexões')).click();expect(page.get_by_text('O canal certo, com expectativas claras.',exact=True)).to_be_visible()
            candidate={'id':'a'*32,'name':'Produto do catálogo HTTP simulado','price_cents':1990,'url':'https://shopee.com.br/product/1/2','product_key':'1:2','image_url':'https://cf.shopee.com.br/fixture.jpg','commission_cents':200,'rate_percent':10,'rating':4.8,'sales':80,'discount_percent':None,'reasons':['Nicho compatível no contrato simulado'],'status':'pending','foundAt':'2026-11-19T12:00:00Z','profileId':'b'*32,'niche':'Cozinha'}
            page.route('**/scout/candidates?*',lambda route:route.fulfill(json={'items':[candidate],'next_cursor':None}))
            image=page.request.get(BASE+'/api/v1/public/demo/products/phone/image').body()
            page.route('**/scout/candidates/'+candidate['id']+'/image',lambda route:route.fulfill(body=image,content_type='image/jpeg'))
            nav.get_by_role('button',name='Garimpo inteligente',exact=True).click();expect(page.get_by_role('img',name=candidate['name'],exact=True)).to_be_visible();page.get_by_role('button',name='Ver detalhes de '+candidate['name']).click();expect(page.get_by_role('dialog',name='Detalhes do produto')).to_be_visible();page.get_by_role('button',name='Fechar detalhes').click()
            page.get_by_role('button',name='Lista',exact=True).click();expect(page.locator('.scout-table')).to_be_visible()
            for theme in ('light','dark'):
                page.evaluate('(theme)=>{localStorage.setItem("filiauto-theme",theme);document.documentElement.dataset.theme=theme}',theme)
                for width in (390,1440):
                    page.set_viewport_size({'width':width,'height':950});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                    if width==390:
                        page.get_by_role('button',name='Mais áreas',exact=True).click();dialog=page.get_by_role('dialog',name='Navegar no Filiauto');expect(dialog.get_by_role('button',name='Grupos e automações',exact=True)).to_be_visible();dialog.get_by_role('button',name='Fechar navegação').click()
            page.goto(BASE+'/admin');expect(page.get_by_role('heading',name='Acesso exclusivo da administração')).to_be_visible()
            assert not errors and not external
            browser.close()
        print('DOM V2 aprovado: landing/demo, checkout real sandbox, oferta/destino salvos, assistentes, integração, sidebar oficial 270px/9 entradas, fotos com HTTP simulado, light/dark mobile/desktop; sem screenshots/chamadas externas.')
    finally:
        if uid:call(AUTH+'update?key=emulator',{'localId':uid,'disableUser':True},{'Authorization':'Bearer owner'})
if __name__=='__main__':
    try:main()
    except Exception as error:
        lines=[f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename==__file__]
        print('DOM V2 não concluiu: '+type(error).__name__+' linhas '+str(lines)+'; nenhum corpo/campo de acesso/screenshot registrado.');sys.exit(1)
