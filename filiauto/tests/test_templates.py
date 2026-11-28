"""Private versioned templates and deterministic promotional composition."""
from io import BytesIO
from unittest.mock import patch
import unittest
from PIL import Image
from tests import test_platform as helpers
from server import art,models
from server.art_v3 import render as classic_render
from server.templates import Templates,render_message
from server.destinations import Destinations
from server.distribution import Distribution
from server.message_preferences import DEFAULT_BODY,PREVIOUS_DEFAULT_BODY,MessagePreferences
from server.repository import AccessDenied,now


class TemplatesTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call
    image=helpers.PlatformTest.image
    def service(self):return Templates(self.operations)

    def test_versions_restore_roles_cross_tenant_and_logo_reference(self):
        mid=self.operations.upload(self.a['localId'],self.ta,self.image())
        first=self.service().save(self.a['localId'],self.ta,'arts',models.ArtTemplate(name='Modelo original',identity=models.Brand(brand='Marca do teste',logo_asset=mid)))
        second=self.service().save(self.a['localId'],self.ta,'arts',models.ArtTemplate(name='Modelo editado',config=models.ArtConfig(family='premium_minimalista')),first['id'],1)
        self.assertEqual(second['version'],2)
        with self.assertRaises(ValueError):self.service().save(self.a['localId'],self.ta,'arts',models.ArtTemplate(name='Versão antiga'),first['id'],1)
        restored=self.service().restore(self.a['localId'],self.ta,'arts',first['id'],1)
        self.assertEqual(restored['version'],3);self.assertEqual(restored['identity']['logo_asset'],mid)
        self.assertTrue(self.operations.storage.protected(self.ta,mid))
        with self.assertRaises(AccessDenied):self.service().get(self.b['localId'],self.tb,'arts',first['id'])
        self.repo.db.collection('tenants').document(self.ta).collection('members').document(self.b['localId']).set({'role':'reader','active':True})
        with self.assertRaises(AccessDenied):self.service().save(self.b['localId'],self.ta,'arts',models.ArtTemplate(name='Leitor'))
        self.assertEqual(len(self.service().history(self.a['localId'],self.ta,'arts',first['id'])['items']),3)

    def test_optional_message_fields_and_explicit_commercial_confirmation(self):
        offer={'name':'Produto','price_cents':1990,'url':'https://shopee.com.br/product/1/2','brand':'Marca'}
        text=render_message('{nome}\nDe {preco_anterior}\nCupom {cupom}\n{preco}\n{link}',offer)
        self.assertNotIn('Cupom',text);self.assertNotIn('De ',text);self.assertIn('R$ 19,90',text)
        confirmed={**offer,'conditions':{'confirmed':True,'previous_price_cents':2990,'coupon_code':'TESTE'}}
        text=render_message('{preco_anterior}\n{cupom}\n{desconto}',confirmed)
        self.assertIn('TESTE',text);self.assertIn('R$ 29,90',text);self.assertIn(offer['url'],text)
        self.assertNotIn('Link de afiliado.',text)
        self.assertIn('#publicidade',render_message('{nome}\n{link}\n#publicidade',offer))
        with self.assertRaises(ValueError):models.Draft(name='Produto',price_cents=100,conditions={'previous_price_cents':200})
        with self.assertRaises(ValueError):models.Draft(name='Produto',price_cents=100,conditions={'previous_price_cents':90,'confirmed':True})
        with self.assertRaises(ValueError):self.service().save(self.a['localId'],self.ta,'messages',models.MessageTemplate(name='Variável indevida',body='{segredo}'))

    def test_message_preference_owner_group_fallback_and_saved_queue(self):
        uid=self.a['localId']
        path='/workspaces/'+self.ta+'/message-preference'
        service=MessagePreferences(self.repo)
        service.ref(self.ta,'').set({'body':PREVIOUS_DEFAULT_BODY,'revision':0})
        self.assertEqual(self.call(path,method='GET').json()['body'],DEFAULT_BODY)
        original='https://s.shopee.com.br/exemplo?utm=valor%2Boriginal'
        product={'name':'Produto de teste','price_cents':1990,'url':original}
        initial=service.render(self.ta,product)
        self.assertIn(original,initial)
        self.assertNotIn('Link de afiliado.',initial)
        body='Minha vitrine: *{nome}*\n{descricao}\n{preco}\nDe ~{preco_original}~\nCupom {cupom}\n{link}'
        self.assertEqual(self.call(path,{'body':'Sem link'},'PUT').status_code,400)
        response=self.call(path,{'body':body},'PUT')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.call(path,{'body':body},'PUT').status_code,400)
        preview=self.call(path+'/preview',{'body':body}).json()['message']
        self.assertIn('~R$ 89,90~',preview)
        self.assertNotIn('Cupom',preview)
        self.assertNotIn('Link de afiliado.',preview)

        group=Destinations(self.operations).save(uid,self.ta,models.Destination(name='Grupo simulado',status='active',channel='simulation'))
        other=Destinations(self.operations).save(uid,self.ta,models.Destination(name='Outro destino',status='active',channel='simulation'))
        scoped=path+'?group='+group['id']
        self.assertEqual(self.call(scoped,{'body':'Grupo: {nome}\n{link}'},'PUT').status_code,200)
        draft=models.Draft(name='Produto de teste',price_cents=1990,url=original)
        offer=self.operations.save_draft(uid,self.ta,draft)
        self.assertIn('Minha vitrine',offer['message'])
        self.assertTrue(offer['messageGenerated'])
        self.assertIn(original,offer['message'])
        self.assertNotIn('{',offer['message'])
        distribution=Distribution(self.operations)
        def enqueue(oid,did):
            return distribution.enqueue(uid,self.ta,models.DistributionRequest(offer_id=oid,destination_id=did))
        job=enqueue(offer['id'],group['id'])
        self.assertIn('Grupo:',job['message'])
        self.assertIn(original,job['message'])
        self.assertNotIn('Link de afiliado.',job['message'])
        self.assertIn('Minha vitrine',enqueue(offer['id'],other['id'])['message'])
        edited=self.operations.save_draft(uid,self.ta,draft.model_copy(update={'message':'Texto individual '+original}))
        self.assertEqual(enqueue(edited['id'],group['id'])['message'],'Texto individual '+original)
        self.assertEqual(self.call(scoped,{'body':None,'revision':1},'PUT').status_code,200)
        self.assertEqual(distribution.job(uid,self.ta,job['id'])['message'],job['message'])

        tenant=self.repo.db.collection('tenants').document(self.ta)
        tenant.update({'features':{'custom_messages':False}})
        self.assertFalse(self.call(path,method='GET').json()['enabled'])
        self.assertEqual(self.call(path,{'body':body,'revision':1},'PUT').status_code,404)
        free_message=self.operations.save_draft(uid,self.ta,draft)['message']
        self.assertNotIn('Minha vitrine',free_message)
        self.assertNotIn('Link de afiliado.',free_message)
        self.assertIn(original,free_message)
        tenant.update({'features':{'custom_messages':True}})
        self.assertEqual(self.call(path,method='GET').json()['body'],body)
        self.login(self.b)
        self.assertEqual(self.call(path,method='GET').status_code,404)

    def test_native_styles_preview_group_priority_and_plan_isolation(self):
        uid=self.a['localId']
        path='/workspaces/'+self.ta+'/message-styles'
        preferences=MessagePreferences(self.repo)
        first=self.call(path,method='GET').json()
        self.assertIsNone(first['style'])
        self.assertEqual(first['recommended'],'interest')
        examples={option['example'] for option in first['options']}
        self.assertEqual(len(examples),5)
        for message in examples:
            self.assertIn('R$ 79,90',message)
            self.assertIn('https://exemplo.invalid/fone-bluetooth',message)
            self.assertIn('Publicidade.',message)
        self.assertEqual(self.call(path,{'style':'interest','revision':0},'PUT').status_code,200)
        self.assertEqual(self.call(path,{'style':'natural','revision':0},'PUT').status_code,400)
        self.assertEqual(self.call(path,method='GET').json()['style'],'interest')
        product={'name':'Panela Panela de inox 5 L','price_cents':1990,'maximum_price_cents':2990,
                 'conditions':{'confirmed':True,'previous_price_cents':3990},
                 'url':'https://s.shopee.com.br/exemplo?sub_id=original%2Bvalor'}
        native=preferences.render(self.ta,product)
        for value in ('*Panela de inox 5 L*','a partir de *R$ 19,90*','~R$ 39,90~',product['url'],'Publicidade.'):
            self.assertIn(value,native)
        group=Destinations(self.operations).save(uid,self.ta,models.Destination(name='Grupo',status='active',channel='simulation'))
        scoped=path+'?group='+group['id']
        model='/workspaces/'+self.ta+'/message-preference?group='+group['id']
        self.assertEqual(self.call(scoped,{'style':'minimal','revision':0},'PUT').status_code,200)
        self.assertTrue(preferences.render(self.ta,product,group=group['id']).startswith('*Panela'))
        self.assertEqual(self.call(model,{'body':'Minha loja: {nome}\n{link}'},'PUT').status_code,200)
        self.assertTrue(preferences.render(self.ta,product,group=group['id']).startswith('Minha loja'))
        tenant=self.repo.db.collection('tenants').document(self.ta)
        tenant.update({'features':{'custom_messages':False,'ai':False}})
        self.assertEqual(self.call(model,{'body':'Outro: {link}','revision':1},'PUT').status_code,404)
        self.assertEqual(self.call(path,{'style':'spontaneous','revision':1},'PUT').status_code,200)
        self.assertTrue(preferences.render(self.ta,product,group=group['id']).startswith('*Panela'))
        self.assertIn('E o preço?',preferences.render(self.ta,product))
        self.login(self.b)
        self.assertEqual(self.call(path,method='GET').status_code,404)
        self.assertEqual(self.call(scoped,{'style':'minimal','revision':1},'PUT').status_code,404)

    def test_style_test_requires_consent_and_falls_back_after_invalid_copy(self):
        tenant=self.repo.db.collection('tenants').document(self.ta)
        tenant.collection('settings').document('offerAdvisor').set({
            'revision':'styled-preview-fixture','uses':{'messages':True,'selection':False},
            'config':{'provider':'groq','model':'fixture','allow_paid':True,
                      'input_price_million':1,'output_price_million':1},
            'encrypted':self.repo.vault.encrypt(self.ta+':offerAdvisor','fixture'),'budget_usd':1,
        })
        path='/workspaces/'+self.ta+'/ai-center/workspace/preview'
        results=[({'headline':'Fone de ouvido Bluetooth','detail':'sem fio'},[100,30]),
                 ({'headline':'Fone com cancelamento de ruído','detail':''},[100,30])]
        with patch('server.selection_ai.provider_result',side_effect=results) as provider:
            self.assertEqual(self.call(path,{'style':'spontaneous','authorized':False}).status_code,400)
            provider.assert_not_called()
            result=self.call(path,{'style':'spontaneous','authorized':True}).json()
            self.assertEqual(result['mode'],'ai',result)
            self.assertTrue(result['provider_called'])
            self.assertIn('*Fone de ouvido Bluetooth*',result['message'])
            self.assertIn('R$ 79,90',result['message'])
            result=self.call(path,{'style':'spontaneous','authorized':True}).json()
            self.assertEqual(result['mode'],'deterministic',result)
            self.assertNotIn('cancelamento',result['message'])
            self.assertIn('https://exemplo.invalid/fone-bluetooth',result['message'])
            self.assertEqual(provider.call_count,2)

    def test_offer_application_defaults_and_queue_keep_verified_product(self):
        template=self.service().save(self.a['localId'],self.ta,'arts',models.ArtTemplate(name='Eletrônicos',config=models.ArtConfig(family='eletronicos')))
        copy=self.service().save(self.a['localId'],self.ta,'messages',models.MessageTemplate(name='Texto',body='{chamada}\n{nome}\n{preco}\n{cupom}\n{link}'))
        offer=self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Produto conferido',price_cents=1990,url='https://shopee.com.br/product/1/2'))
        sid='a'*32;value={**offer,'source':'shopee','verifiedAt':now()}
        self.repo.db.collection('tenants').document(self.ta).collection('productSnapshots').document(sid).set(value)
        current=self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Produto conferido',price_cents=1990,url=value['url'],verification_id=sid),offer['id'])
        applied=self.service().apply(self.a['localId'],self.ta,offer['id'],template['id'],copy['id'])
        self.assertEqual(applied['source'],'shopee');self.assertEqual(applied['price_cents'],1990)
        self.assertEqual(applied['art_config']['family'],'eletronicos')
        dest=Destinations(self.operations).save(self.a['localId'],self.ta,models.Destination(name='Destino',channel='simulation',status='active',art_template_id=template['id'],message_template_id=copy['id']))
        job=Distribution(self.operations).enqueue(self.a['localId'],self.ta,models.DistributionRequest(offer_id=offer['id'],destination_id=dest['id']))
        self.assertEqual(job['snapshot']['art_template_version'],1);self.assertIn('R$ 19,90',job['message'])
        with self.assertRaises(AccessDenied):self.operations.save_draft(self.b['localId'],self.tb,models.Draft(name='Tentativa',price_cents=100,art_template_id=template['id']))

    def test_family_settings_invalidate_art_fingerprint_and_classic_is_identical(self):
        mid=self.operations.upload(self.a['localId'],self.ta,self.image())
        data=models.Draft(name='Produto conferido',price_cents=1990,photo_asset=mid)
        saved=self.operations.save_draft(self.a['localId'],self.ta,data)
        first=self.operations.queue_art(self.a['localId'],self.ta,saved['id'],models.ArtRequest())
        self.operations.save_draft(self.a['localId'],self.ta,data.model_copy(update={'art_config':models.ArtConfig(family='moda_beleza')}),saved['id'])
        second=self.operations.queue_art(self.a['localId'],self.ta,saved['id'],models.ArtRequest())
        self.assertNotEqual(first,second)
        photo=Image.new('RGBA',(100,200),(12,48,121,255))
        product=data.model_dump()
        self.assertEqual(art.render(product,photo,'square'),classic_render(product,photo,'square'))

    def test_niche_default_applies_explicitly_and_preview_does_not_change_offer(self):
        template=self.service().save(self.a['localId'],self.ta,'arts',models.ArtTemplate(name='Nicho premium',config=models.ArtConfig(family='premium_minimalista')))
        Destinations(self.operations).niche(self.a['localId'],self.ta,models.Niche(name='Beleza',art_template_id=template['id']))
        mid=self.operations.upload(self.a['localId'],self.ta,self.image())
        offer=self.operations.save_draft(self.a['localId'],self.ta,models.Draft(name='Produto de beleza',price_cents=10000,photo_asset=mid,niche='Beleza'))
        applied=self.service().apply(self.a['localId'],self.ta,offer['id'],use_niche=True)
        self.assertEqual(applied['art_config']['family'],'premium_minimalista')
        before=applied['updatedAt']
        response=self.call('/workspaces/'+self.ta+'/templates/arts/preview',{'offer_id':offer['id'],'template':{'name':'Prévia eletrônicos','config':{'family':'eletronicos'}}})
        self.assertEqual(response.status_code,200,response.text)
        job=self.repo.db.collection('jobs').document(response.json()['id']).get().to_dict()
        self.assertEqual(job['snapshot']['art_config']['family'],'eletronicos')
        self.assertEqual(self.operations.draft(self.a['localId'],self.ta,offer['id'])['updatedAt'],before)
        self.assertEqual(job['renderVersion'],art.RENDER_VERSION)
        self.repo.db.collection('jobs').document(response.json()['id']).update({'renderVersion':'incompatible-renderer'})
        self.operations.process_one(tenant_id=self.ta,actor=self.a['localId'])
        # A worker can pick another pending art fixture first; reject the incompatible job directly when reached.
        for _ in range(10):
            if self.repo.db.collection('jobs').document(response.json()['id']).get().to_dict()['state']=='failed':break
            self.operations.process_one(tenant_id=self.ta,actor=self.a['localId'])
        self.assertEqual(self.repo.db.collection('jobs').document(response.json()['id']).get().to_dict()['state'],'failed')

    def test_all_families_and_proportions_preserve_product_and_png_dimensions(self):
        from server.art_families import FAMILIES,slots
        source=Image.new('RGBA',(150,300),(12,48,121,255))
        product={'name':'Produto de teste','headline':'Produto de teste','price_cents':12990,'brand':'DEMONSTRAÇÃO','color':'#164b3b','secondary_color':'#d8ef9a','demo':True}
        original=source.tobytes()
        for family in FAMILIES:
            for fmt,dimensions in art.FORMATS.items():
                with self.subTest(family=family,format=fmt):
                    png=art.render({**product,'art_config':models.ArtConfig(family=family).model_dump()},source,fmt)
                    with Image.open(BytesIO(png)) as result:
                        self.assertEqual(result.size,dimensions)
                        self.assertIn((12,48,121),result.getdata())
        self.assertEqual(source.tobytes(),original)


if __name__=='__main__':unittest.main()
