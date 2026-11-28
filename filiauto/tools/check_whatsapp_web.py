"""Observe a real unpaired QR, without scanning, sending or exposing it in output."""
import json,time,urllib.request,http.cookiejar
from uuid import uuid4
from hashlib import sha256
from check_v2 import BASE,AUTH,call


def main():
    uid=None;cid=None
    opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def request(path,body=None):
        data=json.dumps(body).encode() if body is not None else None
        req=urllib.request.Request(BASE+'/api/v1'+path,data=data,headers={'Content-Type':'application/json','Origin':BASE})
        with opener.open(req,timeout=15) as response:return json.load(response)
    try:
        email='whatsapp-qr-probe-'+uuid4().hex+'@example.test';password='Senha sintetica isolada para QR'
        request('/auth/register',{'email':email,'password':password,'password_confirmation':password,'display_name':'Ensaio local sem pareamento','terms_accepted':True})
        account=call(AUTH+'signInWithPassword?key=emulator',{'email':email,'password':password,'returnSecureToken':True});uid=account['localId'];tid=sha256(uid.encode()).hexdigest()
        call(AUTH+'update?key=emulator',{'localId':uid,'emailVerified':True},{'Authorization':'Bearer owner'})
        request('/auth/login',{'email':email,'password':password})
        root='/workspaces/'+tid+'/whatsapp-web/'
        state=request(root+'connect',{'unofficial_accepted':True});cid=state['id']
        deadline=time.monotonic()+150
        while time.monotonic()<deadline:
            state=request(root+cid)
            if state['qr']:
                with opener.open(BASE+'/api/v1'+root+cid+'/qr',timeout=10) as response:
                    assert response.read(8)==b'\x89PNG\r\n\x1a\n'
                    assert response.headers.get('Cache-Control')=='no-store'
                from playwright.sync_api import sync_playwright,expect
                with sync_playwright() as p:
                    browser=p.chromium.launch(channel='chrome')
                    page=browser.new_page(viewport={'width':1440,'height':1000})
                    assert page.request.post(BASE+'/api/v1/auth/login',data={'email':email,'password':password},headers={'Origin':BASE}).ok
                    page.goto(BASE+'/app?area=integrations')
                    nav=page.locator('aside.sidebar').get_by_role('navigation',name='Áreas de trabalho')
                    expect(nav.get_by_role('button',name='Integrações',exact=True)).to_be_visible()
                    expect(page.get_by_role('button',name='Conectar WhatsApp',exact=True)).to_be_visible()
                    expect(page.get_by_role('button',name='Shopee',exact=True)).to_be_visible()
                    expect(page.get_by_role('button',name='Inteligência artificial',exact=True)).to_be_visible()
                    page.get_by_role('button',name='Acompanhar conexão',exact=True).click()
                    expect(page.get_by_role('img',name='QR Code real para vincular seu WhatsApp')).to_be_visible()
                    page.get_by_role('button',name='Fechar',exact=True).click()
                    nav.get_by_role('button',name='Configurações',exact=True).click()
                    expect(page.get_by_role('navigation',name='Configurações da operação',exact=True).get_by_role('button',name='Minha marca',exact=True)).to_be_visible()
                    expect(page.get_by_role('button',name='Conectar WhatsApp',exact=True)).to_have_count(0)
                    page.set_viewport_size({'width':390,'height':844})
                    page.goto(BASE+'/app?area=integrations')
                    expect(page.get_by_role('button',name='Conectar WhatsApp',exact=True)).to_be_visible()
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                    browser.close()
                print('QR real observado via WhatsApp Web: PNG privado, expiravel; sidebar Integracoes/Configuracoes, abas, consentimento e mobile passaram. Nenhum aparelho pareado, numero pessoal, envio ou QR exposto.')
                return
            if state['status'] in {'error','auth_failure','capacity','timeout'}:raise RuntimeError('O adaptador nao chegou ao QR: '+state['status'])
            time.sleep(2)
        raise RuntimeError('QR nao observado dentro do prazo; nao declarar vinculacao validada.')
    finally:
        if uid and cid:
            try:
                root='/workspaces/'+sha256(uid.encode()).hexdigest()+'/whatsapp-web/'
                state=request(root+cid)
                request(root+cid,{'action':'logout','expected_revision':state['revision']})
                for _ in range(15):
                    if request(root+cid)['status']=='disconnected':break
                    time.sleep(1)
            except Exception:pass
        if uid:call(AUTH+'update?key=emulator',{'localId':uid,'disableUser':True},{'Authorization':'Bearer owner'})


if __name__=='__main__':main()
