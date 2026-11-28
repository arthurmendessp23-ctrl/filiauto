"""Commercial revalidation with a simulated authorized provider result."""
import unittest
from unittest.mock import patch
from uuid import uuid4
from tests import test_platform as helpers
from server.models import Draft
from server.repository import now
from server.shopee import ProductNotReturned


class ReviewTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call

    def create_offer(self):
        value=self.operations.save_draft(self.a['localId'],self.ta,Draft(name='Produto conferido',price_cents=1990,url='https://shopee.com.br/product/1/2'))
        return value['id']

    def proposed(self,price):
        sid=uuid4().hex
        value={'name':'Produto conferido','price_cents':price,'url':'https://shopee.com.br/product/1/2',
               'photo_asset':None,'source':'shopee','verifiedAt':now()}
        self.repo.db.collection('tenants').document(self.ta).collection('productSnapshots').document(sid).set(value)
        return {**value,'verification_id':sid}

    def test_price_change_requires_explicit_review_and_regenerates_message(self):
        oid=self.create_offer()
        with patch.object(self.operations,'lookup',return_value=self.proposed(2190)):
            changed=self.operations.revalidate(self.a['localId'],self.ta,oid)
        self.assertEqual(changed['price_cents'],1990)
        self.assertTrue(changed['commercial']['review_required'])
        self.assertEqual(changed['commercial']['proposed']['price_cents'],2190)
        self.assertEqual(self.call('/workspaces/'+self.ta+'/offers/'+oid+'/art',{'format':'square'}).status_code,400)
        self.login(self.b)
        self.assertEqual(self.call('/workspaces/'+self.ta+'/offers/'+oid+'/review',{'accept':True}).status_code,404)
        self.login(self.a)
        accepted=self.call('/workspaces/'+self.ta+'/offers/'+oid+'/review',{'accept':True})
        self.assertEqual(accepted.status_code,200,accepted.text)
        self.assertEqual(accepted.json()['price_cents'],2190)
        self.assertFalse(accepted.json()['commercial']['review_required'])
        self.assertIn('R$ 21,90',accepted.json()['message'])
        self.assertNotIn('R$ 19,90',accepted.json()['message'])

    def test_not_returned_does_not_infer_stock_and_manual_review_is_explicit(self):
        oid=self.create_offer()
        with patch.object(self.operations,'lookup',side_effect=ProductNotReturned('synthetic')):
            result=self.operations.revalidate(self.a['localId'],self.ta,oid)
        self.assertEqual(result['commercial']['state'],'not_returned')
        self.assertEqual(result['price_cents'],1990)
        self.assertEqual(self.call('/workspaces/'+self.ta+'/offers/'+oid+'/review',{'accept':True}).status_code,400)
        manual=self.operations.save_draft(self.a['localId'],self.ta,Draft(name='Produto conferido',price_cents=1990,
            url='https://shopee.com.br/product/1/2',manual_reviewed=True),oid)
        self.assertEqual(manual['source'],'manual')
        self.assertEqual(manual['commercial']['state'],'manual_reviewed')
        self.assertFalse(manual['commercial']['review_required'])

    def test_revalidation_does_not_overwrite_a_concurrent_edit(self):
        oid=self.create_offer()
        def concurrent(*args):
            self.operations.save_draft(self.a['localId'],self.ta,Draft(name='Edição concorrente',price_cents=3000),oid)
            return self.proposed(2190)
        with patch.object(self.operations,'lookup',side_effect=concurrent),self.assertRaises(ValueError):
            self.operations.revalidate(self.a['localId'],self.ta,oid)
        self.assertEqual(self.operations.draft(self.a['localId'],self.ta,oid)['name'],'Edição concorrente')

    def test_versions_paginate_and_cannot_be_read_across_tenants(self):
        oid=self.create_offer()
        self.operations.save_draft(self.a['localId'],self.ta,Draft(name='Segunda versão',price_cents=2100),oid)
        path='/api/v1/workspaces/'+self.ta+'/offers/'+oid+'/versions?size=1'
        first=self.client.get(path).json()
        self.assertEqual(first['items'][0]['snapshot']['name'],'Segunda versão')
        second=self.client.get(path+'&before='+first['next_cursor']).json()
        self.assertEqual(second['items'][0]['snapshot']['price_cents'],1990)
        self.login(self.b)
        self.assertEqual(self.client.get(path).status_code,404)
