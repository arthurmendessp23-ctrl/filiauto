"""CSV contracts, reconciliation, fencing, private files and report coverage."""
from datetime import timedelta
import unittest
from server import csv_data,models
from server.imports import Imports
from server.results import Results
from server.repository import now,AccessDenied
from tests import test_platform as helpers


class CSVParserTest(unittest.TestCase):
    def test_encoding_locale_nulls_and_formula_export(self):
        parsed=csv_data.decode('Nome;Preço;Link de afiliado\r\nCalçado;1.234,56;https://s.shopee.com.br/a\r\n'.encode('cp1252'))
        self.assertEqual(parsed['encoding'],'cp1252');mapping=csv_data.mapping_for(parsed['headers'],'products')
        csv_data.validate_mapping(parsed['headers'],mapping,'products')
        row=csv_data.canonical(parsed['rows'][0]['values'],mapping,'products','pt-BR')
        self.assertEqual(row['price_cents'],123456);self.assertIsNone(row['sales']);self.assertIsNone(row['rate_percent'])
        with self.assertRaisesRegex(ValueError,'^Link incompatível com a Shopee.$'):
            csv_data.canonical(['Produto','10,00','https://shopee.com.br:NAO_ECOAR_PORTA/product/1/2'],{'name':0,'price':1,'product_url':2},'products','pt-BR')
        with self.assertRaises(ValueError):csv_data.number('1,234.56','pt-BR',money=True)
        with self.assertRaises(ValueError):csv_data.number('1,234','pt-BR',money=True)
        self.assertIn("'=HYPERLINK",csv_data.export_rows(['name'],[{'name':'=HYPERLINK("x")'}]))
        self.assertTrue(csv_data.safe_cell('\t=1').startswith("'"))
        with self.assertRaises(ValueError):csv_data.decode(b'name;api_key\nX;secret\n')
        with self.assertRaises(ValueError):csv_data.decode(b'name;price\na;1\nb;2',1)
        with self.assertRaises(ValueError):csv_data.decode(b'name;price\n"unclosed')


