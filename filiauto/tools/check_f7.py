"""Short DOM acceptance: no screenshots, media export or external integrations."""
import json,sys,traceback
from uuid import uuid4
from hashlib import sha256
from urllib.request import Request,build_opener,ProxyHandler
from playwright.sync_api import sync_playwright,expect

BASE='http://127.0.0.1:8769'
AUTH='http://127.0.0.1:19099/identitytoolkit.googleapis.com/v1/accounts:'
opener=build_opener(ProxyHandler({}))
def call(url,data,headers=None):
    with opener.open(Request(url,data=json.dumps(data).encode(),headers={'Content-Type':'application/json',**(headers or {})}),timeout=15) as response:return json.load(response)
def main():
    expect.set_options(timeout=15000)
    email='f7-dom-'+uuid4().hex+'@example.test';password='Senha de laboratorio F7 temporaria';uid=None;operator_uid=None
    try:
        call(BASE+'/api/v1/auth/register',{'email':email,'password':password},{'Origin':BASE})
        identity=call(AUTH+'signInWithPassword?key=emulator',{'email':email,'password':password,'returnSecureToken':True});uid=identity['localId']
        call(AUTH+'update?key=emulator',{'localId':uid,'emailVerified':True},{'Authorization':'Bearer owner'})
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome');page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];external=[]
            page.on('pageerror',lambda _:errors.append('javascript_error'))
            page.on('request',lambda r:external.append('external_request') if r.url.startswith(('http:','https:')) and not r.url.startswith(BASE+'/') else None)
            page.goto(BASE);expect(page.get_by_role('heading',name='Boas ofertas. Uma operação mais leve.')).to_be_visible()
            page.goto(BASE+'/demo');page.get_by_role('button',name='Preparar mensagem →').click();expect(page.get_by_label('Mensagem de demonstração')).to_have_value(__import__('re').compile('Caderno'))
            page.get_by_role('button',name='Experimentar composição →').click();page.get_by_role('button',name='Salvar na biblioteca de demonstração').click();page.get_by_role('button',name='Favoritar',exact=True).click();expect(page.get_by_role('button',name='Remover dos favoritos')).to_be_visible()
            page.goto(BASE+'/entrar');page.get_by_label('E-mail',exact=True).fill(email);page.get_by_label('Senha',exact=True).fill(password);page.get_by_role('button',name='Entrar',exact=True).click();page.wait_for_url('**/conta/assinatura')
            expect(page.get_by_role('heading',name='Seu plano, com clareza.')).to_be_visible()
            tid=sha256(uid.encode()).hexdigest();catalogue=page.request.get(BASE+'/api/v1/workspaces/'+tid+'/billing/catalog').json()
            plan=next(row for row in catalogue['plans'] if row['name']=='Plano de teste F7' and row.get('monthly_cents')==1234 and not row.get('trial_days'))
            page.get_by_label('Plano da assinatura').select_option(plan['id']);page.get_by_role('button',name='Revisar checkout simulado').click();page.get_by_role('button',name='Simular confirmação do provedor').click();expect(page.get_by_text('Resultado do provedor simulado conferido pelo backend.')).to_be_visible()
            page.get_by_role('button',name='Conferir acesso e continuar configuração →').click();page.wait_for_url('**/app?area=onboarding')
            nav=page.locator('aside.sidebar').get_by_role('navigation',name='Áreas de trabalho')
            try:expect(nav.get_by_role('button')).to_have_count(9)
            except AssertionError:
                print('F7 DOM quantidade de áreas acessíveis: '+str(nav.get_by_role('button').count()))
                raise
            nav.get_by_role('button',name='Ofertas',exact=True).click();expect(page.get_by_role('navigation',name='Ofertas').get_by_role('button',name='Favoritos',exact=True)).to_be_visible()
            for width in (390,1440):
                page.set_viewport_size({'width':width,'height':900})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                if width==390:
                    page.get_by_role('button',name='Mais áreas',exact=True).click();dialog=page.get_by_role('dialog',name='Navegar no Filiauto');expect(dialog.get_by_role('button',name='Resultados',exact=True)).to_be_visible();dialog.get_by_text('Minha conta',exact=True).click();expect(dialog.get_by_role('link',name='Cancelar assinatura',exact=True)).to_be_visible();dialog.get_by_role('button',name='Fechar navegação').click()
            page.goto(BASE+'/admin');expect(page.get_by_role('heading',name='Acesso exclusivo da administração')).to_be_visible()
            operator_email='f7-operator-'+uuid4().hex+'@example.test'
            call(BASE+'/api/v1/auth/register',{'email':operator_email,'password':password},{'Origin':BASE})
            operator_uid=call(AUTH+'signInWithPassword?key=emulator',{'email':operator_email,'password':password,'returnSecureToken':True})['localId']
            call(AUTH+'update?key=emulator',{'localId':operator_uid,'emailVerified':True},{'Authorization':'Bearer owner'})
            invitation=page.request.post(BASE+'/api/v1/workspaces/'+tid+'/invites',data={'email':operator_email,'role':'operator'},headers={'Origin':BASE}).json()['url']
            context=browser.new_context();guest=context.new_page();guest.goto(BASE+invitation);guest.get_by_label('E-mail',exact=True).fill(operator_email);guest.get_by_label('Senha',exact=True).fill(password);guest.get_by_role('button',name='Entrar',exact=True).click();guest.get_by_role('button',name='Aceitar convite').click()
            expect(guest.get_by_role('button',name='Aceitar convite')).to_have_count(0)
            expect(guest.locator('aside.sidebar').get_by_role('button',name='Ofertas',exact=True)).to_be_visible();context.close()
            page.goto(BASE+'/endereco-inexistente');expect(page.get_by_role('heading',name='Vamos encontrar seu caminho.')).to_be_visible()
            assert not errors and not external
            browser.close()
        print('F7 DOM: landing/demo/checkout backend/onboarding/9 áreas/mobile/negação admin/convite operador/404 aprovados; sem screenshots ou requisições externas.')
    finally:
        if uid:call(AUTH+'update?key=emulator',{'localId':uid,'disableUser':True},{'Authorization':'Bearer owner'})
        if operator_uid:call(AUTH+'update?key=emulator',{'localId':operator_uid,'disableUser':True},{'Authorization':'Bearer owner'})
if __name__=='__main__':
    try:main()
    except Exception as error:
        lines=[frame.lineno for frame in traceback.extract_tb(error.__traceback__) if frame.filename==__file__]
        print('F7 DOM não concluiu: '+type(error).__name__+' nas linhas '+str(lines)+'; nenhum corpo, tela ou campo de acesso registrado.');sys.exit(1)
