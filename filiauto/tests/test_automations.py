"""Opt-in automated preparation is sandbox-only and never a real send."""
from unittest.mock import patch
import unittest
from tests import test_platform as helpers
from server import models
from server.automations import Automations
from server.destinations import Destinations
from server.distribution import Distribution
from server.repository import AccessDenied,key,now


class AutomationsTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    def tearDown(self):
        from google.cloud.firestore import FieldFilter
        for row in self.repo.db.collection('automationSchedules').where(filter=FieldFilter('tenantId','==',self.ta)).limit(100).stream():
            row.reference.update({'enabled':False})
        helpers.PlatformTest.tearDown(self)
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call
    def service(self):return Automations(self.operations)
    def fixture(self,count=1):
        destinations=[Destinations(self.operations).save(self.a['localId'],self.ta,models.Destination(name=f'Simulador {i}',channel='simulation',status='active'))['id'] for i in range(count)]
        self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Produto da automação',price_cents=1990))
        return destinations

    def test_opt_in_global_pause_and_manual_approval(self):
        ids=self.fixture()
        with self.assertRaises(ValueError):self.service().save(self.a['localId'],self.ta,models.Automation(name='Sem consentimento',enabled=True,destination_ids=ids))
        config=self.service().save(self.a['localId'],self.ta,models.Automation(name='Teste autorizado',enabled=True,consent=True,destination_ids=ids))
        with self.assertRaises(ValueError):self.service().run(self.a['localId'],self.ta,config['id'])
        Distribution(self.operations).set_control(self.a['localId'],self.ta,False)
        result=self.service().run(self.a['localId'],self.ta,config['id'])
        self.assertEqual(result['queued'],1)
        jobs=Distribution(self.operations).page(self.a['localId'],self.ta)['items']
        self.assertEqual(jobs[0]['state'],'review');self.assertFalse(jobs[0]['real_delivery'])
        self.service().save(self.a['localId'],self.ta,models.Automation(name='Pausada',destination_ids=ids),config['id'])
        with self.assertRaises(ValueError):self.service().run(self.a['localId'],self.ta,config['id'])

    def test_multi_destination_cursor_resumes_and_budget_does_not_skip(self):
        ids=self.fixture(4)
        config=self.service().save(self.a['localId'],self.ta,models.Automation(name='Quatro destinos',enabled=True,consent=True,destination_ids=ids,max_per_run=2,daily_tasks=4))
        Distribution(self.operations).set_control(self.a['localId'],self.ta,False)
        first=self.service().run(self.a['localId'],self.ta,config['id'])
        second=self.service().run(self.a['localId'],self.ta,config['id'])
        self.assertEqual(first['queued'],2);self.assertEqual(second['queued'],2)
        jobs=Distribution(self.operations).page(self.a['localId'],self.ta)['items']
        self.assertEqual({j['destinationId'] for j in jobs},set(ids))
        third=self.service().run(self.a['localId'],self.ta,config['id'])
        self.assertEqual(third['attempted'],0)
        schedule=self.repo.db.collection('automationSchedules').document(key(self.ta+':'+config['id'])).get().to_dict()
        self.assertTrue(schedule['cursor']['resume'])

    def test_channel_and_tenant_role_boundaries(self):
        ids=self.fixture()
        group=Destinations(self.operations).save(self.a['localId'],self.ta,models.Destination(name='Grupo convencional',channel='whatsapp_group',status='active'))['id']
        with self.assertRaises(ValueError):self.service().save(self.a['localId'],self.ta,models.Automation(name='Canal bloqueado',enabled=True,consent=True,destination_ids=[group]))
        self.assertFalse(self.service().save(self.a['localId'],self.ta,models.Automation(name='Planejada sem ativar',destination_ids=[group]))['enabled'])
        config=self.service().save(self.a['localId'],self.ta,models.Automation(name='Isolamento',destination_ids=ids))
        with self.assertRaises(AccessDenied):self.service().get(self.b['localId'],self.tb,config['id'])
        tenant=self.repo.db.collection('tenants').document(self.ta)
        tenant.collection('members').document(self.b['localId']).set({'role':'operator','active':True})
        with self.assertRaises(AccessDenied):self.service().save(self.b['localId'],self.ta,models.Automation(name='Operador não configura automação',destination_ids=ids))

    def test_pause_race_blocks_enqueue_and_manual_run_is_durable(self):
        ids=self.fixture()
        config=self.service().save(self.a['localId'],self.ta,models.Automation(name='Pausa concorrente',enabled=True,consent=True,destination_ids=ids))
        Distribution(self.operations).set_control(self.a['localId'],self.ta,False)
        requested=self.service().request_run(self.a['localId'],self.ta,config['id'])
        self.assertEqual(requested['status'],'queued')
        original=Distribution.enqueue
        def paused(service,*args,**kwargs):
            Distribution(self.operations).set_control(self.a['localId'],self.ta,True)
            return original(service,*args,**kwargs)
        with patch.object(Distribution,'enqueue',new=paused):result=self.service().run(self.a['localId'],self.ta,config['id'])
        self.assertEqual(result['queued'],0);self.assertEqual(result['errors'],1)
        self.assertEqual(Distribution(self.operations).page(self.a['localId'],self.ta)['items'],[])


if __name__=='__main__':unittest.main()
