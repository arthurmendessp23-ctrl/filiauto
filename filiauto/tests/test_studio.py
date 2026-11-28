"""Deterministic Studio contracts with synthetic media and isolated data."""
from io import BytesIO
from unittest import TestCase

from PIL import Image

from server.models import ArtConfig, StudioStyle
from server.studio import Artwork
from server import art, studio_art
from tests import test_platform as harness


class StudioRendererTest(TestCase):
    def test_four_layouts_three_formats_and_long_content(self):
        photo=Image.new('RGBA',(222,184))
        photo.paste((215,42,37,255),(7,7,216,180))
        url='https://s.shopee.com.br/exemplo?subid=cozinha%2Bstory&x=12'
        for model in ('impacto','premium','relampago','moderno'):
            for format_name,dimensions in art.FORMATS.items():
                with self.subTest(model=model,format=format_name):
                    artwork=Artwork(name='SUPERPRODUTO'*14,description='Descrição de demonstração '*5,
                        price_cents=99999999,previous_price_cents=100000000,url=url,format=format_name,
                        config=ArtConfig(studio=StudioStyle(model=model,link_mode='qr')))
                    png=art.render(artwork.product(),photo,format_name)
                    with Image.open(BytesIO(png)) as result:
                        self.assertEqual((result.format,result.size),('PNG',dimensions))
                        self.assertTrue(result.getpixel((80,80))!=result.getpixel((80,dimensions[1]-80)))
        self.assertIn('não cabe',studio_art.url_warning(url+'A'*1200,'visible'))
        self.assertIn('longo',studio_art.url_warning(url+'A'*1200,'qr'))
        self.assertEqual(studio_art.affiliate_url(url),url)
        for bad in ('javascript:alert(1)','https://user:password@example.test','https://example.test/a b'):
            with self.assertRaises(ValueError):
                studio_art.affiliate_url(bad)


class StudioApiTest(TestCase):
    setUpClass=classmethod(harness.PlatformTest.setUpClass.__func__)
    setUp=harness.PlatformTest.setUp
    tearDown=harness.PlatformTest.tearDown
    account=harness.PlatformTest.account
    login=harness.PlatformTest.login
    call=harness.PlatformTest.call
    image=harness.PlatformTest.image

    def test_preview_and_queued_export_share_identical_png(self):
        root='/workspaces/'+self.ta
        uid=self.a['localId']
        photo=self.operations.upload(uid,self.ta,self.image())
        data=Artwork(name='Fone de ouvido',price_cents=12890,url='https://s.shopee.com.br/A?sub=Z%2BX',
            photo_asset=photo,format='square',config=ArtConfig(studio=StudioStyle(link_mode='qr'))).model_dump()
        preview=self.call(root+'/studio/preview',data)
        self.assertEqual(preview.status_code,200,preview.text[:300] if not preview.is_success else '')
        self.assertIn('no-store',preview.headers['Cache-Control'])
        saved=self.call(root+'/studio/export',data)
        self.assertEqual(saved.status_code,200,saved.text)
        self.assertEqual(self.call(root+'/studio/export',data).json(),saved.json())
        self.assertTrue(self.operations.process_one(tenant_id=self.ta,actor=uid))
        job=self.client.get('/api/v1'+root+'/jobs/'+saved.json()['id']).json()
        self.assertEqual(job['state'],'completed',job)
        output=self.client.get('/api/v1'+root+'/media/'+job['mediaId'])
        self.assertEqual(output.content,preview.content)
        self.login(self.b)
        self.assertEqual(self.call('/workspaces/'+self.tb+'/studio/preview',data).status_code,404)
        self.assertEqual(self.call(root+'/studio/export',data).status_code,404)

    def test_palettes_and_reusable_models_persist_in_workspace(self):
        root='/workspaces/'+self.ta
        style=StudioStyle(model='premium',link_mode='visible')
        save={'action':'save','revision':0,'name':'Minha loja','colors':style.colors.model_dump()}
        response=self.call(root+'/studio/palettes',save)
        self.assertEqual(response.status_code,200,response.text)
        palette=response.json()['items'][0]
        updated=self.call(root+'/studio/palettes',{**save,'revision':1,'id':palette['id'],'name':'Atualizada'})
        self.assertEqual(updated.json()['items'][0]['name'],'Atualizada')
        self.assertEqual(self.call(root+'/studio/palettes',{'action':'default','revision':2,'id':palette['id']}).json()['default'],palette['id'])
        self.assertEqual(self.call(root+'/studio/palettes',save).status_code,400)
        template=self.call(root+'/templates/arts',{'name':'Loja', 'config':ArtConfig(studio=style).model_dump()})
        self.assertEqual(template.status_code,200,template.text)
        self.assertEqual(self.client.get('/api/v1'+root+'/templates/arts').json()['items'][0]['config']['studio']['link_mode'],'visible')
        self.login(self.b)
        self.assertEqual(self.client.get('/api/v1'+root+'/studio/palettes').status_code,404)
        self.login(self.a)
        self.assertIsNone(self.call(root+'/studio/palettes',{'action':'remove','revision':3,'id':palette['id']}).json()['default'])
