"""Chrome acceptance using a synthetic account and a local product fixture."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect,sync_playwright

from check_v2 import AUTH,BASE,call


def main():
    uid=None
    email=f'studio-dom-{uuid4().hex}@example.test'
    password='Senha sintética do editor Filiauto'
    headers={'Origin':BASE}
    expect.set_options(timeout=25000)
    try:
        call(BASE+'/api/v1/auth/register',{'email':email,'password':password,'password_confirmation':password,
             'display_name':'Estúdio de teste','terms_accepted':True},headers)
        account=call(AUTH+'signInWithPassword?key=emulator',{'email':email,'password':password,'returnSecureToken':True})
        uid=account['localId']
        tid=sha256(uid.encode()).hexdigest()
        call(AUTH+'update?key=emulator',{'localId':uid,'emailVerified':True},{'Authorization':'Bearer owner'})
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(channel='chrome')
            page=browser.new_page(viewport={'width':1440,'height':900})
            page.route('**/*',lambda route:route.continue_() if route.request.url.startswith((BASE+'/','blob:'+BASE+'/')) else route.abort())
            session=page.request.post(BASE+'/api/v1/auth/login',headers=headers,data={'email':email,'password':password})
            assert session.ok, session.text()
            page.goto(BASE+'/entrar')
            page.wait_for_url(BASE+'/app')
            page.get_by_role('button',name='Pular apresentação').click()
            page.goto(BASE+'/app?area=studio')
            studio=page.locator('.studio-editor')
            name=studio.get_by_label('Nome do produto',exact=True)
            image=studio.get_by_role('img',name='Prévia da arte promocional')
            expect(image).to_be_visible()
            assert studio.evaluate("""el=>{
                const form=el.querySelector('.studio-fields').getBoundingClientRect();
                const preview=el.querySelector('.studio-preview-panel');
                return preview.getBoundingClientRect().left>form.left && getComputedStyle(preview).position==='sticky';
            }""")
            studio.get_by_label('Link de afiliado',exact=True).fill('https://s.shopee.com.br/exemplo?subid=A%2BB')
            studio.get_by_label('Enviar foto',exact=True).set_input_files(str(Path(__file__).parents[1]/'tests/fixtures/headphones.jpg'))
            expect(studio.get_by_role('img',name='Foto do produto',exact=True)).to_be_visible()
            name.fill('Fone Bluetooth com estojo compacto')
            studio.get_by_label('Preço atual (R$)',exact=True).fill('299,90')
            studio.get_by_label('Preço anterior (R$)',exact=True).fill('499,90')
            studio.get_by_label('Conferi o preço anterior').check()
            studio.get_by_role('button',name='Premium',exact=True).click()
            studio.get_by_label('Como mostrar o link',exact=True).select_option('qr')
            studio.get_by_label('Formato',exact=True).select_option('portrait')
            studio.get_by_label('HEX principal').fill('#803B77')
            studio.get_by_text('Paletas salvas',exact=True).click()
            studio.get_by_label('Nome da paleta',exact=True).fill('Minha paleta de teste')
            studio.get_by_role('button',name='Salvar nova paleta').click()
            expect(studio.get_by_role('option',name='Minha paleta de teste')).to_have_count(1)
            studio.get_by_role('button',name='Definir como padrão').click()
            expect(studio.get_by_role('option',name='Minha paleta de teste (padrão)')).to_have_count(1)
            studio.get_by_label('Nome do modelo',exact=True).fill('Modelo de teste')
            studio.get_by_role('button',name='Salvar como modelo').click()
            expect(studio.get_by_role('option',name='Modelo de teste')).to_have_count(1)
            expect(studio.locator('.studio-preview-heading [role=status]')).to_have_text('Prévia atualizada')
            studio.get_by_role('button',name='Preparar PNG').click()
            download=studio.get_by_role('link',name='Baixar PNG')
            expect(download).to_be_visible()
            assert page.evaluate("""async ({preview,exported})=>{
                const hash=async url=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await (await fetch(url)).arrayBuffer()))).join(',');
                return await hash(preview)===await hash(exported);
            }""",{'preview':image.get_attribute('src'),'exported':download.get_attribute('href')})
            page.set_viewport_size({'width':390,'height':844})
            expect(studio.get_by_role('button',name='Ver prévia')).to_be_visible()
            studio.get_by_role('button',name='Ver prévia').click()
            expect(image).to_be_visible()
            expect(name).not_to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            studio.get_by_role('button',name='Editar',exact=True).click()
            expect(name).to_be_visible()
            page.reload()
            expect(studio.get_by_role('option',name='Modelo de teste')).to_have_count(1)
            expect(studio.get_by_role('option',name='Minha paleta de teste (padrão)')).to_have_count(1)
            assert page.request.get(BASE+'/api/v1/workspaces/'+tid+'/studio/palettes').ok
            browser.close()
        print('Estúdio no Chrome: desktop, celular, paleta, modelo e PNG idêntico à prévia.')
    finally:
        if uid:
            call(AUTH+'update?key=emulator',{'localId':uid,'disableUser':True},{'Authorization':'Bearer owner'})


if __name__=='__main__':
    main()
