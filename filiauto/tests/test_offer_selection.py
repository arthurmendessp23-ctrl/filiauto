from datetime import timedelta
import json
from unittest import TestCase
from unittest.mock import patch

from google.cloud import firestore
import httpx

from server.offer_lab import LABELS, Lab, scenario
from server.offer_prices import histories, record
from server.offer_selection import assess_price, evaluate, fingerprint, observation, select
from server.repository import now
from server.selection_ai import Advice, AdvisorConfig, Limited, provider_result
from tests import test_platform as harness


class NativeSelectionTest(TestCase):
    def test_nine_offers_without_ai(self):
        items=[(item['product_key'],item) for item in scenario('Casa e Cozinha')]
        self.assertEqual(tuple(item['name'] for _,item in items),LABELS)
        choices,decisions=select(items,'Casa e Cozinha',[],{},now(),9)
        families=[decisions[id]['family'] for id in choices]
        self.assertEqual(sum(decision['family']=='panela de pressão' for decision in decisions.values()),3)
        self.assertEqual(sum(decision['family']=='chaleira' for decision in decisions.values()),2)
        self.assertEqual(len(set(families)),5)
        self.assertTrue(all(a!=b for a,b in zip(families,families[1:])))
        self.assertTrue(all(d['price']['status']=='insuficiente' and not d['exceptional'] for d in decisions.values()))

    def test_variant_market_and_quality_evidence(self):
        instant=now()
        original={'product_key':'1:2','name':'Panela de pressão 4,5 L','price_cents':4000,'price_scope':'single',
                  'verifiedAt':instant,'variant_key':'4.5L','equivalence_key':'gtin:12345678','discount_percent':65}
        earlier=[observation({**original,'price_cents':price},instant-timedelta(days=i)) for i,price in enumerate((6000,5500),1)]
        other=observation({**original,'variant_key':'7L','price_cents':2000},instant-timedelta(days=1))
        peer=observation({**original,'product_key':'1:3','price_cents':5000},instant-timedelta(hours=2))
        priced=assess_price(original,[*earlier,other,peer])
        self.assertEqual((priced['samples'],priced['previous_cents'],priced['peer_count']),(2,6000,1))
        decision=evaluate(original,'Cozinha',[fingerprint(original)]*3,earlier,instant)
        self.assertTrue(decision['exceptional'])
        self.assertEqual(decision['status'],'elegível')
        self.assertIsNone(decision['factors']['quality'])
        self.assertFalse(evaluate(original,'Cozinha',[],[],instant)['exceptional'])
        self.assertEqual(evaluate({**original,'rating':1.5,'commission_cents':2000},'Cozinha',[],[],instant)['status'],'qualidade')
        self.assertEqual(evaluate({'name':'Batom','price_cents':2000},'Cozinha',[],[],instant)['status'],'incompatível')

    def test_structured_provider_contracts(self):
        content=json.dumps({'decisions':[{'decision':'aprovar','reason':'relevante'}]})
        responses={
            'openai':{'status':'completed','output':[{'content':[{'type':'output_text','text':content}]}],'usage':{'input_tokens':10,'output_tokens':5}},
            'gemini':{'status':'completed','steps':[{'type':'model_output','content':[{'type':'text','text':content}]}],'usage':{'input_tokens':10,'output_tokens':5}},
            'groq':{'choices':[{'finish_reason':'stop','message':{'content':content}}],'usage':{'prompt_tokens':10,'completion_tokens':5}},
            'ollama':{'done':True,'message':{'content':content},'prompt_eval_count':10,'eval_count':5},
        }
        with patch.dict('os.environ',{'FILIAUTO_OLLAMA_LOCAL':'1'}):
            for provider,response in responses.items():
                with self.subTest(provider=provider),patch('server.selection_ai.httpx.Client.post',
                    return_value=httpx.Response(200,json=response,request=httpx.Request('POST','https://fixture.invalid'))) as post:
                    result,tokens=provider_result(provider,'fixture-model','fake','produtos',700)
                    self.assertEqual((result,tokens),(json.loads(content),[10,5]))
                    self.assertIn('decisions',str(post.call_args.kwargs['json']))


