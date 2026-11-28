"""Storage budget and cleanup use synthetic private files in development only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from uuid import uuid4
import unittest
from PIL import Image
from tests import test_platform as helpers
from server.models import Draft
from server.repository import now,AccessDenied


class StorageTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call

    def upload(self):
        image=BytesIO();Image.new('RGB',(20,30),'navy').save(image,'PNG')
        return self.operations.upload(self.a['localId'],self.ta,image.getvalue())

    def age(self,mid):
        self.repo.db.collection('tenants').document(self.ta).collection('media').document(mid).update({'createdAt':now()-timedelta(hours=25),'gcAt':now()-timedelta(hours=25)})

    def test_cleanup_preserves_recent_and_version_references(self):
        old=self.upload()
        oid=self.operations.save_draft(self.a['localId'],self.ta,Draft(name='Foto histórica',price_cents=100,photo_asset=old))['id']
        new=self.upload()
        self.operations.save_draft(self.a['localId'],self.ta,Draft(name='Nova foto',price_cents=100,photo_asset=new),oid)
        self.age(old)
        with self.assertRaises(ValueError):self.operations.storage.remove(self.a['localId'],self.ta,old)
        self.assertTrue(self.operations.file(self.a['localId'],self.ta,old).exists())
        with self.assertRaises(ValueError):self.operations.storage.remove(self.a['localId'],self.ta,new)
        orphan=self.upload();self.age(orphan)
        before=self.operations.storage.inventory(self.a['localId'],self.ta)['bytes']
        size=self.operations.file(self.a['localId'],self.ta,orphan).stat().st_size
        self.assertTrue(self.operations.storage.remove(self.a['localId'],self.ta,orphan))
        self.assertFalse(self.operations.storage.remove(self.a['localId'],self.ta,orphan))
        self.assertEqual(self.operations.storage.inventory(self.a['localId'],self.ta)['bytes'],before-size)
        with self.assertRaises(AccessDenied):self.operations.file(self.a['localId'],self.ta,orphan)

    def test_concurrent_reservations_obey_byte_budget(self):
        self.repo.db.collection('tenants').document(self.ta).update({'limits':{'storage_mb':1}})
        self.operations.storage.ensure(self.a['localId'],self.ta)
        def upload(_):
            mid=uuid4().hex
            try:
                self.operations.write_file(self.a['localId'],self.ta,mid,b'x'*(256*1024),'synthetic')
                return mid
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(upload,range(6)))
        ids=[mid for mid in results if mid]
        self.assertEqual(len(ids),4)
        inventory=self.operations.storage.inventory(self.a['localId'],self.ta)
        self.assertEqual(inventory['bytes'],1024*1024)
        for mid in ids:self.operations.storage.remove(self.a['localId'],self.ta,mid,failed_write=True)
        self.assertEqual(self.operations.storage.inventory(self.a['localId'],self.ta)['bytes'],0)

    def test_cleanup_racing_with_new_reference_never_breaks_offer(self):
        mid=self.upload();self.age(mid)
        def save():
            try:return self.operations.save_draft(self.a['localId'],self.ta,Draft(name='Corrida controlada',price_cents=100,photo_asset=mid))['id']
            except (ValueError,AccessDenied):return None
        def cleanup():
            try:return self.operations.storage.remove(self.a['localId'],self.ta,mid)
            except ValueError:return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            writing=pool.submit(save);removing=pool.submit(cleanup)
            oid,removed=writing.result(),removing.result()
        if oid:
            self.assertFalse(removed)
            self.assertTrue(self.operations.file(self.a['localId'],self.ta,mid).exists())
        else:
            self.assertTrue(removed)

    def test_storage_api_is_owner_only_and_tenant_scoped(self):
        mid=self.upload()
        path='/workspaces/'+self.ta+'/storage'
        self.assertEqual(self.client.get('/api/v1'+path).status_code,200)
        self.login(self.b)
        self.assertEqual(self.client.get('/api/v1'+path).status_code,404)
        self.assertEqual(self.call(path+'/cleanup',{'ids':[mid]}).status_code,404)
        self.assertEqual(self.call('/workspaces/'+self.tb+'/storage/cleanup',{'ids':[mid]}).status_code,404)
        self.login(self.a)
        self.repo.db.collection('tenants').document(self.ta).collection('members').document(self.a['localId']).update({'role':'reader'})
        self.assertEqual(self.client.get('/api/v1'+path).status_code,404)

    def test_automatic_photo_cleanup_preserves_history_and_shared_media(self):
        uid=self.a['localId']
        storage=self.operations.storage
        tenant,usage=storage.refs(self.ta)
        mid=self.upload()
        offer=self.operations.save_draft(uid,self.ta,Draft(name='Oferta automática',price_cents=2000,
            photo_asset=mid,url='https://example.test/affiliate'),origin='auto_scout')
        oid=offer['id']
        photo=self.operations.file(uid,self.ta,mid)
        size=photo.stat().st_size
        before=usage.get().get('bytes')
        snapshot=tenant.collection('productSnapshots').document()
        snapshot.set({'photo_asset':mid,'name':offer['name']})
        jobs=self.repo.db.collection('distributionJobs')
        sent=jobs.document(uuid4().hex)
        payload={'tenantId':self.ta,'offerId':oid,'workflow':'automated','origin':'auto_scout','state':'sent',
                 'receipt':{'transport_accepted':True},'snapshot':{'photo_asset':mid,'price_cents':2000},'message':'Texto original'}
        sent.set(payload)
        other=jobs.document(uuid4().hex)
        other.set({**payload,'state':'unknown'})
        media=tenant.collection('media').document(mid)
        media.collection('references').document('distribution-'+sent.id).set({'kind':'distribution','jobId':sent.id})
        self.assertFalse(storage.remove(uid,self.ta,mid,automatic_job=sent.id))
        self.assertTrue(photo.exists())
        other.delete()
        self.operations.favorite(uid,self.ta,oid,True)
        self.assertFalse(storage.remove(uid,self.ta,mid,automatic_job=sent.id))
        self.operations.favorite(uid,self.ta,oid,False)
        media.update({'autoCleanupAt':now()-timedelta(minutes=1),'autoCleanupJob':sent.id,'autoCleanupActor':uid})
        storage.retire_published_photos()
        self.assertFalse(photo.exists())
        self.assertEqual(usage.get().get('bytes'),before-size)
        self.assertEqual(sent.get().get('state'),'sent')
        self.assertEqual(sent.get().get('message'),'Texto original')
        self.assertEqual(sent.get().get('snapshot.price_cents'),2000)
        self.assertIsNone(snapshot.get().get('photo_asset'))
        self.assertFalse(storage.remove(uid,self.ta,mid,automatic_job=sent.id))
