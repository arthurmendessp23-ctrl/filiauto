"""Security and operational integration tests against development emulators."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
import os
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
from PIL import Image
import pyotp

from server.app import create_app
from server.config import load_profile
from server.models import Draft, Plan
from server.repository import key, now


class PlatformTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_profile()
        if cls.profile.name != "development":
            raise RuntimeError("Os testes exigem development.")
        cls.headers = {"Origin": "http://127.0.0.1:8769"}
        cls.password = "Senha de laboratorio isolado"

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def setUp(self):
        self.client = TestClient(create_app(), base_url="http://127.0.0.1:8769", client=("test-" + uuid4().hex, 50000))
        self.client.__enter__()
        self.repo = self.client.app.state.repository
        # These tests never claim the real platform control record.
        self.repo.control = self.repo.db.collection("testPlatform-" + uuid4().hex)
        self.repo.owner_ref = self.repo.control.document("owner")
        self.identity = self.client.app.state.identity
        self.operations = self.client.app.state.operations
        self.a = self.account()
        self.b = self.account()
        self.ta, self.tb = key(self.a["localId"]), key(self.b["localId"])
        self.login(self.a)
        self.token = self.client.cookies.get("filiauto_session")

    def account(self):
        value = self.identity.call("signUp", {"email": uuid4().hex + "@example.test",
            "password": self.password, "returnSecureToken": True})
        response = httpx.post(self.profile.auth_base + "/accounts:update", params={"key": "emulator"},
            headers={"Authorization": "Bearer owner"}, json={"localId": value["localId"], "emailVerified": True},
            trust_env=False)
        response.raise_for_status()
        result = self.identity.lookup(value["idToken"])
        self.repo.provision(result)
        return result

    def login(self, account):
        self.client.cookies.clear()
        response = self.client.post("/api/v1/auth/login", headers=self.headers,
            json={"email": account["email"], "password": self.password})
        self.assertEqual(response.status_code, 200, response.text)

    def call(self, path, body=None, method="POST"):
        if path=='/auth/register' and body is not None:body={'display_name':'Pessoa de teste','password_confirmation':body.get('password',''),'terms_accepted':True,**body}
        return self.client.request(method, "/api/v1" + path, headers=self.headers, json=body)

    def bootstrap(self):
        token = self.repo.bootstrap(self.a["email"])
        result = self.call("/platform/enroll", {"token": token})
        self.assertEqual(result.status_code, 200, result.text)
        secret = result.json()["secret"]
        response = self.call("/platform/claim", {"token": token, "code": pyotp.TOTP(secret).now()})
        self.assertEqual(response.status_code, 200, response.text)
        return secret

    def image(self):
        value = BytesIO()
        Image.new("RGB", (200, 300), "white").save(value, "PNG")
        return value.getvalue()

    def draft(self, tid=None):
        response = self.call("/workspaces/" + (tid or self.ta) + "/offers", {
            "name": "Produto de teste", "price_cents": 1990, "brand": "Vitrine teste",
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["id"]

    def test_bootstrap_bound_to_email_single_use_and_mfa_replay(self):
        self.assertFalse(self.client.get('/api/v1/platform/status').json()['bootstrap_available'])
        token = self.repo.bootstrap(self.a["email"])
        self.assertTrue(self.client.get('/api/v1/platform/status').json()['bootstrap_available'])
        self.login(self.b)
        self.assertFalse(self.client.get('/api/v1/platform/status').json()['bootstrap_available'])
        self.assertEqual(self.call("/platform/enroll", {"token": token}).status_code, 404)
        self.login(self.a)
        secret = self.bootstrap()
        self.assertEqual(self.client.get("/api/v1/platform/clients").status_code, 200)
        self.assertEqual(self.call("/platform/mfa", {"code": pyotp.TOTP(secret).now()}).status_code, 404)
        self.assertEqual(self.call("/platform/enroll", {"token": token}).status_code, 404)
        self.login(self.a)
        self.assertEqual(self.client.get("/api/v1/platform/clients").status_code, 404)
        future_time = time.time() + 31
        future = pyotp.TOTP(secret).at(future_time)
        with patch("server.platform.time.time", return_value=future_time):
            self.assertEqual(self.call("/platform/mfa", {"code": future}).status_code, 200)

    def test_admin_policy_plan_version_suspension_and_expiring_trial(self):
        self.assertEqual(self.client.get("/api/v1/platform/clients").status_code, 404)
        self.bootstrap()
        plan = {"name": "Plano de laboratório", "features": {"offers": False},
                "limits": {"drafts": 1}, "benefits": ["Teste de configuração"]}
        response = self.call("/platform/plans", plan)
        self.assertEqual(response.status_code, 200, response.text)
        plan_id = response.json()["id"]
        change = {"status": "active", "plan_id": plan_id, "reason": "Teste isolado",
                  "features": {"offers": True}, "limits": {"drafts": 2}, "trial_days": 1}
        self.assertEqual(self.call("/platform/clients/" + self.ta, change, "PATCH").status_code, 200)
        self.draft()
        self.assertEqual(self.repo.features(self.ta)["limits"]["drafts"], 2)
        self.assertEqual(self.call("/platform/plans/" + plan_id, plan, "PUT").status_code, 200)
        self.assertEqual(self.repo.db.collection("plans").document(plan_id).get().to_dict()["version"], 2)
        self.call("/platform/clients/" + self.ta, {**change, "status": "suspended"}, "PATCH")
        self.assertEqual(self.client.get("/api/v1/workspaces/" + self.ta).status_code, 404)
        self.call("/platform/clients/" + self.ta, change, "PATCH")
        self.repo.db.collection("tenants").document(self.ta).update({"trialEndsAt": now() - timedelta(seconds=1)})
        self.assertEqual(self.call("/workspaces/" + self.ta + "/offers", {"name": "Teste", "price_cents": 100}).status_code, 404)

    def test_invite_scoped_email_role_revocation_and_consumption(self):
        invite = self.call("/workspaces/" + self.ta + "/invites", {"email": self.b["email"], "role": "reader"})
        self.assertEqual(invite.status_code, 200, invite.text)
        token = invite.json()["url"].split("invite=")[1]
        self.assertEqual(self.call("/invites/accept", {"token": token}).status_code, 404)
        self.login(self.b)
        self.assertEqual(self.call("/invites/accept", {"token": token}).status_code, 200)
        self.assertEqual(self.call("/invites/accept", {"token": token}).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/workspaces/" + self.ta).status_code, 200)
        self.assertEqual(self.call("/workspaces/" + self.ta + "/offers", {"name": "Teste", "price_cents": 100}).status_code, 404)
        self.login(self.a)
        path = "/workspaces/" + self.ta + "/members/" + self.b["localId"]
        self.assertEqual(self.call(path, {"role": "operator", "active": False}, "PATCH").status_code, 200)
        self.login(self.b)
        self.assertEqual(self.client.get("/api/v1/workspaces/" + self.ta).status_code, 404)
        self.login(self.a)
        self.repo.db.collection('tenants').document(self.ta).update({'limits': {'members': 1}})
        self.assertEqual(self.call(path, {'role': 'operator', 'active': True}, 'PATCH').status_code, 400)

    def test_credentials_encrypted_without_readback_and_aad_isolation(self):
        secret = "sandbox-placeholder-not-a-live-key"
        value = {"provider": "shopee", "app_id": "sandbox", "secret": secret}
        response = self.call("/workspaces/" + self.ta + "/integrations", value, "PUT")
        self.assertEqual(response.status_code, 200, response.text)
        record = self.repo.db.collection("tenants").document(self.ta).collection("connections").document("shopee").get().to_dict()
        self.assertNotIn(secret, str(record))
        self.assertNotIn(secret, self.client.get("/api/v1/workspaces/" + self.ta + "/integrations").text)
        with self.assertRaises(Exception):
            self.repo.vault.decrypt(self.tb + ":shopee", record["encrypted"])
        self.assertEqual(self.client.get("/api/v1/workspaces/" + self.tb + "/integrations").status_code, 404)

    def test_media_drafts_jobs_and_favorites_are_tenant_scoped(self):
        media = self.client.post("/api/v1/workspaces/" + self.ta + "/media", headers=self.headers, content=self.image())
        self.assertEqual(media.status_code, 200, media.text)
        media_id = media.json()["id"]
        self.assertEqual(self.client.get("/api/v1/workspaces/" + self.tb + "/media/" + media_id).status_code, 404)
        draft_id = self.draft()
        value = {"name": "Produto teste", "price_cents": 1990, "photo_asset": media_id}
        self.assertEqual(self.call("/workspaces/" + self.ta + "/offers/" + draft_id, value, "PUT").status_code, 200)
        response = self.call("/workspaces/" + self.ta + "/offers/" + draft_id + "/art", {"format": "square"})
        self.assertEqual(response.status_code, 200, response.text)
        job_id = response.json()["id"]
        self.assertEqual(self.client.get("/api/v1/workspaces/" + self.tb + "/jobs/" + job_id).status_code, 404)
        self.operations.process_one(tenant_id=self.ta,actor=self.a['localId'])
        self.assertIn(self.client.get("/api/v1/workspaces/" + self.ta + "/jobs/" + job_id).json()["state"], {"completed", "running", "pending"})
        self.assertEqual(self.call("/workspaces/" + self.tb + "/offers/" + draft_id + "/favorite", {"enabled": True}, "PUT").status_code, 404)
        self.assertEqual(self.call("/workspaces/" + self.ta + "/offers/" + draft_id + "/favorite", {"enabled": True}, "PUT").status_code, 200)

    def test_logout_all_and_password_change_revoke_existing_sessions(self):
        self.assertEqual(self.call("/auth/revoke", {}).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)
        self.login(self.a)
        token = self.identity.password_token(self.a["email"], self.password)
        self.identity.call("update", {"idToken": token, "password": "Nova senha de teste local"})
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)

    def test_brand_persisted_and_logo_cross_tenant_denied(self):
        uid = self.a['localId']
        media = self.operations.upload(uid, self.ta, self.image())
        brand = {'brand': 'Minha marca persistente', 'color': '#183829', 'secondary_color': '#e5edab', 'logo_asset': media}
        path = '/workspaces/' + self.ta + '/brand'
        self.assertEqual(self.call(path, brand, 'PUT').status_code, 200)
        self.assertEqual(self.client.get('/api/v1' + path).json(), brand)
        self.login(self.b)
        self.assertEqual(self.client.get('/api/v1' + path).status_code, 404)
        self.assertEqual(self.call('/workspaces/' + self.tb + '/brand', brand, 'PUT').status_code, 404)
        self.assertNotEqual(self.client.get('/api/v1/workspaces/' + self.tb + '/brand').json()['brand'], brand['brand'])

    def test_library_search_filter_sort_and_pagination_isolated(self):
        for number in range(15):
            self.operations.save_draft(self.a['localId'], self.ta,
                Draft(name='Café especial ' + str(number), price_cents=(number+1)*100, niche='Cozinha' if number%2 else 'Casa'))
        path = '/api/v1/workspaces/' + self.ta + '/library'
        first = self.client.get(path + '?size=12&order=price_asc').json()
        second = self.client.get(path + '?size=12&page=2&order=price_asc').json()
        self.assertEqual(first['total'], 15)
        self.assertEqual(len(first['items']), 12)
        self.assertEqual(len(second['items']), 3)
        self.assertFalse({v['id'] for v in first['items']} & {v['id'] for v in second['items']})
        filtered = self.client.get(path + '?search=CAFE&minimum=1000&niche=Casa&order=price_desc').json()
        self.assertEqual([v['price_cents'] for v in filtered['items']], [1500, 1300, 1100])
        self.operations.favorite(self.a['localId'], self.ta, first['items'][0]['id'], True)
        self.assertEqual(self.client.get(path+'?favorite=true').json()['total'], 1)
        self.login(self.b)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get('/api/v1/workspaces/'+self.tb+'/library').json()['total'], 0)

    def test_library_thousand_records_returns_only_requested_page(self):
        col = self.repo.db.collection('tenants').document(self.ta).collection('offers')
        for start in range(0,1001,400):
            batch = self.repo.db.batch()
            for i in range(start,min(start+400,1001)):
                batch.set(col.document(f'{i:032x}'), {'name':f'Fixture {i:04}', 'price_cents':i+1,
                    'source':'manual', 'status':'draft', 'updatedAt':now()})
            batch.commit()
        # One-time bounded projection migration, not repeated by ordinary library reads.
        while not self.operations.search.ensure(self.ta,advance=True):
            pass
        started = time.monotonic()
        response = self.client.get('/api/v1/workspaces/'+self.ta+'/library?page=84&size=12&order=name')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['total'],1001)
        self.assertEqual(len(response.json()['items']),5)
        print(f'Library 1001 fixtures: {time.monotonic()-started:.3f}s, five items returned')

    def test_bulk_archive_restore_duplicate_and_isolation(self):
        first, second = self.draft(), self.draft()
        path = '/workspaces/'+self.ta+'/offers/bulk'
        result = self.call(path,{'ids':[first,second],'action':'archive'})
        self.assertEqual(result.status_code,200,result.text)
        library = '/api/v1/workspaces/'+self.ta+'/library'
        self.assertEqual(self.client.get(library).json()['total'],0)
        self.assertEqual(self.client.get(library+'?status=archived').json()['total'],2)
        self.assertEqual(self.call(path,{'ids':[first],'action':'restore'}).status_code,200)
        result = self.call(path,{'ids':[first],'action':'duplicate'}).json()['results'][0]
        copy = self.operations.draft(self.a['localId'],self.ta,result['created_id'])
        self.assertEqual(copy['name'],'Produto de teste')
        self.assertEqual(copy['price_cents'],1990)
        self.assertEqual(self.client.get(library).json()['total'],2)
        self.login(self.b)
        foreign = self.draft(self.tb)
        self.login(self.a)
        self.assertEqual(self.call(path,{'ids':[first,foreign],'action':'archive'}).status_code,404)
        self.assertEqual(self.operations.draft(self.a['localId'],self.ta,first)['status'],'draft')
        self.repo.db.collection('tenants').document(self.ta).collection('members').document(self.a['localId']).update({'role':'reader'})
        self.assertEqual(self.call(path,{'ids':[first],'action':'archive'}).status_code,404)

    def test_search_outbox_recovers_after_projection_failure(self):
        import sqlite3
        with patch.object(self.operations.search,'offer',side_effect=sqlite3.OperationalError('synthetic index failure')):
            oid = self.draft()
        path = '/api/v1/workspaces/'+self.ta+'/library'
        self.assertEqual(self.client.get(path).status_code,503)
        from google.cloud import firestore
        events = self.repo.db.collection('searchEvents').where(filter=firestore.FieldFilter('tenantId','==',self.ta)).get()
        self.assertEqual(len(events),1)
        self.operations.search.apply(events[0].reference,events[0].to_dict())
        self.assertEqual(self.client.get(path).json()['items'][0]['id'],oid)
        from server.search_index import SearchIndex
        self.assertEqual(SearchIndex(self.repo.db).query(self.ta,self.a['localId'])['total'],1)

    def test_indexed_library_does_not_stream_offer_collection(self):
        for i in range(8): self.draft()
        path = '/api/v1/workspaces/'+self.ta+'/library'
        self.assertEqual(self.client.get(path).status_code,200)
        from google.cloud.firestore_v1.query import Query
        original = Query.stream
        def guarded(query,*args,**kwargs):
            if query._parent.id=='offers':
                raise AssertionError('An indexed read must not stream the Firestore offer collection')
            return original(query,*args,**kwargs)
        with patch.object(Query,'stream',guarded):
            result = self.client.get(path+'?search=teste&order=price_asc&size=3&page=2')
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(len(result.json()['items']),3)

    def test_art_retries_quota_cancel_and_cross_tenant_denial(self):
        from server.models import ArtRequest
        uid = self.a['localId']
        media = self.operations.upload(uid, self.ta, self.image())
        offer = self.operations.save_draft(uid, self.ta, Draft(name='Arte idempotente', price_cents=100, photo_asset=media))
        request = ArtRequest()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = list(pool.map(lambda _: self.operations.queue_art(uid, self.ta, offer['id'], request), range(2)))
        self.assertEqual(jobs[0], jobs[1])
        usage = self.repo.db.collection('tenants').document(self.ta).collection('usage').document('arts-' + now().strftime('%Y-%m-%d')).get().to_dict()
        self.assertEqual(usage['count'], 1)
        path = '/workspaces/' + self.ta + '/jobs/' + jobs[0] + '/cancel'
        self.login(self.b)
        self.assertEqual(self.call(path, {}).status_code, 404)
        self.login(self.a)
        ref = self.repo.db.collection('jobs').document(jobs[0])
        ref.update({'state': 'running', 'fence': 'old-worker'})
        self.assertEqual(self.call(path, {}).json()['state'], 'cancelled')
        self.assertNotEqual(ref.get().to_dict()['fence'], 'old-worker')
        self.assertEqual(self.call(path, {}).json()['state'], 'cancelled')
        replacement = self.operations.queue_art(uid, self.ta, offer['id'], request)
        self.assertNotEqual(replacement, jobs[0])
        self.repo.db.collection('jobs').document(replacement).update({'state': 'completed'})
        self.assertEqual(self.call('/workspaces/' + self.ta + '/jobs/' + replacement + '/cancel', {}).json()['state'], 'completed')

    def test_admin_invites_new_client_without_joining_it(self):
        self.bootstrap()
        result = self.call('/platform/clients', {'name': 'Cliente independente', 'email': self.b['email']})
        self.assertEqual(result.status_code, 200, result.text)
        invitation = result.json()['url'].split('invite=')[1]
        record = self.repo.db.collection('invites').document(key(invitation)).get().to_dict()
        tid = record['tenantId']
        self.assertEqual(self.client.get('/api/v1/workspaces/' + tid).status_code, 404)
        self.login(self.b)
        self.assertEqual(self.call('/invites/accept', {'token': invitation}).status_code, 200)
        self.assertEqual(self.client.get('/api/v1/workspaces/' + tid).json()['role'], 'owner')
        self.assertEqual(self.call('/invites/accept', {'token': invitation}).status_code, 404)

    def test_editing_client_preserves_expirations_and_override_expires(self):
        self.bootstrap()
        plan = self.call('/platform/plans', {'name': 'Teste', 'features': {'arts': False}}).json()['id']
        payload = {'status': 'active', 'plan_id': plan, 'reason': 'Ensaio de vigência',
                   'features': {'arts': True}, 'trial_days': 4, 'override_days': 1}
        self.assertEqual(self.call('/platform/clients/' + self.ta, payload, 'PATCH').status_code, 200)
        ref = self.repo.db.collection('tenants').document(self.ta)
        original = ref.get().to_dict()
        payload.pop('trial_days'); payload.pop('override_days')
        self.assertEqual(self.call('/platform/clients/' + self.ta, payload, 'PATCH').status_code, 200)
        updated = ref.get().to_dict()
        self.assertEqual(original['trialEndsAt'], updated['trialEndsAt'])
        self.assertEqual(original['overrideEndsAt'], updated['overrideEndsAt'])
        self.assertTrue(self.repo.features(self.ta)['features']['arts'])
        ref.update({'overrideEndsAt': now() - timedelta(seconds=1)})
        self.assertFalse(self.repo.features(self.ta)['features']['arts'])

    def test_batch_retry_idempotency_and_concurrent_quota(self):
        ref = self.repo.db.collection('tenants').document(self.ta)
        ref.update({'limits': {'drafts': 1}})
        draft = Draft(name='Produto real conferido', price_cents=100, import_key='https://example.test/1')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.operations.save_draft(self.a['localId'], self.ta, draft), range(2)))
        self.assertEqual(results[0]['id'], results[1]['id'])
        self.assertEqual(len(list(ref.collection('offers').stream())), 1)
        denied = self.call('/workspaces/' + self.ta + '/offers', {'name': 'Outra oferta', 'price_cents': 100})
        self.assertEqual(denied.status_code, 400, denied.text)

    def test_forged_shopee_source_is_not_accepted(self):
        value = {'name': 'Dados preenchidos', 'price_cents': 100, 'source': 'shopee', 'verification_id': 'a' * 32}
        response = self.call('/workspaces/' + self.ta + '/offers', value)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['source'], 'manual')
        self.assertEqual(self.call('/workspaces/' + self.tb + '/lookup', {'url': 'https://shopee.com.br/product/1/2'}).status_code, 404)
        missing = self.call('/workspaces/' + self.ta + '/lookup', {'url': 'https://shopee.com.br/product/1/2'})
        self.assertEqual(missing.status_code, 400)
        self.assertIn('credenciais', missing.text)

    def test_verified_source_survives_edit_and_invalidates_commercial_change(self):
        snapshot_id = uuid4().hex
        data = {'name':'Produto consultado de teste','price_cents':1990,'url':'https://shopee.com.br/product/1/2','photo_asset':None}
        self.repo.db.collection('tenants').document(self.ta).collection('productSnapshots').document(snapshot_id).set(data)
        saved = self.operations.save_draft(self.a['localId'],self.ta,Draft(**data,verification_id=snapshot_id))
        self.assertEqual(saved['source'],'shopee')
        self.assertEqual(saved['verification_id'],snapshot_id)
        draft = Draft(**data,verification_id=saved['verification_id'],headline='Título curto editável')
        updated = self.operations.save_draft(self.a['localId'],self.ta,draft,saved['id'])
        self.assertEqual(updated['source'],'shopee')
        draft.price_cents = 2000
        changed = self.operations.save_draft(self.a['localId'],self.ta,draft,saved['id'])
        self.assertEqual(changed['source'],'manual')
        self.assertNotIn('verification_id',changed)

    def test_job_quota_revocation_and_worker_recovery(self):
        media = self.client.post('/api/v1/workspaces/' + self.ta + '/media', headers=self.headers, content=self.image()).json()['id']
        offer = self.call('/workspaces/' + self.ta + '/offers', {'name': 'Teste worker', 'price_cents': 100, 'photo_asset': media}).json()['id']
        self.repo.db.collection('tenants').document(self.ta).update({'limits': {'arts_per_day': 1}})
        job_id = self.call('/workspaces/' + self.ta + '/offers/' + offer + '/art', {'format': 'square'}).json()['id']
        self.assertEqual(self.call('/workspaces/' + self.ta + '/offers/' + offer + '/art', {'format': 'story'}).status_code, 400)
        job_ref = self.repo.db.collection('jobs').document(job_id)
        # Expired leases are reclaimable after a worker crash.
        job_ref.update({'state': 'running', 'leaseUntil': now() - timedelta(seconds=1), 'fence': 'old'})
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            self.operations.process_one(tenant_id=self.ta,actor=self.a['localId'])
            data = job_ref.get().to_dict()
            if data['state'] in {'completed', 'failed'}:
                break
        self.assertEqual(data['state'], 'completed')
        self.assertNotEqual(data['fence'], 'old')
        output = self.client.get('/api/v1/workspaces/' + self.ta + '/media/' + data['mediaId'])
        self.assertEqual(Image.open(BytesIO(output.content)).size, (1080, 1080))
        self.repo.db.collection('tenants').document(self.ta).update({'status': 'suspended'})
        self.assertEqual(self.client.get('/api/v1/workspaces/' + self.ta + '/media/' + data['mediaId']).status_code, 404)

    def test_expired_transient_records_removed_without_live_records(self):
        prefix = uuid4().hex
        for name in ('sessions', 'rateLimits', 'invites', 'mfaEnrollment'):
            collection = self.repo.db.collection(name)
            collection.document(prefix + '-old').set({'expiresAt': now() - timedelta(days=1)})
            collection.document(prefix + '-live').set({'expiresAt': now() + timedelta(days=1)})
        self.repo.expire_transient()
        for name in ('sessions', 'rateLimits', 'invites', 'mfaEnrollment'):
            self.assertFalse(self.repo.db.collection(name).document(prefix + '-old').get().exists)
            self.assertTrue(self.repo.db.collection(name).document(prefix + '-live').get().exists)
