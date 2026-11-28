"""F7 public projection, server-side acquisition gate and account recovery rights."""
import secrets,unittest,json
from datetime import timedelta
from unittest.mock import patch
from tests import test_platform as h
from server import models,billing_models
from server.commercial import Commercial,Settings
from server.billing import Billing
from server.repository import key,now,AccessDenied

class CommercialTest(unittest.TestCase):
    setUpClass=classmethod(h.PlatformTest.setUpClass.__func__)
    setUp=h.PlatformTest.setUp;tearDown=h.PlatformTest.tearDown
    account=h.PlatformTest.account;login=h.PlatformTest.login;call=h.PlatformTest.call;bootstrap=h.PlatformTest.bootstrap
    def plan(self,days=0):
        pid=secrets.token_hex(16);self.repo.save_plan(self.a['localId'],pid,models.Plan(name='Plano de teste F7',monthly_cents=1234,annual_cents=12000,trial_days=days,benefits=['Benefício fictício configurado'],limits={'drafts':4}))
        return pid
    def publish(self,pid):
        self.repo.control.document('commercial').set(Settings(published_plan_ids=[pid]).model_dump())
    def registration(self,pid=None):
        email=secrets.token_hex(16)+'@example.test'
        response=self.call('/auth/register',{'email':email,'password':self.password,'plan_id':pid,'interval':'annual'})
        self.assertEqual(response.status_code,201)
        user=self.identity.lookup(self.identity.password_token(email,self.password))
        self.assertEqual(self.call('/auth/login',{'email':email,'password':self.password}).status_code,403)
        self.identity.client.post('/accounts:update',params={'key':'emulator'},headers={'Authorization':'Bearer owner'},json={'localId':user['localId'],'emailVerified':True}).raise_for_status()
        return user
    def test_public_catalogue_allowlist_updates_without_tenant_data(self):
        pid=self.plan();unlisted=self.plan();self.publish(pid)
        self.repo.control.document('commercial').update({'contact_email':'contato@example.test'})
        response=self.client.get('/api/v1/public/commercial');self.assertEqual(response.status_code,200)
        value=response.json();self.assertEqual([p['id'] for p in value['plans']],[pid]);self.assertEqual(value['plans'][0]['monthly_cents'],1234)
        self.assertNotIn(self.a['email'],response.text);self.assertNotIn(self.ta,response.text);self.assertNotIn(unlisted,response.text)
        self.repo.save_plan(self.a['localId'],pid,models.Plan(name='Preço de teste alterado',monthly_cents=4321))
        self.assertEqual(self.client.get('/api/v1/public/commercial').json()['plans'][0]['monthly_cents'],4321)
        self.assertFalse(value['capabilities']['real_whatsapp']);self.assertTrue(value['production_locked'])
    def test_commercial_admin_mfa_csrf_and_closed_registration_preserves_login(self):
        self.assertEqual(self.client.get('/api/v1/platform/commercial').status_code,404)
        self.bootstrap();pid=self.plan();s=Commercial(self.repo)
        s.save(self.repo.session(self.token),Settings(registration_open=False,published_plan_ids=[pid]))
        email=secrets.token_hex(16)+'@example.test'
        self.assertEqual(self.call('/auth/register',{'email':email,'password':self.password}).status_code,400)
        self.login(self.a);self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        self.assertEqual(self.client.put('/api/v1/platform/commercial',json=Settings().model_dump()).status_code,403)
        self.repo.session_ref(self.client.cookies.get('filiauto_session')).update({'mfaUntil':now()-timedelta(seconds=1)})
        self.assertEqual(self.call('/platform/commercial',Settings().model_dump(),method='PUT').status_code,404)
    def test_registration_locked_until_backend_payment_and_cross_tenant_denied(self):
        pid=self.plan();self.publish(pid);user=self.registration(pid);tid=key(user['localId']);self.login(user)
        policy=self.repo.features(tid);self.assertFalse(policy['features']['offers']);self.assertTrue(policy['features']['support'])
        self.assertEqual(self.call('/workspaces/'+tid+'/offers',{'name':'Tentativa bloqueada','price_cents':100}).status_code,404)
        acquisition=self.client.get('/api/v1/workspaces/'+tid+'/acquisition').json();self.assertEqual(acquisition['selection']['plan_id'],pid);self.assertEqual(acquisition['selection']['interval'],'annual');self.assertFalse(acquisition['financial_access'])
        self.assertEqual(self.client.get('/api/v1/workspaces/'+self.ta+'/acquisition').status_code,404)
        s=Billing(self.repo);invoice=s.checkout(user['localId'],tid,billing_models.Checkout(plan_id=pid,plan_version=1,interval='annual',request_key=secrets.token_hex(16)))
        self.assertEqual(invoice['amount_cents'],12000);self.assertFalse(self.repo.features(tid)['features']['offers'])
        s.provider.transition(invoice['id'],'paid');s.reconcile(invoice['id']);self.assertTrue(self.repo.features(tid)['features']['offers'])
        self.assertTrue(self.client.get('/api/v1/workspaces/'+tid+'/acquisition').json()['financial_access'])
        self.assertTrue(self.repo.features(self.ta)['features']['offers'])
    def test_trial_expiration_support_financial_pages_and_cancellation(self):
        pid=self.plan(days=2);self.publish(pid);user=self.registration(pid);tid=key(user['localId']);self.login(user)
        s=Billing(self.repo);invoice=s.checkout(user['localId'],tid,billing_models.Checkout(plan_id=pid,plan_version=1,interval='monthly',request_key=secrets.token_hex(16)))
        self.assertTrue(self.repo.features(tid)['features']['offers']);sub=s.subscription(tid).get().to_dict()
        with patch('server.platform.now',return_value=sub['trial_end']+timedelta(seconds=1)):
            self.assertFalse(self.repo.features(tid)['features']['offers']);self.assertTrue(self.repo.features(tid)['features']['support'])
            self.assertEqual(self.client.get('/api/v1/workspaces/'+tid+'/billing').status_code,200)
            self.assertEqual(self.client.get('/api/v1/workspaces/'+tid+'/support/tickets').status_code,200)
        s.action(user['localId'],tid,billing_models.SubscriptionAction(action='cancel_at_end',expected_revision=sub['revision']))
        self.assertFalse(self.repo.features(tid)['features']['offers']);self.assertEqual(s.invoice(user['localId'],tid,invoice['id'])['status'],'cancelled')
        with self.assertRaises(ValueError):s.provider.transition(invoice['id'],'paid')
        retry=s.checkout(user['localId'],tid,billing_models.Checkout(plan_id=pid,plan_version=1,interval='monthly',request_key=secrets.token_hex(16)))
        self.assertFalse(self.repo.features(tid)['features']['offers']);self.assertEqual(retry['status'],'pending')
    def test_reject_unpublished_selection_and_maintenance_and_no_false_trial(self):
        pid=self.plan(days=3);email=secrets.token_hex(16)+'@example.test'
        self.assertEqual(self.call('/auth/register',{'email':email,'password':self.password,'plan_id':pid}).status_code,400)
        self.repo.control.document('commercial').set(Settings(maintenance=True).model_dump())
        self.assertEqual(self.call('/auth/register',{'email':email,'password':self.password}).status_code,400)
        self.repo.control.document('commercial').set(Settings().model_dump())
        user=self.registration();tid=key(user['localId']);self.assertFalse(self.repo.features(tid)['features']['offers'])
        self.assertFalse(self.repo.db.collection('tenants').document(tid).collection('billing').document('subscription').get().exists)
    def test_orphan_auth_account_is_fail_closed_on_first_login(self):
        email=secrets.token_hex(16)+'@example.test';account=self.identity.register(email,self.password)
        self.identity.client.post('/accounts:update',params={'key':'emulator'},headers={'Authorization':'Bearer owner'},json={'localId':account['localId'],'emailVerified':True}).raise_for_status()
        self.login({'email':email});self.assertFalse(self.repo.features(key(account['localId']))['features']['offers'])
    def test_expired_paid_cancellation_then_recovery_and_coupon_release(self):
        pid=self.plan();s=Billing(self.repo);uid=self.a['localId']
        def checkout():return s.checkout(uid,self.ta,billing_models.Checkout(plan_id=pid,plan_version=1,interval='monthly',request_key=secrets.token_hex(16)))
        invoice=checkout();s.provider.transition(invoice['id'],'paid');s.reconcile(invoice['id'])
        s.subscription(self.ta).update({'period_end':now()-timedelta(days=1),'status':'expired'})
        sub=s.subscription(self.ta).get().to_dict();s.action(uid,self.ta,billing_models.SubscriptionAction(action='cancel_at_end',expected_revision=sub['revision']))
        self.assertFalse(self.repo.features(self.ta)['features']['offers'])
        invoice=checkout();s.provider.transition(invoice['id'],'paid');s.reconcile(invoice['id']);self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        self.bootstrap();s.coupon(self.repo.session(self.token),billing_models.Coupon(code='CANCELAR',percent_bps=1000,max_redemptions=1,expires_at=now()+timedelta(days=1)))
        pending=s.checkout(self.b['localId'],self.tb,billing_models.Checkout(plan_id=pid,plan_version=1,interval='monthly',coupon='CANCELAR',request_key=secrets.token_hex(16)))
        sub=s.subscription(self.tb).get().to_dict();s.action(self.b['localId'],self.tb,billing_models.SubscriptionAction(action='cancel_at_end',expected_revision=sub['revision']))
        coupon=self.repo.control.document('billingCoupons').collection('items').get()[0].to_dict();self.assertEqual((coupon['reserved'],coupon['used']),(0,0))
    def test_legacy_expired_trial_admin_grant_has_consistent_backend_gate(self):
        tenant=self.repo.db.collection('tenants').document(self.ta)
        tenant.update({'trialEndsAt':now()-timedelta(days=1)})
        self.assertFalse(self.repo.features(self.ta)['features']['offers'])
        tenant.update({'billingOverride':{'status':'active','until':now()+timedelta(days=1),'reason':'Teste de concessão'}})
        self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        self.assertTrue(self.client.get('/api/v1/workspaces/'+self.ta+'/acquisition').json()['financial_access'])
    def test_invited_operator_keeps_client_access_with_unpaid_personal_operation(self):
        user=self.registration();own=key(user['localId'])
        token=self.repo.invite(self.a['localId'],self.ta,models.Invite(email=user['email'],role='operator'))
        self.login(user);self.assertEqual(self.call('/invites/accept',{'token':token}).status_code,200)
        self.repo.require(user['localId'],self.ta,'offers',write=True)
        with self.assertRaises(AccessDenied):self.repo.require(user['localId'],own,'offers',write=True)
        self.assertEqual(len(self.client.get('/api/v1/me').json()['workspaces']),2)
    def test_public_cache_bounded_projection_never_drives_checkout_permissions(self):
        from server.commercial import invalidate_catalogue
        s=Commercial(self.repo);pid=self.plan();self.publish(pid);initial=s.public()
        with patch.object(s,'settings',side_effect=AssertionError('Cached catalogue should not reread Firestore')):self.assertEqual(s.public(),initial)
        self.repo.control.document('commercial').update({'registration_open':False})
        with self.assertRaises(ValueError):s.selection(pid,'monthly')
        invalidate_catalogue();self.assertFalse(s.public()['registration_open'])
