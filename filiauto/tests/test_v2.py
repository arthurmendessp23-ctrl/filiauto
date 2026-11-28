"""2.0 seed/consent/quota/image contracts; all providers mocked, no real accounts."""
import secrets,unittest,socket
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch,MagicMock
from tests import test_platform as h
from tests.test_scout import node
from server import models,shopee,sandbox_seed
from server.repository import AccessDenied,key,now
from server.scout import Scout,candidate
from server.private_images import preview,_cache,_lock

class V2Test(unittest.TestCase):
    setUpClass=classmethod(h.PlatformTest.setUpClass.__func__)
    setUp=h.PlatformTest.setUp;tearDown=h.PlatformTest.tearDown
    account=h.PlatformTest.account;login=h.PlatformTest.login;call=h.PlatformTest.call;bootstrap=h.PlatformTest.bootstrap;image=h.PlatformTest.image;draft=h.PlatformTest.draft
    def test_seed_is_create_only_and_preserves_commercial_and_owner(self):
        self.repo.control.document('commercial').set({'published_plan_ids':[],'registration_open':False})
        self.repo.owner_ref.set({'uid':self.b['localId']})
        result=sandbox_seed.seed(self.repo);self.assertTrue(result['existing_commercial_preserved'])
        pid=result['plan_ids'][0];ref=self.repo.db.collection('plans').document(pid)
        ref.update({'monthly_cents':888,'trial_days':2})
        sandbox_seed.seed(self.repo)
        self.assertEqual(ref.get().to_dict()['monthly_cents'],888)
        self.assertFalse(self.repo.control.document('commercial').get().to_dict()['registration_open'])
        self.assertEqual(self.repo.owner_ref.get().to_dict()['uid'],self.b['localId'])
        self.assertFalse(self.repo.control.document('bootstrapRecipient').get().exists)
    def test_bootstrap_recipient_bound_not_owner_and_no_secret_emitted(self):
        sandbox_seed.prepare_recipient(self.repo)
        self.assertFalse(self.repo.owner_ref.get().exists)
        with self.assertRaises(AccessDenied):self.repo.bootstrap(self.a['email'])
        token=self.repo.bootstrap(sandbox_seed.BOOTSTRAP_EMAIL)
        with self.assertRaises(AccessDenied):self.repo.check_claim(self.repo.session(self.token),token)
        self.assertEqual(self.repo.control.document('bootstrapRecipient').get().to_dict()['emailHash'],key(sandbox_seed.BOOTSTRAP_EMAIL))
    def test_registration_consent_confirmation_and_profile_persist(self):
        base={'email':secrets.token_hex(16)+'@example.test','password':self.password,'display_name':'Pessoa fictícia','password_confirmation':'diferente','terms_accepted':True}
        self.assertEqual(self.call('/auth/register',base).status_code,400)
        base.update(password_confirmation=self.password,terms_accepted=False);self.assertEqual(self.call('/auth/register',base).status_code,400)
        base['terms_accepted']=True;self.assertEqual(self.call('/auth/register',base).status_code,201)
        user=self.identity.lookup(self.identity.password_token(base['email'],self.password))
        profile=self.repo.db.collection('users').document(user['localId']).get().to_dict()
        self.assertEqual(profile['displayName'],'Pessoa fictícia');self.assertEqual(profile['legalAcceptance']['version'],'sandbox-v2-preliminary')
        self.assertFalse(self.repo.features(key(user['localId']))['features']['offers'])
    def test_monthly_art_reservation_concurrent_idempotent_and_daily_limit_preserved(self):
        t=self.repo.db.collection('tenants').document(self.ta);t.update({'limits':{'arts_per_month':1,'arts_per_day':10}})
        photo=self.operations.upload(self.a['localId'],self.ta,self.image());ids=[]
        for i in range(2):ids.append(self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Foto teste '+str(i),price_cents=1990,photo_asset=photo))['id'])
        def request(oid):
            try:return self.operations.queue_art(self.a['localId'],self.ta,oid,models.ArtRequest())
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(request,ids))
        self.assertEqual(sum(r is not None for r in results),1)
        usage=t.collection('usage').document('arts-month-'+now().strftime('%Y-%m')).get().to_dict();self.assertEqual(usage['count'],1)
        winner=ids[next(i for i,r in enumerate(results) if r)]
        self.assertEqual(request(winner),next(r for r in results if r));self.assertEqual(t.collection('usage').document('arts-month-'+now().strftime('%Y-%m')).get().to_dict()['count'],1)
    def test_scout_photo_private_cache_and_cross_tenant_guard(self):
        url='https://cf.shopee.com.br/fixture.jpg';value=candidate(node(imageUrl=url));self.assertEqual(value['image_url'],url)
        self.assertIsNone(candidate(node(imageUrl='https://127.0.0.1/a'))['image_url'])
        cid=secrets.token_hex(16);self.repo.db.collection('tenants').document(self.ta).collection('scoutCandidates').document(cid).set(value)
        with _lock:_cache.clear()
        with patch('server.shopee.fetch_image',return_value=self.image()) as fetch:
            result=Scout(self.operations).image(self.a['localId'],self.ta,cid);self.assertTrue(result.startswith(b'\x89PNG'))
            Scout(self.operations).image(self.a['localId'],self.ta,cid);self.assertEqual(fetch.call_count,1)
            with self.assertRaises(AccessDenied):Scout(self.operations).image(self.b['localId'],self.ta,cid)
            with self.assertRaises(AccessDenied):Scout(self.operations).image(self.b['localId'],self.tb,cid)
        self.repo.db.collection('tenants').document(self.ta).update({'status':'suspended'})
        with patch('server.shopee.fetch_image',side_effect=AssertionError('No network after suspension')):
            with self.assertRaises(AccessDenied):Scout(self.operations).image(self.a['localId'],self.ta,cid)
    def test_summary_scope_and_public_fixture_allowlist(self):
        from datetime import timedelta
        for actor in [self.a['localId'],self.b['localId']]:self.repo.db.collection('distributionJobs').document(secrets.token_hex(16)).set({'tenantId':self.ta,'actor':actor,'state':'pending','dueAt':now()+timedelta(hours=1)})
        response=self.client.get('/api/v1/workspaces/'+self.ta+'/overview');self.assertEqual(response.status_code,200);self.assertEqual(response.json()['scheduled_own'],1)
        self.assertEqual(self.client.get('/api/v1/workspaces/'+self.tb+'/overview').status_code,404)
        self.assertEqual(self.client.get('/api/v1/public/demo/products/phone/image').status_code,200)
        self.assertEqual(self.client.get('/api/v1/public/demo/products/foreign/image').status_code,404)
    def test_demo_catalogue_remains_bounded_and_seed_visible(self):
        from server.billing import Billing
        result=sandbox_seed.seed(self.repo);data=Billing(self.repo).catalog(self.a['localId'],self.ta)
        self.assertTrue(set(result['plan_ids'])<={p['id'] for p in data['plans']})
        self.assertLessEqual(len(data['plans']),103)
    def test_mark_all_is_per_member_and_does_not_hide_late_projection(self):
        from server.notifications import Notifications
        from google.cloud import firestore
        from datetime import timedelta
        t=self.repo.db.collection('tenants').document(self.ta);s=Notifications(self.operations)
        nid=secrets.token_hex(16)
        t.collection('notifications').document(nid).set({'visibility':'team','at':now(),'kind':'task','title':'Teste','message':'Teste','module':'distribution','resource':''})
        s.read_all(self.a['localId'],self.ta)
        self.assertTrue(next(r for r in s.page(self.a['localId'],self.ta)['items'] if r['id']==nid)['read'])
        late=secrets.token_hex(16);t.collection('notifications').document(late).set({'visibility':'team','at':now()-timedelta(hours=1),'projectedAt':firestore.SERVER_TIMESTAMP,'kind':'task','title':'Chegou depois','message':'Teste','module':'distribution','resource':''})
        self.assertFalse(next(r for r in s.page(self.a['localId'],self.ta)['items'] if r['id']==late)['read'])
        with self.assertRaises(AccessDenied):s.read_all(self.b['localId'],self.ta)

