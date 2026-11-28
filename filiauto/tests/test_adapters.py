"""Offline contracts; these are not evidence of live provider authorization."""
from io import BytesIO
import hashlib
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from server import art, shopee
from server.backup import validate_manifest
from server.config import PROFILES


class AdapterTest(unittest.TestCase):
    def test_universal_whatsapp_message_preserves_verified_price_semantics(self):
        from server.operations import promotional_message
        offer={'name':'Produto','price_cents':2999,'url':'https://s.shopee.com.br/exemplo'}
        plain=promotional_message(offer)
        self.assertIn('🔥 *Olha esse achado da Shopee!*',plain)
        self.assertIn('Por *R$ 29,99*',plain)
        self.assertIn('🛒 *COMPRE AQUI*\n'+offer['url'],plain)
        self.assertNotIn('De ~',promotional_message({**offer,'conditions':{'previous_price_cents':3999,'confirmed':False}}))
        discounted=promotional_message({**offer,'maximum_price_cents':3999,'conditions':{'previous_price_cents':4999,'confirmed':True}})
        self.assertIn('De ~R$ 49,99~\nPor a partir de *R$ 29,99*',discounted)
    def test_backup_manifest_prevents_cross_environment_restore(self):
        value = {'version': 1, 'project': 'demo-filiauto-development', 'environment': 'development'}
        validate_manifest(value, PROFILES['development'])
        with self.assertRaises(RuntimeError):
            validate_manifest(value, PROFILES['staging'])
        with self.assertRaises(RuntimeError):
            validate_manifest({}, PROFILES['development'])

    def test_signed_shopee_query_and_provider_error_redaction(self):
        def handle(request):
            self.assertEqual(str(request.url), shopee.API)
            signature = hashlib.sha256(b'app1234' + request.content + b'sandbox-secret').hexdigest()
            self.assertIn('Signature=' + signature, request.headers['Authorization'])
            return httpx.Response(200, json={'data': {'productOfferV2': {'nodes': [{
                'productName': 'Resposta de contrato simulada', 'priceMin': '19.90','shopId':1,'itemId':2,
                'productLink': 'https://shopee.com.br/product/1/2',
            }]}}})
        client = httpx.Client(transport=httpx.MockTransport(handle))
        with patch('server.shopee.httpx.Client', return_value=client), patch('server.shopee.time.time', return_value=1234):
            result = shopee.lookup('https://shopee.com.br/product/1/2', {'app_id': 'app', 'secret': 'sandbox-secret'})
        self.assertEqual(result['price_cents'], 1990)
        self.assertEqual(result['source'], 'shopee')
        client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={'errors': [{'message': 'private provider diagnostic'}]})))
        with patch('server.shopee.httpx.Client', return_value=client):
            with self.assertRaises(ValueError) as error:
                shopee.lookup('https://shopee.com.br/product/1/2', {'app_id': 'app', 'secret': 'sandbox-secret'})
        self.assertNotIn('private provider diagnostic', str(error.exception))

    def test_outbound_urls_block_local_hosts_and_short_redirects(self):
        for url in ('https://127.0.0.1/product/1/2', 'https://shopee.com.br.evil.test/product/1/2',
                    'http://shopee.com.br/product/1/2', 'https://shope.ee/example', 'https://user@shopee.com.br/product/1/2'):
            with self.assertRaises(ValueError):
                shopee.product_ids(url)
        for url in ('http://cf.shopee.com.br/image.jpg', 'https://127.0.0.1/image.jpg', 'https://evil.test/image.jpg'):
            with self.assertRaises(ValueError):
                shopee.fetch_image(url)

    def test_three_art_formats_and_optional_cutout_preserve_original(self):
        photo = Image.new('RGBA', (200, 300), 'white')
        for x in range(40, 160):
            for y in range(40, 260):
                photo.putpixel((x, y), (12, 48, 121, 255))
        original = photo.tobytes()
        scene = art.extended_scene(photo, (400, 600), (100, 150))
        self.assertEqual(scene.crop((100, 150, 300, 450)).tobytes(), original)
        cut = art.remove_edge_background(photo)
        self.assertEqual(photo.tobytes(), original)
        self.assertIn((12, 48, 121, 255), cut.getdata())
        for name, dimensions in art.FORMATS.items():
            data = art.render({'name': 'Produto conferido', 'brand': 'Laboratório', 'price_cents': 12345,
                               'color': '#164b3b'}, photo, name, True)
            self.assertEqual(Image.open(BytesIO(data)).size, dimensions)
