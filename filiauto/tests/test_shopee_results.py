from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import patch

import httpx

from server.shopee_results import fetch


class ShopeeResultsTest(unittest.TestCase):
    def test_pages_use_cursor_and_do_not_count_duplicate_or_unpaid_orders(self):
        start = datetime(2026, 11, 19, tzinfo=timezone.utc)
        order = {'orderId': 'one', 'orderStatus': 'COMPLETED', 'items': [
            {'itemId': 12, 'itemName': 'Produto A', 'itemTotalCommission': '1.25'},
        ]}
        calls = []

        def respond(request):
            body = json.loads(request.content)
            calls.append(body['variables']['cursor'])
            self.assertIn('conversionReport', body['query'])
            self.assertTrue(request.headers['Authorization'].startswith('SHA256 Credential=test'))
            return httpx.Response(200, json={'data': {'conversionReport': {
                'nodes': [{'purchaseTime': int(start.timestamp()), 'orders': [
                    order, {**order, 'orderId': 'unpaid', 'orderStatus': 'UNPAID'},
                ]}, {'purchaseTime': int((start + timedelta(days=1)).timestamp()), 'orders': [
                    {**order, 'orderId': 'outside-period'},
                ]}],
                'pageInfo': {'hasNextPage': len(calls) == 1, 'scrollId': 'next'},
            }}})

        client = httpx.Client(transport=httpx.MockTransport(respond))
        with patch('server.shopee_results.httpx.Client', return_value=client):
            result = fetch({'app_id': 'test', 'secret': 'test-secret'}, start, start + timedelta(days=1))
        self.assertEqual(calls, ['', 'next'])
        self.assertEqual(result['totals']['orders'], 1)
        self.assertEqual(result['totals']['commission_cents'], 125)
        self.assertEqual(result['daily_utc'][0]['commission_cents'], 125)
        self.assertEqual(result['breakdowns']['commission_status'][0]['label'], 'estimated')
        self.assertEqual(result['breakdowns']['name'][0]['orders'], 1)
