from datetime import datetime, timezone
import json
from unittest import TestCase
from unittest.mock import Mock, patch

from server.ai_catalog import catalog_metadata, facts, operation_groups, scenarios
from server.ai_center import projections, publication_capacity, recommend
from server.selection_ai import AdvisorConfig, discover, endpoint, provider_result, retry_delay, valid_decisions


class AiCenterTest(TestCase):
    def test_two_groups_and_calendar_use_actual_windows(self):
        instant=datetime(2026,2,1,13,tzinfo=timezone.utc)
        windows=[{'start':'09:00','end':'21:00','weekdays':list(range(7))}]
        group={'interval_minutes':10,'windows':windows}
        result=projections([group,group],[],instant)
        self.assertEqual((result['slots_today'],result['slots_month']),(144,4032))
        self.assertIsNone(result['calls_daily'])
        self.assertEqual(publication_capacity({'interval_minutes':15,'windows':[
            {'start':'22:00','end':'06:00','weekdays':[6]}]},instant.date()),32)
        modified={'interval_minutes':20,'windows':windows}
        self.assertEqual(projections([group,modified],[],instant)['slots_today'],108)

    def test_measured_and_reserved_usage_are_distinct(self):
        instant=datetime(2026,2,6,tzinfo=timezone.utc)
        usage=[{'at':instant.replace(day=4),'calls':2,'reserved':4000,'measured':2,'input':450,'output':90},
               {'at':instant.replace(day=5),'calls':1,'reserved':2500,'measured':0}]
        result=projections([],usage,instant)
        self.assertEqual(result['calls_daily'],1.5)
        self.assertEqual(result['reserved_daily'],3250)
        self.assertEqual(result['peak_calls_daily'],2)
        self.assertIsNone(result['input_daily'])

    def test_free_never_selects_remote_and_incompatible_catalogue_is_excluded(self):
        config=AdvisorConfig(provider='groq',model='fixture',allow_paid=True).model_dump()
        instant=datetime.now(timezone.utc)
        sample={'quality':2,'checked':instant,'elapsed_ms':70}
        item={'config':config,'revision':'r','configured':True,'sample':sample}
        forecast=projections([],[],instant)
        self.assertEqual(recommend({'groq':item},'free',forecast,{},100),[])
        self.assertEqual(recommend({'groq':item},'quality',forecast,{},100),[])
        self.assertFalse(valid_decisions({'decisions':[{'decision':'aprovar','reason':'inventado'}]},1))

    def test_discovery_uses_provider_catalogues_and_only_returns_normalized_ids(self):
        for provider in ('groq','openai','gemini','ollama','anthropic','mistral','deepseek','openrouter','xai','compatible'):
            with self.subTest(provider=provider), patch.dict('os.environ', {
                    'FILIAUTO_OLLAMA_LOCAL':'1','FILIAUTO_AI_COMPATIBLE_URL':'https://example.test/v1'}):
                client=Mock()
                client.get.return_value.json.return_value={
                    'models':[{'name':'models/fixture'},{'name':'not valid'}],
                    'data':[{'id':'fixture'},{'id':'not valid'}],
                }
                with patch('server.selection_ai.httpx.Client') as session:
                    session.return_value.__enter__.return_value=client
                    self.assertEqual(discover(provider,'test-only'),['fixture'])
                    path={'ollama':'/api/tags','openrouter':'/models/user'}.get(provider,'/models')
                    self.assertTrue(client.get.call_args.args[0].endswith(path))
        with patch.dict('os.environ',{'FILIAUTO_AI_COMPATIBLE_URL':'http://169.254.169.254'}):
            with self.assertRaises(ValueError):endpoint('compatible')

    def test_catalogue_labels_and_pagination_are_based_on_provider_evidence(self):
        client=Mock()
        with patch('server.selection_ai.httpx.Client') as session:
            session.return_value.__enter__.return_value=client
            client.get.return_value.json.return_value={'data':[
                {'id':'test/example:free'},{'id':'test/paid','pricing':{'prompt':'0.00001'}},
                {'id':'test/unspecified','pricing':{'prompt':'0'}},
            ]}
            self.assertEqual(discover('openrouter','fixture',with_billing=True)[1],
                             {'test/example:free':'free','test/paid':'paid','test/unspecified':'unknown'})
            client.get.return_value.json.return_value={'data':[{'id':'openai/gpt-oss-20b'},{'id':'future-model'}]}
            self.assertEqual(discover('groq','fixture',with_billing=True)[1],
                             {'openai/gpt-oss-20b':'quota','future-model':'unknown'})
            client.get.return_value.json.side_effect=[
                {'models':[{'name':'models/first'}],'nextPageToken':'next-page'},
                {'models':[{'name':'models/second'}]},
            ]
            self.assertEqual(discover('gemini','fixture'),['first','second'])
            self.assertEqual(client.get.call_args.kwargs['params']['pageToken'],'next-page')

    def test_adapters_parse_reported_tokens_and_structured_decisions(self):
        expected={'decisions':[{'decision':'aprovar','reason':'relevante'}]}
        content=json.dumps(expected)
        completion={'choices':[{'finish_reason':'stop','message':{'content':content}}],
                    'usage':{'prompt_tokens':30,'completion_tokens':10}}
        responses={
            'openai':{'status':'completed','output':[{'content':[{'type':'output_text','text':content}]}],
                      'usage':{'input_tokens':30,'output_tokens':10}},
            'gemini':{'status':'completed','steps':[{'type':'model_output','content':[{'type':'text','text':content}]}],
                      'usage':{'input_tokens':30,'output_tokens':10}},
            'anthropic':{'stop_reason':'end_turn','content':[{'type':'text','text':content}],
                         'usage':{'input_tokens':30,'output_tokens':10}},
            'ollama':{'done':True,'message':{'content':content},'prompt_eval_count':30,'eval_count':10},
            **dict.fromkeys(('groq','mistral','deepseek','openrouter','compatible'),completion)
        }
        responses['xai']=responses['openai']
        for provider,data in responses.items():
            with self.subTest(provider=provider),patch.dict('os.environ',{
                    'FILIAUTO_OLLAMA_LOCAL':'1','FILIAUTO_AI_COMPATIBLE_URL':'https://example.test/v1'}):
                with patch('server.selection_ai.httpx.Client') as session:
                    response=session.return_value.__enter__.return_value.post.return_value
                    response.status_code=200
                    response.json.return_value=data
                    self.assertEqual(provider_result(provider,'fixture','test-only','Avalie o produto.',700),(expected,[30,10]))
        with patch('server.selection_ai.httpx.Client') as session:
            client=session.return_value.__enter__.return_value
            client.post.return_value.status_code=200
            client.post.return_value.json.return_value=completion
            client.post.return_value.headers={'x-ratelimit-limit-requests':'70','x-ratelimit-limit-tokens':'1100'}
            observed={}
            provider_result('groq','fixture','test-only','Avalie o produto.',700,observed=observed)
            self.assertEqual(observed,{'requests_day':70,'tokens_minute':1100})
            provider_result('openrouter','fixture:free','test-only','Avalie o produto.',700)
            routing=client.post.call_args.kwargs['json']['provider']
            self.assertEqual(routing['max_price'],{'prompt':0,'completion':0,'request':0})

    def test_thirty_day_operation_and_measured_usage(self):
        instant=datetime(2026,11,27,14,tzinfo=timezone.utc)
        group={'name':'Cozinha','groupConfig':{'automation_configured':True},'operationMode':'automated',
               'interval_minutes':10,'timezone':'America/Sao_Paulo',
               'windows':[{'start':'09:00','end':'21:00','weekdays':list(range(7))}]}
        for count in (1,3,10):
            with self.subTest(count=count):
                groups=operation_groups([group]*count+[{**group,'operationMode':'stopped'}],True,instant)
                self.assertEqual(sum(row['slots_30'] for row in groups),72*30*count)
                self.assertEqual(groups[-1]['slots_today'],0)
        night={**group,'timezone':'Asia/Tokyo','interval_minutes':20,
               'windows':[{'start':'22:00','end':'06:00','weekdays':[5]}]}
        self.assertEqual(operation_groups([night],True,instant)[0]['slots_today'],0)
        history=[{'at':instant.replace(day=24+index),'task':'selection','calls':calls,'input':1000*calls,
                  'output':100*calls,'measured':calls,'cached':4,'items':12} for index,calls in enumerate((1,2,3))]
        self.assertIsNone(scenarios(history,['copy','selection']))
        observed=scenarios(history,['selection'])
        self.assertEqual((observed['economy'],observed['expected'],observed['peak'],observed['next_30_days']),(1,2,3,60))
        self.assertEqual((observed['tokens_daily'],observed['cached']),(2200,12))

    def test_documented_quota_is_not_account_balance_and_unknown_price_stays_unknown(self):
        at=datetime(2026,11,27,tzinfo=timezone.utc)
        groq=facts('groq','openai/gpt-oss-20b',{},at)
        self.assertEqual((groq['rates']['requests_day'],groq['context']),(1000,131072))
        self.assertNotIn('remaining',groq)
        router=catalog_metadata('openrouter','vendor/example',{'pricing':{'prompt':'0.000001','completion':'0.000002','request':'0.01'}})
        self.assertNotIn('input_price',router)
        self.assertNotIn('input_price',facts('compatible','unpriced',{},at))
        self.assertNotIn('input_price',facts('groq','openai/gpt-oss-20b',{},at.replace(year=2027)))
        self.assertEqual(AdvisorConfig(requests_month=7000).requests_month,7000)
        xai=catalog_metadata('xai','grok-4.7',{'prompt_text_token_price':12500,
                                      'completion_text_token_price':25000,'completion_text_token_price_long_context':50000})
        self.assertEqual((xai['input_price'],xai['output_price']),(1.25,5))
        throttled=Mock(headers={'x-ratelimit-remaining-requests':'0','x-ratelimit-reset-requests':'2m59.56s'})
        self.assertEqual(retry_delay(throttled,'groq'),180)
        throttled.headers['Retry-After']='240'
        self.assertEqual(retry_delay(throttled,'groq'),240)
