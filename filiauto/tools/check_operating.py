"""Focused DOM acceptance; no screenshots or external calls. Synthetic account only."""
from uuid import uuid4
from hashlib import sha256
from time import monotonic
from playwright.sync_api import sync_playwright,expect
from check_v2 import BASE,AUTH,call


def main():
    uid=None
    tid=None
    expect.set_options(timeout=30000)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome')
            context=browser.new_context(viewport={'width':1440,'height':1000})
            page=context.new_page();errors=[]
            page.on('pageerror',lambda _:errors.append('javascript_error'))
            if not {'--app-only','--welcome-only'}.intersection(__import__('sys').argv):
                page.goto(BASE+'/demo')
                nav=page.get_by_role('navigation',name='Demonstração',exact=True)
                nav.get_by_role('button',name='Ofertas',exact=True).click()
                page.get_by_role('button',name='Usar links de exemplo',exact=True).click()
                page.get_by_role('button',name='Processar links',exact=True).click()
                # Navigation must not own or interrupt backend processing.
                page.reload();nav.get_by_role('button',name='Ofertas',exact=True).click()
                add=page.get_by_role('button',name='Adicionar à fila',exact=True)
                expect(add).to_have_count(3,timeout=90000)
                add.first.click(timeout=30000)
                page.get_by_role('button',name='Enviar próxima',exact=True).click()
                expect(page.get_by_text('Publicação simulada',exact=False)).to_be_visible(timeout=90000)
                nav.get_by_role('button',name='Criar arte',exact=True).click()
                page.get_by_role('combobox',name='Produto da arte demonstrativa').select_option(index=1)
                page.get_by_role('button',name='Gerar PNG',exact=True).click()
                download=page.get_by_role('link',name='Baixar PNG',exact=True)
                expect(download).to_be_visible(timeout=90000)
                response=page.request.get(BASE+download.get_attribute('href'))
                assert response.ok and response.body().startswith(b'\x89PNG\r\n\x1a\n')
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                second=browser.new_context();other=second.new_page();other.goto(BASE+'/demo')
                expect(other.get_by_role('heading',name='Sua operação',exact=True)).to_be_visible()
                assert other.request.get(BASE+'/api/v1/demo/state').json()['products']==[]
                second.close()

            email='operating-dom-'+uuid4().hex+'@example.test';password='Senha sintetica operacao Filiauto'
            call(BASE+'/api/v1/auth/register',{'email':email,'password':password,'password_confirmation':password,'display_name':'Pessoa sintética operacional','terms_accepted':True},{'Origin':BASE})
            account=call(AUTH+'signInWithPassword?key=emulator',{'email':email,'password':password,'returnSecureToken':True});uid=account['localId'];tid=sha256(uid.encode()).hexdigest()
            call(AUTH+'update?key=emulator',{'localId':uid,'emailVerified':True},{'Authorization':'Bearer owner'})
            assert page.request.post(BASE+'/api/v1/auth/login',data={'email':email,'password':password},headers={'Origin':BASE}).ok
            page.goto(BASE+'/')
            public_nav=page.get_by_role('navigation',name='Site público')
            page.set_viewport_size({'width':1440,'height':900})
            expect(public_nav.get_by_role('link',name='Minha operação')).to_be_visible()
            expect(page.get_by_role('heading',name='Filiauto, a melhor plataforma para afiliados')).to_be_visible()
            expect(page.get_by_role('link',name='Experimentar o Filiauto')).to_have_attribute('href','/demo')
            def verify_landing():
                assert page.evaluate("""() => {
                    const blocks = [...document.querySelectorAll('.landing-header,.landing-showcase,.landing-features,.landing-plans')];
                    const rects = blocks.map(block => block.getBoundingClientRect());
                    return rects.length === 4 && rects.every(rect =>
                        Math.abs(rect.left + rect.right - document.documentElement.clientWidth) < 3 &&
                        Math.abs(rect.width - rects[0].width) < 3);
                }""")
            verify_landing()
            artwork=page.get_by_alt_text('Arte demonstrativa de tênis esportivo gerada pelo Filiauto')
            artwork.scroll_into_view_if_needed()
            assert artwork.evaluate('image=>image.decode().then(()=>image.naturalWidth===1080&&image.naturalHeight===1080)')
            page.evaluate('scrollTo(0,0)')
            page.emulate_media(reduced_motion='reduce')
            page.get_by_role('button',name='WhatsApp',exact=True).click()
            expect(page.get_by_role('button',name='WhatsApp',exact=True)).to_have_attribute('aria-pressed','true')
            page.set_viewport_size({'width':390,'height':844})
            verify_landing()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            page.set_viewport_size({'width':1440,'height':900})
            page.reload()
            expect(public_nav.get_by_role('link',name='Minha operação')).to_be_visible()
            page.goto(BASE+'/entrar')
            page.wait_for_url(BASE+'/app')
            def verify_welcome(title,step):
                expect(page.get_by_role('heading',name=title,exact=True)).to_be_visible()
                expect(page.locator('.sidebar,.app-topbar,.main-shell')).to_have_count(0)
                expect(page.locator('.welcome-progress .current')).to_have_count(step)
                for width,height in ((390,844),(1440,900)):
                    page.set_viewport_size({'width':width,'height':height})
                    assert page.locator('.welcome-screen').evaluate('el=>el.getBoundingClientRect().height>=innerHeight-1')
                    assert page.locator('.welcome-shell').evaluate('el=>Math.abs(el.getBoundingClientRect().left+el.getBoundingClientRect().right-innerWidth)<3')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')

            verify_welcome('Bem-vindo ao Filiauto!',1)
            page.get_by_role('button',name='Vamos começar').click()
            verify_welcome('Você já trabalha como afiliado?',2)
            page.get_by_text('Já sou afiliado',exact=True).click()
            page.get_by_role('button',name='Continuar').click()
            verify_welcome('Qual é o seu principal nicho?',3)
            for niche in ('Casa e cozinha','Tecnologia','Pets'):
                page.get_by_role('button',name=niche,exact=True).click()
            expect(page.get_by_label('Qual outro nicho?')).to_have_count(0)
            page.get_by_label('Nicho principal').select_option('Tecnologia')
            page.get_by_role('button',name='Continuar').click()
            verify_welcome('Como você prefere suas mensagens?',4)
            page.reload()
            verify_welcome('Como você prefere suas mensagens?',4)
            page.get_by_text('Simples e objetiva',exact=False).click()
            expect(page.get_by_label('Prévia demonstrativa no WhatsApp').get_by_text('Fone Bluetooth sem fio')).to_be_visible()
            page.get_by_text('Personalizada — Pro',exact=False).click()
            expect(page.get_by_role('heading',name='Modelo de mensagem')).to_be_visible()
            editor=page.get_by_label('Seu modelo')
            if editor.count():
                editor.fill('Modelo inicial DOM: *{nome}*\n{link}')
                expect(page.get_by_label('Prévia da mensagem').get_by_text('Modelo inicial DOM:',exact=False)).to_be_visible()
                page.get_by_role('button',name='Salvar modelo',exact=True).click()
                expect(page.get_by_text('Modelo salvo para os próximos envios.')).to_be_visible()
            else:
                expect(page.get_by_role('link',name='Ver opções do Pro')).to_be_visible()
            page.get_by_role('button',name='Continuar').click()
            verify_welcome('O que você deseja alcançar?',5)
            page.get_by_text('Economizar tempo',exact=True).click()
            page.get_by_role('button',name='Continuar').click()
            verify_welcome('Tudo pronto!',5)
            page.get_by_role('button',name='Acessar Filiauto').click()
            expect(page.locator('.main-shell')).to_be_visible()
            page.reload()
            expect(page.locator('.main-shell')).to_be_visible()
            welcome=page.request.get(f'{BASE}/api/v1/workspaces/{tid}/welcome').json()
            assert welcome['status']=='complete' and welcome['answers']['primary']=='Tecnologia'
            if '--welcome-only' in __import__('sys').argv:
                assert not errors
                print('Boas-vindas DOM OK: cinco etapas e conclusão em 1440 e 390 px, recarga, múltiplos nichos, editor compartilhado e acesso ao painel.')
                return
            expect(page.get_by_role('button',name='Primeiros passos')).to_have_count(0)
            root=BASE+'/api/v1/workspaces/'+tid
            headers={'Origin':BASE}
            connection=page.request.post(root+'/channels',data={'name':'Conexão sintética DOM'},headers=headers)
            assert connection.ok
            group=page.request.post(root+'/groups',data={'connection_id':connection.json()['id'],'external_id':'sandbox-offers','name':'Grupo DOM Casa','niche':'Casa','start':'00:00','end':'23:59'},headers=headers)
            assert group.ok
            delayed_reads=[]
            reading_endpoint=root+'/links?before='
            def delay_first_read(route):
                delayed_reads.append(True)
                if len(delayed_reads)==1:
                    page.wait_for_timeout(3400)
                    assert len(delayed_reads)==1
                route.continue_()
            page.route(reading_endpoint,delay_first_read)
            page.goto(BASE+'/app?area=offers')
            navigation=page.get_by_role('navigation',name='Ofertas manuais')
            expect(navigation.get_by_role('button')).to_have_count(3)
            expect(navigation.get_by_role('button',name='Ler links')).to_have_attribute('aria-pressed','true')
            page.wait_for_load_state('networkidle')
            assert len(delayed_reads)==1
            page.unroute(reading_endpoint,delay_first_read)
            navigation.get_by_role('button',name='Histórico').click()
            expect(page.get_by_role('heading',name='Histórico de envios')).to_be_visible()
            expect(navigation.get_by_role('button',name='Histórico')).to_have_attribute('aria-pressed','true')
            navigation.get_by_role('button',name='Enviar ofertas').click()
            expect(page.get_by_role('heading',name='Próximas ofertas')).to_be_visible()
            navigation.get_by_role('button',name='Ler links').click()
            for width,columns in ((1440,3),(390,1)):
                page.set_viewport_size({'width':width,'height':900})
                assert navigation.evaluate('element=>getComputedStyle(element).gridTemplateColumns.split(" ").length')==columns
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            page.set_viewport_size({'width':1440,'height':900})
            expect(page.get_by_role('combobox',name='Grupo de destino',exact=True)).to_have_count(0)
            page.get_by_label('Cole seus links de afiliado, um por linha',exact=True).fill('https://shopee.com.br/product/1/2?affiliate=preservado\ninvalid-link')
            page.get_by_role('button',name='Ler produtos',exact=True).click()
            expect(page.get_by_text('1 links não aceitos',exact=True)).to_be_visible()
            page.locator('summary[aria-label="Ações do produto"]').first.click(timeout=30000)
            page.get_by_role('button',name='Informar dados',exact=True).click(timeout=30000)
            row=page.locator('.operating-product').first
            row.get_by_label('Nome',exact=True).fill('Produto corrigido no próprio fluxo')
            row.get_by_label('Preço (R$)',exact=True).fill('19.90')
            row.get_by_role('button',name='Salvar oferta',exact=True).click()
            expect(row.get_by_text('Produto corrigido no próprio fluxo',exact=True)).to_be_visible()
            page.get_by_role('button',name='Preparar para envio').click()
            page.get_by_role('combobox',name='Grupo de destino',exact=True).select_option(group.json()['id'])
            page.get_by_role('button',name='Adicionar à fila deste grupo',exact=True).click()
            def verify_vertical_operation():
                assert page.evaluate("""() => {
                    const main = document.querySelector('.operation-summary').getBoundingClientRect();
                    const list = document.querySelector('.operation-queue').getBoundingClientRect();
                    return main.bottom <= list.top && Math.abs(main.left - list.left) < 2 &&
                        Math.abs(main.width - list.width) < 2;
                }""")
            page.locator('.operation-summary').wait_for()
            verify_vertical_operation()
            for name in ('Frigideira de teste','Chaleira de teste'):
                offer=page.request.post(root+'/offers',data={'name':name,'price_cents':3290},headers=headers)
                assert offer.ok
                queued=page.request.post(root+'/distribution',data={'offer_id':offer.json()['id'],'destination_id':group.json()['id'],
                    'require_review':True,'stage_only':True},headers=headers)
                assert queued.ok
            upcoming=page.locator('.operation-queue')
            send_buttons=upcoming.get_by_role('button',name='Enviar agora',exact=True)
            expect(send_buttons).to_have_count(3)
            expect(send_buttons.first).to_be_disabled()
            product_names=upcoming.locator('.queue-product-title')
            before=product_names.all_text_contents()
            upcoming.get_by_role('button',name='Embaralhar',exact=True).click()
            expect(page.get_by_text('Fila embaralhada.',exact=True)).to_be_visible()
            shuffled=product_names.all_text_contents()
            assert sorted(before)==sorted(shuffled) and before!=shuffled
            page.reload()
            navigation.get_by_role('button',name='Enviar ofertas').click()
            expect(product_names).to_have_text(shuffled)
            page.get_by_role('button',name='Iniciar envio',exact=True).click()
            deadline=monotonic()+105
            while True:
                response=page.request.get(root+'/distribution')
                assert response.ok
                if any(row['state']=='simulated' for row in response.json()['items']):break
                assert monotonic()<deadline,'O worker ainda não confirmou a primeira publicação simulada.'
                page.wait_for_timeout(1500)
            expect(send_buttons).to_have_count(2)
            expect(send_buttons.first).to_be_enabled()
            expect(send_buttons.last).to_be_enabled()
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            page.set_viewport_size({'width':1440,'height':900})
            page.reload()
            expect(page.locator('.operating-product').first.get_by_text('Produto corrigido no próprio fluxo',exact=True)).to_be_visible()
            assert page.request.get(BASE+'/api/v1/workspaces/'+tid+'/links').json()['items'][0]['product']['url']=='https://shopee.com.br/product/1/2?affiliate=preservado'
            page.goto(BASE+'/app?area=automations')
            expect(page.get_by_role('link',name='Ver Filiauto Pro')).to_be_visible()
            for width in (1440,390):
                page.set_viewport_size({'width':width,'height':900})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            page.set_viewport_size({'width':1440,'height':900})
            expect(page.get_by_text('Produto corrigido no próprio fluxo',exact=True)).to_have_count(0)
            page.goto(BASE+'/app?area=integrations')
            expect(page.get_by_role('button',name='Conectar WhatsApp',exact=True)).to_be_visible()
            expect(page.get_by_role('link',name='Conectar pela API oficial')).to_have_count(0)
            page.goto(BASE+'/app?area=brand&panel=messages')
            preference=page.request.get(root+'/message-preference').json()
            if not preference['enabled']:
                expect(page.get_by_role('link',name='Ver opções do Pro')).to_be_visible()
                catalog=page.request.get(root+'/billing/catalog').json()['plans']
                pro=next(plan for plan in catalog if plan['access_type']!='free' and plan['trial_days']>0)
                checkout=page.request.post(root+'/billing/checkout',headers=headers,data={
                    'plan_id':pro['id'],'plan_version':pro['version'],'interval':'monthly','request_key':uuid4().hex})
                assert checkout.ok,checkout.status
                page.reload()
            editor=page.get_by_role('textbox',name='Seu modelo')
            editor.fill('Oferta do painel: *{nome}*\nDe ~{preco_original}~\n{link}')
            expect(page.get_by_label('Prévia da mensagem').locator('strong',has_text='Fone de ouvido')).to_be_visible()
            expect(page.get_by_label('Prévia da mensagem').locator('s')).to_have_text('R$ 89,90')
            page.get_by_role('button',name='Salvar modelo',exact=True).click()
            expect(page.get_by_text('Modelo salvo para os próximos envios.')).to_be_visible()
            page.reload()
            expect(editor).to_have_value('Oferta do painel: *{nome}*\nDe ~{preco_original}~\n{link}')
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            page.goto(BASE+'/app?area=results')
            expect(page.locator('.results-kpis section')).to_have_count(4)
            expect(page.get_by_role('heading',name='Evolução das comissões',exact=True)).to_be_visible()
            expect(page.get_by_role('heading',name='Produtos mais vendidos',exact=True)).to_be_visible()
            for width in (1440,390):
                page.set_viewport_size({'width':width,'height':900})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            assert not errors
            browser.close()
        print('DOM app OK: lote parcial, correção inline, persistência após recarga, fila no grupo, WhatsApp sem Meta, Resultados desktop/mobile. Sem integrações externas.' if '--app-only' in __import__('sys').argv else 'DOM completo OK: demo isolada/PNG, ofertas, integrações e Resultados desktop/mobile. Sem integrações externas.')
    finally:
        if tid:
            from urllib.request import Request,urlopen
            from urllib.error import HTTPError
            url='http://127.0.0.1:18089/v1/projects/demo-filiauto-development/databases/(default)/documents/affiliateWelcome/'+tid
            try:
                with urlopen(Request(url,method='DELETE',headers={'Authorization':'Bearer owner'}),timeout=5):
                    pass
            except HTTPError as error:
                if error.code!=404:raise
        if uid:call(AUTH+'update?key=emulator',{'localId':uid,'disableUser':True},{'Authorization':'Bearer owner'})


if __name__=='__main__':main()
