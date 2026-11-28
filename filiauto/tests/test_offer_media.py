from datetime import timedelta
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from PIL import Image

from server import models, shopee
from server.distribution import Distribution
from server.groups import GroupInput, Groups, OperationInput
from server.offer_media import PhotoUnavailable, automatic_message, download, stored_photo, verified_png
from server.private_bot import PrivateBot
from server.repository import key, now
from tests import test_local_delivery as harness
from tests import test_platform as platform_harness


def png():
    stream=BytesIO()
    Image.new('RGB',(20,20),'purple').save(stream,'PNG')
    return stream.getvalue()


class OfferMediaTest(TestCase):
    def test_custom_message_is_preserved_and_completed_with_verified_fields(self):
        item={'name':'Panela de aço','url':'https://shopee.com.br/product/1/4','price_cents':2050,
              'conditions':{'confirmed':False,'previous_price_cents':3000}}
        custom='🔥 Minha chamada\n'+item['url']
        full=automatic_message(item,custom)
        self.assertTrue(full.startswith(custom))
        self.assertEqual(full.count(item['url']),1)
        self.assertIn('R$ 20,50',full)
        self.assertNotIn('R$ 30,00',full)
        self.assertEqual(full,automatic_message(item,full))

    def test_expired_url_falls_back_to_same_listing(self):
        urls=['https://cf.shopee.com.br/a','https://cf.shopee.com.br/b']
        events=[]
        with patch('server.shopee.fetch_image',side_effect=[shopee.ImageDownloadError('photo_expired','cdn'),png()]) as fetch:
            self.assertTrue(verified_png(download(urls,lambda *event:events.append(event))))
        self.assertEqual([call.args[0] for call in fetch.call_args_list],urls)
        self.assertIn(('failure','photo_expired'),events)
        self.assertEqual(events[-1],('ready',None))

    def test_temporary_error_retries_once_and_recovers(self):
        url='https://cf.shopee.com.br/a'
        failure=shopee.ImageDownloadError('photo_temporary','network')
        with patch('server.shopee.fetch_image',side_effect=[failure,png()]) as fetch:
            self.assertTrue(download([url]))
            self.assertEqual(fetch.call_count,2)
        with patch('server.shopee.fetch_image',side_effect=failure) as fetch:
            with self.assertRaises(PhotoUnavailable):download([url])
            self.assertEqual(fetch.call_count,2)

    def test_missing_invalid_and_incompatible_are_refused(self):
        url='https://cf.shopee.com.br/a'
        with patch('server.shopee.fetch_image',return_value=b'<html>') as fetch:
            with self.assertRaisesRegex(PhotoUnavailable,'Imagem indisponível') as missing:
                download([])
            self.assertEqual(missing.exception.code,'photo_missing')
            with self.assertRaises(PhotoUnavailable) as invalid_url:
                download(['https://example.com/foto'])
            self.assertEqual(invalid_url.exception.code,'photo_url_invalid')
            fetch.assert_not_called()
            with self.assertRaises(PhotoUnavailable) as invalid:
                download([url])
            self.assertEqual(invalid.exception.code,'photo_invalid')
        with self.assertRaises(PhotoUnavailable) as oversized:
            verified_png(b'a'*5_000_001)
        self.assertEqual(oversized.exception.code,'photo_incompatible')


