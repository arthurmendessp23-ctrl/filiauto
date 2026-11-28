"""Focused browser acceptance of F, with a new synthetic development account."""
import json
from pathlib import Path
from uuid import uuid4
from urllib.request import Request,build_opener,ProxyHandler
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[2]
BASE='http://127.0.0.1:8769'
AUTH='http://127.0.0.1:19099/identitytoolkit.googleapis.com/v1'


def main():
    output=ROOT/'filiauto/test-output';output.mkdir(exist_ok=True)
    email='templates-'+uuid4().hex+'@example.test';password='Senha temporaria de laboratorio'
    opener=build_opener(ProxyHandler({}))
    def auth(action,data,admin=False):
        request=Request(AUTH+'/accounts:'+action+'?key=emulator',data=json.dumps(data).encode(),headers={'Content-Type':'application/json',**({'Authorization':'Bearer owner'} if admin else {})})
        with opener.open(request,timeout=10) as response:return json.load(response)
    account=auth('signUp',{'email':email,'password':password,'returnSecureToken':True})
    auth('update',{'localId':account['localId'],'emailVerified':True},True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome')
        page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        try:
            page.goto(BASE)
            page.get_by_label('E-mail',exact=True).fill(email);page.get_by_label('Senha',exact=True).fill(password)
            page.get_by_role('button',name='Entrar',exact=True).click()
            page.get_by_role('heading',name='Tudo pronto para a próxima oferta.').wait_for()
            tid=page.request.get(BASE+'/api/v1/me').json()['workspaces'][0]['tenant_id'];root=BASE+'/api/v1/workspaces/'+tid
            photo=page.request.post(root+'/media',data=(ROOT/'filiauto/tests/fixtures/headphones.jpg').read_bytes(),headers={'Origin':BASE,'Content-Type':'image/jpeg'})
            assert photo.ok
            offer=page.request.post(root+'/offers',data={'name':'Fone · demonstração do editor','price_cents':12990,'photo_asset':photo.json()['id'],'niche':'Laboratório'},headers={'Origin':BASE}).json()
            page.get_by_role('button',name='Meus modelos',exact=True).click();page.get_by_role('button',name='+ Novo modelo',exact=True).click()
            page.get_by_label('Nome do modelo',exact=True).fill('Premium · laboratório')
            page.get_by_label('Família visual',exact=True).select_option('premium_minimalista')
            page.get_by_role('checkbox',name='Usar identidade própria no modelo',exact=True).check()
            with page.expect_response(lambda r:r.url.endswith('/templates/arts') and r.request.method=='POST') as saved:
                page.get_by_role('button',name='Salvar versão do modelo',exact=True).click()
            assert saved.value.ok;aid=saved.value.json()['id']
            page.get_by_label('Pesquisar produto para prévia',exact=True).fill('Fone')
            page.get_by_role('button',name='Buscar produto para prévia',exact=True).click()
            page.get_by_role('button',name='Gerar prévia PNG',exact=True).click()
            preview=page.get_by_alt_text('Prévia real do template',exact=True)
            preview.wait_for(timeout=45000);preview.evaluate('img=>img.decode()')
            for theme in ('light','dark'):
                page.locator('#theme').select_option(theme)
                for label,width in (('desktop',1440),('mobile',390)):
                    page.set_viewport_size({'width':width,'height':1000})
                    if label=='desktop':page.evaluate('window.scrollTo(0,0)')
                    else:preview.scroll_into_view_if_needed()
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    page.screenshot(path=output/f'template-preview-{label}-{theme}.png',full_page=label=='desktop',animations='disabled')
            page.set_viewport_size({'width':1440,'height':1000})
            page.get_by_label('Chamada padrão (opcional)',exact=True).fill('Fone em destaque')
            page.get_by_role('button',name='Salvar versão do modelo',exact=True).click()
            page.get_by_role('status').filter(has_text='Modelo salvo com nova versão').wait_for()
            page.get_by_role('button',name='Histórico do modelo',exact=True).click()
            page.get_by_role('button',name='Restaurar versão 1',exact=True).click()
            page.get_by_role('status').filter(has_text='Versão anterior restaurada').wait_for()
            page.get_by_role('button',name='Modelos de mensagem',exact=True).click()
            page.get_by_role('button',name='+ Novo modelo',exact=True).click()
            page.get_by_label('Nome do modelo',exact=True).fill('Mensagem · laboratório')
            page.get_by_label('Texto do modelo',exact=True).fill('{nome}\n{preco}\nCupom {cupom}\n{link}')
            with page.expect_response(lambda r:r.url.endswith('/templates/messages') and r.request.method=='POST') as saved_message:
                page.get_by_role('button',name='Salvar versão do modelo',exact=True).click()
            assert saved_message.value.ok
            page.get_by_label('Pesquisar produto para mensagem',exact=True).fill('Fone')
            page.get_by_role('button',name='Buscar produto da mensagem',exact=True).click()
            page.get_by_role('button',name='Visualizar mensagem do modelo',exact=True).click()
            result=page.get_by_label('Mensagem resultante',exact=True);result.wait_for()
            assert 'Cupom' not in result.input_value() and 'R$ 129,90' in result.input_value()
            applied=page.request.post(root+'/offers/'+offer['id']+'/templates',data={'art_template_id':aid,'message_template_id':saved_message.value.json()['id']},headers={'Origin':BASE})
            assert applied.ok and applied.json()['price_cents']==12990 and applied.json()['photo_asset']==photo.json()['id']
            page.screenshot(path=output/'message-template-desktop.png',full_page=True)
            assert not errors,errors
            print('F browser OK: identidade, modelo/versões/restore, preview PNG real, mensagem sem campos fictícios, aplicação preserva produto/preço e telas claro/escuro desktop/mobile.')
        finally:browser.close()


if __name__=='__main__':main()
