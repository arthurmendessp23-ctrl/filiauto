"""Local browser acceptance; an administrative fixture is allowed only in staging."""
import argparse
import base64
import hashlib
import hmac
import json
from pathlib import Path
import re
import struct
import subprocess
import time
from uuid import uuid4
from urllib.request import ProxyHandler, build_opener
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def otp(secret):
    digest = hmac.new(base64.b32decode(secret), struct.pack('>Q', int(time.time()) // 30), hashlib.sha1).digest()
    i = digest[-1] & 15
    return f'{(struct.unpack(">I", digest[i:i+4])[0] & 0x7fffffff) % 1000000:06d}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--environment', choices=['development', 'staging'], default='development')
    parser.add_argument('--admin', action='store_true')
    args = parser.parse_args()
    stage = args.environment == 'staging'
    if args.admin and not stage:
        parser.error('Administração temporária somente em staging; não substitui contas existentes.')
    base = 'http://127.0.0.1:' + ('8770' if stage else '8769')
    auth = 'http://127.0.0.1:' + ('29099' if stage else '19099')
    project = 'demo-filiauto-' + args.environment
    compose = ['docker', 'compose']
    if stage:
        compose += ['-p', 'filiauto-staging', '--env-file', 'filiauto/docker/staging.env']
    compose += ['-f', 'filiauto/compose.yaml']
    output = ROOT / 'filiauto/test-output'
    (output / 'art').mkdir(parents=True, exist_ok=True)
    email, password = 'visual-' + uuid4().hex + '@example.test', 'Senha temporaria de laboratorio'
    operation = 'Vitrine de demonstração · ' + uuid4().hex[:4]
    enrolled, uid = False, None
    worker_paused = False
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chrome')
        try:
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(base)
            page.locator('#theme').select_option('light')
            page.get_by_role('button', name='Criar conta', exact=True).click()
            page.get_by_label('E-mail', exact=True).fill(email)
            page.get_by_label('Senha', exact=True).fill(password)
            page.get_by_role('button', name='Criar conta', exact=True).click()
            page.get_by_role('status').filter(has_text='logs locais').wait_for()
            with build_opener(ProxyHandler({})).open(f'{auth}/emulator/v1/projects/{project}/oobCodes', timeout=5) as r:
                code = next(row for row in json.load(r)['oobCodes'] if row['email'] == email and row['requestType'] == 'VERIFY_EMAIL')
            # Apply once through the selected emulator, avoiding a second consumption
            # and the internal port embedded in staging's generated action links.
            from urllib.request import Request
            request = Request(auth + '/identitytoolkit.googleapis.com/v1/accounts:update?key=emulator',
                data=json.dumps({'oobCode': code['oobCode']}).encode(), headers={'Content-Type': 'application/json'})
            with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
                assert response.status == 200
            page.goto(base)
            page.get_by_label('E-mail', exact=True).fill(email)
            page.get_by_label('Senha', exact=True).fill(password)
            page.get_by_role('button', name='Entrar', exact=True).click()
            page.get_by_role('heading', name='Tudo pronto para a próxima oferta.').wait_for()
            page.get_by_role('button', name='Segurança', exact=True).click()
            page.get_by_label('Nome da operação', exact=True).fill(operation)
            page.get_by_role('button', name='Salvar nome', exact=True).click()
            page.get_by_role('status').filter(has_text='Nome salvo').wait_for()
            page.reload()
            page.get_by_role('heading', name='Tudo pronto para a próxima oferta.').wait_for()
            if args.admin:
                status = page.request.get(base + '/api/v1/platform/status').json()
                assert not status['owner'], 'A fixture não substitui administradores existentes.'
                uid = page.request.get(base + '/api/v1/me').json()['workspaces'][0]['uid']
                result = subprocess.run(compose + ['exec', '-T', 'backend', 'python', '-m', 'server.manage', 'bootstrap', '--email', email],
                    cwd=ROOT, text=True, capture_output=True, check=True)
                token = next(line for line in result.stdout.splitlines() if re.fullmatch(r'[\w-]{43}', line))
                page.get_by_role('button', name='Segurança', exact=True).click()
                page.get_by_label('Código de bootstrap', exact=True).fill(token)
                page.get_by_role('button', name='Cadastrar autenticador', exact=True).click()
                secret = page.locator('.secret').inner_text()
                page.get_by_label('Código de seis dígitos', exact=True).fill(otp(secret))
                with page.expect_response(lambda response: response.url.endswith('/platform/claim')) as claim:
                    page.get_by_role('button', name='Confirmar ativação', exact=True).click()
                assert claim.value.status == 200
                enrolled = True
                page.get_by_role('status').filter(has_text='Autenticador cadastrado').wait_for()
                assert page.locator('.secret').count() == 0
                page.reload()
                page.get_by_role('button', name='Administração', exact=True).click()
                page.get_by_role('heading', name='Operações cadastradas').wait_for()
                for state in ('suspended', 'active'):
                    page.locator('.admin .row-list .list-row').filter(has_text=operation).click()
                    page.get_by_label('Estado da conta').select_option(state)
                    page.get_by_label('Motivo da alteração').fill('Ensaio de suspensão e reativação somente da fixture')
                    with page.expect_response(lambda response: '/platform/clients/' in response.url and response.request.method == 'PATCH') as changed:
                        page.get_by_role('button', name='Salvar cliente', exact=True).click()
                    assert changed.value.status == 200
                    page.get_by_role('status').filter(has_text='Configurações do cliente atualizadas').wait_for()
                    page.get_by_label('Estado da conta').wait_for(state='detached')
                page.locator('.admin .row-list .list-row').filter(has_text=operation).click()
                page.get_by_label('Estado da conta').wait_for()
                page.screenshot(path=output / 'admin-clients.png', full_page=True, animations="disabled")
                page.get_by_role('tab', name='Planos e benefícios').click()
                page.get_by_label('Nome do plano', exact=True).fill('Plano de laboratório · sem cobrança')
                page.get_by_label('Benefícios, um por linha').fill('Preparação de ofertas\nEstúdio Vitrine Moderna')
                page.get_by_role('button', name='Salvar plano', exact=True).click()
                page.get_by_role('status').filter(has_text='nova versão').wait_for()
                page.screenshot(path=output / 'admin-plans.png', full_page=True, animations="disabled")
            page.get_by_role('button', name='Minha marca', exact=True).click()
            page.get_by_label('Nome da marca', exact=True).fill('Vitrine · demonstração')
            page.get_by_label('Logomarca', exact=True).set_input_files(ROOT/'filiauto/test-output/art/demo-logo.png')
            page.get_by_role('button', name='Salvar identidade', exact=True).click()
            page.get_by_role('status').filter(has_text='Identidade visual salva').wait_for()
            page.reload()
            page.get_by_role('button', name='Minha marca', exact=True).click()
            assert page.get_by_label('Nome da marca', exact=True).input_value() == 'Vitrine · demonstração'
            for theme in ('light', 'dark'):
                page.locator('#theme').select_option(theme)
                for label,width in (('desktop',1440),('mobile',390)):
                    page.set_viewport_size({'width':width,'height':1000})
                    page.screenshot(path=output/f'brand-{label}-{theme}.png',full_page=True,animations='disabled')
            page.set_viewport_size({'width':1440,'height':1000})
            page.locator('#theme').select_option('light')
            page.get_by_role('button', name='Visão geral', exact=True).click()
            page.get_by_role('button',name='Recolher menu',exact=True).click()
            page.screenshot(path=output/'dashboard-collapsed.png',full_page=True,animations='disabled')
            page.get_by_role('button',name='Expandir menu',exact=True).click()
            page.get_by_label('Link da Shopee',exact=True).fill('https://shopee.com.br/product/1/2')
            page.get_by_role('button',name=re.compile('^Preparar oferta')).click()
            assert page.get_by_label('Link completo do produto').input_value() == 'https://shopee.com.br/product/1/2'
            page.get_by_label('Link completo do produto').fill('https://shopee.com.br/product/1/2')
            page.get_by_role('button', name='Consultar produto', exact=True).click()
            page.get_by_role('status').filter(has_text='credenciais').wait_for()
            page.get_by_label('Nome do produto', exact=True).fill('Fone de ouvido · demonstração')
            page.get_by_label('Preço em reais').fill('129.90')
            page.get_by_label('Título na arte').fill('Som para o seu dia')
            page.get_by_label('Nicho', exact=True).fill('Eletrônicos')
            page.get_by_label('Foto do produto').set_input_files(ROOT / 'filiauto/tests/fixtures/headphones.jpg')
            page.get_by_role('button', name='Gerar texto', exact=True).click()
            page.get_by_label('Mensagem promocional', exact=True).fill('Produto demonstrativo\nPreço ilustrativo: R$ 129,90\nConfira as condições no anúncio.')
            page.get_by_role('button', name='Salvar rascunho', exact=True).click()
            page.get_by_role('status').filter(has_text='Rascunho salvo').wait_for()
            page.get_by_label('Remover fundo branco nas bordas').check()
            subprocess.run(compose + ['stop', 'worker'], cwd=ROOT, check=True, capture_output=True)
            worker_paused = True
            page.get_by_role('button', name='Gerar arte', exact=True).click()
            page.get_by_role('button', name='Cancelar geração', exact=True).wait_for()
            for theme in ('light', 'dark'):
                page.locator('#theme').select_option(theme)
                for label, width in (('desktop', 1440), ('mobile', 390)):
                    page.set_viewport_size({'width': width, 'height': 1000})
                    page.screenshot(path=output / ('cancel-' + label + '-' + theme + '.png'), full_page=True, animations='disabled')
            page.get_by_role('button', name='Cancelar geração', exact=True).click()
            page.get_by_role('status').filter(has_text='Geração cancelada').wait_for()
            subprocess.run(compose + ['start', 'worker'], cwd=ROOT, check=True, capture_output=True)
            worker_paused = False
            page.set_viewport_size({'width': 1440, 'height': 1000})
            page.locator('#theme').select_option('light')
            page.get_by_role('button', name='Gerar arte', exact=True).click()
            page.get_by_alt_text('Arte promocional gerada').wait_for(timeout=60000)
            first_art = page.get_by_alt_text('Arte promocional gerada').get_attribute('src')
            page.get_by_label('Título na arte').fill('Som que acompanha você')
            assert page.get_by_alt_text('Arte promocional gerada').count() == 0
            assert page.get_by_role('link',name='Baixar PNG').count() == 0
            page.get_by_role('button',name='Gerar arte',exact=True).click()
            page.get_by_alt_text('Arte promocional gerada').wait_for(timeout=60000)
            assert page.get_by_alt_text('Arte promocional gerada').get_attribute('src') != first_art
            for theme in ('light','dark'):
                page.locator('#theme').select_option(theme)
                for label,width in (('desktop',1440),('mobile',390)):
                    page.set_viewport_size({'width':width,'height':1000})
                    if label=='mobile':page.get_by_alt_text('Arte promocional gerada').scroll_into_view_if_needed()
                    page.screenshot(path=output/f'studio-{label}-{theme}.png',full_page=label=='desktop',animations='disabled')
            page.set_viewport_size({'width':1440,'height':1000})
            page.locator('#theme').select_option('light')
            page.screenshot(path=output / 'studio-desktop.png', full_page=True, animations="disabled")
            png = page.request.get(base + page.get_by_role('link', name='Baixar PNG').get_attribute('href'))
            assert png.ok
            (output / 'art/from-worker.png').write_bytes(png.body())
            page.get_by_role('button', name='Minhas ofertas', exact=True).click()
            page.get_by_role('button', name='Favoritar', exact=True).click()
            page.get_by_role('button', name='Remover favorito').wait_for()
            tid_for_library = page.request.get(base+'/api/v1/me').json()['workspaces'][0]['tenant_id']
            api_root = base+'/api/v1/workspaces/'+tid_for_library
            identity = page.request.get(api_root+'/brand').json()
            (output/'visual-state.json').write_text(json.dumps({'tenant_id':tid_for_library,'brand':identity}),encoding='utf-8')
            fixture_names = [('phone','Celular','Eletrônicos',99990),('appliance','Forno elétrico','Casa',34990),('sneaker','Calçado','Moda',19990),('beauty','Cosmético','Beleza',6990),('headphones','Fone de ouvido','Eletrônicos',12990)]
            assets = {}
            for filename,_,_,_ in fixture_names:
                uploaded=page.request.post(api_root+'/media',data=(ROOT/f'filiauto/tests/fixtures/{filename}.jpg').read_bytes(),headers={'Origin':base,'Content-Type':'image/jpeg'})
                assert uploaded.ok
                assets[filename]=uploaded.json()['id']
            for i in range(25):
                filename,name,niche,price=fixture_names[i%5]
                result=page.request.post(api_root+'/offers',data={**identity,'name':f'{name} · demonstração {i:02}', 'niche':niche,'price_cents':price+i,'photo_asset':assets[filename]},headers={'Origin':base})
                assert result.ok
            page.get_by_role('button',name='Visão geral',exact=True).click()
            page.get_by_role('button',name='Minhas ofertas',exact=True).click()
            page.get_by_role('button',name='Abrir oferta',exact=True).first.wait_for()
            page.get_by_label('Pesquisar ofertas',exact=True).fill('Celular')
            page.get_by_text('5 ofertas encontradas',exact=True).wait_for()
            page.get_by_label('Pesquisar ofertas',exact=True).fill('')
            page.get_by_text('26 ofertas encontradas',exact=True).wait_for()
            page.get_by_role('button',name='Próxima',exact=True).click()
            page.get_by_text('Página 2 de 3',exact=True).wait_for()
            page.get_by_role('button',name='Anterior',exact=True).click()
            page.get_by_text('Página 1 de 3',exact=True).wait_for()
            page.get_by_label('Só favoritos',exact=True).check()
            page.get_by_text('1 oferta encontrada',exact=True).wait_for()
            page.get_by_label('Só favoritos',exact=True).uncheck()
            page.get_by_text('26 ofertas encontradas',exact=True).wait_for()
            # Real bulk operations: duplicate then archive the copy; 26 active + one archived.
            page.get_by_role('checkbox',name='Selecionar Celular · demonstração 20',exact=True).check()
            page.get_by_role('button',name='Duplicar',exact=True).click()
            page.get_by_text('27 ofertas encontradas',exact=True).wait_for()
            page.get_by_role('checkbox',name='Selecionar Celular · demonstração 20',exact=True).first.check()
            page.get_by_role('button',name='Arquivar',exact=True).click()
            page.get_by_text('26 ofertas encontradas',exact=True).wait_for()
            page.get_by_role('checkbox',name='Selecionar Cosmético · demonstração 23',exact=True).check()
            page.get_by_role('checkbox',name='Selecionar Calçado · demonstração 22',exact=True).check()
            page.get_by_role('button',name='Arquivar',exact=True).click()
            page.get_by_text('24 ofertas encontradas',exact=True).wait_for()
            page.get_by_text('Filtros da biblioteca',exact=True).click()
            page.get_by_label('Status',exact=True).select_option('archived')
            page.get_by_text('3 ofertas encontradas',exact=True).wait_for()
            page.get_by_role('checkbox',name='Selecionar Cosmético · demonstração 23',exact=True).check()
            page.get_by_role('checkbox',name='Selecionar Calçado · demonstração 22',exact=True).check()
            page.get_by_role('button',name='Restaurar',exact=True).click()
            page.get_by_text('1 oferta encontrada',exact=True).wait_for()
            page.get_by_label('Status',exact=True).select_option('draft')
            page.get_by_text('26 ofertas encontradas',exact=True).wait_for()
            page.get_by_text('Filtros da biblioteca',exact=True).click()
            (output/'visual-state.json').write_text(json.dumps({'tenant_id':tid_for_library,'brand':identity,'expected_offer_count':27}),encoding='utf-8')
            page.get_by_role('button',name='Garimpo',exact=True).click()
            page.get_by_role('button',name='+ Criar perfil',exact=True).click()
            page.get_by_label('Nome do perfil',exact=True).fill('Cozinha · laboratório sem integração')
            page.get_by_label('Nicho personalizado',exact=True).fill('Casa e cozinha')
            page.get_by_label('Palavras-chave, separadas por vírgula',exact=True).fill('cafeteira, air fryer')
            page.get_by_label('Comissão mínima estimada (R$)',exact=True).fill('5')
            page.get_by_role('button',name='Salvar perfil',exact=True).click()
            page.get_by_role('status').filter(has_text='Perfil salvo.').wait_for()
            page.get_by_role('button',name='Buscar produtos',exact=True).click()
            page.get_by_role('status').filter(has_text='Configure a credencial Shopee').wait_for()
            assert page.locator('.scout-result').count()==0,'No invented catalogue on missing integration.'
            page.reload()
            page.get_by_role('button',name='Garimpo',exact=True).click()
            page.get_by_label('Perfil de busca',exact=True).select_option(label='Cozinha · laboratório sem integração')
            page.get_by_role('button',name='Destinos e nichos',exact=True).click()
            page.get_by_role('button',name='Nichos',exact=True).click()
            page.get_by_role('button',name='+ Novo nicho',exact=True).click()
            page.get_by_label('Nome do nicho',exact=True).fill('Casa e cozinha · laboratório')
            page.get_by_label('Termos do nicho',exact=True).fill('cafeteira, air fryer')
            page.get_by_role('button',name='Salvar nicho',exact=True).click()
            page.get_by_role('status').filter(has_text='Nicho salvo.').wait_for()
            page.get_by_role('button',name='Destinos',exact=True).click()
            page.get_by_role('button',name='+ Novo destino',exact=True).click()
            page.get_by_label('Nome do destino',exact=True).fill('Vitrine de testes · sem envio real')
            page.get_by_label('Canal',exact=True).select_option('simulation')
            page.get_by_label('Estado do destino',exact=True).select_option('active')
            page.get_by_role('button',name='Salvar destino',exact=True).click()
            page.get_by_role('status').filter(has_text='Destino salvo.').wait_for()
            page.get_by_role('button',name='Conferir oferta',exact=True).click()
            page.get_by_label('Buscar oferta salva',exact=True).fill('demonstração')
            page.get_by_role('button',name='Buscar na biblioteca',exact=True).click()
            page.get_by_label('Oferta para conferir',exact=True).wait_for()
            page.get_by_role('button',name='Explicar compatibilidade',exact=True).click()
            page.get_by_role('heading',name='Atende às regras da oferta',exact=True).wait_for()
            page.get_by_text('Somente execução simulada local. Não há envio real.',exact=True).first.wait_for()
            for theme in ('light','dark'):
                page.locator('#theme').select_option(theme)
                for label,width in (('desktop',1440),('mobile',390)):
                    page.set_viewport_size({'width':width,'height':1000})
                    page.locator('.compatibility-result').evaluate("el=>el.scrollIntoView({block:'start'})")
                    page.screenshot(path=output/f'compatibility-{label}-{theme}.png',full_page=label=='desktop',animations='disabled')
            page.set_viewport_size({'width':1440,'height':1000})
            page.get_by_role('button',name='Fila de teste',exact=True).click()
            page.get_by_label('Pesquisar oferta salva',exact=True).fill('demonstração')
            page.get_by_role('button',name='Buscar oferta para a fila',exact=True).click()
            page.get_by_label('Destino da simulação',exact=True).wait_for()
            page.get_by_role('button',name='Adicionar ao simulador',exact=True).click()
            page.locator('.queue-row .tag').filter(has_text='Aguardando revisão').first.wait_for()
            page.get_by_role('button',name='Aprovar simulação',exact=True).click()
            page.get_by_role('button',name='Retomar simulador',exact=True).click()
            page.locator('.queue-row .tag').filter(has_text='Simulação concluída').first.wait_for(timeout=90000)
            page.get_by_label('Oferta selecionada',exact=True).select_option(index=1)
            page.get_by_role('button',name='Adicionar ao simulador',exact=True).click()
            page.get_by_role('button',name='Cancelar tarefa',exact=True).click()
            page.locator('.queue-row .tag').filter(has_text='Cancelada').first.wait_for()
            page.get_by_role('button',name='Atendimento privado',exact=True).click()
            page.get_by_text('Adicionar conexão',exact=True).click()
            page.get_by_label('Nome da conexão',exact=True).fill('Simulador privado de laboratório')
            page.get_by_role('button',name='Salvar conexão de teste',exact=True).click()
            page.get_by_label('Nome do remetente',exact=True).fill('Remetente sintético de laboratório')
            page.get_by_label('Número autorizado',exact=True).fill('+5511999990000')
            page.get_by_role('button',name='Autorizar remetente',exact=True).click()
            page.get_by_role('status').filter(has_text='Remetente autorizado').wait_for()
            page.get_by_label('Remetente do evento de teste',exact=True).fill('+5511999990001')
            page.get_by_label('Texto recebido no simulador',exact=True).fill('2')
            page.get_by_role('button',name='Processar evento simulado',exact=True).click()
            page.get_by_role('status').filter(has_text='Evento de teste processado').wait_for()
            assert page.locator('.private-conversation').count()==0
            page.get_by_label('Remetente do evento de teste',exact=True).fill('+5511999990000')
            page.get_by_label('Texto recebido no simulador',exact=True).fill('2')
            page.get_by_role('button',name='Processar evento simulado',exact=True).click()
            page.get_by_text('Envie o link da Shopee para gerar sua mensagem.',exact=True).wait_for()
            page.get_by_label('Texto recebido no simulador',exact=True).fill('https://shopee.com.br/product/1/2')
            page.get_by_role('button',name='Processar evento simulado',exact=True).click()
            page.get_by_text('Não foi possível concluir. Confira o link e a integração e tente novamente. Nenhum envio real.',exact=True).wait_for(timeout=30000)
            page.get_by_role('button',name='Automações',exact=True).click()
            page.get_by_role('button',name='+ Nova automação',exact=True).click()
            page.get_by_label('Nome da automação',exact=True).fill('Rotina de laboratório · sem envio real')
            page.get_by_role('checkbox',name=re.compile('Vitrine de testes.*simulador ativo')).check()
            page.get_by_role('checkbox',name=re.compile('Autorizo preparar rascunhos')).check()
            page.get_by_role('checkbox',name='Ativar esta rotina',exact=True).check()
            with page.expect_response(lambda r:r.url.endswith('/automations') and r.request.method=='POST') as auto_saved:
                page.get_by_role('button',name='Salvar automação',exact=True).click()
            assert auto_saved.value.status==200
            automation=auto_saved.value.json()
            page.get_by_role('button',name='Histórico da rotina',exact=True).click()
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                response=page.request.get(base+'/api/v1/workspaces/'+tid_for_library+'/automations/'+automation['id']+'/history')
                if response.ok and response.json()['items']:break
                page.wait_for_timeout(500)
            assert response.ok and response.json()['items'],'Automation did not run in worker.'
            page.get_by_role('button',name='Atualizar histórico',exact=True).click()
            page.get_by_role('heading',name='Rodadas de preparação',exact=True).wait_for()
            page.get_by_role('button',name='Calendário',exact=True).click()
            future=page.evaluate("""()=>{const d=new Date(Date.now()+2*3600000);const pad=x=>String(x).padStart(2,'0');return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`}""")
            later=page.evaluate("""value=>{const d=new Date(value);d.setHours(d.getHours()+1);const pad=x=>String(x).padStart(2,'0');return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`}""",future)
            page.get_by_role('button',name='+ Lembrete assistido',exact=True).click()
            page.get_by_label('Pesquisar oferta do lembrete',exact=True).fill('demonstração')
            page.get_by_role('button',name='Encontrar oferta',exact=True).click()
            page.get_by_label('Horário do lembrete',exact=True).fill(future)
            page.get_by_label('Nota para quem publica',exact=True).fill('Lembrete de laboratório: ação humana, sem envio real.')
            page.get_by_role('button',name='Salvar lembrete assistido',exact=True).click()
            page.get_by_role('status').filter(has_text='Lembrete assistido salvo').wait_for()
            page.get_by_label('Data de referência',exact=True).fill(future[:10])
            page.get_by_role('button',name='Dia',exact=True).click()
            page.locator('.calendar-event.assisted').first.click()
            page.get_by_role('heading',name='Detalhes do planejamento',exact=True).wait_for()
            page.get_by_label('Reagendar',exact=True).fill(later)
            page.get_by_role('button',name='Salvar novo horário',exact=True).click()
            page.get_by_role('status').filter(has_text='Horário alterado.').wait_for()
            page.get_by_label('Data de referência',exact=True).fill(later[:10])
            page.locator('.calendar-event.assisted').first.click()
            page.get_by_role('button',name='Concluir lembrete assistido',exact=True).click()
            page.get_by_role('status').filter(has_text='Lembrete encerrado pelo usuário').wait_for()
            for view in ('Dia','Semana','Mês'):
                page.get_by_role('button',name=view,exact=True).click()
                for theme in ('light','dark'):
                    page.locator('#theme').select_option(theme)
                    for label,width in (('desktop',1440),('mobile',390)):
                        page.set_viewport_size({'width':width,'height':1000})
                        if label=='desktop':page.evaluate('window.scrollTo(0,0)')
                        else:page.locator('.calendar-surface').evaluate("el=>el.scrollIntoView({block:'start'})")
                        page.screenshot(path=output/f'calendar-{view}-{label}-{theme}.png',full_page=label=='desktop',animations='disabled')
                for width in (360,390,430,768,1024,1280,1440):
                    page.set_viewport_size({'width':width,'height':1000})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'Calendar document overflow at {width}'
            page.set_viewport_size({'width':1440,'height':1000})
            page.get_by_role('button',name='Meus modelos',exact=True).click()
            page.get_by_role('button',name='+ Novo modelo',exact=True).click()
            page.get_by_label('Nome do modelo',exact=True).fill('Premium · laboratório')
            page.get_by_label('Família visual',exact=True).select_option('premium_minimalista')
            page.get_by_text('Ajustar produto na área segura',exact=True).click()
            slider=page.get_by_label('Tamanho do produto',exact=True)
            slider.press('Home')
            for _ in range(6):slider.press('ArrowRight')
            assert abs(float(slider.input_value())-.8)<.001
            page.get_by_role('checkbox',name='Usar identidade própria no modelo',exact=True).check()
            page.get_by_label('Marca do modelo',exact=True).wait_for()
            with page.expect_response(lambda r:r.url.endswith('/templates/arts') and r.request.method=='POST') as saved_template:
                page.get_by_role('button',name='Salvar versão do modelo',exact=True).click()
            assert saved_template.value.status==200
            art_template=saved_template.value.json()
            page.get_by_label('Pesquisar produto para prévia',exact=True).fill('demonstração')
            page.get_by_role('button',name='Buscar produto para prévia',exact=True).click()
            page.get_by_role('button',name='Gerar prévia PNG',exact=True).click()
            preview=page.get_by_alt_text('Prévia real do template',exact=True)
            preview.wait_for(timeout=30000);preview.evaluate('img=>img.decode()')
            for theme in ('light','dark'):
                page.locator('#theme').select_option(theme)
                for label,width in (('desktop',1440),('mobile',390)):
                    page.set_viewport_size({'width':width,'height':1000})
                    if label=='desktop':page.evaluate('window.scrollTo(0,0)')
                    else:preview.scroll_into_view_if_needed()
                    page.screenshot(path=output/f'template-preview-{label}-{theme}.png',full_page=label=='desktop',animations='disabled')
            page.set_viewport_size({'width':1440,'height':1000})
            page.get_by_label('Chamada padrão (opcional)',exact=True).fill('Calçado em destaque')
            page.get_by_role('button',name='Salvar versão do modelo',exact=True).click()
            page.get_by_role('status').filter(has_text='Modelo salvo com nova versão.').wait_for()
            page.get_by_role('button',name='Histórico do modelo',exact=True).click()
            page.get_by_role('button',name='Restaurar versão 1',exact=True).click()
            page.get_by_role('status').filter(has_text='Versão anterior restaurada').wait_for()
            page.get_by_role('button',name='Modelos de mensagem',exact=True).click()
            page.get_by_role('button',name='+ Novo modelo',exact=True).click()
            page.get_by_label('Nome do modelo',exact=True).fill('Texto · laboratório')
            page.get_by_label('Texto do modelo',exact=True).fill('{nome}\n{preco}\nCupom: {cupom}\n{link}')
            with page.expect_response(lambda r:r.url.endswith('/templates/messages') and r.request.method=='POST') as saved_message:
                page.get_by_role('button',name='Salvar versão do modelo',exact=True).click()
            assert saved_message.value.status==200
            message_template=saved_message.value.json()
            page.get_by_label('Pesquisar produto para mensagem',exact=True).fill('demonstração')
            page.get_by_role('button',name='Buscar produto da mensagem',exact=True).click()
            page.get_by_role('button',name='Visualizar mensagem do modelo',exact=True).click()
            message_preview=page.get_by_label('Mensagem resultante',exact=True)
            message_preview.wait_for()
            assert 'Cupom' not in message_preview.input_value() and 'R$' in message_preview.input_value()
            page.get_by_role('button',name='Destinos e nichos',exact=True).click()
            page.get_by_role('button',name='Nichos',exact=True).click()
            page.get_by_role('button',name='Editar nicho',exact=True).click()
            page.get_by_label('Modelo de arte padrão',exact=True).select_option(art_template['id'])
            page.get_by_label('Modelo de mensagem padrão',exact=True).select_option(message_template['id'])
            page.get_by_role('button',name='Salvar nicho',exact=True).click()
            page.get_by_role('status').filter(has_text='Nicho salvo.').wait_for()
            for section,slug in (('Meus modelos','templates'),('Calendário','calendar'),('Automações','automations'),('Fila de teste','distribution'),('Atendimento privado','private-bot'),('Destinos e nichos','destinations'),('Garimpo','scout'),('Minhas ofertas','library'),('Minha marca','brand'),('Integrações','integrations'),('Arquivos e limites','storage'),('Visão geral','dashboard')):
                page.set_viewport_size({'width':1440,'height':1000})
                page.get_by_role('button',name=section,exact=True).click()
                if section=='Minhas ofertas':page.get_by_role('button',name='Abrir oferta',exact=True).first.wait_for()
                if section=='Minhas ofertas':
                    page.locator('.offer-photo img').evaluate_all("imgs=>Promise.all(imgs.map(img=>{img.loading='eager';return img.decode()}))")
                    print('Library photo check:',page.locator('.offer-photo img').first.evaluate("img=>({loaded:img.complete,height:Math.round(img.getBoundingClientRect().height),fit:getComputedStyle(img).objectFit})"))
                if section=='Minha marca':page.get_by_label('Nome da marca',exact=True).wait_for()
                if section=='Integrações':page.get_by_role('heading',name='Seu provedor, seus limites.',exact=True).wait_for()
                if section=='Arquivos e limites':page.get_by_role('meter',name='Armazenamento utilizado').wait_for()
                if section=='Garimpo':page.get_by_label('Perfil de busca',exact=True).wait_for()
                if section=='Destinos e nichos':page.get_by_role('button',name='Conferir oferta',exact=True).wait_for()
                if section=='Atendimento privado':page.get_by_role('heading',name='Respostas simuladas',exact=True).wait_for()
                if section=='Fila de teste':page.get_by_role('heading',name='Tarefas da operação',exact=True).wait_for()
                if section=='Automações':page.get_by_role('button',name='Histórico da rotina',exact=True).wait_for()
                if section=='Calendário':page.get_by_role('region',name='Agenda de publicações',exact=True).wait_for()
                if section=='Meus modelos':page.get_by_role('heading',name='Modelos que trabalham com seu produto.',exact=True).wait_for()
                for theme in ('light','dark'):
                    page.locator('#theme').select_option(theme)
                    for label,width in (('desktop',1440),('mobile',390)):
                        page.set_viewport_size({'width':width,'height':1000})
                        if section=='Visão geral':page.get_by_text('26',exact=True).wait_for()
                        page.evaluate('window.scrollTo(0,0)')
                        page.screenshot(path=output/f'{slug}-{label}-{theme}.png',full_page=label=='desktop',animations='disabled')
                        if section=='Integrações':
                            page.get_by_role('heading',name='Seu provedor, seus limites.',exact=True).scroll_into_view_if_needed()
                            page.screenshot(path=output/f'ai-{label}-{theme}.png',animations='disabled')
                if section=='Minhas ofertas':
                    page.set_viewport_size({'width':1440,'height':1000})
                    page.get_by_role('button',name='Lista',exact=True).click()
                    page.screenshot(path=output/'library-list.png',full_page=True,animations='disabled')
                    page.get_by_text('Filtros da biblioteca',exact=True).click()
                    page.get_by_label('Nicho',exact=True).select_option('Beleza')
                    page.get_by_text('5 ofertas encontradas',exact=True).wait_for()
                    page.get_by_label('Ordenar',exact=True).select_option('price_asc')
                    for theme in ('light','dark'):
                        page.locator('#theme').select_option(theme)
                        for label,width in (('desktop',1440),('mobile',390)):
                            page.set_viewport_size({'width':width,'height':1000})
                            page.screenshot(path=output/f'library-list-{label}-{theme}.png',full_page=label=='desktop',animations='disabled')
                    page.get_by_label('Nicho',exact=True).select_option('')
            page.set_viewport_size({'width':390,'height':844})
            page.get_by_role('button',name='Mais',exact=True).click()
            page.get_by_role('dialog').wait_for()
            page.screenshot(path=output/'mobile-navigation.png',animations='disabled')
            page.get_by_role('button',name='Fechar navegação',exact=True).click()
            # Leave the synthetic routine paused after its worker evidence is captured.
            data=json.loads(auto_saved.value.request.post_data)
            data['enabled']=False
            assert page.request.put(base+'/api/v1/workspaces/'+tid_for_library+'/automations/'+automation['id'],
                data=data,headers={'Origin':base}).ok
            page.set_viewport_size({'width':1440,'height':1000})
            page.get_by_role('button', name='Visão geral', exact=True).click()
            page.get_by_text('26',exact=True).wait_for()
            page.screenshot(path=output / 'dashboard-desktop.png', full_page=True, animations="disabled")
            for section in ('Visão geral', 'Minhas ofertas', 'Minha marca', 'Integrações', 'Arquivos e limites','Minha equipe', 'Segurança'):
                page.get_by_role('button', name=section, exact=True).click()
                for theme in ('light', 'dark'):
                    page.locator('#theme').select_option(theme)
                    for width in (360, 390, 430, 768, 1024, 1440, 1920):
                        page.set_viewport_size({'width': width, 'height': 1000})
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (section, theme, width)
            page.get_by_role('button', name='Visão geral', exact=True).click()
            page.get_by_text('26',exact=True).wait_for()
            page.set_viewport_size({'width': 390, 'height': 844})
            for theme in ('light', 'dark'):
                page.locator('#theme').select_option(theme)
                page.screenshot(path=output / ('dashboard-mobile-' + theme + '.png'), animations="disabled")
            # A second independent client must not see this tenant, media or offer.
            me = page.request.get(base + '/api/v1/me').json()
            tid = me['workspaces'][0]['tenant_id']
            offers = page.request.get(base + '/api/v1/workspaces/' + tid + '/offers').json()
            # Client payload contract only: no provider call and no extra persistent draft.
            page.set_viewport_size({'width':1440,'height':1000})
            page.get_by_role('button',name=re.compile(r'^\+ Nova oferta$')).click()
            page.get_by_role('button',name='Links em lote',exact=True).click()
            batch_payloads = []
            query_pattern = '**/api/v1/workspaces/'+tid+'/lookup'
            offers_pattern = '**/api/v1/workspaces/'+tid+'/offers'
            def mock_batch_lookup(route):
                route.fulfill(json={'id':'','name':'Produto simulado · contrato de marca', 'price_cents':100,
                    'url':route.request.post_data_json['url'],'photo_asset':offers[0]['photo_asset'],
                    'source':'manual','brand':'Marca do adaptador','color':'#000000','message':''})
            def capture_batch_save(route):
                if route.request.method != 'POST':
                    route.continue_(); return
                payload = route.request.post_data_json
                batch_payloads.append(payload)
                route.fulfill(json={'id':uuid4().hex,**payload})
            page.route(query_pattern,mock_batch_lookup)
            page.route(offers_pattern,capture_batch_save)
            try:
                page.get_by_label('Links da Shopee',exact=True).fill('https://shopee.com.br/product/11/22\nhttps://shopee.com.br/product/33/44')
                page.get_by_role('button',name='Consultar e salvar lote',exact=True).click()
                page.get_by_role('status').filter(has_text='Salvo · Produto simulado').wait_for()
                assert len(batch_payloads)==2
                for payload in batch_payloads:
                    assert all(payload[field]==identity[field] for field in ('brand','color','secondary_color','logo_asset'))
                print('Batch brand contract OK: two simulated lookup/save responses, no provider call.')
            finally:
                page.unroute(query_pattern,mock_batch_lookup)
                page.unroute(offers_pattern,capture_batch_save)
            other = browser.new_context()
            other_email = 'isolated-' + uuid4().hex + '@example.test'
            response = other.request.post(base + '/api/v1/auth/register', data={'email': other_email, 'password': password}, headers={'Origin': base})
            assert response.status == 201
            opener = build_opener(ProxyHandler({}))
            with opener.open(f'{auth}/emulator/v1/projects/{project}/oobCodes') as response:
                code = next(row for row in json.load(response)['oobCodes'] if row['email'] == other_email)
            request = Request(auth + '/identitytoolkit.googleapis.com/v1/accounts:update?key=emulator',
                data=json.dumps({'oobCode': code['oobCode']}).encode(), headers={'Content-Type': 'application/json'})
            with opener.open(request) as response:
                assert response.status == 200
            assert other.request.post(base + '/api/v1/auth/login', data={'email': other_email, 'password': password}, headers={'Origin': base}).ok
            assert other.request.get(base + '/api/v1/me').json()['workspaces'][0]['tenant_id'] != tid
            for path in ('', '/offers', '/media/' + offers[0]['photo_asset']):
                assert other.request.get(base + '/api/v1/workspaces/' + tid + path).status == 404
            other.close()
            page.get_by_role('button', name='Sair', exact=True).click()
            page.get_by_role('heading', name='Entre no Filiauto').wait_for()
            page.set_viewport_size({'width': 1440, 'height': 1000})
            page.locator('#theme').select_option('light')
            page.screenshot(path=output / 'access-desktop.png')
            page.goto(base + '/demo')
            page.get_by_text('DEMONSTRAÇÃO · DADOS ILUSTRATIVOS').wait_for()
            assert not errors, errors
            print('Browser OK: cadastro verificado, marca/logo persistidos, entrada rápida, consulta sem credencial, edição invalida PNG antigo, favorito, biblioteca, cancelamento e PNG pelo worker, isolamento A/B, nove telas/sete larguras/dois temas, perfil persistente, destino/nicho/compatibilidade, logout e demo.' + (' Administração e planos validados.' if args.admin else ''))
        except Exception:
            print('Jornada interrompida. Nenhum corpo de tela ou campo de acesso foi copiado para o diagnóstico.')
            raise
        finally:
            if 'automation' in locals() and 'auto_saved' in locals():
                try:
                    cleanup_data=json.loads(auto_saved.value.request.post_data)
                    cleanup_data['enabled']=False
                    response=page.request.put(base+'/api/v1/workspaces/'+tid_for_library+'/automations/'+automation['id'],data=cleanup_data,headers={'Origin':base})
                    if not response.ok and response.status!=401:print('A pausa da rotina sintética precisa de conferência.')
                except Exception:print('Não foi possível conferir a pausa da rotina sintética na saída da jornada.')
            if worker_paused:
                subprocess.run(compose + ['start', 'worker'], cwd=ROOT, check=True, capture_output=True)
            browser.close()
            if enrolled and uid:
                cleanup = ('from server.platform import Platform; from server.config import load_profile; '
                    'p=Platform(load_profile()); r=p.owner_ref; d=r.get().to_dict() or {}; '
                    f'assert d.get("uid")=={uid!r}; r.delete(); p.revoke({uid!r}); p.db.close()')
                subprocess.run(compose + ['exec', '-T', 'backend', 'python', '-c', cleanup], cwd=ROOT, check=True, capture_output=True)


if __name__ == '__main__':
    main()