class OfferLabTest(TestCase):
    setUpClass=classmethod(harness.PlatformTest.setUpClass.__func__)
    setUp=harness.PlatformTest.setUp
    tearDown=harness.PlatformTest.tearDown
    bootstrap=harness.PlatformTest.bootstrap
    account=harness.PlatformTest.account
    login=harness.PlatformTest.login
    call=harness.PlatformTest.call

    def test_admin_mfa_simulates_without_writing_jobs(self):
        base='/platform/offer-lab'
        self.assertEqual(self.call(base,method='GET').status_code,404)
        self.bootstrap()
        before=self.repo.db.collection('distributionJobs').count().get()[0][0].value
        self.assertEqual(self.call(base+'/runs',{'models':[{'provider':'openai','model':'fixture'}]}).status_code,400)
        self.assertEqual(self.call(base+'/runs',{'source':'shopee'}).status_code,400)
        result=self.call(base+'/runs',{})
        self.assertEqual(result.status_code,200,result.text)
        endpoint=base+'/runs/'+result.json()['id']
        data=self.call(endpoint,method='GET').json()
        self.assertEqual((data['status'],data['metrics']['encontrados'],data['metrics']['chamadas']),('concluído',9,0))
        self.assertEqual(self.repo.db.collection('distributionJobs').count().get()[0][0].value,before)
        self.repo.session_ref(self.token).update({'mfaUntil':now()-timedelta(seconds=1)})
        self.assertEqual(self.call(endpoint,method='GET').status_code,404)
        self.login(self.b)
        self.assertEqual(self.call(endpoint,method='GET').status_code,404)
        self.assertEqual(self.call('/workspaces/'+self.ta+'/offer-advisor',method='GET').status_code,404)

    def test_price_history_isolation_and_provider_budget(self):
        root=self.repo.db.collection('tenants')
        price_log=root.document(self.ta).collection('offerPrices')
        row={'name':'Panela de pressão','product_key':'1:1','price_cents':6000,'price_scope':'single'}
        @firestore.transactional
        def write(tx):
            record(price_log,row,now()-timedelta(days=1),tx)
        write(self.repo.db.transaction())
        self.assertEqual(histories(self.repo.db,price_log,[('a',row)],now())['a'][0]['price'],6000)
        self.assertEqual(histories(self.repo.db,root.document(self.tb).collection('offerPrices'),[('a',row)],now()),{'a':[]})
        ref=Lab(self.repo,self.a['localId']).root.collection('providers').document('openai')
        cfg=AdvisorConfig(provider='openai',model='test',requests_month=2)
        advice=Advice(self.repo.db,ref,cfg,'fixture','revision')
        rows=[('a',{'x':5})]
        with patch('server.selection_ai.provider_result') as provider:
            self.assertEqual(advice.run(rows)[1]['calls'],0)
            provider.assert_not_called()
            provider.return_value=({'decisions':[{'decision':'aprovar','reason':'inventado'}]},[3,2])
            self.assertEqual(advice.run(rows,authorized=True)[0],{})
            provider.side_effect=Limited('Provedor em espera (429).',60)
            self.assertEqual(advice.run(rows,authorized=True)[1]['calls'],1)
            self.assertEqual(advice.run(rows,authorized=True)[1]['calls'],0)
            self.assertEqual(provider.call_count,2)

    def test_lab_comparison_uses_the_same_snapshot_and_reports_usage(self):
        self.bootstrap()
        base='/platform/offer-lab'
        for name in ('openai','groq'):
            response=self.call(base+'/provider',{'config':{'provider':name,'model':'fixture-model'},'secret':'fixture-token'},'PUT')
            self.assertEqual(response.status_code,200,response.text)
        command={'models':[{'provider':name,'model':'fixture-model'} for name in ('openai','groq')],
                 'authorize_paid':True,'mode':'inteligente','maximum_candidates':3}
        def respond(_provider,_model,_secret,prompt,_cap,**_):
            self.assertNotIn('fixture-token',prompt)
            count=len(json.loads(prompt.split('Dados: ',1)[1]))
            return {'decisions':[{'decision':'aprovar','reason':'relevante'} for _ in range(count)]},[54,30]
        with patch('server.selection_ai.provider_result',side_effect=respond) as provider:
            result=self.call(base+'/runs',command)
            self.assertEqual(result.status_code,200,result.text)
            reports=self.call(base+'/runs/'+result.json()['id'],method='GET').json()['comparisons']
            first,second=provider.call_args_list
            self.assertEqual(first.args[3],second.args[3])
            self.assertEqual([report['consistency'] for report in reports],[100,100])
            self.assertEqual([report['stats']['input_tokens'] for report in reports],[54,54])
            self.assertTrue(all(report['stats']['cost_usd'] is None for report in reports))

    def test_ai_center_reuses_legacy_key_without_returning_it_and_protects_apply(self):
        base='/workspaces/'+self.ta+'/ai-center'
        secret='fixture-private-key'
        old='/workspaces/'+self.ta+'/offer-advisor'
        self.assertEqual(self.call(old,{'config':{'provider':'groq','model':'fixture'},'secret':secret},'PUT').status_code,200)
        view=self.call(base,method='GET')
        self.assertNotIn(secret,view.text)
        self.assertTrue(view.json()['providers']['groq']['configured'])
        data={'config':{'provider':'groq','model':'fixture','allow_paid':True,'input_price_million':1,'output_price_million':1}}
        saved=self.call(base+'/providers/groq',data,'PUT')
        self.assertEqual(saved.status_code,200,saved.text)
        self.assertNotIn(secret,saved.text)
        choice={'provider':'groq','strategy':'free','revision':saved.json()['revision'],'budget_usd':1}
        self.assertEqual(self.call(base+'/apply',choice).status_code,400)
        self.assertEqual(self.call(base+'/apply',{**choice,'strategy':'balanced'}).status_code,200)
        with patch('server.selection_ai.provider_result') as model:
            self.assertEqual(self.call(base+'/providers/groq/sample',{'authorized':False}).status_code,400)
            model.assert_not_called()
        with patch('server.ai_center.discover',return_value=(['fixture'],{'fixture':'unknown'})) as catalogue:
            temporary=self.call(base+'/providers/groq/discover',{'secret':'test-only-alternate'})
            self.assertEqual(temporary.json(),{'models':['fixture'],'billing':{'fixture':'unknown'}})
            self.assertNotIn('test-only-alternate',temporary.text)
            self.assertNotIn('models',self.call(base,method='GET').json()['providers']['groq'])
            self.assertEqual(self.call(base+'/providers/groq/discover',{}).status_code,200)
            self.assertEqual(catalogue.call_args.args,('groq',secret))
        self.login(self.b)
        self.assertEqual(self.call(base,method='GET').status_code,404)
        self.assertEqual(self.call(base+'/providers/groq/discover',{'secret':'fixture'}).status_code,404)

    def test_workspace_ai_automatic_catalogue_budget_and_refresh(self):
        base='/workspaces/'+self.ta+'/ai-center/workspace'
        discover='/workspaces/'+self.ta+'/ai-center/providers/openrouter/discover'
        free,paid='vendor/chat:free','vendor/chat'
        choices=([free,paid],{free:'free',paid:'paid'},
                 {free:{'structured':True},paid:{'structured':True,'input_price':.10,'output_price':.30}})
        config={'provider':'openrouter','model':'','allow_paid':True}
        body={'config':config,'secret':'fixture-key','messages':True,'selection':True,'budget_usd':0,'automatic':True,'limit_month':7000}
        with patch('server.ai_center.discover',return_value=choices) as query, patch('server.selection_ai.provider_result') as inference:
            self.assertIsNone(self.call(base+'/analyze',{**body,'cache_only':True}).json())
            analysis=self.call(base+'/analyze',body)
            self.assertEqual(analysis.status_code,200,analysis.text)
            self.assertEqual(analysis.json()['recommended']['model'],free)
            self.assertEqual(self.call(base+'/analyze',body).status_code,200)
            query.assert_called_once()
            self.assertEqual(self.call(base,{**body,'config':{**config,'model':paid}},'PUT').status_code,400)
            saved=self.call(base,{**body,'config':{**config,'model':free}},'PUT')
            self.assertEqual(saved.status_code,200,saved.text)
            self.assertEqual(saved.json()['profile']['config']['requests_month'],7000)
            self.assertIsNone(saved.json()['profile']['config']['tokens_month'])
            self.assertEqual(self.call(base,method='GET').json()['budget_usd'],0)
            query.return_value=([paid],{paid:'paid'},choices[2])
            self.assertEqual(self.call(discover,{'fresh_catalogue':True}).json()['models'],[paid])
            body={**body,'secret':'','expected_revision':saved.json()['revision']}
            self.assertEqual(self.call(base,{**body,'config':{**config,'model':free}},'PUT').status_code,400)
            switched=self.call(base,{**body,'budget_usd':1,'config':{**config,'model':paid}},'PUT')
            self.assertEqual(switched.status_code,200,switched.text)
            self.assertEqual(switched.json()['profile']['config']['input_price_million'],.10)
            inference.assert_not_called()
            self.assertEqual(self.call(base+'/evaluate',{'authorized':False}).status_code,400)
            inference.assert_not_called()
            inference.return_value=({'decisions':[
                {'decision':'aprovar','reason':'relevante'},{'decision':'rejeitar','reason':'fora_do_nicho'},
                {'decision':'rejeitar','reason':'repetitivo'},{'decision':'incerto','reason':'preço_sem_evidência'},
            ]},[100,30])
            benchmark=self.call(base+'/evaluate',{'authorized':True})
            self.assertEqual(benchmark.status_code,200,benchmark.text)
            self.assertEqual(benchmark.json()['quality'],4)
            inference.assert_called_once()
            self.assertTrue(self.call(base+'/analyze',{**body,'budget_usd':1}).json()['recommended']['tested'])
        self.login(self.b)
        self.assertEqual(self.call(base+'/analyze',body).status_code,404)

    def test_workspace_ai_persists_both_uses_and_generates_safe_copy(self):
        base='/workspaces/'+self.ta+'/ai-center/workspace'
        config={'provider':'groq','model':'example','allow_paid':True,'input_price_million':1,'output_price_million':1}
        body={'config':config,'secret':'fixture-key','messages':True,'selection':False,'budget_usd':2}
        self.assertEqual(self.call(base,{**body,'budget_usd':None},'PUT').status_code,400)
        saved=self.call(base,body,'PUT')
        self.assertEqual(saved.status_code,200,saved.text)
        state=self.call(base,method='GET')
        self.assertNotIn('fixture-key',state.text)
        self.assertEqual(state.json()['uses'],{'messages':True,'selection':False})
        self.assertTrue(state.json()['providers']['groq']['configured'])
        self.assertEqual(self.call(base,body,'PUT').status_code,400)
        result={'headline':'Confira escorredor de louças','category':'Casa','niche':'Casa'}
        with patch('server.selection_ai.provider_result',return_value=(result,[120,35])) as provider:
            self.assertEqual(self.call(base+'/preview',{'authorized':False}).status_code,400)
            provider.assert_not_called()
            preview=self.call(base+'/preview',{'authorized':True})
            self.assertEqual(preview.status_code,200,preview.text)
            self.assertEqual(preview.json()['mode'],'ai')
            self.assertIn('76,80',preview.json()['message'])
            self.assertIn('https://shopee.com.br/product/1/1',preview.json()['message'])
            self.assertEqual(provider.call_args.args[:3],('groq','example','fixture-key'))
        paused=self.call(base,{**body,'secret':'','messages':False,'selection':True,
                               'expected_revision':saved.json()['revision']},'PUT')
        self.assertEqual(paused.status_code,200,paused.text)
        self.assertEqual(self.call(base+'/preview',{'authorized':True}).status_code,400)
        self.assertEqual(self.call(base,method='GET').json()['uses'],{'messages':False,'selection':True})
        from server.ai import AI
        with patch('server.selection_ai.provider_result',return_value=(
                {'decisions':[{'decision':'rejeitar','reason':'fora_do_nicho'}]},[100,30])) as provider:
            result=AI(self.repo).niche_hints(self.a['localId'],self.ta,
                [{'name':'Suporte articulado','product_key':'1:2'}],niche='Casa e cozinha')
            self.assertEqual(result,{'1:2':'outro'})
            provider.assert_called_once()
        self.login(self.b)
        self.assertEqual(self.call(base,method='GET').status_code,404)
        self.assertEqual(self.call(base,body,'PUT').status_code,404)

    def test_selection_minute_day_month_and_cost_caps(self):
        valid={'decisions':[{'decision':'aprovar','reason':'relevante'}]}
        for limits in ({'requests_minute':1},{'requests_day':1},{'requests_month':1}):
            with self.subTest(limits=limits):
                ref=Lab(self.repo,self.a['localId']).root.collection('verifiedLimits').document(next(iter(limits)))
                config=AdvisorConfig(provider='groq',model='fixture',**limits)
                advice=Advice(self.repo.db,ref,config,'fixture','first')
                with patch('server.selection_ai.provider_result',return_value=(valid,[30,20])) as model:
                    self.assertEqual(advice.run([('a',{'title':'Primeiro'})],authorized=True)[1]['calls'],1)
                    self.assertEqual(advice.run([('a',{'title':'Primeiro'})],authorized=True)[1]['cached'],1)
                    restarted=Advice(self.repo.db,ref,config,'fixture','after-restart')
                    self.assertEqual(restarted.run([('b',{'title':'Segundo'})],authorized=True)[1]['calls'],0)
                    model.assert_called_once()
        ref=Lab(self.repo,self.a['localId']).root.collection('verifiedLimits').document('budget')
        config=AdvisorConfig(provider='groq',model='fixture',input_price_million=100,output_price_million=100)
        with patch('server.selection_ai.provider_result') as model:
            advice=Advice(self.repo.db,ref,config,'fixture','first')
            self.assertEqual(advice.run([('a',{'title':'Primeiro'})],authorized=True,budget_usd=.01)[1]['calls'],0)
            model.assert_not_called()
