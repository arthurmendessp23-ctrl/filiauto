"""Real browser CSV/report journey, with one fresh synthetic development owner."""
import json
from datetime import datetime,timedelta,timezone
from pathlib import Path
from uuid import uuid4
from urllib.request import Request,build_opener,ProxyHandler
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[2]
BASE='http://127.0.0.1:8769'
AUTH='http://127.0.0.1:19099/identitytoolkit.googleapis.com/v1'

def main():
    output=ROOT/'filiauto/test-output';output.mkdir(exist_ok=True)
    email='csv-'+uuid4().hex+'@example.test';password='Senha temporaria de laboratorio'
    opener=build_opener(ProxyHandler({}))
    def auth(action,data,admin=False):
        request=Request(AUTH+'/accounts:'+action+'?key=emulator',data=json.dumps(data).encode(),headers={'Content-Type':'application/json',**({'Authorization':'Bearer owner'} if admin else {})})
        with opener.open(request,timeout=10) as response:return json.load(response)
    account=auth('signUp',{'email':email,'password':password,'returnSecureToken':True})
    auth('update',{'localId':account['localId'],'emailVerified':True},True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome');page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        try:
            page.goto(BASE);page.get_by_label('E-mail',exact=True).fill(email);page.get_by_label('Senha',exact=True).fill(password)
            page.get_by_role('button',name='Entrar',exact=True).click()
            page.get_by_role('heading',name='Tudo pronto para a próxima oferta.').wait_for()
            tid=page.request.get(BASE+'/api/v1/me').json()['workspaces'][0]['tenant_id'];root=BASE+'/api/v1/workspaces/'+tid
            page.get_by_role('button',name='Resultados e CSV',exact=True).first.click()
            page.get_by_role('heading',name='Dados com origem clara.').wait_for()
            page.get_by_role('button',name='CSV de produtos',exact=True).click()
            csv='name;price;affiliate_url;item_id\nCelular demonstrativo;999,90;https://s.shopee.com.br/demo-phone;10\nCalçado demonstrativo;199,90;https://s.shopee.com.br/demo-shoe;11\nLinha com erro;inválido;https://s.shopee.com.br/demo-error;12\n'
            page.get_by_label('Selecionar CSV',exact=True).set_input_files({'name':'produtos-demo.csv','mimeType':'text/csv','buffer':csv.encode()})
            page.get_by_role('heading',name='Mapear colunas',exact=True).wait_for()
            page.get_by_role('button',name='Validar prévia',exact=True).click()
            page.get_by_role('button',name='Iniciar importação',exact=True).wait_for(state='visible')
            page.get_by_role('button',name='Iniciar importação',exact=True).click()
            page.get_by_role('heading',name='Concluído',exact=True).wait_for(timeout=90000)
            page.get_by_text('3/3 linhas · 2 aplicadas · 0 duplicadas · 1 com erro',exact=True).wait_for()
            page.get_by_label('Selecionar Celular demonstrativo',exact=True).check()
            page.get_by_label('Selecionar Calçado demonstrativo',exact=True).check()
            page.get_by_role('button',name='Criar 2 rascunho(s) selecionado(s)',exact=True).click()
            page.get_by_role('status').filter(has_text='2 rascunho(s) salvo(s)').wait_for()
            assert len(page.request.get(root+'/offers?size=4').json())==2
            page.screenshot(path=output/'csv-products-desktop.png',full_page=True)
            with page.expect_download() as download:
                page.get_by_role('button',name='Exportar CSV filtrado',exact=True).click()
            exported=Path(download.value.path()).read_text(encoding='utf-8-sig');assert 'Celular demonstrativo' in exported and 'affiliate_url' in exported
            page.get_by_role('button',name='CSV de conversões',exact=True).click()
            purchased=(datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()
            conversions='order_id;item_id;name;purchased_at;sales_amount;commission;order_status;commission_status\n100;10;Celular demonstrativo;'+purchased+';999,90;99,99;completed;pending\n101;11;Calçado demonstrativo;'+purchased+';199,90;19,99;completed;confirmed\n'
            page.get_by_label('Selecionar CSV',exact=True).set_input_files({'name':'conversoes-demo.csv','mimeType':'text/csv','buffer':conversions.encode()})
            page.get_by_role('heading',name='Mapear colunas',exact=True).wait_for()
            page.get_by_label('Atualização do relatório de origem',exact=True).fill(datetime.now().strftime('%Y-%m-%dT%H:%M'))
            page.get_by_role('button',name='Validar prévia',exact=True).click()
            page.get_by_role('button',name='Iniciar importação',exact=True).click()
            page.get_by_role('heading',name='Concluído',exact=True).wait_for(timeout=90000)
            page.get_by_text('2/2 linhas · 2 aplicadas · 0 duplicadas · 0 com erro',exact=True).wait_for()
            page.screenshot(path=output/'csv-conversions-desktop.png',full_page=True)
            page.get_by_role('button',name='Relatórios',exact=True).click()
            page.get_by_text('COBERTURA PARCIAL · CSV IMPORTADO',exact=True).wait_for(timeout=30000)
            page.get_by_role('heading',name='Comissões por situação',exact=True).wait_for()
            assert page.locator('td[data-label="Segmento"]').filter(has_text='Pendente').count()==1
            for theme in ['light','dark']:
                page.get_by_label('Tema',exact=True).select_option(theme)
                page.set_viewport_size({'width':1440,'height':1000});page.evaluate('scrollTo(0,0)');page.screenshot(path=output/f'results-desktop-{theme}.png',full_page=True)
                page.set_viewport_size({'width':390,'height':844});page.evaluate('scrollTo(0,0)');page.screenshot(path=output/f'results-mobile-{theme}.png',full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),'Horizontal page overflow'
            # Metadata contains IDs only, for isolated restart/recovery checks; never credentials/cookies.
            (output/'results-state.json').write_text(json.dumps({'tenant_id':tid,'uid':account['localId'],'offers':2,'conversions':2}),encoding='utf-8')
            assert not errors,errors
            print('G browser OK: CSV produtos/conversões, erro por linha, dois rascunhos, exportação e comissão pendente separada de confirmada; desktop/mobile claro/escuro.')
        finally:browser.close()

if __name__=='__main__':main()
