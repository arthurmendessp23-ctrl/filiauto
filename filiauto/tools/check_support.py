"""Support/admin browser acceptance ONLY in staging, with disposable owner enrollment."""
import json
from pathlib import Path
import re
import subprocess
from uuid import uuid4
from urllib.request import Request,build_opener,ProxyHandler
from playwright.sync_api import sync_playwright
from check_journey import otp

ROOT=Path(__file__).resolve().parents[2]
BASE='http://127.0.0.1:8770'
AUTH='http://127.0.0.1:29099/identitytoolkit.googleapis.com/v1'
COMPOSE=['docker','compose','-p','filiauto-staging','--env-file','filiauto/docker/staging.env','-f','filiauto/compose.yaml']

def main():
    output=ROOT/'filiauto/test-output';output.mkdir(exist_ok=True)
    opener=build_opener(ProxyHandler({}));password='Senha temporaria de laboratorio'
    def auth(action,data,admin=False):
        request=Request(AUTH+'/accounts:'+action+'?key=emulator',data=json.dumps(data).encode(),headers={'Content-Type':'application/json',**({'Authorization':'Bearer owner'} if admin else {})})
        with opener.open(request,timeout=10) as response:return json.load(response)
    def account():
        email='support-'+uuid4().hex+'@example.test';data=auth('signUp',{'email':email,'password':password,'returnSecureToken':True})
        auth('update',{'localId':data['localId'],'emailVerified':True},True);return email,data['localId']
    customer,cuid=account();administrator,auid=account();enrolled=False
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome');errors=[]
        def login(email):
            context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page()
            page.on('pageerror',lambda error:errors.append(str(error)));page.goto(BASE)
            page.get_by_label('E-mail',exact=True).fill(email);page.get_by_label('Senha',exact=True).fill(password)
            page.get_by_role('button',name='Entrar',exact=True).click();page.get_by_role('heading',name='Tudo pronto para a próxima oferta.').wait_for();return page
        try:
            page=login(customer);tid=page.request.get(BASE+'/api/v1/me').json()['workspaces'][0]['tenant_id']
            # Register only this customer's audit projection before opening the ticket.
            assert page.request.get(BASE+'/api/v1/workspaces/'+tid+'/notifications').ok
            page.get_by_role('button',name='Ajuda e suporte',exact=True).first.click()
            page.get_by_text('Prepare sua primeira oferta',exact=True).click()
            page.get_by_text('Abrir um chamado',exact=True).click()
            page.get_by_label('Assunto',exact=True).fill('Modelo para minha primeira oferta')
            page.get_by_label('Descreva o que aconteceu',exact=True).fill('Quero aprender a salvar as cores do meu modelo, sem alterar o preço do produto.')
            with page.expect_response(lambda response:response.url.endswith('/support/tickets') and response.request.method=='POST') as created:
                page.get_by_role('button',name='Abrir chamado',exact=True).click()
            assert created.value.ok;ticket=created.value.json()
            page.get_by_role('status').filter(has_text='Chamado aberto').wait_for()
            adm=login(administrator)
            # management command refuses an existing owner; never replace one.
            result=subprocess.run(COMPOSE+['exec','-T','backend','python','-m','server.manage','bootstrap','--email',administrator],cwd=ROOT,capture_output=True,text=True,check=True)
            token=next(line for line in result.stdout.splitlines() if re.fullmatch(r'[\w-]{43}',line))
            adm.reload();adm.get_by_role('button',name='Segurança',exact=True).first.click()
            adm.get_by_label('Código de bootstrap',exact=True).fill(token);adm.get_by_role('button',name='Cadastrar autenticador',exact=True).click()
            secret=adm.locator('.secret').inner_text();adm.get_by_label('Código de seis dígitos',exact=True).fill(otp(secret))
            with adm.expect_response(lambda response:response.url.endswith('/platform/claim')) as claim:
                adm.get_by_role('button',name='Confirmar ativação',exact=True).click()
            assert claim.value.ok;enrolled=True
            adm.get_by_role('status').filter(has_text='Autenticador cadastrado').wait_for();assert adm.locator('.secret').count()==0
            adm.reload();adm.get_by_role('button',name='Administração',exact=True).first.click()
            adm.get_by_role('tab',name='Atendimento',exact=True).click()
            adm.get_by_role('button').filter(has_text='Modelo para minha primeira oferta').first.click()
            adm.get_by_label('Resposta ao chamado',exact=True).fill('Abra Meus modelos, escolha a família e salve a identidade. A prévia preserva o produto e o preço informado.')
            adm.get_by_role('button',name='Registrar resposta',exact=True).click()
            adm.get_by_role('status').filter(has_text='Resposta registrada no chamado').wait_for()
            assert adm.request.get(BASE+'/api/v1/workspaces/'+tid+'/integrations').status==404
            adm.get_by_label('Cliente do aviso',exact=True).select_option(tid)
            adm.get_by_label('Título do aviso',exact=True).fill('Bem-vindo ao ambiente de testes')
            adm.get_by_label('Mensagem do aviso',exact=True).fill('As publicações deste ambiente são simuladas. A ajuda está disponível no painel.')
            adm.get_by_role('button',name='Registrar aviso interno',exact=True).click()
            adm.get_by_role('status').filter(has_text='Aviso interno registrado').wait_for()
            for theme in ['light','dark']:
                adm.get_by_label('Tema',exact=True).select_option(theme)
                for width,height,label in [(1440,1000,'desktop'),(390,844,'mobile')]:
                    adm.set_viewport_size({'width':width,'height':height});adm.evaluate('scrollTo(0,0)')
                    adm.screenshot(path=output/(f'support-admin-{theme}.png' if label=='desktop' else f'support-admin-mobile-{theme}.png'),full_page=True)
                    assert adm.evaluate('document.documentElement.scrollWidth<=innerWidth'),'Admin horizontal overflow'
            page.get_by_role('button',name='Atualizar conversa',exact=True).click()
            page.get_by_text('Abra Meus modelos, escolha a família e salve a identidade. A prévia preserva o produto e o preço informado.',exact=True).wait_for()
            for theme in ['light','dark']:
                page.get_by_label('Tema',exact=True).select_option(theme)
                for width,height,label in [(1440,1000,'desktop'),(390,844,'mobile')]:
                    page.set_viewport_size({'width':width,'height':height});page.evaluate('scrollTo(0,0)');page.screenshot(path=output/f'support-{label}-{theme}.png',full_page=True)
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.set_viewport_size({'width':1440,'height':1000});page.get_by_role('button',name='Notificações',exact=True).first.click()
            for _ in range(12):
                page.get_by_role('button',name='Atualizar notificações',exact=True).click()
                if page.get_by_role('heading',name='Resposta no chamado',exact=True).count():break
                page.wait_for_timeout(3000)
            page.get_by_role('heading',name='Resposta no chamado',exact=True).wait_for()
            card=page.locator('article').filter(has=page.get_by_role('heading',name='Resposta no chamado',exact=True))
            card.get_by_role('button',name='Marcar como lida',exact=True).click();card.get_by_text(re.compile('^LIDA')).wait_for()
            page.wait_for_timeout(1500)
            card.get_by_text(re.compile('^LIDA')).wait_for()
            read_state=page.request.get(BASE+'/api/v1/workspaces/'+tid+'/notifications?kind=support').json()['items']
            assert len(read_state)==1 and read_state[0]['read'] is True
            for theme in ['light','dark']:
                page.get_by_label('Tema',exact=True).select_option(theme)
                for width,height,label in [(1440,1000,'desktop'),(390,844,'mobile')]:
                    page.set_viewport_size({'width':width,'height':height});page.evaluate('scrollTo(0,0)');page.screenshot(path=output/f'notifications-{label}-{theme}.png',full_page=True)
                    card.get_by_text(re.compile('^LIDA')).wait_for()
            page.set_viewport_size({'width':1440,'height':1000});card.get_by_role('button',name='Ver detalhes',exact=True).click()
            page.get_by_label('Resposta ao chamado',exact=True).wait_for()
            assert not errors,errors
            (output/'support-state.json').write_text(json.dumps({'tenant_id':tid,'uid':cuid,'ticket_id':ticket['id']}),encoding='utf-8')
            print('H browser OK em staging: ajuda, chamado real, resposta admin com MFA, sem acesso a credenciais do cliente, aviso interno, notificação lida e link direto; capturas desktop/mobile claro/escuro.')
        finally:
            browser.close()
            if enrolled:
                cleanup=('from server.platform import Platform; from server.config import load_profile; p=Platform(load_profile()); '
                    'assert p.profile.name=="staging"; r=p.owner_ref; d=r.get().to_dict() or {}; '
                    f'assert d.get("uid")=={auid!r}; r.delete(); p.revoke({auid!r}); p.db.close()')
                subprocess.run(COMPOSE+['exec','-T','backend','python','-c',cleanup],cwd=ROOT,capture_output=True,check=True)

if __name__=='__main__':main()
