"""Backend acceptance with isolated clients, MFA and sandbox plans."""
from datetime import timedelta
import unittest

from server import billing_models, models
from server.billing import Billing
from server.product_policy import seed
from server.repository import now
from tests import test_platform as harness


class WelcomeTest(unittest.TestCase):
    setUpClass = classmethod(harness.PlatformTest.setUpClass.__func__)
    setUp = harness.PlatformTest.setUp
    account = harness.PlatformTest.account
    login = harness.PlatformTest.login
    call = harness.PlatformTest.call
    bootstrap = harness.PlatformTest.bootstrap

    def tearDown(self):
        for tid in (self.ta, self.tb):
            self.repo.db.collection('affiliateWelcome').document(tid).delete()
        harness.PlatformTest.tearDown(self)

    def test_persistence_skip_and_private_analytics(self):
        endpoint = '/workspaces/'+self.ta+'/welcome'
        analytics = '/platform/affiliate-profile'
        self.assertTrue(self.call(endpoint, method='GET').json()['eligible'])
        self.assertEqual(self.call(analytics, method='GET').status_code, 404)
        self.bootstrap()
        before = self.call(analytics, method='GET').json()
        answers = {'experience':'beginner', 'niches':['Outros','Tecnologia'], 'primary':'Tecnologia',
                   'other':'Campo privado de teste', 'goal':'automation', 'style':'direct'}
        progress = {'answers':answers, 'revision':0, 'step':3, 'action':'progress'}
        self.assertEqual(self.call(endpoint, progress, 'PUT').json()['status'], 'in_progress')
        self.assertEqual(self.call(endpoint, progress, 'PUT').status_code, 409)
        self.assertEqual(self.call(endpoint, method='GET').json()['answers'], answers)
        completed = self.call(endpoint, {**progress,'revision':1,'step':5,'action':'complete'}, 'PUT')
        self.assertEqual(completed.json()['status'], 'complete')
        self.assertTrue(self.repo.db.collection('affiliateWelcome').document(self.ta).get().to_dict()['completedAt'])
        result = self.call(analytics, method='GET').json()
        self.assertEqual(result['started'], before['started']+1)
        self.assertEqual(result['completed'], before['completed']+1)
        self.assertEqual(result['niches']['Outros'], before['niches'].get('Outros',0)+1)
        self.assertNotIn(answers['other'], str(result))
        self.assertNotIn(self.ta, str(result))
        self.login(self.a)
        self.assertEqual(self.call(analytics, method='GET').status_code, 404)
        self.login(self.b)
        self.assertEqual(self.call(endpoint, method='GET').status_code, 404)
        self.assertEqual(self.call(endpoint, progress, 'PUT').status_code, 404)
        other = '/workspaces/'+self.tb+'/welcome'
        response = self.call(other, {'answers':{},'revision':0,'step':1,'action':'skip'}, 'PUT')
        self.assertEqual(response.json()['status'], 'skipped')
        self.assertEqual(self.call(other, method='GET').json()['status'], 'skipped')

    def test_free_and_pro_trial_share_existing_template_policy(self):
        plans = seed(self.repo)
        tenant = self.repo.db.collection('tenants').document(self.ta)
        tenant.update({'billingManaged':True, 'freeEligible':True})
        model = '/workspaces/'+self.ta+'/message-preference'
        data = {'body':'Modelo das boas-vindas: *{nome}*\n{link}', 'revision':0}
        self.assertFalse(self.call(model, method='GET').json()['enabled'])
        self.assertEqual(self.call(model, data, 'PUT').status_code, 404)
        billing = Billing(self.repo)
        paid = self.repo.db.collection('plans').document(plans['pro_plan_id']).get().to_dict()
        billing.checkout(self.a['localId'], self.ta, billing_models.Checkout(
            plan_id=plans['pro_plan_id'], plan_version=paid['version'], interval='monthly', request_key='6'*32))
        self.assertTrue(self.call(model, method='GET').json()['enabled'])
        self.assertEqual(self.call(model, data, 'PUT').status_code, 200)
        draft = models.Draft(name='Produto sintético',price_cents=3990,url='https://s.shopee.com.br/exemplo')
        offer = self.operations.save_draft(self.a['localId'],self.ta,draft)
        self.assertIn('Modelo das boas-vindas:',offer['message'])
        self.assertIn(draft.url,offer['message'])
        other_offer = self.operations.save_draft(self.b['localId'],self.tb,draft)
        self.assertNotIn('Modelo das boas-vindas:',other_offer['message'])
        billing.subscription(self.ta).update({'trial_end':now()-timedelta(seconds=1)})
        self.assertFalse(self.call(model, method='GET').json()['enabled'])
        self.assertEqual(tenant.collection('messagePreferences').document('default').get().to_dict()['body'], data['body'])
