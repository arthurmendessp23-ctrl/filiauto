"""Directed DOM acceptance of continuation; synthetic account, no screenshots.

Profile, private preferences and library use the real local backend. Financial
chart edge cases use explicitly mocked report HTTP, never claimed as sales.
"""
import json,re,sys,traceback
from uuid import uuid4
from hashlib import sha256
from playwright.sync_api import sync_playwright,expect
from check_v2 import BASE,AUTH,call


def main():
    uid=None;expect.set_options(timeout=15000)
    email='v2-continuity-'+uuid4().hex+'@example.test';password='Senha sintetica Filiauto 2.0'
    try:
        call(BASE+'/api/v1/auth/register',{'email':email,'password':password,'password_confirmation':password,'display_name':'Perfil sintético inicial','terms_accepted':True},{'Origin':BASE})
        account=call(AUTH+'signInWithPassword?key=emulator',{'email':email,'password':password,'returnSecureToken':True});uid=account['localId'];tid=sha256(uid.encode()).hexdigest()
        call(AUTH+'update?key=emulator',{'localId':uid,'emailVerified':True},{'Authorization':'Bearer owner'})
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome');page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];external=[]
            page.on('pageerror',lambda _:errors.append('javascript_error'))
            page.on('request',lambda r:external.append('external_request') if r.url.startswith(('http:','https:')) and not r.url.startswith(BASE+'/') else None)
            headers={'Origin':BASE}
            response=page.request.post(BASE+'/api/v1/auth/login',data={'email':email,'password':password},headers=headers);assert response.ok
            root=BASE+'/api/v1/workspaces/'+tid
            catalogue=page.request.get(root+'/billing/catalog').json()
            plan=next(p for p in catalogue['plans'] if p['name']=='Pro' and p.get('monthly_cents')==5990)
            checkout=page.request.post(root+'/billing/checkout',data={'plan_id':plan['id'],'plan_version':plan['version'],'interval':'monthly','request_key':uuid4().hex},headers=headers);assert checkout.ok
            # Checkout provisions the configured trial in the server; no browser grant.
            entry=page.request.get(BASE+'/api/v1/workspaces/'+tid+'/acquisition').json()
            assert entry['financial_access']
            page.goto(BASE+'/app?area=security');page.get_by_label('Seu nome',exact=True).fill('Perfil DOM atualizado');page.get_by_role('button',name='Salvar dados pessoais',exact=True).click();expect(page.get_by_text('Dados pessoais salvos.',exact=True)).to_be_visible()
            page.reload();expect(page.get_by_label('Seu nome',exact=True)).to_have_value('Perfil DOM atualizado')
            page.goto(BASE+'/app?area=private_bot');page.get_by_label('Mensagem inicial personalizada').fill('Olá, vitrine sintética!');page.get_by_role('button',name='Salvar preferências do bot').click();expect(page.get_by_text(re.compile('Preferências salvas. Novos pedidos'))).to_be_visible()
            page.reload();expect(page.get_by_label('Mensagem inicial personalizada')).to_have_value('Olá, vitrine sintética!')
            settings=page.request.get(root+'/private/settings').json();assert settings['revision']==1
            page.get_by_label('Ativar atendimento simulado para remetentes autorizados').uncheck();page.get_by_role('button',name='Salvar preferências do bot').click();expect(page.get_by_text(re.compile('Preferências salvas. Novos pedidos'))).to_be_visible();assert not page.request.get(root+'/private/settings').json()['enabled']
            page.goto(BASE+'/app?area=brand');page.get_by_label('Família visual',exact=True).select_option('eletronicos');page.get_by_label('Posição do preço',exact=True).select_option('right');page.get_by_role('button',name='Salvar composição padrão').click();expect(page.get_by_text('Composição padrão salva para novas ofertas.',exact=True)).to_be_visible()
            page.goto(BASE+'/app?area=composer');expect(page.get_by_label('Família visual',exact=True)).to_have_value('eletronicos');expect(page.get_by_label('Posição do preço',exact=True)).to_have_value('right')
            page.goto(BASE+'/app?area=offers');tabs=page.get_by_role('group',name='Situação das ofertas');tabs.get_by_role('button',name='Aguardando revisão',exact=True).click();expect(page.get_by_label('Status',exact=True)).to_have_value('review');expect(page.get_by_role('alert')).to_have_count(0)
            # Deterministic UI-only report with a loss and unknown/zero bases.
            report={'totals':{'orders':2,'sales_cents':10000,'commission_cents':-200},'previous_period':{'orders':0,'sales_cents':None,'commission_cents':0},'breakdowns':{},'daily_utc':[{'day':'2026-11-18','commission_cents':100},{'day':'2026-11-19','commission_cents':-300}],'coverage':'partial_csv','operational':{},'notice':'HTTP simulado para verificar sinais; não são vendas reais.'}
            page.route('**/results/report?*',lambda route:route.fulfill(json=report))
            page.goto(BASE+'/app?area=results');expect(page.get_by_role('heading',name='Comparação com o período anterior')).to_be_visible();expect(page.get_by_text('Sem percentual: base anterior igual a zero.')).to_have_count(2)
            chart=page.locator('svg.daily-chart');expect(chart).to_be_visible();bars=chart.locator('rect');expect(bars).to_have_count(2);assert float(bars.nth(0).get_attribute('y'))<110;assert float(bars.nth(1).get_attribute('y'))==110
            for theme in ('light','dark'):
                page.evaluate('(v)=>{localStorage.setItem("filiauto-theme",v);document.documentElement.dataset.theme=v;dispatchEvent(new Event("filiauto-theme"))}',theme)
                for width in (390,1440):
                    page.set_viewport_size({'width':width,'height':950});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            assert not errors and not external
            browser.close()
        print('DOM continuidade OK: perfil/preferências/composição persistidos no backend, composição herdada pelo editor, pausa própria, filtro revisão, gráfico assinado/zero/ausente com HTTP simulado, 390/1440 claro/escuro; sem screenshots/envios externos.')
    finally:
        if uid:call(AUTH+'update?key=emulator',{'localId':uid,'disableUser':True},{'Authorization':'Bearer owner'})


if __name__=='__main__':
    try:main()
    except Exception as error:
        lines=[f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename==__file__]
        print('DOM continuidade não concluiu: '+type(error).__name__+' linhas '+str(lines)+'; sem corpo/campos de acesso registrados.');sys.exit(1)
