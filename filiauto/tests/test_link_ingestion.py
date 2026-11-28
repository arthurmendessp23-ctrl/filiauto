"""Durable links against isolated emulator accounts; providers are mocked."""
from datetime import timedelta
from unittest.mock import patch
import unittest
from tests import test_platform as h
from server import models
from server.link_ingestion import Links, Submit, Correct
from server.repository import AccessDenied, now
from server.distribution import Distribution
from server.destinations import Destinations


class LinkTest(unittest.TestCase):
    setUpClass=classmethod(h.PlatformTest.setUpClass.__func__)
    setUp=h.PlatformTest.setUp
    tearDown=h.PlatformTest.tearDown
    account=h.PlatformTest.account
    login=h.PlatformTest.login
    call=h.PlatformTest.call
    image=h.PlatformTest.image

    def service(self):return Links(self.operations)
    def submit(self,urls,request_key='a'*32):return self.service().submit(self.a['localId'],self.ta,Submit(urls=urls,request_key=request_key))
    def tick(self):return self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
    def item(self):return self.service().page(self.a['localId'],self.ta)['items'][0]

    def test_discard_removes_link_from_view_and_stops_pending_read(self):
        uid = self.a['localId']
        self.submit(['https://shopee.com.br/product/1/2'])
        iid = self.item()['id']
        with self.assertRaises(AccessDenied):
            self.service().discard(self.b['localId'], self.tb, iid)
        self.service().discard(uid, self.ta, iid)
        self.assertEqual(self.service().page(uid,self.ta)['items'], [])
        self.assertFalse(self.tick())

    def test_lookup_short_link_message_and_real_png_pipeline(self):
        from PIL import Image
        uid=self.a['localId'];original='https://s.shopee.com.br/fixture'
        self.repo.db.collection('tenants').document(self.ta).collection('connections').document('shopee').set({
            'encrypted':self.repo.vault.encrypt(self.ta+':shopee','{"app_id":"fixture","secret":"fake-test-secret"}')})
        with patch('server.short_links.redirect',return_value='https://shopee.com.br/product/1/2'),patch('server.shopee.lookup',return_value={
            'name':'Produto API de contrato','price_cents':2590,'url':'https://shopee.com.br/product/1/2','source':'shopee','image_url':'https://cf.shopee.com.br/fixture.png'}),patch('server.shopee.fetch_image',return_value=self.image()):
            result=self.call('/workspaces/'+self.ta+'/lookup',{'url':original})
        self.assertEqual(result.status_code,200,result.text)
        item=result.json();self.assertEqual(item['url'],original);self.assertIn(original,item['message'])
        payload={k:v for k,v in item.items() if k in models.Draft.model_fields}
        offer=self.operations.save_draft(uid,self.ta,models.Draft(**payload))
        jid=self.operations.queue_art(uid,self.ta,offer['id'],models.ArtRequest(format='story'))
        self.operations.process_one(tenant_id=self.ta,actor=uid)
        job=self.repo.db.collection('jobs').document(jid).get().to_dict()
        self.assertEqual(job['state'],'completed')
        with Image.open(self.operations.file(uid,self.ta,job['mediaId'])) as image:self.assertEqual(image.size,(1080,1920))

    def test_partial_acceptance_idempotency_quota_and_cross_tenant(self):
        urls=['https://shopee.com.br/product/1/2','invalid','https://shopee.com.br/product/1/2']
        result=self.submit(urls)
        self.assertEqual([r['accepted'] for r in result['results']],[True,False,False])
        self.assertEqual(self.submit(urls),result)
        with self.assertRaises(ValueError):self.submit([urls[0]])
        with self.assertRaises(AccessDenied):self.service().get(self.b['localId'],self.tb,self.item()['id'])
        self.repo.db.collection('tenants').document(self.ta).update({'limits':{'drafts':1}})
        self.assertFalse(self.submit(['https://shopee.com.br/product/1/3'],'b'*32)['results'][0]['accepted'])

    def test_waiting_link_can_be_completed_without_retrying_shopee(self):
        from server.shopee import RequestWait
        url='https://s.shopee.com.br/fixture-afiliado'
        uid=self.a['localId']
        self.submit([url])
        retry_at=now()+timedelta(minutes=5)
        with patch.object(self.operations,'lookup',side_effect=RequestWait('shopee_rate',retry_at,'http_429')) as lookup:
            self.assertTrue(self.tick())
            self.assertFalse(self.tick())
            lookup.assert_called_once()
        pending=self.item()
        self.assertEqual((pending['state'],pending['retry_at']),('pending',retry_at))
        product=models.Draft(name='Produto preenchido durante a espera',price_cents=2590,url=url)
        self.service().correct(uid,self.ta,pending['id'],Correct(expected_fence=pending['fence'],product=product))
        ready=self.item()
        self.assertEqual(ready['state'],'ready')
        self.assertIsNone(ready['retry_at'])
        self.assertIn(url,ready['product']['message'])
        self.assertFalse(self.tick())

    def test_worker_persists_product_message_original_and_continues_after_failure(self):
        from server.message_preferences import MessagePreferences,DraftTemplate
        MessagePreferences(self.repo).save(self.a['localId'],self.ta,'',DraftTemplate(body='Modelo da leitura: {nome}\n{link}'))
        first='https://shopee.com.br/product/1/2?affiliate=exact%2Bvalue'
        second='https://shopee.com.br/product/1/3'
        self.submit([first,second])
        def lookup(uid,tid,url):
            if url==first:raise ValueError('private diagnostic')
            return {'name':'Produto confirmado','price_cents':1990,'url':url,'photo_asset':None,'source':'manual','brand':'Teste','color':'#7c3aed'}
        with patch.object(self.operations,'lookup',side_effect=lookup):
            self.tick();self.tick()
        items=self.service().page(self.a['localId'],self.ta)['items']
        failed=next(r for r in items if r['url']==first)
        ready=next(r for r in items if r['url']==second)
        self.assertEqual(failed['state'],'needs_input');self.assertNotIn('private diagnostic',failed['error'])
        self.assertEqual(ready['state'],'ready');self.assertIn(second,ready['product']['message'])
        self.assertIn('Modelo da leitura:',ready['product']['message'])
        self.assertEqual(ready['product']['id'],ready['offerId'])
        group=Destinations(self.operations).save(self.a['localId'],self.ta,models.Destination(name='Contrato',status='active',channel='simulation'))
        job=Distribution(self.operations).enqueue(self.a['localId'],self.ta,models.DistributionRequest(offer_id=ready['product']['id'],destination_id=group['id']))
        self.assertEqual(job['offerId'],ready['offerId'])
        # A new service instance sees the same durable work, independently of browser lifecycle.
        self.assertEqual(len(Links(self.operations).page(self.a['localId'],self.ta)['items']),2)

    def test_manual_completion_fence_and_stale_edit_cas(self):
        url='https://shopee.com.br/product/1/2?affiliate=original'
        self.submit([url])
        with patch.object(self.operations,'lookup',side_effect=ValueError('missing credentials')):self.tick()
        row=self.item();product=models.Draft(name='Informado manualmente',price_cents=2990,url=url,manual_reviewed=True)
        command=Correct(expected_fence=row['fence'],product=product)
        saved=self.service().correct(self.a['localId'],self.ta,row['id'],command)
        self.assertEqual(saved['url'],url);self.assertIn(url,saved['message'])
        with self.assertRaises(ValueError):self.service().correct(self.a['localId'],self.ta,row['id'],command)
        current=self.item()
        self.operations.save_draft(self.a['localId'],self.ta,product.model_copy(update={'name':'Editado em outra tela'}),saved['id'])
        with self.assertRaises(ValueError):self.service().correct(self.a['localId'],self.ta,row['id'],Correct(expected_fence=current['fence'],expected_revision=saved['updatedAt'],product=product))

    def test_existing_pending_is_completed_by_new_inline_flow(self):
        url='https://shopee.com.br/product/1/8?affiliate=original'
        pending=self.repo.db.collection('tenants').document(self.ta).collection('pendingOffers').document('b'*32)
        pending.set({'url':url,'state':'pending','actor':self.a['localId'],'createdAt':now()})
        self.submit([url])
        with patch.object(self.operations,'lookup',side_effect=ValueError('no credential')):self.tick()
        row=self.item()
        saved=self.service().correct(self.a['localId'],self.ta,row['id'],Correct(expected_fence=row['fence'],product=models.Draft(name='Completar antigo',price_cents=1990,url=url)))
        self.assertEqual(pending.get().to_dict()['offerId'],saved['id'])
        self.assertEqual(pending.get().to_dict()['state'],'completed')

    def test_group_context_supplies_niche_and_foreign_group_is_denied(self):
        uid=self.a['localId']
        group=Destinations(self.operations).save(uid,self.ta,models.Destination(name='Casa',channel='simulation',status='active'))
        self.repo.db.collection('tenants').document(self.ta).collection('destinations').document(group['id']).update({'groupConfig':{'niche':'Casa'}})
        self.service().submit(uid,self.ta,Submit(urls=['https://shopee.com.br/product/1/9'],request_key='f'*32,destination_id=group['id']))
        with patch.object(self.operations,'lookup',return_value={'name':'Produto do grupo','price_cents':1990,'url':'https://shopee.com.br/product/1/9'}):self.tick()
        self.assertEqual(self.item()['product']['niche'],'Casa')
        with self.assertRaises(AccessDenied):self.service().submit(self.b['localId'],self.tb,Submit(urls=['https://shopee.com.br/product/1/9'],request_key='e'*32,destination_id=group['id']))

    def test_lease_recovery_and_revocation_prevent_commit(self):
        self.submit(['https://shopee.com.br/product/1/2'])
        row=self.item();ref=self.service().items.document(row['id'])
        ref.update({'state':'running','dueAt':now()-timedelta(seconds=1)})
        def revoke(*_):
            self.repo.db.collection('tenants').document(self.ta).update({'status':'suspended'})
            return {'name':'Produto','price_cents':1990,'url':row['url']}
        with patch.object(self.operations,'lookup',side_effect=revoke):self.tick()
        self.assertEqual(ref.get().to_dict()['state'],'needs_input')
        self.assertEqual(self.repo.db.collection('tenants').document(self.ta).collection('offers').count().get()[0][0].value,0)

    def test_scoped_release_cannot_release_other_group_or_reuse_key(self):
        uid=self.a['localId'];service=Distribution(self.operations)
        groups=[Destinations(self.operations).save(uid,self.ta,models.Destination(name='Grupo '+str(i),status='active',channel='simulation'))['id'] for i in range(2)]
        oid=self.operations.save_draft(uid,self.ta,models.Draft(name='Produto',price_cents=1990))['id']
        jobs=[service.enqueue(uid,self.ta,models.DistributionRequest(offer_id=oid,destination_id=did)) for did in groups]
        command=models.QueueRelease(destination_id=groups[1],count=None,request_key='d'*32)
        result=service.release(uid,self.ta,command)
        self.assertEqual([r['id'] for r in result['results']],[jobs[1]['id']])
        self.assertEqual(service.job(uid,self.ta,jobs[0]['id'])['state'],'review')
        with self.assertRaises(ValueError):service.release(uid,self.ta,models.QueueRelease(destination_id=groups[0],count=None,request_key='d'*32))
