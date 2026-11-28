"""F6 fixture-only migration, metadata authorization and offline production guards."""
import copy,json,os,secrets,unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from tests import test_platform as h
from server.migration import Migration,Bundle
from server.onboarding import Onboarding,Skip
from server.cockpit import Cockpit
from server.repository import AccessDenied,now
from server.production import ProductionSpec,ProductionBlocked,FirebaseIdentity,firestore_client
from server.production_ops import archive_local,inspect_archive,restore_local
from server.results import Results

class LaunchTest(unittest.TestCase):
    setUpClass=classmethod(h.PlatformTest.setUpClass.__func__)
    setUp=h.PlatformTest.setUp;tearDown=h.PlatformTest.tearDown
    account=h.PlatformTest.account;login=h.PlatformTest.login;call=h.PlatformTest.call;bootstrap=h.PlatformTest.bootstrap
    def bundle(self):
        data=json.loads((Path(__file__).parent/'fixtures'/'migration-v1.json').read_text())
        data['source']='Fixture isolada '+secrets.token_hex(8)
        return data
    def run_migration(self,data):
        service=Migration(self.operations);preview=service.preview(self.a['localId'],self.ta,Bundle(**data));service.start(self.a['localId'],self.ta,preview['id'])
        for _ in range(5):
            service.tick(self.ta,self.a['localId'])
            if service.get(self.a['localId'],self.ta,preview['id'])['state']!='pending':break
        self.assertEqual(service.get(self.a['localId'],self.ta,preview['id'])['state'],'completed')
        return service,preview['id']
    def test_migration_all_types_encrypted_idempotent_reversible_and_financial_label(self):
        data=self.bundle();s,mid=self.run_migration(data);tenant=self.repo.db.collection('tenants').document(self.ta)
        saved=tenant.collection('migrations').document(mid).get().to_dict()
        self.assertNotIn('Produto fictício',str(saved['encrypted']));self.assertEqual(saved['processed'],12)
        offer=tenant.collection('offers').get()[0];self.assertEqual(offer.to_dict()['source'],'manual');self.assertFalse(offer.to_dict()['manual_reviewed'])
        dest=tenant.collection('destinations').get()[0].to_dict();self.assertEqual(dest['status'],'paused')
        auto=tenant.collection('automations').get()[0].to_dict();self.assertFalse(auto['enabled']);self.assertFalse(auto['consent'])
        contact=tenant.collection('privateWhitelist').get()[0].to_dict();self.assertNotIn('phone',contact)
        self.assertEqual(s.preview(self.a['localId'],self.ta,Bundle(**data))['id'],mid)
        s.start(self.a['localId'],self.ta,mid);self.assertEqual(len(tenant.collection('offers').get()),1)
        results=Results(self.operations);results.migrate(self.ta,'conversions')
        for row in self.repo.db.collection('resultEvents').where('tenantId','==',self.ta).get():row.reference.delete()
        report=results.report(self.a['localId'],self.ta,now()-timedelta(days=10),now()+timedelta(days=1))
        self.assertEqual(report['coverage'],'partial_imported_test');self.assertIsNone(report['totals']['commission_cents'])
        reverted=s.rollback(self.a['localId'],self.ta,mid);self.assertEqual(reverted['conflicts'],[]);self.assertEqual(reverted['reverted'],12)
        self.assertEqual(tenant.collection('offers').get()[0].to_dict()['status'],'archived');self.assertFalse(tenant.collection('conversions').get())
    def test_migration_cross_tenant_schema_secrets_references_and_changed_record(self):
        s=Migration(self.operations);data=self.bundle()
        with self.assertRaises(AccessDenied):s.preview(self.b['localId'],self.ta,Bundle(**data))
        bad=copy.deepcopy(data);bad['rows'][0]['data']['credentials']='not-a-real-key'
        with self.assertRaises(ValueError):s.validate(Bundle(**bad))
        bad=copy.deepcopy(data);bad['rows'][0]['data']['headline']='senha=segredo-ficticio'
        with self.assertRaises(ValueError):s.validate(Bundle(**bad))
        bad=copy.deepcopy(data);bad['rows'][5]['data']['photo_asset']=secrets.token_hex(16)
        with self.assertRaises(ValueError):s.validate(Bundle(**bad))
        bad=copy.deepcopy(data);bad['rows'][8]['data']['destination_ids']=['foreign-id']
        with self.assertRaises(ValueError):s.validate(Bundle(**bad))
        s,mid=self.run_migration(data);tenant=self.repo.db.collection('tenants').document(self.ta)
        offer=tenant.collection('offers').get()[0];offer.reference.update({'name':'Editado depois'})
        result=s.rollback(self.a['localId'],self.ta,mid);self.assertTrue(any(r['kind']=='offers' for r in result['conflicts']))
        self.assertEqual(offer.reference.get().to_dict()['name'],'Editado depois')
    def test_migration_dedup_across_packages_and_revoked_actor_fence(self):
        data=self.bundle();s,mid=self.run_migration(data)
        data['exported_at']='2026-11-19T13:00:00Z'
        _,second=self.run_migration(data)
        result=s.get(self.a['localId'],self.ta,second);self.assertEqual(result['duplicates'],12)
        simple=self.bundle();simple['rows']=simple['rows'][5:6];simple['rows'][0]['data'].pop('art_template_id');simple['rows'][0]['data'].pop('message_template_id')
        preview=s.preview(self.a['localId'],self.ta,Bundle(**simple));s.start(self.a['localId'],self.ta,preview['id'])
        with patch.object(self.repo,'actor_active',side_effect=AccessDenied):s.tick(self.ta,self.a['localId'])
        self.assertEqual(s.get(self.a['localId'],self.ta,preview['id'])['state'],'blocked')
    def test_migration_quota_and_preview_configuration_cas(self):
        s=Migration(self.operations);data=self.bundle();data['rows']=[r for r in data['rows'] if r['kind']=='brand']
        preview=s.preview(self.a['localId'],self.ta,Bundle(**data));self.repo.db.collection('tenants').document(self.ta).collection('settings').document('brand').set({'brand':'Nova marca'})
        s.start(self.a['localId'],self.ta,preview['id']);s.tick(self.ta,self.a['localId']);self.assertEqual(s.get(self.a['localId'],self.ta,preview['id'])['state'],'blocked')
        self.repo.db.collection('tenants').document(self.ta).update({'limits':{'migration_items':1}})
        with self.assertRaises(ValueError):s.preview(self.a['localId'],self.ta,Bundle(**self.bundle()))
    def test_onboarding_resumes_optional_steps_and_denies_cross_tenant(self):
        s=Onboarding(self.operations);uid=self.a['localId'];initial=s.progress(uid,self.ta)
        self.assertEqual(len(initial['steps']),3);self.assertFalse(next(r for r in initial['steps'] if r['id']=='whatsapp')['state']=='configured')
        s.skip(uid,self.ta,Skip(step='whatsapp',skipped=True));self.assertEqual(next(r for r in Onboarding(self.operations).progress(uid,self.ta)['steps'] if r['id']=='whatsapp')['state'],'skipped')
        s.skip(uid,self.ta,Skip(step='shopee',skipped=True));self.assertEqual(next(r for r in s.progress(uid,self.ta)['steps'] if r['id']=='shopee')['state'],'skipped')
        with self.assertRaises(ValueError):Skip(step='security',skipped=True)
        with self.assertRaises(AccessDenied):s.progress(self.b['localId'],self.ta)
    def test_cockpit_requires_mfa_and_never_returns_vault_payload(self):
        s=Cockpit(self.repo)
        with self.assertRaises(AccessDenied):s.page(self.repo.session(self.token))
        self.bootstrap();session=self.repo.session(self.token)
        tenant=self.repo.db.collection('tenants').document(self.ta);tenant.collection('connections').document('shopee').set({'encrypted':'private-test-placeholder'})
        page=s.page(session);raw=json.dumps(page,default=str);self.assertNotIn('private-test-placeholder',raw);self.assertNotIn('encrypted',raw)
        self.assertTrue(s.health(session)['production_locked'])
        session['mfaUntil']=now()-timedelta(seconds=1)
        with self.assertRaises(AccessDenied):s.health(session)

