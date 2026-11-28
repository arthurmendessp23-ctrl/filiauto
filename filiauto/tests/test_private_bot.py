"""Signed simulated events; no Meta calls or WhatsApp delivery."""
from datetime import timedelta
import hashlib
import hmac
import json
import unittest
from unittest.mock import patch
from uuid import uuid4
from tests import test_platform as helpers
from server import models
from server.private_bot import PrivateBot,phone
from server.repository import AccessDenied,now,key


class PrivateBotTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call
    image=helpers.PlatformTest.image
    number='+5511999990000'
    def service(self):return PrivateBot(self.operations)
    def fixture(self):
        cid=self.service().save_connection(self.a['localId'],self.ta,models.ChannelConnection(name='Simulador de teste'))['id']
        pid=self.service().contact(self.a['localId'],self.ta,models.WhitelistContact(name='Remetente sintético',phone=self.number))['id']
        return cid,pid
    def send(self,cid,text,event=None,sender=None):
        return self.service().simulate(self.a['localId'],self.ta,cid,models.SimulatedInbound(sender=sender or self.number,text=text,event_id=event or uuid4().hex))
    def conversations(self,cid):return self.service().conversations(self.a['localId'],self.ta,cid)['items']
    def fresh(self,*_):
        mid=self.operations.upload(self.a['localId'],self.ta,self.image())
        sid=uuid4().hex
        value={'name':'Produto sintético consultado','price_cents':1990,'url':'https://shopee.com.br/product/1/2',
            'source':'shopee','photo_asset':mid,'brand':'Teste','verifiedAt':now()}
        self.repo.db.collection('tenants').document(self.ta).collection('productSnapshots').document(sid).set(value)
        return {**value,'verification_id':sid}

    def test_normalization_silence_for_unauthorized_and_cross_tenant(self):
        self.assertEqual(phone('55 (11) 99999-0000'),self.number)
        with self.assertRaises(ValueError):phone('11999990000')
        cid,pid=self.fixture()
        self.send(cid,'1',sender='+5511999990001')
        self.assertEqual(self.conversations(cid),[])
        self.send(cid,'1')
        self.assertIn('Envie o link',self.conversations(cid)[0]['replies'][-1]['text'])
        with self.assertRaises(AccessDenied):self.service().connection(self.b['localId'],self.tb,cid)
        self.login(self.b)
        self.assertEqual(self.client.get('/api/v1/workspaces/'+self.ta+'/private/whitelist').status_code,404)

    def test_option_before_link_message_reuses_offer_service_and_deduplicates(self):
        from server.message_preferences import MessagePreferences,DraftTemplate
        MessagePreferences(self.repo).save(self.a['localId'],self.ta,'',DraftTemplate(body='Vitrine do bot: {nome}\n{preco}\n{link}'))
        cid,pid=self.fixture();self.send(cid,'1');self.send(cid,'https://shopee.com.br/product/1/2','repeatable-event')
        self.send(cid,'https://shopee.com.br/product/1/2','repeatable-event')
        conversation=self.conversations(cid)[0];jid=conversation['busyJob']
        with patch.object(self.operations,'lookup',side_effect=self.fresh) as lookup:self.service().tick(self.ta,self.a['localId'])
        self.assertEqual(lookup.call_count,1)
        job=self.service().job(self.a['localId'],self.ta,jid)
        self.assertEqual(job['state'],'completed');self.assertFalse(job['real_delivery'])
        reply=self.conversations(cid)[0]['replies'][-1]
        self.assertIn('R$ 19,90',reply['text'])
        self.assertIn('Vitrine do bot:',reply['text'])
        self.assertIn('https://shopee.com.br/product/1/2',reply['text'])
        self.assertIsNotNone(reply['offerId'])

    def test_link_before_option_art_persistent_state_and_private_media(self):
        cid,pid=self.fixture();self.send(cid,'https://shopee.com.br/product/1/2');self.send(cid,'2')
        jid=self.conversations(cid)[0]['busyJob']
        with patch.object(self.operations,'lookup',side_effect=self.fresh):self.service().tick(self.ta,self.a['localId'])
        job=self.service().job(self.a['localId'],self.ta,jid)
        self.assertEqual(job['state'],'waiting_art')
        self.operations.process_one(tenant_id=self.ta,actor=self.a['localId'])
        PrivateBot(self.operations).tick(self.ta,self.a['localId']) # New instance resumes persisted conversation/job.
        job=self.service().job(self.a['localId'],self.ta,jid)
        self.assertEqual(job['state'],'completed')
        self.assertTrue(self.operations.file(self.a['localId'],self.ta,job['mediaId']).exists())
        with self.assertRaises(AccessDenied):self.operations.file(self.b['localId'],self.tb,job['mediaId'])

    def test_revocation_expiration_and_connection_rotation_stop_jobs(self):
        cid,pid=self.fixture();self.send(cid,'1');self.send(cid,'https://shopee.com.br/product/1/2')
        jid=self.conversations(cid)[0]['busyJob'];self.service().remove_contact(self.a['localId'],self.ta,pid)
        with patch.object(self.operations,'lookup',side_effect=AssertionError('Revoked sender')):self.service().tick(self.ta,self.a['localId'])
        self.assertEqual(self.service().job(self.a['localId'],self.ta,jid)['state'],'failed')
        replies=len(self.conversations(cid)[0]['replies'])
        self.send(cid,'1')
        self.assertEqual(len(self.conversations(cid)[0]['replies']),replies)
        cid2,pid2=self.fixture();self.send(cid2,'1');self.send(cid2,'https://shopee.com.br/product/1/2')
        jid2=self.conversations(cid2)[0]['busyJob']
        self.repo.db.collection('privateJobs').document(jid2).update({'expiresAt':now()-timedelta(seconds=1)})
        with patch.object(self.operations,'lookup',side_effect=AssertionError('Expired')):self.service().tick(self.ta,self.a['localId'])
        self.assertEqual(self.service().job(self.a['localId'],self.ta,jid2)['state'],'failed')

    def test_signed_webhook_strict_path_and_csrf_protection(self):
        cid,pid=self.fixture();body=json.dumps({'sender':self.number,'text':'1','event_id':'signed-fixture'}).encode()
        conn=self.service().connection(self.a['localId'],self.ta,cid)
        credentials=json.loads(self.repo.vault.decrypt(self.ta+':channel:'+cid,conn['encrypted']))
        signature='sha256='+hmac.new(credentials['signing_secret'].encode(),body,hashlib.sha256).hexdigest()
        endpoint='/api/v1/webhooks/simulation/'+cid
        self.assertEqual(self.client.post(endpoint,content=body,headers={'Content-Type':'application/json'}).status_code,401)
        self.assertEqual(self.client.post(endpoint,content=body,headers={'Content-Type':'application/json','X-Hub-Signature-256':signature}).status_code,200)
        count=len(self.conversations(cid)[0]['replies'])
        self.client.post(endpoint,content=body,headers={'Content-Type':'application/json','X-Hub-Signature-256':signature})
        self.assertEqual(len(self.conversations(cid)[0]['replies']),count)
        self.assertEqual(self.client.post('/api/v1/workspaces/'+self.ta+'/channels',json={'name':'CSRF'}).status_code,403)
        altered=body.replace(b'"1"',b'"2"')
        self.assertEqual(self.client.post(endpoint,content=altered,headers={'Content-Type':'application/json','X-Hub-Signature-256':signature}).status_code,401)

    def test_cloud_blocked_and_concurrent_task_limit(self):
        with self.assertRaises(ValueError):self.service().save_connection(self.a['localId'],self.ta,models.ChannelConnection(name='Sem autorização',provider='whatsapp_cloud'))
        cloud=self.service().save_connection(self.a['localId'],self.ta,models.ChannelConnection(name='Contrato sem conexão',provider='whatsapp_cloud',test_credentials=True,access_token='synthetic-test-token',app_secret='synthetic-test-secret',phone_number_id='123456'))
        self.assertFalse(cloud['capabilities']['real_private']);self.assertEqual(cloud['status'],'awaiting_validation')
        self.assertNotIn('encrypted',cloud);self.assertNotIn('access_token',json.dumps(cloud,default=str))
        cid,pid=self.fixture();self.send(cid,'1');self.send(cid,'https://shopee.com.br/product/1/2')
        first=self.conversations(cid)[0]['busyJob'];self.send(cid,'https://shopee.com.br/product/1/3')
        self.assertEqual(self.conversations(cid)[0]['busyJob'],first)
        self.assertIn('anterior está em processamento',self.conversations(cid)[0]['replies'][-1]['text'])
        self.service().connect(self.a['localId'],self.ta,cid,False)
        with patch.object(self.operations,'lookup',side_effect=AssertionError('Disconnected')):self.service().tick(self.ta,self.a['localId'])
        self.assertEqual(self.service().job(self.a['localId'],self.ta,first)['state'],'failed')

    def test_disabled_auth_actor_blocks_job_without_reply(self):
        cid,pid=self.fixture();self.send(cid,'1');self.send(cid,'https://shopee.com.br/product/1/2')
        conversation=self.conversations(cid)[0];jid=conversation['busyJob'];replies=len(conversation['replies'])
        response=self.identity.client.post('/accounts:update',params={'key':'emulator'},headers={'Authorization':'Bearer owner'},json={'localId':self.a['localId'],'disableUser':True})
        self.assertTrue(response.is_success)
        with patch.object(self.operations,'lookup',side_effect=AssertionError('Disabled Auth actor')):self.service().tick(self.ta,self.a['localId'])
        self.assertEqual(self.service().job(self.a['localId'],self.ta,jid)['state'],'failed')
        self.assertEqual(len(self.conversations(cid)[0]['replies']),replies)


if __name__=='__main__':unittest.main()
