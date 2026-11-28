"""Tenant notification ACL and support without integration credential access."""
from datetime import datetime,timezone
import secrets
import unittest
from unittest.mock import patch
from google.cloud import firestore
from server import models
from server.notifications import Notifications
from server.support import Support
from server.repository import now,AccessDenied
from tests import test_platform as helpers


class SupportTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp;tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account;login=helpers.PlatformTest.login;call=helpers.PlatformTest.call
    bootstrap=helpers.PlatformTest.bootstrap
    def service(self):return Support(self.operations)
    def ticket(self):
        return self.service().create(self.a['localId'],self.ta,models.SupportTicket(subject='Ajuda para configurar',message='Como configurar meu modelo?',request_key=secrets.token_hex(16)))
    def test_tickets_cross_tenant_roles_secret_guard_and_revision(self):
        service=self.service();ticket=self.ticket();uid=self.a['localId'];rid=ticket['id']
        with self.assertRaises(AccessDenied):service.detail(self.b['localId'],self.tb,rid)
        with self.assertRaises(AccessDenied):service.detail(self.b['localId'],self.ta,rid)
        self.repo.db.collection('tenants').document(self.ta).collection('members').document(self.b['localId']).set({'role':'operator','active':True})
        with self.assertRaises(AccessDenied):service.create(self.b['localId'],self.ta,models.SupportTicket(subject='Sem permissão',message='Não sou proprietário',request_key=secrets.token_hex(16)))
        reply=models.SupportReply(message='Mais detalhes do problema',expected_revision=1,request_key=secrets.token_hex(16))
        self.assertFalse(service.reply(uid,self.ta,rid,reply)['reused']);self.assertTrue(service.reply(uid,self.ta,rid,reply)['reused'])
        with self.assertRaises(ValueError):service.reply(uid,self.ta,rid,reply.model_copy(update={'request_key':secrets.token_hex(16)}))
        with self.assertRaises(ValueError):service.reply(uid,self.ta,rid,models.SupportReply(message='api_key=SEGREDO_DE_TESTE',expected_revision=2,request_key=secrets.token_hex(16)))
        self.assertEqual(len(service.detail(uid,self.ta,rid)['messages']),2)
        service.status(uid,self.ta,rid,models.SupportStatus(status='closed',expected_revision=2))
        with self.assertRaises(ValueError):service.reply(uid,self.ta,rid,models.SupportReply(message='Não pode responder fechado',expected_revision=3,request_key=secrets.token_hex(16)))
    def test_admin_response_requires_mfa_and_does_not_grant_vault_membership(self):
        ticket=self.ticket();url='/platform/support/'+self.ta+'/tickets/'+ticket['id']
        self.assertEqual(self.client.get('/api/v1'+url).status_code,404)
        self.bootstrap()
        reply={'message':'Abra Meus modelos e escolha a família desejada.','expected_revision':1,'request_key':secrets.token_hex(16)}
        result=self.call(url+'/reply',reply);self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(self.client.get('/api/v1'+url).json()['ticket']['status'],'waiting_customer')
        # Another tenant's credentials remain inaccessible even to this global owner.
        self.assertEqual(self.client.get('/api/v1/workspaces/'+self.tb+'/integrations').status_code,404)
        self.assertEqual(self.client.get('/api/v1/platform/support/tickets').status_code,200)
        self.login(self.a)
        self.assertEqual(self.client.get('/api/v1'+url).status_code,404)
    def test_notification_projection_dedup_read_state_filters_and_privacy(self):
        tenant=self.repo.db.collection('tenants').document(self.ta);uid=self.a['localId'];n=Notifications(self.operations)
        for i in range(55):tenant.collection('audit').document().create({'action':'art.completed' if i%2 else 'channel.disconnected','resource':secrets.token_hex(16),'at':now(),'ignored_secret':'NAO_COPIAR'})
        n.page(uid,self.ta);n.tick(self.ta);n.tick(self.ta)
        all_items=n.page(uid,self.ta);self.assertEqual(len(all_items['items']),20)
        self.assertIsNotNone(all_items['next_cursor']);nid=all_items['items'][0]['id']
        n.read(uid,self.ta,nid);self.assertTrue(any(r['read'] for r in n.page(uid,self.ta)['items']))
        self.assertNotIn(nid,{r['id'] for r in n.page(uid,self.ta,unread=True)['items']})
        total=tenant.collection('notifications').count().get()[0][0].value;n.tick(self.ta)
        self.assertEqual(tenant.collection('notifications').count().get()[0][0].value,total)
        self.assertNotIn('ignored_secret',str(all_items));self.assertEqual({r['kind'] for r in n.page(uid,self.ta,kind='art')['items']},{'art'})
        self.repo.db.collection('tenants').document(self.ta).collection('members').document(self.b['localId']).set({'role':'reader','active':True})
        reader=n.page(self.b['localId'],self.ta);self.assertTrue(all(r['visibility']=='team' for r in reader['items']))
        private=n.page(uid,self.ta,kind='connection')['items'][0]['id']
        with self.assertRaises(AccessDenied):n.read(self.b['localId'],self.ta,private)
        with self.assertRaises(AccessDenied):n.read(uid,self.tb,nid)
    def test_support_quota_idempotency_flags_and_limit_notification(self):
        uid=self.a['localId'];service=self.service();tenant=self.repo.db.collection('tenants').document(self.ta)
        tenant.update({'limits':{'support_tickets_day':1,'storage_mb':1}})
        data=models.SupportTicket(subject='Dúvida inicial',message='Como começar?',request_key=secrets.token_hex(16))
        first=service.create(uid,self.ta,data);self.assertEqual(service.create(uid,self.ta,data)['id'],first['id'])
        with self.assertRaises(ValueError):self.ticket()
        tenant.collection('usage').document('storage').set({'state':'ready','bytes':1024*1024})
        n=Notifications(self.operations);one=n.page(uid,self.ta,kind='limit');self.assertEqual(len(one['items']),1)
        n.page(uid,self.ta,kind='limit');self.assertEqual(tenant.collection('notifications').count().get()[0][0].value,1)
        tenant.update({'features':{'support':False,'notifications':False}})
        with self.assertRaises(AccessDenied):service.detail(uid,self.ta,first['id'])
        with self.assertRaises(AccessDenied):n.page(uid,self.ta)

    def test_support_notification_uses_commit_clock_after_projection_cursor(self):
        uid=self.a['localId'];ticket=self.ticket();tenant=self.repo.db.collection('tenants').document(self.ta)
        n=Notifications(self.operations);n.page(uid,self.ta)
        tenant.collection('audit').document().create({'action':'art.completed','resource':secrets.token_hex(16),'at':firestore.SERVER_TIMESTAMP})
        n.tick(self.ta);self.assertEqual(len(n.page(uid,self.ta)['items']),1)
        self.bootstrap()
        # A producer clock behind the projection cursor must not lose the notification.
        with patch('server.support.now',return_value=datetime(2000,1,1,tzinfo=timezone.utc)):
            response=self.call('/platform/support/'+self.ta+'/tickets/'+ticket['id']+'/reply',{'message':'Orientação de teste sem dados sensíveis.','expected_revision':1,'request_key':secrets.token_hex(16)})
        self.assertEqual(response.status_code,200,response.text)
        n.tick(self.ta)
        notices=n.page(uid,self.ta,kind='support')['items']
        self.assertEqual(len(notices),1);self.assertEqual(notices[0]['resource'],ticket['id'])
