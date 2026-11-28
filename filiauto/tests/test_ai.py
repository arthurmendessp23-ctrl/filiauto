"""Provider responses are simulated. No real AI call or bill is generated."""
import json
import unittest
from unittest.mock import patch
import httpx
from tests import test_platform as helpers
from server.ai import safe_suggestion


class AITest(unittest.TestCase):
    setUpClass=classmethod(helpers.PlatformTest.setUpClass.__func__)
    setUp=helpers.PlatformTest.setUp
    tearDown=helpers.PlatformTest.tearDown
    account=helpers.PlatformTest.account
    login=helpers.PlatformTest.login
    call=helpers.PlatformTest.call

    def configure(self,provider='openai',requests=10):
        self.assertEqual(self.call('/workspaces/'+self.ta+'/integrations',{'provider':provider,'secret':'synthetic-ai-key'},'PUT').status_code,200)
        settings={'enabled':True,'provider':provider,'model':'gpt-4.1-mini' if provider=='openai' else 'gemini-3.5-flash-lite','daily_requests':requests}
        self.assertEqual(self.call('/workspaces/'+self.ta+'/ai/settings',settings,'PUT').status_code,200)

    def generate(self,name='Fone Bluetooth'):
        return self.call('/workspaces/'+self.ta+'/ai/generate',{'product':{'name':name,'price_cents':1990,'url':'https://shopee.com.br/product/1/2'}})

    def test_no_key_and_disabled_use_deterministic_without_network(self):
        with patch('server.ai.httpx.Client') as provider:
            result=self.generate()
        provider.assert_not_called()
        self.assertEqual(result.json()['mode'],'deterministic')
        self.assertIn('R$ 19,90',result.json()['message'])

    def test_optional_niche_hints_batch_and_cache(self):
        from server.ai import AI
        self.configure()
        service=AI(self.repo)
        uid=self.a['localId']
        items=[{'product_key':'1:2','name':'Artigo compacto'},{'product_key':'1:3','name':'Acessório portátil'}]
        with patch('server.ai.httpx.Client') as client:
            self.assertEqual(service.niche_hints(uid,self.ta,items),{})
            client.assert_not_called()
        service.save(uid,self.ta,service.settings(self.ta).model_copy(update={'scout_classification':True}))
        requests=[]
        def response(request):
            body=json.loads(request.content)
            self.assertIn('Artigo compacto',body['input'])
            self.assertIn('Acessório portátil',body['input'])
            requests.append(body)
            return httpx.Response(200,json={'output':[{'content':[{'type':'output_text',
                'text':json.dumps({'labels':['beleza','incerto']})}]}]})
        real_client=httpx.Client
        with patch('server.ai.httpx.Client',side_effect=lambda **kw:real_client(transport=httpx.MockTransport(response),**kw)):
            expected={'1:2':'beleza','1:3':'incerto'}
            self.assertEqual(service.niche_hints(uid,self.ta,items,niche='Pets'),expected)
            self.assertEqual(service.niche_hints(uid,self.ta,[items[1],items[0]],niche='pet shop'),expected)
            self.assertEqual(service.niche_hints(uid,self.ta,items,niche='Casa e cozinha'),expected)
        self.assertEqual(len(requests),2)
        self.assertIn('passeio e descanso para animais',requests[0]['input'])
        self.assertIn('aquecedores de cera para depilação',requests[1]['input'])
        self.assertEqual(AI(self.repo).niche_hints(self.b['localId'],self.tb,items),{})

    def test_openai_success_cached_and_tenant_isolation(self):
        self.configure()
        calls=[]
        def respond(request):
            calls.append(request)
            payload=json.loads(request.content)
            self.assertFalse(payload['store'])
            self.assertNotIn('1990',payload['input'])
            return httpx.Response(200,json={'status':'completed','output':[{'content':[{'type':'output_text','text':json.dumps({'headline':'Conheça seu Fone Bluetooth','category':'Eletrônicos','niche':'Eletrônicos'})}]}],'usage':{'total_tokens':123}})
        provider=httpx.Client(transport=httpx.MockTransport(respond))
        with patch('server.ai.httpx.Client',return_value=provider):
            result=self.generate().json()
            cached=self.generate().json()
        self.assertEqual(result['mode'],'ai')
        self.assertEqual(cached['mode'],'ai_cache')
        self.assertEqual(len(calls),1)
        self.assertIn('R$ 19,90',result['message'])
        self.assertNotIn('synthetic-ai-key',json.dumps(result))
        self.login(self.b)
        self.assertEqual(self.client.get('/api/v1/workspaces/'+self.ta+'/ai/settings').status_code,404)
        denied=self.call('/workspaces/'+self.ta+'/ai/generate',{'product':{'name':'Fone Bluetooth','price_cents':1990}})
        self.assertEqual(denied.status_code,404)
        with patch('server.ai.httpx.Client') as untouched:
            self.assertEqual(self.call('/workspaces/'+self.tb+'/ai/generate',{'product':{'name':'Fone Bluetooth','price_cents':1990}}).json()['mode'],'deterministic')
        untouched.assert_not_called()

    def test_429_backoff_then_fallback_and_budget(self):
        self.configure(requests=2)
        calls=[]
        def reject(request):
            calls.append(request)
            return httpx.Response(429,headers={'Retry-After':'0.2'},json={'secret-diagnostic':'synthetic-ai-key'})
        provider=httpx.Client(transport=httpx.MockTransport(reject))
        with patch('server.ai.httpx.Client',return_value=provider),patch('server.ai.time.sleep') as sleep:
            result=self.generate().json()
        self.assertEqual(result['mode'],'deterministic')
        self.assertIn('429',result['reason'])
        self.assertEqual(len(calls),2)
        sleep.assert_called_once()
        with patch('server.ai.httpx.Client',return_value=httpx.Client(transport=httpx.MockTransport(reject))):
            limited=self.generate('Outro Fone Bluetooth').json()
        self.assertEqual(limited['mode'],'deterministic')
        self.assertIn('espera após 429',limited['reason'])
        self.assertEqual(len(calls),2)

    def test_timeout_and_invalid_commercial_output_fallback(self):
        self.configure()
        def timeout(request):raise httpx.ReadTimeout('private diagnostics',request=request)
        with patch('server.ai.httpx.Client',return_value=httpx.Client(transport=httpx.MockTransport(timeout))):
            result=self.generate().json()
        self.assertEqual(result['mode'],'deterministic')
        self.assertNotIn('private diagnostics',str(result))
        for headline in ['Frete grátis por R$ 1','Fone com bateria potente','Cupom dez por cento']:
            with self.subTest(headline=headline),self.assertRaises(ValueError):
                safe_suggestion({'headline':headline,'category':'Eletrônicos','niche':'Eletrônicos'},'Fone Bluetooth')

    def test_gemini_structured_contract_and_model_test(self):
        self.configure('gemini')
        def respond(request):
            if request.method=='GET':return httpx.Response(200,json={'name':'models/gemini-3.5-flash-lite'})
            payload=json.loads(request.content)
            self.assertFalse(payload['store'])
            self.assertEqual(request.headers['x-goog-api-key'],'synthetic-ai-key')
            return httpx.Response(200,json={'status':'completed','steps':[{'type':'model_output','content':[{'type':'text','text':json.dumps({'headline':'Confira o Fone Bluetooth','category':'Eletrônicos','niche':'Eletrônicos'})}]}],'usage':{'total_tokens':80}})
        with patch('server.ai.httpx.Client',return_value=httpx.Client(transport=httpx.MockTransport(respond))):
            self.assertEqual(self.call('/workspaces/'+self.ta+'/ai/test',{}).json()['status'],'model_access_confirmed')
        with patch('server.ai.httpx.Client',return_value=httpx.Client(transport=httpx.MockTransport(respond))):
            result=self.generate().json()
        self.assertEqual(result['mode'],'ai')
        self.assertIn('R$ 19,90',result['message'])
