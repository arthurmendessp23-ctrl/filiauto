from datetime import timedelta
from io import BytesIO
from unittest.mock import patch
import unittest
import httpx
from PIL import Image
from tests import test_platform as h
from server import models,whatsapp_cloud
from server.private_bot import PrivateBot
from server.whatsapp_cloud import Cloud
from server.demo_operating import Demo,Action
from server.repository import AccessDenied,now

class CloudContractTest(unittest.TestCase):
 def test_fixed_get_endpoint_redaction_and_group_response(self):
  requests=[]
  def handle(req):
   requests.append(req)
   self.assertEqual(req.method,'GET');self.assertEqual(req.url.host,'graph.facebook.com')
   self.assertNotIn('access_token',str(req.url));self.assertEqual(req.headers['Authorization'],'Bearer fake-test-token')
   return httpx.Response(200,json={'data':{'groups':[{'id':'official-group','subject':'Grupo oficial de teste'}]},'paging':{'next':'https://evil.invalid/?secret=never-follow','cursors':{'after':'cursor'}}})
  client=httpx.Client(transport=httpx.MockTransport(handle))
  with patch('server.whatsapp_cloud.httpx.Client',return_value=client):r=whatsapp_cloud.query('123','fake-test-token',groups=True)
  self.assertEqual(r['items'][0]['name'],'Grupo oficial de teste');self.assertEqual(r['next_cursor'],'cursor');self.assertEqual(len(requests),1)
  client=httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(403,json={'error':{'message':'secret-provider-error'}})))
  with patch('server.whatsapp_cloud.httpx.Client',return_value=client):
   with self.assertRaises(ValueError) as e:whatsapp_cloud.query('123','fake-test-token')
  self.assertNotIn('secret-provider-error',str(e.exception))

class OperatingTest(unittest.TestCase):
 setUpClass=classmethod(h.PlatformTest.setUpClass.__func__)
 setUp=h.PlatformTest.setUp;tearDown=h.PlatformTest.tearDown
 account=h.PlatformTest.account;login=h.PlatformTest.login;call=h.PlatformTest.call;image=h.PlatformTest.image
 def test_existing_connection_can_be_replaced_without_second_slot_or_stale_overwrite(self):
  uid=self.a['localId'];bot=PrivateBot(self.operations)
  self.repo.db.collection('tenants').document(self.ta).update({'limits':{'channel_connections':1}})
  original=bot.save_connection(uid,self.ta,models.ChannelConnection(name='Simulador'))
  data=models.ChannelConnection(name='Minha Cloud de teste',provider='whatsapp_cloud',test_credentials=True,access_token='fake-test-token',app_secret='fake-test-secret',phone_number_id='123',expected_revision=original['revision'])
  replaced=bot.save_connection(uid,self.ta,data,original['id'])
  self.assertEqual(replaced['id'],original['id']);self.assertEqual(len(bot.connections(uid,self.ta)),1)
  with self.assertRaises(ValueError):bot.save_connection(uid,self.ta,data,original['id'])
  with self.assertRaises(AccessDenied):bot.save_connection(self.b['localId'],self.ta,data,original['id'])
 def test_cloud_read_only_consent_scope_disconnect_and_revocation(self):
  uid=self.a['localId'];bot=PrivateBot(self.operations)
  cid=bot.save_connection(uid,self.ta,models.ChannelConnection(name='Teste Meta',provider='whatsapp_cloud',test_credentials=True,access_token='fake-test-token',app_secret='fake-test-secret',phone_number_id='123'))['id']
  with patch('server.whatsapp_cloud.query',return_value={'number':'+5500000000000','verified_name':'Fixture'}) as query:
   self.assertEqual(self.call('/workspaces/'+self.ta+'/channels/'+cid+'/test',{'authorized_test':False}).status_code,400);query.assert_not_called()
   r=self.call('/workspaces/'+self.ta+'/channels/'+cid+'/test',{'authorized_test':True})
   self.assertEqual(r.status_code,200,r.text);self.assertFalse(r.json()['sending_enabled'])
   self.assertEqual(bot.connection(uid,self.ta,cid)['status'],'api_verified')
   with self.assertRaises(AccessDenied):Cloud(self.operations).test(self.b['localId'],self.tb,cid)
   bot.connect(uid,self.ta,cid,False)
   with self.assertRaises(ValueError):Cloud(self.operations).test(uid,self.ta,cid)
 def demo(self):return Demo(self.repo)
 def advance(self,token,times=1):
  ref,_=self.demo().session(token)
  for _ in range(times):ref.update({'dueAt':now()-timedelta(seconds=1)});self.demo().tick(session_id=ref.id)
 def command(self,token,action,**values):
  import secrets
  return self.demo().command(token,Action(action=action,request_key=secrets.token_hex(16),**values))
 def test_demo_persistent_isolated_queue_checkout_and_real_png(self):
  demo=self.demo();token=demo.start();other=demo.start()
  self.command(token,'process',urls=['https://shopee.com.br/product/999/1'])
  self.advance(token)
  state=Demo(self.repo).public(token);product=state['products'][0]
  self.assertEqual(product['state'],'ready');self.assertEqual(demo.public(other)['products'],[])
  self.command(token,'queue',id=product['id'],group='tech')
  self.command(token,'release',group='kitchen',count=None);self.advance(token)
  self.assertEqual(len(demo.public(token)['history']),0)
  self.command(token,'release',group='tech',count=1);self.advance(token)
  self.assertFalse(demo.public(token)['history'][0]['real_delivery'])
  self.command(token,'checkout');self.assertIn('simulado',demo.public(token)['plan'])
  self.command(token,'art',id=product['id'],format='story');self.advance(token)
  state=demo.public(token);aid=next(iter(state['arts']))
  path=demo.file(token,aid);self.assertEqual(Image.open(BytesIO(path.read_bytes())).size,(1080,1920))
  with self.assertRaises(AccessDenied):demo.file(other,aid)
  self.assertEqual(self.repo.db.collection('tenants').document(self.ta).collection('offers').count().get()[0][0].value,0)
  ref,_=demo.session(token);ref.update({'expiresAt':now()-timedelta(seconds=1)});demo.cleanup();self.assertFalse(path.exists())
 def test_demo_http_cookie_csrf_and_real_session_unchanged(self):
  token=self.client.cookies.get('filiauto_session')
  r=self.call('/demo/start',{});self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.client.cookies.get('filiauto_session'),token)
  self.assertIn('HttpOnly',r.headers['set-cookie']);self.assertIn('SameSite=strict',r.headers['set-cookie'])
  r=self.client.post('/api/v1/demo/action',json={'action':'discover','request_key':'a'*32})
  self.assertEqual(r.status_code,403)
  r=self.call('/demo/action',{'action':'discover','request_key':'a'*32})
  self.assertEqual(r.status_code,200,r.text);self.assertEqual(len(r.json()['products']),5)
  r=self.call('/demo/action',{'action':'discover','request_key':'a'*32})
  self.assertEqual(len(r.json()['products']),5)
 def test_demo_automatic_discovers_and_expiry_denies_access(self):
  token=self.demo().start();self.command(token,'automation',enabled=True,group='tech');self.advance(token,4)
  state=self.demo().public(token);self.assertGreater(len(state['products']),0);self.assertGreater(len(state['history']),0)
  ref,_=self.demo().session(token);ref.update({'expiresAt':now()-timedelta(seconds=1)})
  with self.assertRaises(AccessDenied):self.demo().public(token)