class ImageTransportTest(unittest.TestCase):
    def test_pinned_public_ip_tls_host_redirect_and_size(self):
        address=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('93.184.216.34',443))]
        raw=MagicMock();tls=MagicMock();tls.makefile.return_value.__enter__.return_value=MagicMock()
        response=MagicMock(status=200);response.read.return_value=b'fixture'
        with patch('server.shopee.socket.getaddrinfo',return_value=address),patch('server.shopee.socket.create_connection',return_value=raw) as connect,patch('ssl.create_default_context') as context,patch('http.client.HTTPSConnection.getresponse',return_value=response):
            context.return_value.wrap_socket.return_value=tls
            self.assertEqual(shopee.fetch_image('https://cf.shopee.com.br/a.jpg'),b'fixture')
            connect.assert_called_once_with(('93.184.216.34',443),timeout=12);context.return_value.wrap_socket.assert_called_once_with(raw,server_hostname='cf.shopee.com.br')
            response.status=302
            with self.assertRaises(ValueError):shopee.fetch_image('https://cf.shopee.com.br/a.jpg')
            response.status=200;response.read.return_value=b'x'*5000001
            with self.assertRaises(ValueError):shopee.fetch_image('https://cf.shopee.com.br/a.jpg')
        with patch('server.shopee.socket.getaddrinfo',return_value=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('127.0.0.1',443))]),patch('server.shopee.socket.create_connection',side_effect=AssertionError('SSRF')):
            with self.assertRaises(ValueError):shopee.fetch_image('https://cf.shopee.com.br/a.jpg')
