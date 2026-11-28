"""Destination rules and identity references, with no channel delivery."""
from datetime import datetime,timedelta,timezone
from io import BytesIO
import unittest
from PIL import Image
from tests import test_platform as helpers
from server import models
from server.destinations import Destinations,evaluate,open_window
from server.repository import AccessDenied,now


class DestinationsTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call
    def service(self):return Destinations(self.operations)
    def save(self,**kw):return self.service().save(self.a['localId'],self.ta,models.Destination(name='Destino de laboratório',**kw))
    def offer(self,**kw):return self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Cafeteira real conferida',price_cents=10000,**kw))['id']

    def test_niches_normalized_and_cross_tenant_ids_rejected(self):
        niche=self.service().niche(self.a['localId'],self.ta,models.Niche(name='Eletrônicos'))
        with self.assertRaises(ValueError):self.service().niche(self.a['localId'],self.ta,models.Niche(name='eletronicos'))
        with self.assertRaises(AccessDenied):self.service().save(self.b['localId'],self.tb,models.Destination(name='Tentativa',niche_ids=[niche['id']]))
        dest=self.save(niche_ids=[niche['id']],status='active')
        oid=self.offer(niche='eletronicos')
        check=self.service().check(self.a['localId'],self.ta,dest['id'],oid)
        self.assertTrue(check['rules_accepted']);self.assertFalse(check['ready'])
        self.assertIn('humano',check['capability']['reason'])
        self.service().niche(self.a['localId'],self.ta,models.Niche(name='Eletrônicos',active=False),niche['id'])
        self.assertFalse(self.service().check(self.a['localId'],self.ta,dest['id'],oid)['rules_accepted'])

    def test_hours_midnight_timezone_daily_limit_and_interval(self):
        dest=models.Destination(name='Teste',channel='simulation',status='active',timezone='America/Sao_Paulo',
            windows=[models.TimeWindow(weekdays=[0],start='22:00',end='02:00')]).model_dump()
        offer={'name':'Produto', 'price_cents':10000,'source':'manual'}
        monday=datetime(2026,11,17,2,0,tzinfo=timezone.utc) # Monday 23h in São Paulo.
        self.assertTrue(evaluate(dest,offer,[],at=monday)['ready'])
        tuesday=datetime(2026,11,17,4,0,tzinfo=timezone.utc)
        self.assertTrue(evaluate(dest,offer,[],at=tuesday)['ready'])
        self.assertFalse(evaluate(dest,offer,[],at=tuesday+timedelta(hours=2))['ready'])
        limited=evaluate(dest,offer,[],{'count':10,'lastAt':tuesday-timedelta(minutes=2)},tuesday)
        self.assertEqual(len(limited['timing_reasons']),2)
        self.assertTrue(limited['rules_accepted'])
        self.assertEqual(limited['date_key'],'2026-11-17')

    def test_metrics_unknown_commercial_review_and_channel_capabilities(self):
        dest=self.save(status='active',channel='whatsapp_group',minimum_rate_percent=5)
        oid=self.offer(rate_percent=10)
        result=self.service().check(self.a['localId'],self.ta,dest['id'],oid)
        self.assertFalse(result['rules_accepted']);self.assertFalse(result['capability']['automatic'])
        self.assertIn('preservado',result['capability']['reason'])
        self.assertTrue(any('confirmados' in r for r in result['rejected_reasons']))
        doc=self.repo.db.collection('tenants').document(self.ta).collection('offers').document(oid)
        doc.update({'rate_percent':None,'commercial':{'review_required':True}})
        result=self.service().check(self.a['localId'],self.ta,dest['id'],oid)
        self.assertTrue(any('não informado' in r for r in result['rejected_reasons']))
        self.assertTrue(any('revisão' in r for r in result['rejected_reasons']))

    def test_roles_pagination_history_and_feature_revocation(self):
        dest=self.save(status='active')
        tenant=self.repo.db.collection('tenants').document(self.ta)
        tenant.collection('members').document(self.b['localId']).set({'role':'reader','active':True})
        self.login(self.b)
        path='/workspaces/'+self.ta+'/destinations'
        self.assertEqual(self.call(path,{'name':'Leitor'}).status_code,404)
        self.assertEqual(self.client.get('/api/v1'+path).status_code,200)
        tenant.update({'features':{'destinations':False}})
        self.assertEqual(self.client.get('/api/v1'+path).status_code,404)
        tenant.update({'features':{'destinations':True}})
        self.login(self.a)
        self.service().save(self.a['localId'],self.ta,models.Destination(name='Pausado',status='paused'),dest['id'])
        response=self.client.get('/api/v1'+path+'/'+dest['id']+'/history')
        self.assertEqual(len(response.json()['items']),2)
        other=self.service().save(self.b['localId'],self.tb,models.Destination(name='Outro cliente'))
        self.assertEqual(self.client.get('/api/v1'+path+'/'+other['id']).status_code,404)
        for i in range(21):self.service().save(self.a['localId'],self.ta,models.Destination(name=f'Destino {i:02}'))
        first=self.service().page(self.a['localId'],self.ta)
        last=self.service().page(self.a['localId'],self.ta,before=first['next_cursor'])
        self.assertEqual(len(first['items']),20);self.assertEqual(len(last['items']),2)

    def test_destination_logo_survives_orphan_cleanup_and_version_change(self):
        data=BytesIO();Image.new('RGB',(32,32),'green').save(data,'PNG')
        mid=self.operations.upload(self.a['localId'],self.ta,data.getvalue())
        dest=self.save(brand=models.Brand(brand='Marca no destino',logo_asset=mid))
        self.service().save(self.a['localId'],self.ta,models.Destination(name='Sem marca atual'),dest['id'])
        media=self.repo.db.collection('tenants').document(self.ta).collection('media').document(mid)
        media.update({'createdAt':now()-timedelta(days=2)})
        with self.assertRaises(ValueError):self.operations.storage.remove(self.a['localId'],self.ta,mid)
        self.assertTrue(self.operations.file(self.a['localId'],self.ta,mid).exists())

    def test_invalid_windows_templates_and_fuso_rejected(self):
        for value in [models.Destination(name='Fuso',timezone='Europe/Invalid'),
            models.Destination(name='Janela',windows=[models.TimeWindow(weekdays=[9],start='08:00',end='20:00')]),
            models.Destination(name='Modelo',message_template='{segredo}')]:
            with self.assertRaises(ValueError):self.service().save(self.a['localId'],self.ta,value)


if __name__=='__main__':unittest.main()
