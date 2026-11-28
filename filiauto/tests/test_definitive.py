"""Definitive sandbox product: no charges, real groups or OAuth assumptions."""
import unittest
from unittest.mock import patch
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from tests import test_platform as h
from server import models,billing_models
from server.product_policy import seed
from server.billing import Billing
from server.scout import Scout
from server.groups import Groups,GroupInput
from server.private_bot import PrivateBot
from server.onboarding import Onboarding
from server.repository import AccessDenied,now

class DefinitiveTest(unittest.TestCase):
 setUpClass=classmethod(h.PlatformTest.setUpClass.__func__)
 setUp=h.PlatformTest.setUp;tearDown=h.PlatformTest.tearDown
 account=h.PlatformTest.account;login=h.PlatformTest.login;call=h.PlatformTest.call;image=h.PlatformTest.image
 def product(self):
  ids=seed(self.repo);self.repo.db.collection('tenants').document(self.ta).update({'billingManaged':True,'freeEligible':True});return ids
 def pro(self):
  ids=self.product();p=self.repo.db.collection('plans').document(ids['pro_plan_id']).get().to_dict()
  Billing(self.repo).checkout(self.a['localId'],self.ta,billing_models.Checkout(plan_id=ids['pro_plan_id'],plan_version=p['version'],interval='monthly',request_key='a'*32));return ids
 def test_free_is_permanent_and_blocks_pro_in_backend(self):
  ids=self.product();features=self.repo.features(self.ta)
  self.assertTrue(features['features']['offers']);self.assertFalse(features['features']['automations']);self.assertFalse(features['features']['scout_automatic'])
  self.assertEqual(features['limits']['destinations'],1);self.assertEqual(features['limits']['channel_connections'],1)
  self.assertTrue(self.client.get('/api/v1/workspaces/'+self.ta+'/acquisition').json()['financial_access'])
  self.assertIsNone(Billing(self.repo).subscription(self.ta).get().to_dict())
  with self.assertRaises(AccessDenied):Scout(self.operations).save_profile(self.a['localId'],self.ta,models.ScoutProfile(name='Pro bloqueado',automatic=True))
  self.assertEqual(Onboarding(self.operations).progress(self.a['localId'],self.ta)['total'],3)
  with self.assertRaises(ValueError):Billing(self.repo).checkout(self.a['localId'],self.ta,billing_models.Checkout(plan_id=ids['free_plan_id'],plan_version=1,interval='monthly',request_key='b'*32))
 def test_trial_three_days_falls_back_without_deleting_data(self):
  ids=self.pro();billing=Billing(self.repo);ref=billing.subscription(self.ta);sub=ref.get().to_dict()
  self.assertAlmostEqual((sub['trial_end']-now()).total_seconds()/86400,3,places=3)
  self.assertTrue(self.repo.features(self.ta)['features']['automations'])
  model='/workspaces/'+self.ta+'/message-preference'
  body='Texto do teste Pro: {nome}\n{link}'
  self.assertEqual(self.call(model,{'body':body},'PUT').status_code,200)
  offer=self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Preservar oferta',price_cents=1990))
  ref.update({'trial_end':now()-timedelta(seconds=1)})
  self.assertFalse(self.repo.features(self.ta)['features']['automations']);self.assertTrue(self.repo.features(self.ta)['features']['offers'])
  self.assertEqual(self.operations.draft(self.a['localId'],self.ta,offer['id'])['price_cents'],1990)
  self.assertEqual(billing.portal(self.a['localId'],self.ta)['free_fallback']['id'],ids['free_plan_id'])
  self.assertEqual(ref.get().to_dict()['plan_snapshot']['id'],ids['pro_plan_id'])
  self.assertFalse(self.call(model,method='GET').json()['enabled'])
  self.assertEqual(self.call(model,{'body':body,'revision':1},'PUT').status_code,404)
  self.assertEqual(self.repo.db.collection('tenants').document(self.ta).collection('messagePreferences').document('default').get().to_dict()['body'],body)
 def test_seed_archives_for_new_keeps_snapshots_and_is_create_once(self):
  old=self.repo.db.collection('plans').document('f'*32);old.set({'name':'Histórico','active':True,'version':4,'monthly_cents':5990})
  self.repo.control.document('commercial').set({'published_plan_ids':[old.id],'support_whatsapp':'5511999990000'})
  ids=seed(self.repo);self.assertFalse(old.get().to_dict()['active']);self.assertEqual(old.get().to_dict()['version'],4)
  pro=self.repo.db.collection('plans').document(ids['pro_plan_id']);pro.update({'monthly_cents':4100})
  seed(self.repo);self.assertEqual(pro.get().to_dict()['monthly_cents'],4100)
  self.assertIsNone(pro.get().to_dict()['annual_cents']);self.assertEqual(self.repo.control.document('commercial').get().to_dict()['support_whatsapp'],'5511999990000')
 def test_group_configuration_is_atomic_deduplicated_and_scoped(self):
  self.pro();uid=self.a['localId'];bot=PrivateBot(self.operations)
  cid=bot.save_connection(uid,self.ta,models.ChannelConnection(name='Simulação identificada'))['id']
  service=Groups(self.operations);data=GroupInput(connection_id=cid,external_id='sandbox-offers',name='Meu grupo',niche='Cozinha',enabled=True,consent=True)
  def save(_):
   try:return service.save(uid,self.ta,data)
   except ValueError:return None
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(save,range(2)))
  self.assertEqual(len([r for r in results if r]),1)
  tenant=self.repo.db.collection('tenants').document(self.ta)
  for col in ('destinations','niches','scoutProfiles','automations'):self.assertEqual(tenant.collection(col).count().get()[0][0].value,1)
  saved=next(r for r in results if r);self.assertFalse(saved['real_delivery'])
  with self.assertRaises(AccessDenied):service.eligible(self.b['localId'],self.tb,cid)
  with self.assertRaises(ValueError):service.save(uid,self.ta,GroupInput(**{**data.model_dump(),'external_id':'inventado'}))
  self.assertEqual(tenant.collection('destinations').count().get()[0][0].value,1)
 def test_free_connection_can_be_configured_without_private_bot_and_cannot_exceed_one(self):
  self.product();bot=PrivateBot(self.operations);uid=self.a['localId']
  conn=bot.save_connection(uid,self.ta,models.ChannelConnection(name='Simulador'))
  self.assertFalse(self.repo.features(self.ta)['features']['private_bot'])
  self.assertEqual(len(bot.connections(uid,self.ta)),1)
  bot.connect(uid,self.ta,conn['id'],False);self.assertEqual(bot.connections(uid,self.ta)[0]['status'],'disconnected')
  with self.assertRaises(ValueError):bot.save_connection(uid,self.ta,models.ChannelConnection(name='Excesso'))
  with self.assertRaises(AccessDenied):bot.settings(uid,self.ta)
 def test_pending_link_preserves_original_and_completes_without_fake_price(self):
  self.product();uid=self.a['localId'];url='https://shopee.com.br/product/1/2?affiliate=original'
  root='/workspaces/'+self.ta
  first=self.call(root+'/pending-links',{'url':url});self.assertEqual(first.status_code,200)
  self.assertEqual(self.call(root+'/pending-links',{'url':url}).json()['id'],first.json()['id'])
  self.assertNotIn('price_cents',first.json())
  with self.assertRaises(ValueError):self.operations.save_draft(uid,self.ta,models.Draft(name='Produto',price_cents=1990,url='https://shopee.com.br/product/1/3',pending_id=first.json()['id']))
  saved=self.operations.save_draft(uid,self.ta,models.Draft(name='Produto conferido',price_cents=1990,url=url,pending_id=first.json()['id']))
  self.assertEqual(saved['url'],url)
  self.assertEqual(self.client.get('/api/v1'+root+'/pending-links').json()['items'],[])
  self.login(self.b);self.assertEqual(self.client.get('/api/v1'+root+'/pending-links').status_code,404)
 def test_shopee_connection_test_requires_explicit_consent_and_never_reads_back_secret(self):
  self.product();uid=self.a['localId'];root='/workspaces/'+self.ta
  self.operations.save_integration(uid,self.ta,models.Integration(provider='shopee',app_id='synthetic-app',secret='synthetic-secret'))
  with patch('server.shopee.search',return_value={'nodes':[],'has_next':False}) as query:
   self.assertEqual(self.call(root+'/integrations/shopee/test',{}).status_code,400);self.assertEqual(query.call_count,0)
   r=self.call(root+'/integrations/shopee/test',{'authorized_test':True});self.assertEqual(r.status_code,200);self.assertEqual(query.call_count,1)
   self.assertNotIn('secret',r.text)
   self.login(self.b);self.assertEqual(self.call(root+'/integrations/shopee/test',{'authorized_test':True}).status_code,404)
 def test_retained_plan_renewal_and_new_registration_cannot_choose_archived(self):
  ids=self.product();uid=self.a['localId'];oldid='e'*32
  old=models.Plan(name='Histórico contratado',monthly_cents=5990,trial_days=0).model_dump()
  self.repo.db.collection('plans').document(oldid).set({**old,'active':False,'version':2})
  sub=Billing(self.repo).subscription(self.ta)
  sub.set({'status':'active','plan_snapshot':{'id':oldid,**old},'revision':1,'period_end':now()+timedelta(days=1)})
  result=Billing(self.repo).checkout(uid,self.ta,billing_models.Checkout(plan_id=oldid,plan_version=2,interval='monthly',request_key='f'*32))
  self.assertEqual(result['base_cents'],5990)
  self.repo.db.collection('tenants').document(self.tb).update({'billingManaged':True,'freeEligible':True})
  with self.assertRaises(ValueError):Billing(self.repo).checkout(self.b['localId'],self.tb,billing_models.Checkout(plan_id=oldid,plan_version=2,interval='monthly',request_key='f'*32))

if __name__=='__main__':unittest.main()
