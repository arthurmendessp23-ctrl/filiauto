"""Queue edits, manual release and verified price repetition under tenant fences."""
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import unittest
from tests import test_distribution as h
from server import models
from server.distribution import Distribution,publication_key,repeat_allowed
from server.repository import now,AccessDenied

class QueueDefinitiveTest(unittest.TestCase):
 setUpClass=classmethod(h.DistributionTest.setUpClass.__func__)
 setUp=h.DistributionTest.setUp;tearDown=h.DistributionTest.tearDown
 account=h.DistributionTest.account;login=h.DistributionTest.login;call=h.DistributionTest.call;image=h.DistributionTest.image
 fixture=h.DistributionTest.fixture;enqueue=h.DistributionTest.enqueue;enable=h.DistributionTest.enable
 def service(self):return Distribution(self.operations)
 def test_edit_cas_preserves_original_link_and_worker_uses_message(self):
  did,oid=self.fixture();tenant=self.repo.db.collection('tenants').document(self.ta)
  offer=self.operations.draft(self.a['localId'],self.ta,oid)
  offer=self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name=offer['name'],price_cents=1990,url='https://shopee.com.br/product/1/2',manual_reviewed=True),oid)
  job=self.enqueue(did,oid);uid=self.a['localId']
  with self.assertRaises(ValueError):self.service().edit(uid,self.ta,job['id'],models.QueueEdit(expected_fence=job['fence'],message='Link removido'))
  edit=self.service().edit(uid,self.ta,job['id'],models.QueueEdit(expected_fence=job['fence'],message='Texto revisado https://shopee.com.br/product/1/2',priority=99))
  with self.assertRaises(ValueError):self.service().edit(uid,self.ta,job['id'],models.QueueEdit(expected_fence=job['fence'],priority=1))
  with self.assertRaises(AccessDenied):self.service().edit(self.b['localId'],self.tb,job['id'],models.QueueEdit(expected_fence=edit['fence'],priority=1))
  self.service().action(uid,self.ta,job['id'],'approve');self.enable()
  with patch('server.distribution.simulate_transport',return_value={'state':'simulated','real_delivery':False}) as transport:self.service().tick(tenant_id=self.ta,actor=uid)
  self.assertEqual(transport.call_args[0][0]['message'],'Texto revisado https://shopee.com.br/product/1/2')
  ledger=tenant.collection('destinations').document(did).collection('productPublications').document(publication_key(offer)).get()
  self.assertTrue(ledger.exists)
 def test_release_exact_count_idempotent_unknown_excluded_and_intervals_obeyed(self):
  did,oid=self.fixture();uid=self.a['localId'];first=self.enqueue(did,oid)
  oid2=self.operations.save_draft(uid,self.ta,models.Draft(name='Outra oferta',price_cents=2990))['id'];second=self.enqueue(did,oid2)
  data=models.QueueRelease(count=1,request_key='c'*32)
  initial=self.service().release(uid,self.ta,data);repeat=self.service().release(uid,self.ta,data)
  self.assertEqual(initial['results'],repeat['results']);self.assertEqual(len(initial['results']),1)
  self.assertTrue(self.service().control(uid,self.ta).get('paused',True))
  self.assertTrue(self.service().control(uid,self.ta)['manualOverride'])
  self.service().tick(tenant_id=self.ta,actor=uid);self.service().tick(tenant_id=self.ta,actor=uid)
  states=[self.service().job(uid,self.ta,j['id'])['state'] for j in (first,second)]
  self.assertEqual(states.count('simulated'),1)
  self.assertEqual(states.count('review'),1)
  with self.assertRaises(ValueError):self.service().release(uid,self.ta,models.QueueRelease(count=2,request_key='c'*32))
  with self.assertRaises(AccessDenied):self.service().release(self.b['localId'],self.ta,models.QueueRelease(request_key='d'*32))
  other=second if second['id']!=initial['results'][0]['id'] else first
  self.repo.db.collection('distributionJobs').document(other['id']).update({'state':'unknown'})
  self.assertEqual(self.service().release(uid,self.ta,models.QueueRelease(count=None,request_key='e'*32))['results'],[])
 def test_verified_change_threshold_and_no_calendar_based_repeat(self):
  offer={'url':'https://shopee.com.br/product/1/2','price_cents':900,'source':'shopee','verifiedAt':now()}
  last={'state':'simulated','price_cents':1000,'verified':True,'at':now()-timedelta(days=30)}
  self.assertFalse(repeat_allowed(last,offer,{}))
  self.assertTrue(repeat_allowed(last,offer,{'repeat_min_delta_percent':10}))
  self.assertFalse(repeat_allowed(last,offer,{'repeat_min_delta_cents':101}))
  self.assertFalse(repeat_allowed({**last,'verified':False},offer,{'repeat_min_delta_cents':1}))
  self.assertFalse(repeat_allowed(last,{**offer,'price_cents':1000},{'repeat_min_delta_cents':1}))
  self.assertFalse(repeat_allowed(last,{**offer,'source':'manual'},{'repeat_min_delta_cents':1}))
  self.assertFalse(repeat_allowed({**last,'state':'unknown'},offer,{'repeat_min_delta_cents':1}))
  self.assertFalse(repeat_allowed({**last,'state':'running'},offer,{'repeat_min_delta_cents':1}))
  self.assertEqual(publication_key(offer),publication_key({**offer,'url':'https://shopee.com.br/nome-i.1.2?tracking=a'}))
 def test_concurrent_jobs_same_product_only_one_simulates_and_old_history_blocks(self):
  uid=self.a['localId'];did,oid=self.fixture();first=self.enqueue(did,oid,require_review=False)
  second=self.enqueue(did,oid,scheduled_at=now()-timedelta(seconds=1),require_review=False);self.enable()
  with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(lambda _:self.service().tick(tenant_id=self.ta,actor=uid),range(2)))
  jobs=[self.service().job(uid,self.ta,j['id']) for j in (first,second)]
  self.assertEqual(sum(j['state']=='simulated' for j in jobs),1)
  tenant=self.repo.db.collection('tenants').document(self.ta)
  for row in tenant.collection('destinations').document(did).collection('productPublications').stream():row.reference.delete()
  tenant.collection('settings').document('publicationHistory').delete()
  self.assertTrue(self.service().ensure_publication_history(uid,self.ta))
  ledger=tenant.collection('destinations').document(did).collection('productPublications').document(publication_key(first['snapshot'])).get().to_dict()
  self.assertEqual(ledger['state'],'simulated')
  self.assertFalse(repeat_allowed(ledger,first['snapshot'],{}))
 def test_manually_prepared_message_is_preserved_and_pro_expiry_blocks_queued_automation(self):
  uid=self.a['localId'];did,oid=self.fixture()
  offer=self.operations.draft(uid,self.ta,oid);message='Texto manual revisado'
  self.operations.save_draft(uid,self.ta,models.Draft(name=offer['name'],price_cents=1990,message=message),oid)
  job=self.enqueue(did,oid);self.assertEqual(job['message'],message)
  tenant=self.repo.db.collection('tenants').document(self.ta)
  aid='a'*32
  tenant.collection('automations').document(aid).set({'enabled':True,'consent':True,'source':'library'})
  automation=self.service().enqueue(uid,self.ta,models.DistributionRequest(offer_id=oid,destination_id=did,scheduled_at=now()-timedelta(seconds=1),require_review=False),automation_id=aid)
  tenant.update({'features':{'automations':False}});self.enable()
  with patch('server.distribution.simulate_transport',side_effect=AssertionError('Pro expired')):self.service().tick(tenant_id=self.ta,actor=uid)
  self.assertEqual(self.service().job(uid,self.ta,automation['id'])['state'],'failed')
 def test_legacy_unknown_origin_after_downgrade_requires_explicit_manual_review(self):
  from google.cloud import firestore
  uid=self.a['localId'];did,oid=self.fixture();job=self.enqueue(did,oid,require_review=False)
  self.repo.db.collection('distributionJobs').document(job['id']).update({'automationId':firestore.DELETE_FIELD})
  self.repo.db.collection('tenants').document(self.ta).update({'features':{'automations':False}});self.enable()
  with patch('server.distribution.simulate_transport',side_effect=AssertionError('Legacy origin requires review')):self.service().tick(tenant_id=self.ta,actor=uid)
  self.assertEqual(self.service().job(uid,self.ta,job['id'])['state'],'review')
  self.service().release(uid,self.ta,models.QueueRelease(count=1,request_key='a'*32))
  self.service().tick(tenant_id=self.ta,actor=uid)
  self.assertEqual(self.service().job(uid,self.ta,job['id'])['state'],'simulated')

if __name__=='__main__':unittest.main()