class ImportsTest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp;tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account;login=helpers.PlatformTest.login;call=helpers.PlatformTest.call
    def service(self):return Imports(self.operations)
    def products(self):return self.service().upload(self.a['localId'],self.ta,'products',b'name;price;affiliate_url;item_id\nProduto teste;19,90;https://s.shopee.com.br/test;10\nInvalido;xx;https://s.shopee.com.br/error;11\nProduto teste;19,90;https://s.shopee.com.br/test;10\n')
    def run_import(self,iid):
        for _ in range(20):
            self.service().tick(self.ta,self.a['localId'])
            if self.service().get(self.a['localId'],self.ta,iid)['state']!='pending':break
        value=self.service().get(self.a['localId'],self.ta,iid)
        self.assertEqual(value['state'],'completed',value)
        results=Results(self.operations)
        for _ in range(10):results.work()
        while not results.migrate(self.ta,value['kind']):pass
        return value
    def test_private_mapping_upload_idempotency_errors_and_draft_reuse(self):
        item=self.products();uid=self.a['localId'];iid=item['id'];service=self.service()
        self.assertEqual(self.products()['id'],iid)
        self.assertTrue(self.operations.storage.protected(self.ta,iid))
        raw=self.operations.files/self.ta/(iid+'.csv.enc')
        self.assertNotIn(b'Produto teste',raw.read_bytes())
        with self.assertRaises(AccessDenied):service.get(self.b['localId'],self.tb,iid)
        with self.assertRaises(AccessDenied):service.source(self.b['localId'],self.ta,iid)
        data=models.CSVMapping(mapping=item['mapping'])
        preview=service.preview(uid,self.ta,iid,data);self.assertEqual(len(preview['items']),3);self.assertIn('error',preview['items'][1])
        service.start(uid,self.ta,iid,data);self.assertEqual(service.start(uid,self.ta,iid,data)['state'],'pending')
        final=self.run_import(iid);self.assertEqual([final[k] for k in ('processed','imported','duplicates','errors')],[3,1,1,1])
        products=Results(self.operations).records(uid,self.ta,'products');self.assertEqual(products['total'],1)
        rid=products['items'][0]['id'];offer=service.draft(uid,self.ta,rid)
        changed=self.operations.save_draft(uid,self.ta,models.Draft(name='Título editado',price_cents=2990,url=offer['url']),offer['id'])
        reused=service.draft(uid,self.ta,rid);self.assertEqual(reused['id'],offer['id']);self.assertEqual(reused['name'],changed['name']);self.assertEqual(reused['source'],'manual')
    def test_cancel_and_revoked_background_actor(self):
        service=self.service();item=self.products();data=models.CSVMapping(mapping=item['mapping'])
        service.start(self.a['localId'],self.ta,item['id'],data)
        before=service.get(self.a['localId'],self.ta,item['id']);service.cancel(self.a['localId'],self.ta,item['id'])
        with self.assertRaises(AccessDenied):service.commit_row(self.a['localId'],self.ta,item['id'],before['fence'],2,None,'erro')
        service.tick(self.ta,self.a['localId']);self.assertEqual(service.rows(self.a['localId'],self.ta,item['id'])['items'],[])
        second=service.upload(self.a['localId'],self.ta,'products',b'name;price;affiliate_url\nOutro;1,00;https://s.shopee.com.br/other\n')
        service.start(self.a['localId'],self.ta,second['id'],models.CSVMapping(mapping=second['mapping']))
        self.identity.client.post(self.profile.auth_base+'/accounts:update',params={'key':'emulator'},headers={'Authorization':'Bearer owner'},json={'localId':self.a['localId'],'disableUser':True}).raise_for_status()
        service.tick(self.ta,self.a['localId'])
        self.assertEqual(service.get(self.a['localId'],self.ta,second['id'])['state'],'blocked')
    def conversion(self,commission='pending',as_of=None):
        content=('order_id;item_id;name;purchased_at;sales_amount;commission;order_status;commission_status;sub_id\n100;10;Produto;2026-11-18T10:00:00-03:00;100,00;10,00;completed;'+commission+';grupo-teste\n').encode()
        item=self.service().upload(self.a['localId'],self.ta,'conversions',content)
        self.service().start(self.a['localId'],self.ta,item['id'],models.CSVMapping(mapping=item['mapping'],as_of=as_of or now()))
        self.run_import(item['id']);return item
    def test_reconciliation_preserves_financial_status_and_rejects_older_updates(self):
        from server.destinations import Destinations
        destination=Destinations(self.operations).save(self.a['localId'],self.ta,models.Destination(name='Teste',sub_id='grupo-teste'))
        self.conversion(as_of=now()-timedelta(hours=1));results=Results(self.operations)
        first=results.records(self.a['localId'],self.ta,'conversions')['items'][0]
        self.assertEqual(first['commission_status'],'pending');self.assertEqual(first['destination_id'],destination['id'])
        self.conversion('confirmed');second=results.records(self.a['localId'],self.ta,'conversions')['items'][0]
        self.assertEqual(second['revision'],2);self.assertEqual(second['commission_status'],'confirmed')
        old=self.conversion('cancelled',now()-timedelta(hours=2))
        self.assertEqual(self.service().get(self.a['localId'],self.ta,old['id'])['errors'],1)
        self.assertEqual(results.records(self.a['localId'],self.ta,'conversions')['items'][0]['commission_status'],'confirmed')
        report=results.report(self.a['localId'],self.ta,now()-timedelta(days=5),now())
        self.assertEqual(report['coverage'],'partial_csv');self.assertEqual(report['totals']['orders'],1);self.assertEqual(report['totals']['commission_cents'],1000)
        self.assertIsNone(report['operational']['confirmed_deliveries'])
        filtered=results.report(self.a['localId'],self.ta,now()-timedelta(days=5),now(),product='10')
        self.assertEqual(filtered['totals']['orders'],1)
        empty=results.report(self.a['localId'],self.ta,now()-timedelta(days=5),now(),product='other')
        self.assertEqual(empty['coverage'],'partial_csv');self.assertEqual(empty['totals']['orders'],0)
        self.assertIn('conversions',self.service().export_history(self.a['localId'],self.ta))
        self.assertNotIn('headers',self.service().export_history(self.a['localId'],self.ta))
        exported=results.export(self.a['localId'],self.ta,'conversions');self.assertNotIn('fingerprint',exported)
        with self.assertRaises(AccessDenied):results.report(self.b['localId'],self.ta,now()-timedelta(days=5),now())
    def test_reader_feature_suspension_and_empty_report_not_zero(self):
        service=self.service();self.repo.db.collection('tenants').document(self.ta).collection('members').document(self.b['localId']).set({'role':'reader','active':True})
        with self.assertRaises(AccessDenied):service.upload(self.b['localId'],self.ta,'products',b'a;b\nx;y')
        result=Results(self.operations);result.migrate(self.ta,'conversions')
        report=result.report(self.a['localId'],self.ta,now()-timedelta(days=1),now())
        self.assertEqual(report['coverage'],'unavailable');self.assertIsNone(report['totals']['orders'])
        self.repo.db.collection('tenants').document(self.ta).update({'status':'suspended'})
        with self.assertRaises(AccessDenied):result.export(self.a['localId'],self.ta,'conversions')

    def test_batches_reclaim_lease_and_cancel_preserve_committed_rows(self):
        from concurrent.futures import ThreadPoolExecutor
        service=self.service();uid=self.a['localId']
        content=('name;price;affiliate_url\n'+''.join(f'Produto {i};10,00;https://s.shopee.com.br/batch{i}\n' for i in range(45))).encode()
        item=service.upload(uid,self.ta,'products',content);iid=item['id']
        service.start(uid,self.ta,iid,models.CSVMapping(mapping=item['mapping']))
        with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(lambda _:Imports(self.operations).tick(self.ta,uid),range(2)))
        current=service.get(uid,self.ta,iid)
        # Workers may execute sequential batches, but never count/process a line twice.
        self.assertIn(current['processed'],[20,40]);self.assertEqual(current['imported'],current['processed'])
        self.repo.db.collection('tenants').document(self.ta).collection('imports').document(iid).update({'leaseUntil':now()-timedelta(minutes=3)})
        self.repo.db.collection('csvJobs').document(iid+'-'+self.ta).update({'dueAt':now()-timedelta(minutes=3)})
        service.tick(self.ta,uid)
        after=service.get(uid,self.ta,iid);self.assertEqual(after['processed'],min(45,current['processed']+20))
        service.cancel(uid,self.ta,iid)
        self.assertEqual(service.get(uid,self.ta,iid)['imported'],after['processed'])
        rows=service.rows(uid,self.ta,iid)['items'];self.assertEqual(len({r['recordId'] for r in rows}),after['processed'])

    def test_upload_http_csrf_and_plan_quotas(self):
        url='/api/v1/workspaces/'+self.ta+'/imports/upload?kind=products'
        content=b'name;price;affiliate_url\nA;1,00;https://s.shopee.com.br/a\n'
        self.assertEqual(self.client.post(url,content=content).status_code,403)
        response=self.client.post(url,content=content,headers={**self.headers,'Content-Type':'text/csv'})
        self.assertEqual(response.status_code,200,response.text)
        iid=response.json()['id']
        self.assertEqual(self.client.get('/api/v1/workspaces/'+self.tb+'/imports/'+iid).status_code,404)
        self.repo.db.collection('tenants').document(self.ta).update({'limits':{'imports':1,'import_rows':1}})
        with self.assertRaises(ValueError):self.service().upload(self.a['localId'],self.ta,'products',content.replace(b'/a',b'/b'))
        self.repo.db.collection('tenants').document(self.ta).update({'limits':{'imports':2,'import_rows':1}})
        retry=self.service().upload(self.a['localId'],self.ta,'products',content.replace(b'/a',b'/b'))
        self.assertEqual(retry['state'],'preview')
        with self.assertRaises(ValueError):self.service().upload(self.a['localId'],self.ta,'products',content+b'B;1,00;https://s.shopee.com.br/b\n')
        self.repo.db.collection('tenants').document(self.ta).update({'features':{'imports':False}})
        with self.assertRaises(AccessDenied):self.service().start(self.a['localId'],self.ta,iid,models.CSVMapping(mapping=response.json()['mapping']))