class OfferMediaQueueTest(TestCase):
    setUpClass=classmethod(harness.LocalDeliveryTest.setUpClass.__func__)
    setUp=harness.LocalDeliveryTest.setUp
    tearDown=harness.LocalDeliveryTest.tearDown
    account=harness.LocalDeliveryTest.account
    login=harness.LocalDeliveryTest.login
    call=harness.LocalDeliveryTest.call
    image=harness.LocalDeliveryTest.image

    def test_full_storage_is_reported_after_photo_validation(self):
        uid,tid=self.a['localId'],self.ta
        self.operations.save_integration(uid,tid,models.Integration(provider='shopee',app_id='fixture',secret='simulated-only'))
        self.operations.storage.ensure(uid,tid)
        _,usage=self.operations.storage.refs(tid)
        limit=self.repo.features(tid)['limits'].get('storage_mb',250)*1024*1024
        usage.update({'bytes':limit})
        product={'name':'Panela de aço','price_cents':2999,'image_url':'https://cf.shopee.com.br/fixture'}
        events=[]
        with patch('server.shopee.lookup',return_value=product),patch('server.shopee.fetch_image',return_value=png()):
            with self.assertRaises(PhotoUnavailable) as error:
                self.operations.lookup(uid,tid,'https://shopee.com.br/product/1/4',require_photo=True,
                    photo_event=lambda *event:events.append(event))
        self.assertEqual(error.exception.code,'photo_storage_full')
        self.assertEqual(events[-2:],[('ready',None),('failure','photo_storage_full')])
        self.assertEqual(usage.get().get('bytes'),limit)

    def test_bad_photo_does_not_hold_queue_and_recovery_keeps_original_link(self):
        uid,tid=self.a['localId'],self.ta
        conn=PrivateBot(self.operations).save_connection(uid,tid,models.ChannelConnection(name='Simulador mídia'))
        groups=Groups(self.operations)
        group=groups.save(uid,tid,GroupInput(name='Teste mídia',connection_id=conn['id'],external_id='sandbox-offers',
                niche='Cozinha',start='00:00',end='23:59',interval_minutes=1))
        did=group['id']
        groups.operate(uid,tid,did,OperationInput(mode='automated',expected_revision=group['revision']))
        aid=key('group-automation:'+did)[:32]
        queue=Distribution(self.operations)
        snapshot_ref=self.repo.db.collection('tenants').document(tid).collection('productSnapshots')
        asset=self.operations.upload(uid,tid,png())
        def offer(item,name,photo=None,verified=False):
            link=f'https://shopee.com.br/product/1/{item}?origin=fixture'
            fields={'name':name,'url':link,'price_cents':9000,'photo_asset':photo,'niche':'Cozinha'}
            if verified:
                sid=uuid4().hex
                snapshot_ref.document(sid).set({**fields,'resolved_url':link,'product_key':f'1:{item}','verifiedAt':now()})
                fields.update(verification_id=sid,resolved_url=link)
            draft=self.operations.save_draft(uid,tid,models.Draft(**fields))
            return queue.enqueue(uid,tid,models.DistributionRequest(offer_id=draft['id'],destination_id=did,require_review=False),
                                 automation_id=aid,require_photo=True)
        missing=offer(1,'Panela de aço')
        valid=offer(2,'Chaleira elétrica',asset)
        recoverable=offer(3,'Escorredor de louças',verified=True)
        clock=now()+timedelta(seconds=1)
        def simulate(job):
            self.assertTrue(stored_photo(self.operations,uid,tid,job['snapshot']['photo_asset']))
            self.assertIn(job['snapshot']['url'],job['message'])
            return {'id':'sim-fixture','state':'simulated'}
        with patch('server.distribution.now',side_effect=lambda:clock),patch('server.destinations.now',side_effect=lambda:clock),patch(
            'server.distribution.simulate_transport',side_effect=simulate) as transport:
            self.assertTrue(queue.tick(tenant_id=tid,actor=uid))
            first=queue.job(uid,tid,missing['id'])
            self.assertEqual((first['state'],first['blocked'],first['attempts']),('pending','photo_unavailable',0))
            transport.assert_not_called()
            self.assertTrue(queue.tick(tenant_id=tid,actor=uid))
            self.assertEqual(queue.job(uid,tid,valid['id'])['state'],'simulated')
            clock+=timedelta(seconds=65)
            with patch.object(self.operations,'lookup',return_value={'product_key':'1:3','photo_asset':asset}) as lookup:
                self.assertTrue(queue.tick(tenant_id=tid,actor=uid))
                lookup.assert_called_once()
                self.assertEqual(lookup.call_args.args[2],recoverable['snapshot']['url'])
            fixed=queue.job(uid,tid,recoverable['id'])
            self.assertEqual((fixed['state'],fixed['snapshot']['photo_asset']),('simulated',asset))
            self.assertEqual(fixed['message'],recoverable['message'])
            clock+=timedelta(seconds=70)
            self.assertTrue(queue.tick(tenant_id=tid,actor=uid))
            last=queue.job(uid,tid,missing['id'])
            self.assertEqual((last['state'],last['photoRecoveryAttempts']),('failed',2))
            self.assertEqual(transport.call_count,2)


class MediaLabTest(TestCase):
    setUpClass=classmethod(platform_harness.PlatformTest.setUpClass.__func__)
    setUp=platform_harness.PlatformTest.setUp
    tearDown=platform_harness.PlatformTest.tearDown
    bootstrap=platform_harness.PlatformTest.bootstrap
    account=platform_harness.PlatformTest.account
    login=platform_harness.PlatformTest.login
    call=platform_harness.PlatformTest.call

    def test_lab_persists_only_verified_photo_and_preview(self):
        self.bootstrap()
        base='/platform/offer-lab/runs'
        stamp=now()
        data=[{'name':'Panela de aço','product_key':'1:10','price_cents':1900,'verifiedAt':stamp,
               'image_url':'https://cf.shopee.com.br/test.png','url':'https://shopee.com.br/product/1/10'},
              {'name':'Chaleira elétrica','product_key':'1:11','price_cents':2900,'verifiedAt':stamp}]
        with patch('server.offer_lab.Lab.live_catalogue',return_value=(data,3,2,2)),patch('server.shopee.fetch_image',return_value=png()):
            result=self.call(base,{'source':'shopee','authorize_catalogue':True})
        self.assertEqual(result.status_code,200,result.text)
        endpoint=base+'/'+result.json()['id']
        report=self.call(endpoint,method='GET').json()
        self.assertEqual(report['selected'],['1:10'])
        by_id={row['id']:row for row in report['products']}
        self.assertTrue(by_id['1:10']['photo'])
        self.assertIn('R$ 19,00',by_id['1:10']['message_preview'])
        self.assertEqual(by_id['1:11']['status'],'imagem_indisponível')
        self.assertTrue(any(row['stage']=='Imagem validada e pronta para transporte' for row in report['events']))
        photograph=self.call(endpoint+'/products/1:10/photo',method='GET')
        self.assertEqual(photograph.status_code,200,photograph.text[:50] if photograph.status_code!=200 else '')
        self.assertTrue(verified_png(photograph.content))
        self.assertEqual(self.call(endpoint+'/products/1:11/photo',method='GET').status_code,404)
