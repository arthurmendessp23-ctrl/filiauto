"""Navigation contract only; no live Shopee navigation is performed."""
import unittest
from unittest.mock import patch
from server import short_links


class ShortLinksTest(unittest.TestCase):
    def test_universal_link_extracts_only_supported_product_targets(self):
        from urllib.parse import urlencode
        product = 'https://shopee.com.br/opaanlp/123/456'
        wrapper = 'https://shopee.com.br/universal-link/redirect?' + urlencode({'redir': product})
        with patch.object(short_links, 'redirect') as request:
            self.assertEqual(short_links.resolve(wrapper), product)
            request.assert_not_called()

    def test_official_universal_link_continues_to_product(self):
        with patch.object(short_links,'redirect',side_effect=['https://shopee.com.br/universal-link/redirect','https://shopee.com.br/product/1/2']):
            self.assertEqual(short_links.resolve('https://s.shopee.com.br/demo'),'https://shopee.com.br/product/1/2')

    def test_redirect_chain_and_original_preserved_by_caller(self):
        original='https://s.shopee.com.br/demo'
        with patch.object(short_links,'redirect',side_effect=['https://br.shp.ee/demo','https://shopee.com.br/product/1/2?x=affiliate']):
            resolved=short_links.resolve(original)
        self.assertEqual(resolved,'https://shopee.com.br/product/1/2?x=affiliate')
        self.assertEqual(original,'https://s.shopee.com.br/demo')

    def test_redirects_reject_external_hosts_downgrades_and_cycles(self):
        for destination in ['http://shopee.com.br/product/1/2','https://127.0.0.1/a','https://shopee.com.br.evil.test/a','https://user@shopee.com.br/product/1/2','https://shope.ee/demo']:
            with self.subTest(destination=destination),patch.object(short_links,'redirect',return_value=destination):
                with self.assertRaises(ValueError):short_links.resolve('https://shope.ee/demo')

    def test_dns_private_is_denied_before_connection(self):
        with patch.object(short_links.socket,'getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]),patch.object(short_links.socket,'create_connection') as connect:
            with self.assertRaises(ValueError):short_links.redirect('https://shope.ee/demo',3)
            connect.assert_not_called()

    def test_pinned_tls_uses_validated_ip_and_original_hostname(self):
        from unittest.mock import MagicMock
        response=MagicMock(status=302)
        response.getheader.return_value='https://shopee.com.br/product/1/2'
        with patch.object(short_links.socket,'getaddrinfo',return_value=[(2,1,6,'',('8.8.8.8',443))]),patch.object(short_links.socket,'create_connection') as connect,patch.object(short_links.ssl,'create_default_context') as tls,patch.object(short_links.http.client.HTTPSConnection,'request'),patch.object(short_links.http.client.HTTPSConnection,'getresponse',return_value=response):
            # Exercise connect explicitly because request is mocked above.
            class Context:
                def wrap_socket(self,raw,server_hostname):
                    self.hostname=server_hostname;return MagicMock()
            context=Context();tls.return_value=context
            original=short_links.http.client.HTTPSConnection.request
            def request(connection,*args,**kwargs):connection.connect()
            with patch.object(short_links.http.client.HTTPSConnection,'request',request):
                short_links.redirect('https://shope.ee/demo',3)
            connect.assert_called_once_with(('8.8.8.8',443),timeout=3)
            self.assertEqual(context.hostname,'shope.ee')
