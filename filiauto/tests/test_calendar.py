"""Calendar merges bounded cursors; human reminders never become delivery receipts."""
from datetime import timedelta
import unittest
from tests import test_platform as helpers
from server import models
from server.calendar import Calendar,cursor_decode
from server.destinations import Destinations
from server.distribution import Distribution
from server.repository import AccessDenied,now


class CalendarTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call
    def service(self):return Calendar(self.operations)
    def fixture(self):
        dest=Destinations(self.operations).save(self.a['localId'],self.ta,models.Destination(name='Calendário de teste',channel='simulation',status='active',daily_limit=1))['id']
        oid=self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Produto agendado',price_cents=10000,niche='Cozinha'))['id']
        return dest,oid
    def ready(self):
        for _ in range(100):
            if self.service().migrate():return
        self.fail('Migração limitada não concluiu no catálogo de fixtures.')

    def test_merge_pagination_filters_and_tenant_isolation(self):
        did,oid=self.fixture();at=now()+timedelta(hours=2)
        Distribution(self.operations).enqueue(self.a['localId'],self.ta,models.DistributionRequest(offer_id=oid,destination_id=did,scheduled_at=at))
        self.service().reminder(self.a['localId'],self.ta,models.CalendarReminder(offer_id=oid,destination_id=did,scheduled_at=at+timedelta(minutes=10)))
        self.ready()
        first=self.service().view(self.a['localId'],self.ta,now(),now()+timedelta(days=1),size=1)
        self.assertEqual(first['items'][0]['kind'],'queue');self.assertIsNotNone(first['next_cursor'])
        tail=self.service().view(self.a['localId'],self.ta,now(),now()+timedelta(days=1),before=first['next_cursor'],size=1)
        self.assertEqual(tail['items'][0]['kind'],'assisted');self.assertIsNone(tail['next_cursor'])
        filtered=self.service().view(self.a['localId'],self.ta,now(),now()+timedelta(days=1),niche='Outro nicho')
        self.assertEqual(filtered['items'],[])
        self.assertEqual(self.service().view(self.b['localId'],self.tb,now(),now()+timedelta(days=1))['items'],[])
        with self.assertRaises(AccessDenied):self.service().view(self.b['localId'],self.ta,now(),now()+timedelta(days=1))
        with self.assertRaises(ValueError):cursor_decode('invalid-cursor')

    def test_conflicts_reschedule_review_and_completed_human_reminder(self):
        did,oid=self.fixture();at=now()+timedelta(hours=3)
        queue=Distribution(self.operations).enqueue(self.a['localId'],self.ta,models.DistributionRequest(offer_id=oid,destination_id=did,scheduled_at=at,require_review=False))
        reminder=self.service().reminder(self.a['localId'],self.ta,models.CalendarReminder(offer_id=oid,destination_id=did,scheduled_at=at+timedelta(minutes=5)))
        detail=self.service().detail(self.a['localId'],self.ta,'assisted',reminder['id'])
        self.assertEqual(len(detail['conflicts']),1);self.assertEqual(len(detail['planning_warnings']),2)
        self.service().reschedule(self.a['localId'],self.ta,'queue',queue['id'],at+timedelta(days=1))
        changed=Distribution(self.operations).job(self.a['localId'],self.ta,queue['id'])
        self.assertEqual(changed['state'],'review');self.assertEqual(changed['calendarAt'],at+timedelta(days=1))
        done=self.service().action(self.a['localId'],self.ta,reminder['id'],'complete')
        self.assertEqual(done['state'],'completed_assisted');self.assertFalse(done['real_delivery'])
        with self.assertRaises(ValueError):self.service().reschedule(self.a['localId'],self.ta,'assisted',reminder['id'],at+timedelta(days=2))

    def test_roles_cancellation_quota_and_immutable_snapshot(self):
        did,oid=self.fixture();at=now()+timedelta(hours=1)
        tenant=self.repo.db.collection('tenants').document(self.ta);tenant.update({'limits':{'calendar_reminders_day':1}})
        data=models.CalendarReminder(offer_id=oid,destination_id=did,scheduled_at=at)
        first=self.service().reminder(self.a['localId'],self.ta,data)
        self.assertEqual(first['id'],self.service().reminder(self.a['localId'],self.ta,data)['id'])
        with self.assertRaises(ValueError):self.service().reminder(self.a['localId'],self.ta,data.model_copy(update={'scheduled_at':at+timedelta(minutes=1)}))
        tenant.collection('members').document(self.b['localId']).set({'role':'reader','active':True})
        with self.assertRaises(AccessDenied):self.service().action(self.b['localId'],self.ta,first['id'],'cancel')
        with self.assertRaises(AccessDenied):self.service().entry(self.b['localId'],self.tb,'assisted',first['id'])
        self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Produto agendado alterado',price_cents=12000),oid)
        detail=self.service().detail(self.a['localId'],self.ta,'assisted',first['id'])
        self.assertTrue(detail['offer_changed']);self.assertEqual(detail['snapshot']['price_cents'],10000);self.assertEqual(detail['current_offer']['price_cents'],12000)
        self.assertEqual(self.service().action(self.a['localId'],self.ta,first['id'],'cancel')['state'],'cancelled')

    def test_date_range_and_running_task_cannot_reschedule(self):
        did,oid=self.fixture();at=now()+timedelta(hours=1)
        job=Distribution(self.operations).enqueue(self.a['localId'],self.ta,models.DistributionRequest(offer_id=oid,destination_id=did,scheduled_at=at))
        self.repo.db.collection('distributionJobs').document(job['id']).update({'state':'running'})
        with self.assertRaises(ValueError):self.service().reschedule(self.a['localId'],self.ta,'queue',job['id'],at+timedelta(days=1))
        with self.assertRaises(ValueError):self.service().view(self.a['localId'],self.ta,now(),now()+timedelta(days=44))
        with self.assertRaises(ValueError):self.service().view(self.a['localId'],self.ta,now().replace(tzinfo=None),now())
        self.repo.db.collection('distributionJobs').document(job['id']).update({'state':'cancelled'})


if __name__=='__main__':unittest.main()