class ProductionTest(unittest.TestCase):
    def test_guard_blocks_before_adc_network_and_contaminated_config(self):
        with patch.dict(os.environ,{'FIRESTORE_EMULATOR_HOST':'','FIREBASE_AUTH_EMULATOR_HOST':''}):
            spec=ProductionSpec('filiauto.invalid','filiauto-preparation')
            self.assertEqual(spec.validate().origin,'https://filiauto.invalid')
            for domain in ('a.invalid:443','https://a.invalid','x.invalid\nadmin off','localhost'):
                with self.assertRaises(ValueError):ProductionSpec(domain,spec.project).validate()
            with patch('google.auth.default',side_effect=AssertionError('ADC must not be read')):
                with self.assertRaises(ProductionBlocked):firestore_client(spec)
                with self.assertRaises(ProductionBlocked):FirebaseIdentity(spec,'unused-public-key')
            with patch.dict(os.environ,{'FIRESTORE_EMULATOR_HOST':'emulators:18089'}):
                with self.assertRaises(ValueError):spec.validate()
    def test_archive_helpers_only_temporary_fake_state_and_checksum(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);state=root/'state';state.mkdir();(state/'encryption.key').write_bytes(b'NONSECRET TEST FIXTURE');(state/'search.sqlite').write_bytes(b'FAKE SQLITE FIXTURE')
            target=root/'fixture.tar.gz'
            with self.assertRaises(ValueError):archive_local(state,target,'test-project','gs://fixture-bucket/export',writers_stopped=False)
            archive_local(state,target,'test-project','gs://fixture-bucket/export',writers_stopped=True)
            self.assertTrue(inspect_archive(target,'test-project')['verified'])
            with self.assertRaises(ValueError):inspect_archive(target,'different-project')
            restore_local(target,root/'restored','test-project',writers_stopped=True);self.assertEqual((root/'restored'/'search.sqlite').read_bytes(),b'FAKE SQLITE FIXTURE')
            with self.assertRaises(ValueError):archive_local(state,target,'test-project','gs://fixture-bucket/export',writers_stopped=True)
