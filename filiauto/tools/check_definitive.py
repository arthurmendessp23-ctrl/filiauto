"""Real local free/Pro core journey, no screenshots, galleries or external calls."""
import json,re,sys,traceback
from uuid import uuid4
from hashlib import sha256
from playwright.sync_api import sync_playwright,expect
from check_v2 import BASE,AUTH,call

def main():
 uid=None;expect.set_options(timeout=25000)
 email='definitive-dom-'+uuid4().hex+'@example.test';password='Senha sintetica Filiauto definitiva'
 try:
  public=call_public()
  assert {p['name'] for p in public['plans']}=={'Gratuito','Filiauto Pro'}
  free=next(p for p in public['plans'] if p['access_type']=='free');pro=next(p for p in public['plans'] if p['access_type']=='paid')
  assert free['monthly_cents']==0 and free['trial_days']==0 and pro['monthly_cents']==2990 and pro['trial_days']==3 and pro['annual_cents'] is None
  call(BASE+'/api/v1/auth/register',{'email':email,'password':password,'password_confirmation':password,'display_name':'Pessoa sintética definitiva','terms_accepted':True},{'Origin':BASE})
  account=call(AUTH+'signInWithPassword?key=emulator',{'email':email,'password':password,'returnSecureToken':True});uid=account['localId'];tid=sha256(uid.encode()).hexdigest()
  call(AUTH+'update?key=emulator',{'localId':uid,'emailVerified':True},{'Authorization':'Bearer owner'})
  with sync_playwright() as p:
   browser=p.chromium.launch(channel='chrome');page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];external=[]
   page.on('pageerror',lambda _:errors.append('javascript_error'))
   page.on('request',lambda r:external.append('external_request') if r.url.startswith(('http:','https:')) and not r.url.startswith(BASE+'/') else None)
   headers={'Origin':BASE};assert page.request.post(BASE+'/api/v1/auth/login',data={'email':email,'password':password},headers=headers).ok
   root=BASE+'/api/v1/workspaces/'+tid
   page.goto(BASE+'/app')
   expect(page.get_by_role('heading',name='Visão geral',exact=True)).to_be_visible()
   nav=page.locator('aside.sidebar').get_by_role('navigation',name='Áreas de trabalho')
   expect(nav.get_by_role('button')).to_have_count(7)
   assert nav.get_by_role('button').all_text_contents()==['Início','Meus grupos','Garimpo','Ofertas','Criar arte','Resultados','Configurações']
   assert page.evaluate('document.documentElement.dataset.theme')=='dark'
   assert page.request.get(root+'/acquisition').json()['financial_access']
   assert not page.request.get(root+'/policy').json()['features']['automations']
   page.goto(BASE+'/app?area=integrations')
   page.get_by_text('Configurar conexão de teste',exact=True).click()
   page.get_by_label('Nome da conexão',exact=True).fill('Conexão DOM demonstrativa')
   page.get_by_role('button',name='Salvar conexão de teste',exact=True).click()
   expect(page.get_by_text('Configuração cifrada salva. Nenhum WhatsApp real conectado.',exact=True)).to_be_visible()
   page.goto(BASE+'/app?area=destinations')
   page.get_by_role('button',name='Adicionar grupo',exact=True).click()
   page.get_by_label('Conexão WhatsApp',exact=True).select_option(label='Conexão DOM demonstrativa')
   page.get_by_label('Grupo elegível',exact=True).select_option('sandbox-offers')
   page.get_by_label('Nome do grupo',exact=True).fill('Grupo DOM gratuito')
   page.get_by_label('Nicho',exact=True).fill('Cozinha')
   page.get_by_role('button',name='Salvar grupo e regras',exact=True).click()
   expect(page.get_by_text('Grupo e regras salvos juntos. Nenhum envio real.',exact=True)).to_be_visible()
   assert page.request.post(root+'/channels',data={'name':'Segundo canal bloqueado'},headers=headers).status==400
   page.goto(BASE+'/app?area=studio')
   page.get_by_label('Nome do produto',exact=True).fill('Produto sintético DOM')
   page.get_by_label('Preço atual (R$)',exact=True).fill('19.90')
   page.get_by_label('Link de afiliado',exact=True).fill('https://shopee.com.br/product/1/2?affiliate=original')
   photo=page.request.get(BASE+'/api/v1/public/demo/products/phone/image').body()
   page.get_by_label('Fotografia do produto',exact=True).set_input_files({'name':'fixture-publica.jpg','mimeType':'image/jpeg','buffer':photo})
   expect(page.get_by_text('Foto carregada. O produto original será preservado.',exact=True)).to_be_visible()
   page.get_by_role('button',name='Gerar arte',exact=True).click()
   expect(page.get_by_role('link',name='Baixar PNG',exact=True)).to_be_visible(timeout=60000)
   image=page.request.get(BASE+page.get_by_role('link',name='Baixar PNG',exact=True).get_attribute('href'));assert image.ok and image.body().startswith(b'\x89PNG')
   page.goto(BASE+'/app?area=composer&link=https%3A%2F%2Fshopee.com.br%2Fproduct%2F1%2F3')
   page.get_by_label('Nome do produto',exact=True).fill('Oferta manual DOM para grupo')
   page.get_by_label('Preço em reais',exact=True).fill('29.90')
   page.get_by_label('Nicho',exact=True).fill('Cozinha')
   page.get_by_role('button',name='Continuar',exact=True).click()
   page.get_by_role('button',name='Gerar texto',exact=True).click()
   page.get_by_role('button',name='Continuar',exact=True).click()
   page.get_by_label(re.compile('Grupo DOM gratuito')).check()
   page.get_by_role('button',name='Salvar e preparar para os grupos',exact=True).click()
   expect(page.get_by_text('Grupo DOM gratuito: na fila para revisão',exact=True)).to_be_visible()
   page.goto(BASE+'/app?area=distribution')
   expect(page.get_by_role('button',name='Simular próxima oferta',exact=True)).to_be_visible()
   expect(page.get_by_role('button',name='Liberar todas deste lote',exact=True)).to_be_visible()
   checkout=page.request.post(root+'/billing/checkout',data={'plan_id':pro['id'],'plan_version':pro['version'],'interval':'monthly','request_key':uuid4().hex},headers=headers);assert checkout.ok
   assert page.request.get(root+'/policy').json()['features']['automations']
   sub=page.request.get(root+'/billing').json()['subscription'];assert sub['status']=='trialing' and sub['plan_snapshot']['trial_days']==3
   for area in ('home','destinations','scout','offers','studio','results','integrations'):
    page.goto(BASE+'/app?area='+area)
    expect(page.locator('aside.sidebar')).to_be_visible()
    for width in (390,1440):
     page.set_viewport_size({'width':width,'height':950});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
   page.goto(BASE+'/admin')
   expect(page.get_by_role('heading',name='Acesso exclusivo da administração')).to_be_visible()
   assert not errors and not external
   browser.close()
  print('DOM definitivo OK: 7 áreas/dark, conta Gratuito sem cobrança, limite de conexão, grupo atômico simulado, PNG real Vitrine story, fila manual, trial Pro 3 dias, 390/1440px, negação admin; sem screenshots/APIs externas.')
 finally:
  if uid:call(AUTH+'update?key=emulator',{'localId':uid,'disableUser':True},{'Authorization':'Bearer owner'})

def call_public():
 from urllib.request import build_opener,ProxyHandler
 with build_opener(ProxyHandler({})).open(BASE+'/api/v1/public/commercial',timeout=20) as r:return json.load(r)

if __name__=='__main__':
 try:main()
 except Exception as error:
  lines=[f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename==__file__]
  print('DOM definitivo não concluiu: '+type(error).__name__+' linhas '+str(lines)+'; sem campos de acesso/corpos/screenshots registrados.');sys.exit(1)
