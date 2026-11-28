"""Remaining 2.0 contracts, synthetic tenants and mocked product lookup only."""
import unittest
from contextlib import closing
from tests import test_platform as helpers
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from tests.test_private_bot import PrivateBotTest as B
from server import models
from server.private_bot import PrivateBot,MENU
from server.repository import AccessDenied
from server.templates import Templates


class ContinuityTest(unittest.TestCase):
    setUpClass=classmethod(B.setUpClass.__func__)
    setUp=B.setUp;tearDown=B.tearDown;account=B.account;login=B.login;call=B.call;image=B.image
    fixture=B.fixture;send=B.send;conversations=B.conversations;fresh=B.fresh;number=B.number
    bootstrap=helpers.PlatformTest.bootstrap
    def service(self):return PrivateBot(self.operations)
    def save(self,**fields):return self.service().save_settings(self.a['localId'],self.ta,models.PrivateBotSettings(**fields))

    def test_settings_owner_scope_csrf_and_concurrent_cas(self):
        root='/api/v1/workspaces/'+self.ta+'/private/settings'
        self.assertEqual(self.client.get(root).json()['revision'],0)
        self.assertEqual(self.client.put(root,json={'greeting':'Sem CSRF'}).status_code,403)
        def write(text):
            try:return self.save(greeting=text)['revision']
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:values=list(pool.map(write,['Primeira edição','Segunda edição']))
        self.assertEqual(sorted(v for v in values if v is not None),[1])
        self.login(self.b)
        self.assertEqual(self.client.get(root).status_code,404)
        self.assertEqual(self.call('/workspaces/'+self.ta+'/private/settings',{'greeting':'Outro cliente','expected_revision':1},'PUT').status_code,404)
        self.repo.db.collection('tenants').document(self.ta).collection('members').document(self.b['localId']).set({'role':'operator','active':True})
        with self.assertRaises(AccessDenied):self.service().settings(self.b['localId'],self.ta)
        with self.assertRaises(AccessDenied):self.service().save_settings(self.b['localId'],self.ta,models.PrivateBotSettings())

    def test_greeting_keeps_menu_and_pause_silences_and_cancels_pending(self):
        cid,_=self.fixture();self.save(greeting='Bem-vindo à minha vitrine!')
        self.send(cid,'olá')
        self.assertEqual(self.conversations(cid)[0]['replies'][-1]['text'],'Bem-vindo à minha vitrine!\n\n'+MENU)
        self.send(cid,'1');self.send(cid,'https://shopee.com.br/product/1/2')
        job=self.conversations(cid)[0]['busyJob'];count=len(self.conversations(cid)[0]['replies'])
        self.save(enabled=False,expected_revision=1)
        with patch.object(self.operations,'lookup',side_effect=AssertionError('Paused bot must not consult')):self.service().tick(self.ta,self.a['localId'])
        self.assertEqual(self.service().job(self.a['localId'],self.ta,job)['state'],'failed')
        self.send(cid,'olá')
        self.assertEqual(len(self.conversations(cid)[0]['replies']),count)
        self.save(expected_revision=2);self.send(cid,'olá')
        self.assertEqual(self.conversations(cid)[0]['replies'][-1]['text'],MENU)

    def test_private_message_template_retains_affiliate_and_omits_unknown(self):
        uid=self.a['localId'];templates=Templates(self.operations)
        template=templates.save(uid,self.ta,'messages',models.MessageTemplate(name='Mensagem do bot',body='Minha chamada\n{nome}\nDe {preco_anterior}\nCupom {cupom}\n{preco}\n{link}'))
        self.save(message_template_id=template['id'])
        cid,_=self.fixture();self.send(cid,'1');self.send(cid,'https://shopee.com.br/product/1/2')
        jid=self.conversations(cid)[0]['busyJob']
        with patch.object(self.operations,'lookup',side_effect=self.fresh):self.service().tick(self.ta,uid)
        reply=self.conversations(cid)[0]['replies'][-1]['text']
        self.assertIn('Minha chamada',reply);self.assertIn('R$ 19,90',reply);self.assertIn('https://shopee.com.br/product/1/2',reply)
        self.assertNotIn('Cupom',reply);self.assertNotIn('De ',reply)
        self.assertFalse(self.service().job(uid,self.ta,jid)['real_delivery'])
        with self.assertRaises(AccessDenied):self.service().save_settings(self.b['localId'],self.tb,models.PrivateBotSettings(message_template_id=template['id']))
        templates.save(uid,self.ta,'messages',models.MessageTemplate(name='Arquivado',body='{nome}',archived=True),template['id'],1)
        with self.assertRaises(ValueError):self.save(message_template_id=template['id'],expected_revision=1)

    def test_art_template_and_format_used_by_real_art_job(self):
        uid=self.a['localId']
        template=Templates(self.operations).save(uid,self.ta,'arts',models.ArtTemplate(name='Bot premium',config=models.ArtConfig(family='premium_minimalista'),headline='Minha oferta'))
        self.save(art_template_id=template['id'],format='portrait')
        cid,_=self.fixture();self.send(cid,'2');self.send(cid,'https://shopee.com.br/product/1/2')
        jid=self.conversations(cid)[0]['busyJob']
        with patch.object(self.operations,'lookup',side_effect=self.fresh):self.service().tick(self.ta,uid)
        job=self.service().job(uid,self.ta,jid)
        art=self.repo.db.collection('jobs').document(job['artJobId']).get().to_dict()
        self.assertEqual(art['request']['format'],'portrait')
        offer=self.operations.draft(uid,self.ta,job['offerId'])
        self.assertEqual(offer['art_config']['family'],'premium_minimalista');self.assertEqual(offer['headline'],'Minha oferta')
        self.operations.process_one(tenant_id=self.ta,actor=uid)
        self.service().tick(self.ta,uid)
        self.assertEqual(self.service().job(uid,self.ta,jid)['state'],'completed')

    def test_profile_is_personal_validated_and_available_without_subscription(self):
        path='/account/profile';before=self.repo.db.collection('users').document(self.b['localId']).get().to_dict()
        self.assertEqual(self.call(path,{'display_name':'Pessoa sintética','expected_revision':0},'PATCH').status_code,200)
        self.assertEqual(self.client.get('/api/v1'+path).json()['display_name'],'Pessoa sintética')
        self.assertEqual(self.call(path,{'display_name':'Edição antiga','expected_revision':0},'PATCH').status_code,400)
        self.assertEqual(self.call(path,{'display_name':'Outro UID','expected_revision':1,'uid':self.b['localId']},'PATCH').status_code,422)
        self.assertEqual(self.call(path,{'display_name':'   ','expected_revision':1},'PATCH').status_code,422)
        self.assertEqual(self.repo.db.collection('users').document(self.b['localId']).get().to_dict(),before)
        self.repo.db.collection('tenants').document(self.ta).update({'billingManaged':True})
        self.assertEqual(self.call(path,{'display_name':'Conta com acesso financeiro restrito','expected_revision':1},'PATCH').status_code,200)
        self.assertEqual(self.client.patch('/api/v1'+path,json={'display_name':'Sem CSRF','expected_revision':2}).status_code,403)
        self.login(self.b);self.assertEqual(self.client.get('/api/v1'+path).json()['display_name'],'')

    def test_review_projection_upgrade_rebuild_and_canonical_library(self):
        import sqlite3,tempfile
        from pathlib import Path
        from server.search_index import SearchIndex
        uid=self.a['localId'];tenant=self.repo.db.collection('tenants').document(self.ta)
        normal=self.operations.save_draft(uid,self.ta,models.Draft(name='Rascunho normal',price_cents=100))['id']
        review=self.operations.save_draft(uid,self.ta,models.Draft(name='Oferta em revisão',price_cents=200))['id']
        archived=self.operations.save_draft(uid,self.ta,models.Draft(name='Revisão arquivada',price_cents=300))['id']
        tenant.collection('offers').document(review).update({'commercial':{'review_required':True}})
        tenant.collection('offers').document(archived).update({'commercial':{'review_required':True},'status':'archived'})
        with tempfile.TemporaryDirectory() as directory:
            with closing(sqlite3.connect(Path(directory)/'search-v1.sqlite3')) as sql,sql:
                sql.executescript('CREATE TABLE offers(tenant TEXT,id TEXT,name TEXT,price INTEGER,source TEXT,status TEXT,niche TEXT,updated REAL,UNIQUE(tenant,id));CREATE TABLE migrations(tenant TEXT PRIMARY KEY,cursor TEXT,ready INTEGER NOT NULL);')
                sql.execute('INSERT INTO migrations VALUES(?,?,1)',(self.ta,'old-cursor'))
            with patch('server.search_index.data_directory',return_value=Path(directory)):index=SearchIndex(self.repo.db)
            self.assertFalse(index.ensure(self.ta))
            self.assertTrue(self.repo.db.collection('searchMigrations').document(self.ta).get().exists)
            self.assertTrue(index.ensure(self.ta,advance=True))
            self.assertEqual([v['id'] for v in index.query(self.ta,uid,status='review')['ids']],[review])
            self.assertEqual(index.query(self.tb,self.b['localId'],status='review')['total'],0)
            self.assertEqual(index.query(self.ta,uid,status='')['total'],3)
            tenant.collection('offers').document(review).update({'commercial':{'review_required':False}})
            index.offer(self.ta,review)
            self.assertEqual(index.query(self.ta,uid,status='review')['total'],0)
            self.assertEqual(tenant.collection('offers').document(normal).get().to_dict()['price_cents'],100)

    def test_composition_defaults_are_tenant_scoped_cas_and_do_not_rewrite(self):
        uid=self.a['localId'];path='/workspaces/'+self.ta+'/brand/composition'
        old=self.operations.save_draft(uid,self.ta,models.Draft(name='Oferta antiga',price_cents=1990))['id']
        config=models.ArtConfig(family='eletronicos',background='contrast',price_position='top',product_scale=.8).model_dump()
        result=self.call(path,{'config':config,'expected_revision':0},'PUT');self.assertEqual(result.status_code,200)
        self.assertEqual(self.call(path,{'config':config,'expected_revision':0},'PUT').status_code,400)
        self.assertEqual(self.client.put('/api/v1'+path,json={'config':config,'expected_revision':1}).status_code,403)
        self.assertEqual(self.client.get('/api/v1'+path).json()['config'],config)
        new=self.operations.save_draft(uid,self.ta,models.Draft(name='Nova oferta',price_cents=2990))
        self.assertEqual(new['art_config'],config)
        self.assertEqual(new['price_cents'],2990)
        self.assertEqual(self.operations.draft(uid,self.ta,old)['art_config']['family'],'vitrine_moderna')
        explicit=self.operations.save_draft(uid,self.ta,models.Draft(name='Modelo explícito',price_cents=3990,art_config=models.ArtConfig(family='moda_beleza')))
        self.assertEqual(explicit['art_config']['family'],'moda_beleza')
        other=self.operations.save_draft(self.b['localId'],self.tb,models.Draft(name='Outro cliente',price_cents=4990))
        self.assertEqual(other['art_config']['family'],'vitrine_moderna')
        self.login(self.b)
        self.assertEqual(self.client.get('/api/v1'+path).status_code,404)
        self.assertEqual(self.call(path,{'config':config,'expected_revision':1},'PUT').status_code,404)

    def test_admin_client_metadata_mfa_allowlist_without_membership(self):
        path='/platform/clients/'+self.tb+'/details'
        self.assertEqual(self.client.get('/api/v1'+path).status_code,404)
        self.bootstrap()
        tenant=self.repo.db.collection('tenants').document(self.tb)
        tenant.collection('connections').document('shopee').set({'encrypted':'synthetic-secret-must-not-leak','status':'saved','app_secret':'synthetic-private-field'})
        self.repo.db.collection('users').document(self.b['localId']).update({'displayName':'Pessoa do outro cliente'})
        response=self.client.get('/api/v1'+path)
        self.assertEqual(response.status_code,200)
        details=response.json()
        self.assertEqual(details['owner']['name'],'Pessoa do outro cliente')
        self.assertEqual(details['owner']['email'],self.b['email'])
        self.assertEqual(details['usage']['drafts'],0)
        self.assertTrue(details['connections'][0]['configured'])
        self.assertNotIn('synthetic-secret',response.text);self.assertNotIn('app_secret',response.text)
        self.assertEqual(self.client.get('/api/v1/workspaces/'+self.tb+'/offers').status_code,404)
        self.login(self.a) # New session has no MFA step-up.
        self.assertEqual(self.client.get('/api/v1'+path).status_code,404)


# Keep unittest from collecting the imported helper class a second time.
del B


if __name__=='__main__':unittest.main()
