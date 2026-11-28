"""Durable sandbox queue: receipts are simulated and never real deliveries."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
import unittest
from tests import test_platform as helpers
from server import models
from server.destinations import Destinations
from server.distribution import Distribution, forecast_slot
from server.repository import AccessDenied,now


class DistributionTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call
    image=helpers.PlatformTest.image
    def service(self):return Distribution(self.operations)
    def fixture(self,**changes):
        dest=Destinations(self.operations).save(self.a['localId'],self.ta,models.Destination(name='Simulador de laboratório',status='active',channel='simulation',interval_minutes=1,**changes))
        oid=self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Produto de teste',price_cents=1990))['id']
        return dest['id'],oid
    def enqueue(self,did,oid,**kw):return self.service().enqueue(self.a['localId'],self.ta,models.DistributionRequest(offer_id=oid,destination_id=did,**kw))
    def enable(self):self.service().set_control(self.a['localId'],self.ta,False)

    def test_forecast_respects_local_midnight_and_overnight_window(self):
        zone=ZoneInfo('America/Sao_Paulo')
        start=datetime(2026,11,21,2,50,tzinfo=timezone.utc)
        rules={'windows':[{'weekdays':[4],'start':'22:00','end':'02:00'}],'daily_limit':1}
        used=lambda day: int(day=='2026-11-20')
        slot=forecast_slot(start,start+timedelta(hours=3),rules,zone,used)
        self.assertEqual(slot,datetime(2026,11,21,3,0,tzinfo=timezone.utc))
        self.assertIsNone(forecast_slot(start,start+timedelta(minutes=5),rules,zone,used))
    def test_forecast_expedite_and_receipt_recalculate_without_concurrent_send(self):
        uid=self.a['localId']
        did,oid=self.fixture()
        service=self.service()
        group=self.repo.db.collection('tenants').document(self.ta).collection('destinations').document(did)
        group.update({'operationMode':'manual','timezone':'America/Sao_Paulo'})
        first=self.enqueue(did,oid,require_review=False)
        other=self.operations.save_draft(uid,self.ta,models.Draft(name='Oferta antecipada',price_cents=2990))['id']
        second=self.enqueue(did,other,require_review=False,scheduled_at=now()+timedelta(hours=1))
        self.assertEqual(service.schedule(uid,self.ta,did,'manual')['status'],'paused')
        self.enable()
        forecast=service.schedule(uid,self.ta,did,'manual')
        self.assertEqual(forecast['next_id'],first['id'])
        self.assertIn(second['id'],forecast['advance_ids'])
        with self.assertRaises(AccessDenied):
            service.expedite(self.b['localId'],self.tb,second['id'])
        service.expedite(uid,self.ta,second['id'])
        self.assertEqual(service.schedule(uid,self.ta,did,'manual')['next_id'],second['id'])
        entered,release=Event(),Event()
        def transport(job):
            entered.set()
            self.assertTrue(release.wait(10))
            return {'id':job['id'],'state':'simulated','real_delivery':False}
        with patch('server.distribution.simulate_transport',side_effect=transport) as dispatch, ThreadPoolExecutor() as pool:
            work=pool.submit(service.tick,tenant_id=self.ta,actor=uid)
            try:
                self.assertTrue(entered.wait(10))
                self.assertEqual(service.schedule(uid,self.ta,did,'manual')['status'],'sending')
                service.tick(tenant_id=self.ta,actor=uid)
                self.assertEqual(dispatch.call_count,1)
            finally:release.set()
            self.assertTrue(work.result(timeout=15))
        published=service.job(uid,self.ta,second['id'])
        self.assertEqual(published['state'],'simulated')
        forecast=service.schedule(uid,self.ta,did,'manual')
        slot=forecast['slots'][first['id']]
        self.assertAlmostEqual((slot-published['completedAt']).total_seconds(),60,places=2)
        service.expedite(uid,self.ta,first['id'])
        self.assertFalse(service.tick(tenant_id=self.ta,actor=uid))
        self.assertEqual(self.service().schedule(uid,self.ta,did,'manual')['slots'][first['id']],slot)

    def test_manual_shuffle_persists_and_middle_expedite_preserves_remaining_order(self):
        uid=self.a['localId']
        did,oid=self.fixture()
        service=self.service()
        group=self.repo.db.collection('tenants').document(self.ta).collection('destinations').document(did)
        group.update({'operationMode':'manual'})
        def create(name,priority):
            offer=self.operations.save_draft(uid,self.ta,models.Draft(name=name,price_cents=1990))
            return self.enqueue(did,offer['id'],require_review=False,priority=priority)['id']
        def order():
            return [item['id'] for item in Distribution(self.operations).page(uid,self.ta,destination_id=did,workflow='manual',upcoming=True)['items']]
        first=self.enqueue(did,oid,require_review=False)['id']
        second=create('Frigideira de cozinha',90)
        third=create('Chaleira elétrica',10)
        self.assertEqual(order(),[first,second,third])
        self.assertFalse(service.tick(tenant_id=self.ta,actor=uid,recent_manual=True))
        self.assertEqual(order(),[first,second,third])
        self.enable()
        with self.assertRaises(AccessDenied):
            service.reorder_manual(self.b['localId'],self.tb,did)
        service.reorder_manual(uid,self.ta,did)
        shuffled=order()
        self.assertCountEqual(shuffled,[first,second,third])
        self.assertNotEqual(shuffled,[first,second,third])
        fourth=create('Liquidificador portátil',100)
        self.assertEqual(order(),shuffled+[fourth])
        forecast=service.schedule(uid,self.ta,did,'manual')
        self.assertCountEqual(forecast['advance_ids'],shuffled+[fourth])
        chosen=shuffled[1]
        service.expedite(uid,self.ta,chosen)
        service.expedite(uid,self.ta,chosen)
        self.assertEqual(order(),shuffled+[fourth])
        self.assertEqual(service.schedule(uid,self.ta,did,'manual')['next_id'],chosen)
        self.assertTrue(service.tick(tenant_id=self.ta,actor=uid,recent_manual=True))
        self.assertFalse(service.tick(tenant_id=self.ta,actor=uid))
        pending=[shuffled[0],shuffled[2],fourth]
        self.assertEqual(order(),pending)
        completed=service.job(uid,self.ta,chosen)
        self.assertEqual(completed['state'],'simulated')
        self.assertFalse(completed['real_delivery'])
        forecast=service.schedule(uid,self.ta,did,'manual')
        self.assertEqual(list(forecast['slots']),pending)
        self.assertAlmostEqual((forecast['slots'][pending[0]]-completed['completedAt']).total_seconds(),60,places=2)

    def test_explicit_review_idempotency_simulated_receipt_and_cross_tenant(self):
        did,oid=self.fixture();job=self.enqueue(did,oid)
        self.assertEqual(job['state'],'review')
        self.assertEqual(self.enqueue(did,oid)['id'],job['id'])
        with self.assertRaises(AccessDenied):self.service().job(self.b['localId'],self.tb,job['id'])
        self.assertFalse(self.service().tick(tenant_id=self.ta,actor=self.a['localId']))
        self.service().action(self.a['localId'],self.ta,job['id'],'approve');self.enable();self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
        finished=self.service().job(self.a['localId'],self.ta,job['id'])
        self.assertEqual(finished['state'],'simulated');self.assertFalse(finished['real_delivery'])
        self.assertFalse(finished['receipt']['real_delivery'])

    def test_pause_schedule_and_limits(self):
        did,oid=self.fixture(daily_limit=1)
        job=self.enqueue(did,oid,require_review=False)
        self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
        blocked=self.service().job(self.a['localId'],self.ta,job['id'])
        self.assertEqual(blocked['state'],'pending');self.assertEqual(blocked['blocked'],'global_pause')
        self.enable()
        ref=self.repo.db.collection('distributionJobs').document(job['id']);ref.update({'dueAt':now()-timedelta(seconds=1)})
        self.service().tick(tenant_id=self.ta,actor=self.a['localId']);self.assertEqual(ref.get().to_dict()['state'],'simulated')
        other=self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Segundo produto',price_cents=1990))['id']
        second=self.enqueue(did,other,require_review=False)
        self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
        record=self.service().job(self.a['localId'],self.ta,second['id'])
        self.assertEqual(record['state'],'pending');self.assertIn('Limite diário',record['blocked'])
        self.service().action(self.a['localId'],self.ta,second['id'],'cancel')
        third=self.enqueue(did,other,scheduled_at=now()+timedelta(hours=1),require_review=False)
        self.assertGreater(third['dueAt'],now())
        self.service().action(self.a['localId'],self.ta,third['id'],'cancel')

    def test_cancel_wins_transport_race_and_quota_is_not_refunded(self):
        did,oid=self.fixture();job=self.enqueue(did,oid,require_review=False);self.enable()
        def cancel(_):
            self.service().action(self.a['localId'],self.ta,job['id'],'cancel')
            return {'id':'fixture','state':'simulated','real_delivery':False}
        with patch('server.distribution.simulate_transport',side_effect=cancel):self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
        self.assertEqual(self.service().job(self.a['localId'],self.ta,job['id'])['state'],'cancelled')
        tenant=self.repo.db.collection('tenants').document(self.ta)
        usage=list(tenant.collection('destinations').document(did).collection('usage').stream())
        self.assertEqual(usage[0].to_dict()['count'],1)

    def test_ambiguous_execution_never_retries_even_after_cancel(self):
        did,oid=self.fixture();job=self.enqueue(did,oid,require_review=False);self.enable()
        with patch('server.distribution.simulate_transport',side_effect=OSError('Synthetic interruption')):self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
        self.assertEqual(self.service().job(self.a['localId'],self.ta,job['id'])['state'],'unknown')
        self.assertEqual(self.service().action(self.a['localId'],self.ta,job['id'],'cancel'),'unknown')
        for action in ['approve','retry']:
            with self.assertRaises(ValueError):self.service().action(self.a['localId'],self.ta,job['id'],action)

    def test_changed_offer_or_destination_requires_review_and_no_real_channel(self):
        did,oid=self.fixture();job=self.enqueue(did,oid,require_review=False);self.enable()
        self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Título atualizado',price_cents=1990),oid)
        self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
        self.assertEqual(self.service().job(self.a['localId'],self.ta,job['id'])['state'],'review')
        other=Destinations(self.operations).save(self.a['localId'],self.ta,models.Destination(name='Grupo convencional',channel='whatsapp_group',status='active'))
        with self.assertRaisesRegex(ValueError,'autorize envios locais'):self.enqueue(other['id'],oid)

    def test_art_job_uses_same_worker_and_private_media(self):
        did,oid=self.fixture()
        mid=self.operations.upload(self.a['localId'],self.ta,self.image())
        self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Produto com imagem',price_cents=1990,photo_asset=mid),oid)
        job=self.enqueue(did,oid,art=True,require_review=False);self.enable()
        self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
        current=self.service().job(self.a['localId'],self.ta,job['id'])
        self.assertIn('artJobId',current)
        self.operations.process_one(tenant_id=self.ta,actor=self.a['localId'])
        self.repo.db.collection('distributionJobs').document(job['id']).update({'dueAt':now()-timedelta(seconds=1)})
        self.service().tick(tenant_id=self.ta,actor=self.a['localId']);self.service().tick(tenant_id=self.ta,actor=self.a['localId'])
        current=self.service().job(self.a['localId'],self.ta,job['id'])
        self.assertEqual(current['state'],'simulated');self.assertIn('mediaId',current)
        self.assertTrue(self.operations.file(self.a['localId'],self.ta,current['mediaId']).exists())

    def test_expiration_retry_backoff_and_disabled_auth_actor(self):
        did,oid=self.fixture();job=self.enqueue(did,oid,require_review=False);self.enable()
        ref=self.repo.db.collection('distributionJobs').document(job['id'])
        ref.update({'expiresAt':now()-timedelta(seconds=1)})
        self.service().tick(tenant_id=self.ta,actor=self.a['localId']);self.assertEqual(ref.get().to_dict()['state'],'expired')
        later=self.enqueue(did,oid,scheduled_at=now()+timedelta(minutes=1),require_review=False)
        second=self.repo.db.collection('distributionJobs').document(later['id'])
        second.update({'state':'failed'})
        self.service().action(self.a['localId'],self.ta,later['id'],'retry')
        self.assertGreaterEqual((second.get().to_dict()['dueAt']-now()).total_seconds(),29)
        second.update({'dueAt':now()-timedelta(seconds=1)})
        response=self.identity.client.post('/accounts:update',params={'key':'emulator'},headers={'Authorization':'Bearer owner'},json={'localId':self.a['localId'],'disableUser':True})
        self.assertTrue(response.is_success)
        self.service().tick(tenant_id=self.ta,actor=self.a['localId']);self.assertEqual(second.get().to_dict()['state'],'failed')


if __name__=='__main__':unittest.main()
