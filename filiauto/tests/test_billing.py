"""Money/entitlements use the sandbox provider, never browser confirmation."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import hashlib,hmac,json,secrets,unittest
from unittest.mock import patch
from tests import test_platform as h
from server import models,billing_models as m
from server.billing import Billing,term_end
from server.repository import AccessDenied,now

class BillingTest(unittest.TestCase):
    setUpClass=classmethod(h.PlatformTest.setUpClass.__func__)
    setUp=h.PlatformTest.setUp;tearDown=h.PlatformTest.tearDown
    account=h.PlatformTest.account;login=h.PlatformTest.login;call=h.PlatformTest.call;bootstrap=h.PlatformTest.bootstrap
    def service(self):return Billing(self.repo)
    def plan(self,price=9900,days=0,features=None):
        pid=secrets.token_hex(16);self.repo.save_plan(self.a['localId'],pid,models.Plan(name='Plano exclusivamente de teste',monthly_cents=price,annual_cents=price*10,trial_days=days,features=features or {},limits={'drafts':3}))
        return pid
    def checkout(self,pid=None,**kwargs):
        data=m.Checkout(plan_id=pid or self.plan(),interval='monthly',plan_version=1,request_key=secrets.token_hex(16),**kwargs)
        return self.service().checkout(self.a['localId'],self.ta,data)
    def pay(self,invoice):self.service().provider.transition(invoice['id'],'paid');self.service().reconcile(invoice['id'])
    def test_price_from_backend_no_frontend_grant_and_cross_tenant(self):
        invoice=self.checkout();s=self.service()
        self.assertEqual(invoice['amount_cents'],9900);self.assertFalse(self.repo.features(self.ta)['features']['offers'])
        with self.assertRaises(AccessDenied):s.invoice(self.b['localId'],self.tb,invoice['id'])
        response=self.call('/workspaces/'+self.ta+'/billing/invoices/'+invoice['id']+'/simulate',{'status':'paid','amount_cents':1})
        self.assertEqual(response.status_code,422)
        self.assertFalse(self.repo.features(self.ta)['features']['offers'])
        self.pay(invoice);self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        self.assertEqual(self.repo.features(self.ta)['limits']['drafts'],3)
    def test_concurrent_idempotent_checkout_and_coupon_reservation(self):
        self.bootstrap();s=self.service();pid=self.plan()
        s.coupon(self.repo.session(self.token),m.Coupon(code='TESTE',percent_bps=1250,max_redemptions=1,expires_at=now()+timedelta(days=1)))
        data=m.Checkout(plan_id=pid,interval='monthly',plan_version=1,coupon='TESTE',request_key=secrets.token_hex(16))
        with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda _:s.checkout(self.a['localId'],self.ta,data),range(4)))
        self.assertEqual(len({r['id'] for r in results}),1);self.assertEqual(results[0]['amount_cents'],8663)
        with self.assertRaises(ValueError):s.checkout(self.b['localId'],self.tb,data)
        self.pay(results[0]);self.assertFalse(s.reconcile(results[0]['id']))
        coupon=self.repo.control.document('billingCoupons').collection('items').get()[0].to_dict();self.assertEqual((coupon['reserved'],coupon['used']),(0,1))
    def test_signed_webhook_is_only_hint_and_ordering_is_idempotent(self):
        invoice=self.checkout();s=self.service();body={'payment_id':invoice['id'],'event_id':secrets.token_hex(16)};raw=json.dumps(body).encode()
        url='/api/v1/webhooks/payments/simulation'
        bad=self.client.post(url,content=raw,headers={'Content-Type':'application/json','X-Filiauto-Signature':'bad'});self.assertEqual(bad.status_code,404)
        signature=hmac.new(s.webhook_secret().encode(),raw,hashlib.sha256).hexdigest()
        response=self.client.post(url,content=raw,headers={'Content-Type':'application/json','X-Filiauto-Signature':signature});self.assertEqual(response.status_code,200,response.text)
        s.reconcile(invoice['id']);self.assertFalse(self.repo.features(self.ta)['features']['offers'])
        self.pay(invoice);s.provider.transition(invoice['id'],'refund',9900);s.reconcile(invoice['id'])
        # Replaying the earlier "payment" event reads the latest refunded provider object.
        self.assertEqual(self.client.post(url,content=raw,headers={'X-Filiauto-Signature':signature}).status_code,200)
        s.reconcile(invoice['id']);self.assertFalse(self.repo.features(self.ta)['features']['offers'])
        totals=self.repo.control.document('billingTotals').get().to_dict();self.assertEqual((totals['collected_cents'],totals['refunded_cents']),(9900,9900))
    def test_trial_expiration_and_grace_enforced_without_worker(self):
        invoice=self.checkout(self.plan(days=2));s=self.service();sub=s.subscription(self.ta).get().to_dict()
        self.assertTrue(self.repo.features(self.ta)['features']['arts'])
        future=sub['trial_end']+timedelta(seconds=1)
        with patch('server.platform.now',return_value=future):self.assertFalse(self.repo.features(self.ta)['features']['arts'])
        self.pay(invoice);sub=s.subscription(self.ta).get().to_dict()
        with patch('server.platform.now',return_value=sub['period_end']):self.assertFalse(self.repo.features(self.ta)['features']['arts'])
        with patch('server.billing.now',return_value=sub['period_end']):s.advance(self.ta)
        self.assertEqual(s.subscription(self.ta).get().to_dict()['status'],'expired')
    def test_cancel_resume_and_future_downgrade_only_after_payment(self):
        invoice=self.checkout();self.pay(invoice);s=self.service();sub=s.subscription(self.ta).get().to_dict()
        s.action(self.a['localId'],self.ta,m.SubscriptionAction(action='cancel_at_end',expected_revision=sub['revision']))
        self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        low=self.plan(1000,features={'arts':False});future=self.checkout(low,timing='next_period');self.pay(future)
        sub=s.subscription(self.ta).get().to_dict();self.assertTrue(self.repo.features(self.ta)['features']['arts'])
        with patch('server.platform.now',return_value=sub['period_end']+timedelta(seconds=1)):
            self.assertFalse(self.repo.features(self.ta)['features']['arts']);self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        s.provider.transition(future['id'],'refund',1000);s.reconcile(future['id'])
        self.assertTrue(self.repo.features(self.ta)['features']['arts'])
    def test_partial_refund_then_full_revokes_once_and_preserves_history(self):
        invoice=self.checkout();self.pay(invoice);s=self.service()
        s.provider.transition(invoice['id'],'refund',100);s.reconcile(invoice['id']);self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        s.provider.transition(invoice['id'],'refund',9900);s.reconcile(invoice['id']);s.reconcile(invoice['id'])
        self.assertFalse(self.repo.features(self.ta)['features']['offers'])
        self.assertEqual(s.invoice(self.a['localId'],self.ta,invoice['id'])['refunded_cents'],9900)
        self.assertGreater(len(s.portal(self.a['localId'],self.ta)['history']),2)
    def test_stale_plan_prices_and_snapshot_entitlements(self):
        pid=self.plan();invoice=self.checkout(pid);self.pay(invoice)
        self.repo.save_plan(self.a['localId'],pid,models.Plan(name='Novo preço de teste',monthly_cents=12345,features={'offers':False}))
        self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        with self.assertRaises(ValueError):self.checkout(pid)
        self.assertEqual(self.service().invoice(self.a['localId'],self.ta,invoice['id'])['amount_cents'],9900)
    def test_payment_received_on_time_can_reconcile_after_expiry(self):
        invoice=self.checkout();s=self.service();s.provider.transition(invoice['id'],'paid')
        with patch('server.billing.now',return_value=invoice['expiresAt']+timedelta(hours=1)):
            s.advance(self.ta);s.reconcile(invoice['id'])
        self.assertEqual(s.subscription(self.ta).get().to_dict()['status'],'active')
    def test_expired_checkout_late_payment_needs_review_not_new_access(self):
        invoice=self.checkout();s=self.service()
        with patch('server.billing.now',return_value=invoice['expiresAt']+timedelta(seconds=1)):s.advance(self.ta)
        s.provider.transition(invoice['id'],'paid');s.reconcile(invoice['id'])
        self.assertEqual(s.invoice(self.a['localId'],self.ta,invoice['id'])['status'],'paid_review')
        self.assertFalse(self.repo.features(self.ta)['features']['offers'])
    def test_calendar_month_and_annual_periods(self):
        value=datetime(2024,1,31,tzinfo=timezone.utc);self.assertEqual(term_end(value,'monthly').day,29)
        self.assertEqual(term_end(datetime(2024,2,29,tzinfo=timezone.utc),'annual'),datetime(2025,2,28,tzinfo=timezone.utc))
    def test_admin_mfa_refund_override_expiry_and_renewal(self):
        invoice=self.checkout();self.pay(invoice);s=self.service();url='/platform/billing/'+self.ta
        result=self.call(url+'/invoices/'+invoice['id']+'/refund',{'total_refunded_cents':9900,'reason':'Teste de reembolso'})
        self.assertEqual(result.status_code,404)
        self.bootstrap()
        result=self.call(url+'/invoices/'+invoice['id']+'/refund',{'total_refunded_cents':9900,'reason':'Teste de reembolso'})
        self.assertEqual(result.status_code,200)
        until=now()+timedelta(hours=1)
        self.assertEqual(self.call(url+'/override',{'status':'active','until':until.isoformat(),'reason':'Concessão de teste'}).status_code,200)
        self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        with patch('server.platform.now',return_value=until+timedelta(seconds=1)):self.assertFalse(self.repo.features(self.ta)['features']['offers'])
        renewal=self.checkout();self.pay(renewal);self.assertTrue(self.repo.features(self.ta)['features']['offers'])
        self.repo.session_ref(self.token).update({'mfaUntil':now()-timedelta(seconds=1)})
        self.assertEqual(self.call(url+'/invoices/'+renewal['id']+'/refund',{'total_refunded_cents':9900,'reason':'MFA expirado'}).status_code,404)
    def test_trial_admin_extension_and_financial_suspension_unmanaged(self):
        invoice=self.checkout(self.plan(days=1));s=self.service();self.bootstrap()
        self.repo.update_client(self.a['localId'],self.ta,models.ClientChange(status='active',trial_days=4,reason='Teste de extensão'))
        sub=s.subscription(self.ta).get().to_dict();self.assertGreater(sub['trial_end'],now()+timedelta(days=3))
        self.assertEqual(sub['status'],'trialing')
        self.call('/platform/billing/'+self.tb+'/override',{'status':'suspended','until':(now()+timedelta(hours=1)).isoformat(),'reason':'Suspensão de teste'})
        self.assertFalse(self.repo.features(self.tb)['features']['offers'])
    def test_csrf_exemption_exact_and_csv_upload_over_old_global_limit(self):
        self.assertEqual(self.client.post('/api/v1/webhooks/payments/simulation/other',content=b'{}').status_code,403)
        self.assertEqual(self.client.put('/api/v1/webhooks/payments/simulation',content=b'{}').status_code,403)
        raw=b'name;price;affiliate_url;item_id\n'+b'Produto de teste;19,90;https://s.shopee.com.br/test;10\n'*400
        self.assertGreater(len(raw),16384)
        response=self.client.post('/api/v1/workspaces/'+self.ta+'/imports/upload?kind=products',headers={**self.headers,'Content-Type':'text/csv'},content=raw)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['total'],400)
