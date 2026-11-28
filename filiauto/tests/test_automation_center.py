"""Independent group routines with a shared catalogue gate and simulated transport."""
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from zoneinfo import ZoneInfo
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4
from google.cloud import firestore

from server import models, shopee
from server.automations import Automations,queue_coverage
from server.billing import Billing
from server.distribution import Distribution
from server.groups import GroupInput, Groups, OperationInput
from server.private_bot import PrivateBot
from server.operational_logs import record
from server.publication_schedule import local_time,next_publication,open_window
from server.repository import key, now
from server.scout import candidate
from server.scout_niches import terms
from tests.test_definitive import DefinitiveTest as Harness
from tests.test_scout import node


class QueueCoverageTest(TestCase):
    def test_thresholds_use_interval_and_preparation_time(self):
        instant=now()
        destination={'interval_minutes':10,'timezone':'America/Sao_Paulo','operationMode':'automated'}
        snapshot={'price_cents':1990,'url':'https://example.test/offer','photo_asset':'fixture','source':'shopee'}
        jobs=[{'id':str(i),'state':'pending','workflow':'automated','dueAt':instant,'createdAt':instant,
               'expiresAt':instant+timedelta(hours=2),'message':'Mensagem pronta','snapshot':snapshot} for i in range(5)]
        jobs.extend([
            {**jobs[0],'id':'expired','expiresAt':instant},
            {**jobs[0],'id':'no-photo','snapshot':{**snapshot,'photo_asset':None}},
            {**jobs[0],'id':'recovering-photo','blocked':'photo_unavailable'},
            {**jobs[0],'id':'unknown','dispatchAttemptedAt':instant},
        ])
        result=queue_coverage(jobs,destination,instant,instant,None)
        self.assertEqual((result['ready'],result['minutes'],result['minimum_minutes'],result['target_minutes']),(5,50,60,120))
        self.assertEqual(result['next_publication'],instant+timedelta(minutes=10))
        longer=queue_coverage(jobs,{**destination,'interval_minutes':20},None,instant,9000)
        self.assertGreater(longer['minimum_minutes'],120)
        self.assertLessEqual(longer['ready'],5)


class AutomationCenterTest(TestCase):
    setUpClass=classmethod(Harness.setUpClass.__func__)
    setUp=Harness.setUp
    account=Harness.account
    login=Harness.login
    call=Harness.call
    image=Harness.image
    pro=Harness.pro
    product=Harness.product

    def tearDown(self):
        try:
            tenant=self.repo.db.collection('tenants').document(self.ta)
            for row in tenant.collection('automations').where(filter=firestore.FieldFilter('enabled','==',True)).stream():
                batch=self.repo.db.batch()
                batch.update(row.reference,{'enabled':False})
                schedule=self.repo.db.collection('automationSchedules').document(key(self.ta+':'+row.id))
                batch.set(schedule,{'enabled':False},merge=True)
                batch.commit()
        finally:
            Harness.tearDown(self)

    def test_operational_logs_filter_cursors_redaction_and_authorization(self):
        root='/workspaces/'+self.ta+'/operational-logs'
        group,correlation=uuid4().hex,uuid4().hex
        record(self.repo.db,'queued',operation=self.ta,group=group,correlation=correlation,
               token='secret fixture',raw_error='private phone',reason='raw model error',photo=True)
        first=self.call(root+'?group='+group,method='GET')
        self.assertEqual(first.status_code,200,first.text)
        item=first.json()['items'][0]
        self.assertEqual((item['correlation'],item['details']),(correlation,{'photo':True}))
        self.assertNotIn('secret fixture',first.text)
        record(self.repo.db,'rejected',operation=self.ta,group=group,correlation=correlation,reason='read_only')
        response=self.call(root+'?group='+group+'&after='+item['id']+'&level=error&search=recusada',method='GET')
        self.assertEqual([(x['code'],x['details']) for x in response.json()['items']],[('rejected',{'reason':'read_only'})])
        self.assertEqual(self.call('/platform/operational-logs',method='GET').status_code,404)
        self.login(self.b)
        self.assertEqual(self.call(root,method='GET').status_code,404)
        self.assertEqual(self.call('/workspaces/'+self.tb+'/operational-logs?after='+item['id'],method='GET').status_code,404)

    def test_publication_windows_use_local_time_and_active_edits_wake_existing_jobs(self):
        self.pro()
        uid,tid=self.a['localId'],self.ta
        zone=ZoneInfo('America/Sao_Paulo')
        today=now().astimezone(zone)
        def at(hour,minute):
            return today.replace(hour=hour,minute=minute,second=0,microsecond=0)
        def windows(start,end):
            return [{'start':start,'end':end,'weekdays':list(range(7))}]
        for hour,minute,start,end,expected in (
            (8,59,'09:00','21:00',False),(9,0,'09:00','21:00',True),(12,0,'09:00','21:00',True),
            (16,49,'09:00','21:00',True),(20,59,'09:00','21:00',True),(21,0,'09:00','21:00',False),
            (8,0,'08:00','18:00',True),(18,0,'08:00','18:00',False),
            (23,0,'22:00','06:00',True),(3,0,'22:00','06:00',True),(6,0,'22:00','06:00',False),
        ):
            with self.subTest(hour=hour,minute=minute,start=start):
                utc=local_time(at(hour,minute),'UTC')
                self.assertEqual(open_window(windows(start,end),local_time(utc,zone)),expected)
        friday=at(23,0)
        overnight=[{'start':'22:00','end':'06:00','weekdays':[friday.weekday()]}]
        after_midnight=friday+timedelta(hours=4)
        self.assertEqual(next_publication(after_midnight,after_midnight+timedelta(hours=1),overnight,zone,lambda _:True),after_midnight)
        self.assertEqual(next_publication(at(21,0),at(21,0)+timedelta(days=1),windows('09:00','21:00'),zone,lambda _:True),
                         at(9,0)+timedelta(days=1))
        self.assertTrue(open_window([],at(3,0)))
        groups,distribution=Groups(self.operations),Distribution(self.operations)
        tenant=self.repo.db.collection('tenants').document(tid)
        conn=PrivateBot(self.operations).save_connection(uid,tid,models.ChannelConnection(name='Janela de teste'))
        clock=at(16,49)
        with ExitStack() as stack:
            for module in ('groups','distribution','destinations','automations'):
                stack.enter_context(patch('server.'+module+'.now',side_effect=lambda:clock))
            group=groups.save(uid,tid,GroupInput(name='Cozinha',connection_id=conn['id'],external_id='sandbox-offers',
                niche='Cozinha',start='18:00',end='21:00',interval_minutes=10))
            did=group['id']
            group=groups.operate(uid,tid,did,OperationInput(mode='automated',expected_revision=group['revision']))
            aid=key('group-automation:'+did)[:32]
            ref=self.repo.db.collection('automationSchedules').document(key(tid+':'+aid))
            self.assertEqual(ref.get().get('dueAt'),clock)
            jobs=[]
            for index in (1,2):
                offer=self.operations.save_draft(uid,tid,models.Draft(
                    name='Panela de inox '+str(index),niche='Cozinha',price_cents=2990,url=f'https://shopee.com.br/product/1/{index}'))
                jobs.append(distribution.enqueue(uid,tid,models.DistributionRequest(
                    offer_id=offer['id'],destination_id=did,require_review=False),automation_id=aid))
            before=distribution.schedule(uid,tid,did,'automated')
            self.assertEqual(before['status'],'window')
            self.assertEqual(before['slots'][before['next_id']],at(18,0))
            self.assertFalse(distribution.tick(tenant_id=tid,actor=uid))
            self.assertTrue(all(distribution.job(uid,tid,job['id'])['dueAt']==at(18,0) for job in jobs))
            path='/workspaces/'+tid+'/group-automations/'+did
            settings={'niche':'Cozinha','start':'09:00','end':'21:00','interval_minutes':10,'expected_revision':group['revision']}
            edited=self.call(path,settings,'PUT')
            self.assertEqual(edited.status_code,200,edited.text)
            self.assertEqual(ref.get().get('dueAt'),clock)
            after=distribution.schedule(uid,tid,did,'automated')
            self.assertEqual(after['status'],'scheduled')
            self.assertEqual(after['slots'][after['next_id']],clock)
            self.assertTrue(distribution.tick(tenant_id=tid,actor=uid))
            self.assertFalse(distribution.tick(tenant_id=tid,actor=uid))
            pending=distribution.page(uid,tid,destination_id=did,state='pending')['items'][0]
            recent=distribution.schedule(uid,tid,did,'automated')
            self.assertEqual(recent['slots'][pending['id']],at(16,59))
            pending_ref=self.repo.db.collection('distributionJobs').document(pending['id'])
            pending_ref.update({'dueAt':at(16,59),'expiresAt':at(16,58)})
            self.assertEqual(distribution.schedule(uid,tid,did,'automated')['status'],'no_slot')
            pending_ref.update({'expiresAt':at(23,59)})
            pending_ref.update({'dueAt':at(21,0),'blocked':'Fora do horário de funcionamento no fuso America/Sao_Paulo'})
            distribution.repair_publication_waits(tenant_id=tid)
            self.assertEqual(pending_ref.get().get('dueAt'),at(16,59))
            clock=at(16,59)
            self.assertTrue(distribution.tick(tenant_id=tid,actor=uid))
            self.assertEqual(distribution.job(uid,tid,pending['id'])['state'],'simulated')
            settings.update(expected_revision=edited.json()['revision'],start='09:00',end='09:00')
            self.assertEqual(self.call(path,settings,'PUT').status_code,400)
            provider_retry=clock+timedelta(minutes=2)
            ref.update({'phase':'shopee_rate','dueAt':provider_retry})
            all_day=self.call(path,{**settings,'all_day':True},'PUT')
            self.assertEqual(all_day.status_code,200,all_day.text)
            self.assertEqual(tenant.collection('destinations').document(did).get().get('windows'),[])
            self.assertEqual(ref.get().get('dueAt'),provider_retry)
            night=PrivateBot(self.operations).save_connection(uid,tid,models.ChannelConnection(name='Janela noturna'))
            night_group=groups.save(uid,tid,GroupInput(name='Cozinha noturna',connection_id=night['id'],
                external_id='sandbox-offers',niche='Cozinha',start='22:00',end='06:00',interval_minutes=30))
            night_group=groups.operate(uid,tid,night_group['id'],OperationInput(mode='automated',expected_revision=night_group['revision']))
            night_id=night_group['id']
            night_aid=key('group-automation:'+night_id)[:32]
            night_jobs=[]
            for index in (3,4):
                offer=self.operations.save_draft(uid,tid,models.Draft(
                    name='Panela de inox '+str(index),niche='Cozinha',price_cents=2990,url=f'https://shopee.com.br/product/1/{index}'))
                night_jobs.append(distribution.enqueue(uid,tid,models.DistributionRequest(
                    offer_id=offer['id'],destination_id=night_id,require_review=False),automation_id=night_aid))
            self.assertFalse(distribution.tick(tenant_id=tid,actor=uid))
            clock=at(23,45)
            self.assertTrue(distribution.tick(tenant_id=tid,actor=uid))
            self.assertFalse(distribution.tick(tenant_id=tid,actor=uid))
            clock+=timedelta(minutes=29)
            self.assertFalse(distribution.tick(tenant_id=tid,actor=uid))
            clock+=timedelta(minutes=1)
            self.assertTrue(distribution.tick(tenant_id=tid,actor=uid))
            self.assertTrue(all(distribution.job(uid,tid,job['id'])['state']=='simulated' for job in night_jobs))

    def test_empty_queue_search_resumes_past_five_pages_and_publishes(self):
        self.assert_progressive_automation(styled=False)

    def test_styles_are_applied_to_new_automatic_offers_without_niche_ai(self):
        self.assert_progressive_automation(styled=True)

    def assert_progressive_automation(self,*,styled):
        self.pro()
        uid,tid=self.a['localId'],self.ta
        tenant=self.repo.db.collection('tenants').document(tid)
        self.operations.save_integration(uid,tid,models.Integration(provider='shopee',app_id='fixture',secret='simulated-only'))
        connection=PrivateBot(self.operations).save_connection(uid,tid,models.ChannelConnection(name='Simulador'))
        groups=Groups(self.operations)
        group=groups.save(uid,tid,GroupInput(name='Cozinha',connection_id=connection['id'],external_id='sandbox-offers',
            niche='Cozinha',start='00:00',end='00:00',all_day=True,interval_minutes=10))
        did=group['id']
        groups.operate(uid,tid,did,OperationInput(mode='automated',expected_revision=group['revision']))
        aid=key('group-automation:'+did)[:32]
        schedule=self.repo.db.collection('automationSchedules').document(key(tid+':'+aid))
        queue=Distribution(self.operations)
        clock=now()+timedelta(seconds=2)
        pages=[]
        item=node(606,productName='Panela de inox com tampa para cozinha panela resistente')
        ai=tenant.collection('settings').document('offerAdvisor')
        if styled:
            response=self.call('/workspaces/'+tid+'/message-styles',{'style':'spontaneous','revision':0},'PUT')
            self.assertEqual(response.status_code,200,response.text)
        ai.set({'revision':uuid4().hex,'uses':{'messages':True,'selection':False,'automatic_messages':not styled},
                'config':{'provider':'groq','model':'fixture','allow_paid':True,
                          'input_price_million':1,'output_price_million':1},
                'encrypted':self.repo.vault.encrypt(tid+':offerAdvisor','fixture'),'budget_usd':1})
        asset=self.operations.upload(uid,tid,self.image())
        supplier_retry=clock+timedelta(seconds=31)
        limited=False

        def search(term,page,_credentials):
            nonlocal limited
            pages.append((term,page))
            if page==4 and not limited:
                limited=True
                raise shopee.RequestWait('shopee_rate',supplier_retry)
            return {'nodes':[item] if page==6 else [node(page,productName='Camiseta masculina')],'has_next':page<6}

        def lookup(_uid,_tid,url,**_):
            self.assertEqual(url,item['offerLink'])
            snapshot={**candidate(item),'source':'shopee','photo_asset':asset,'verifiedAt':clock}
            sid=uuid4().hex
            tenant.collection('productSnapshots').document(sid).set(snapshot)
            return {**snapshot,'verification_id':sid}

        with ExitStack() as stack:
            for module in ('automations','scout','shopee_gate','distribution','destinations'):
                stack.enter_context(patch('server.'+module+'.now',side_effect=lambda:clock))
            stack.enter_context(patch('server.shopee.search',side_effect=search))
            stack.enter_context(patch.object(self.operations,'lookup',side_effect=lookup))
            result={'headline':'Panela de inox com tampa',
                    **({'detail':'para cozinha'} if styled else {'category':'Casa','niche':'Casa'})}
            provider=stack.enter_context(patch('server.selection_ai.provider_result',return_value=(result,[100,35])))
            self.assertTrue(Automations(self.operations).tick(tenant_id=tid))
            state=schedule.get().to_dict()
            self.assertEqual(state['phase'],'searching')
            self.assertEqual(state['scan']['page'],4)
            self.assertEqual(state['dueAt'],clock+timedelta(seconds=2))
            clock=state['dueAt']
            self.assertTrue(Automations(self.operations).tick(tenant_id=tid))
            state=schedule.get().to_dict()
            self.assertEqual(state['phase'],'shopee_rate')
            self.assertEqual(state['dueAt'],supplier_retry)
            self.assertFalse(Automations(self.operations).tick(tenant_id=tid))
            clock=state['dueAt']
            self.assertTrue(Automations(self.operations).tick(tenant_id=tid))
            self.assertEqual([page for _,page in pages],[1,2,3,4,4,5,6])
            self.assertEqual(len({term for term,_ in pages}),1)
            root='/workspaces/'+tid
            activity=self.call(root+'/groups/'+did+'/activity',method='GET').json()
            self.assertEqual((activity['eligible'],activity['prepared'],activity['last']['queued']),(1,1,1))
            prediction=self.call(root+'/distribution/schedule?destination_id='+did+'&workflow=automated',method='GET').json()
            self.assertIsNotNone(prediction['next_id'])
            self.assertIn(prediction['next_id'],prediction['slots'])
            self.assertTrue(queue.tick(tenant_id=tid,actor=uid))
            sent=queue.page(uid,tid,destination_id=did,workflow='automated',state='simulated')['items']
            self.assertEqual(len(sent),1)
            self.assertEqual(sent[0]['snapshot']['url'],item['offerLink'])
            self.assertEqual(sent[0]['snapshot']['name'],item['productName'])
            self.assertEqual(sent[0]['snapshot']['messageProductName'],'Panela de inox com tampa')
            self.assertEqual(sent[0]['snapshot']['photo_asset'],asset)
            self.assertIn('Panela de inox com tampa',sent[0]['message'])
            self.assertNotIn(item['productName'],sent[0]['message'])
            self.assertIn(item['offerLink'],sent[0]['message'])
            if styled:
                self.assertIn('E o preço?',sent[0]['message'])
                self.assertIn('para cozinha',sent[0]['message'])
                self.assertIn('Publicidade.',sent[0]['message'])
            provider.assert_called_once()
            events=self.call(root+'/operational-logs?group='+did,method='GET').json()['items']
            advice=next(event for event in events if event['code']=='message_ai')
            self.assertEqual(advice['job'],sent[0]['id'])
            self.assertEqual(advice['details']['reason'],'ai_completed')
            self.assertEqual(advice['details']['provider'],'groq')
            self.assertEqual(advice['details']['input_tokens'],100)
            self.assertEqual(advice['details']['output_tokens'],35)
            chain={event['code']:event for event in events if event.get('correlation')==sent[0]['correlation']}
            self.assertEqual(chain['candidate_prepared']['offer'],sent[0]['offerId'])
            self.assertEqual(chain['scout_finished']['details']['prepared'],1)
            self.assertTrue(chain['candidate_prepared']['details']['photo'])
            self.assertIn('simulated',chain)
            self.assertNotIn('sent',chain)
            self.assertNotIn(item['offerLink'],str(chain))
            self.login(self.b)
            self.assertEqual(self.call(root+'/groups/'+did+'/activity',method='GET').status_code,404)

    def test_six_schedules_three_cycles_and_scoped_queue_removal(self):
        self.pro()
        uid,tid=self.a['localId'],self.ta
        tenant=self.repo.db.collection('tenants').document(tid)
        tenant.update({'limits.channel_connections':6})
        root='/workspaces/'+tid
        self.operations.save_integration(uid,tid,models.Integration(provider='shopee',app_id='fixture',secret='simulated-only'))
        specs=[('Cozinha',3,'Panela de inox'),('Tecnologia',5,'Teclado mecânico'),
               ('Moda',7,'Blusa de algodão'),('Beleza',9,'Paleta de sombras'),('Pets',11,'Comedouro de cachorro'),
               ('Variedades',13,None)]
        groups=Groups(self.operations)
        scheduler=Automations(self.operations)
        queue=Distribution(self.operations)
        destinations=[]
        for niche,interval,_ in specs:
            connection=PrivateBot(self.operations).save_connection(uid,tid,models.ChannelConnection(name='Simulador '+niche))
            group=groups.save(uid,tid,GroupInput(name=niche,connection_id=connection['id'],external_id='sandbox-offers',
                niche=niche,interval_minutes=interval,start='00:00',end='23:59'))
            response=groups.operate(uid,tid,group['id'],OperationInput(mode='automated',expected_revision=group['revision']))
            destinations.append(response)
        def agenda(group):
            aid=key('group-automation:'+group['id'])[:32]
            return self.repo.db.collection('automationSchedules').document(key(tid+':'+aid))
        agenda(destinations[4]).delete()
        scheduler.restore_missing_group_schedules(tenant_id=tid)
        self.assertTrue(agenda(destinations[4]).get().get('enabled'))
        feeds={}
        products=[
            ('Panela de inox','Frigideira','Kit talheres','Potes herméticos','Air fryer','Liquidificador','Chaleira elétrica','Organizador de cozinha','Escorredor'),
            ('Teclado mecânico','Mouse','Fone de ouvido','Smartphone','Monitor gamer','Carregador','Notebook','Smartwatch','Console'),
            ('Blusa de algodão','Camiseta','Vestido','Calça jeans','Tênis','Sandália','Bermuda','Saia','Jaqueta'),
            ('Paleta de sombras','Protetor solar','Shampoo','Batom','Base facial','Creme facial','Condicionador','Secador de cabelo','Perfume'),
            ('Comedouro de cachorro','Bebedouro gato','Coleira pet','Cama pet','Brinquedo pet','Tapete higiênico','Areia sanitária','Arranhador','Ração'),
        ]
        for index,(niche,_,title) in enumerate(specs):
            if title is None:continue
            for term in terms(niche,[niche]):
                feeds[term]=[node(100*index+j,productName=f'{product} modelo {j}') for j,product in enumerate(products[index],1)]
        by_url={item['offerLink']:item for feed in feeds.values() for item in feed}
        clock=now()+timedelta(seconds=2)
        phase=0
        def search(term,*_):
            items=feeds.get(term,[])
            return {'nodes':items[:3+3*phase],'has_next':False}
        asset=self.operations.upload(uid,tid,self.image())
        def lookup(_uid,_tid,url,**_):
            item={**candidate(by_url[url]),'source':'shopee','photo_asset':asset,'verifiedAt':clock}
            sid=uuid4().hex
            tenant.collection('productSnapshots').document(sid).set(item)
            return {**item,'verification_id':sid}
        def items(index,state=''):
            return queue.page(uid,tid,destination_id=destinations[index]['id'],workflow='automated',state=state)['items']
        def remove(index,ids,workflow='automated'):
            did=destinations[index]['id']
            return self.call(root+'/distribution/removal/'+did+'?workflow='+workflow,{'job_ids':ids})
        def flush(expected):
            before=sum(len(items(index,'simulated')) for index in range(len(specs)))
            for _ in range(30):
                if not queue.tick(tenant_id=tid,actor=uid):break
            else:self.fail('A fila não descansou após os envios e as revalidações de preço.')
            after=sum(len(items(index,'simulated')) for index in range(len(specs)))
            self.assertEqual(after-before,expected)
        with ExitStack() as stack:
            for module in ('automations','scout','distribution','destinations'):
                stack.enter_context(patch('server.'+module+'.now',side_effect=lambda:clock))
            provider=stack.enter_context(patch('server.shopee.search',side_effect=search))
            stack.enter_context(patch.object(self.operations,'lookup',side_effect=lookup))
            first=scheduler.due(tenant_id=tid)
            second=scheduler.due(tenant_id=tid,exclude={first.id})
            self.assertNotEqual(first.id,second.id)
            with ThreadPoolExecutor(2) as pool:
                futures=[pool.submit(scheduler.tick,row=row) for row in (first,second)]
                self.assertTrue(all(future.result() for future in futures))
            for _ in range(4):self.assertTrue(scheduler.tick(tenant_id=tid))
            self.assertGreaterEqual(provider.call_count,5)
            for index,(niche,interval,title) in enumerate(specs):
                pending=items(index,'pending')
                self.assertEqual(len(pending),3)
                self.assertTrue(all(j['snapshot']['niche']==niche and (not title or any(
                    j['snapshot']['name'].startswith(product+' modelo') for product in products[index])) for j in pending))
                slots=sorted(queue.schedule(uid,tid,destinations[index]['id'],'automated')['slots'].values())
                self.assertEqual((slots[1]-slots[0]).total_seconds(),interval*60)
            flush(6)
            removed_urls=set()
            for index,expected in ((0,1),(1,2),(2,2)):
                pending=items(index,'pending')
                selected=pending[:expected]
                ids=[job['id'] for job in selected]
                response=remove(index,ids)
                self.assertEqual(response.status_code,200,response.text)
                self.assertCountEqual(response.json()['removed'],ids)
                self.assertEqual(len(items(index,'pending')),2-expected)
                if index==0:
                    removed_urls={j['snapshot']['url'] for j in selected}
                    own=tenant.collection('destinations').document(destinations[0]['id'])
                    other=tenant.collection('destinations').document(destinations[1]['id'])
                    self.assertTrue(queue.dismissed(own,selected[0]['snapshot'],clock))
                    self.assertFalse(queue.dismissed(other,selected[0]['snapshot'],clock))
            self.assertEqual(remove(0,[items(0,'simulated')[0]['id']]).json()['removed'],[])
            self.assertEqual(remove(0,[items(1,'simulated')[0]['id']]).status_code,404)
            self.login(self.b)
            self.assertEqual(remove(0,[items(0,'pending')[0]['id']]).status_code,404)
            self.login(self.a)
            groups.operate(uid,tid,destinations[4]['id'],OperationInput(mode='stopped',expected_revision=destinations[4]['revision']))
            scheduler.restore_missing_group_schedules(tenant_id=tid)
            self.assertFalse(agenda(destinations[4]).get().get('enabled'))
            for phase in (1,2):
                clock+=timedelta(minutes=16)
                calls=provider.call_count
                for _ in range(5):self.assertTrue(scheduler.tick(tenant_id=tid))
                self.assertGreater(provider.call_count,calls)
                self.assertTrue(all(items(index,'pending') for index in range(4)))
                if phase==1:
                    self.assertFalse(removed_urls & {j['snapshot']['url'] for j in items(0,'pending')})
                flush(5)
            published=[[j['snapshot']['url'] for j in items(index,'simulated')] for index in range(len(specs))]
            self.assertEqual([len(urls) for urls in published],[3,3,3,3,1,3])
            self.assertTrue(all(len(urls)==len(set(urls)) for urls in published))

    def test_manual_batch_removes_only_selected_pending_and_reports_running(self):
        self.pro()
        uid,tid=self.a['localId'],self.ta
        connection=PrivateBot(self.operations).save_connection(uid,tid,models.ChannelConnection(name='Simulador manual'))
        group=Groups(self.operations).save(uid,tid,GroupInput(name='Manual',connection_id=connection['id'],
            external_id='sandbox-offers',niche='Variedades'))
        queue=Distribution(self.operations)
        result=[]
        for index in range(3):
            draft=self.operations.save_draft(uid,tid,models.Draft(name=f'Produto {index}',price_cents=1000,
                url=f'https://shopee.com.br/product/1/{10+index}'))
            result.append(queue.enqueue(uid,tid,models.DistributionRequest(offer_id=draft['id'],destination_id=group['id'],stage_only=True)))
        root='/workspaces/'+tid+'/distribution/removal/'+group['id']+'?workflow=manual'
        first,second,third=(job['id'] for job in result)
        self.assertEqual(len(self.call(root,method='GET').json()['items']),3)
        self.repo.db.collection('distributionJobs').document(second).update({'state':'running','leaseUntil':now()+timedelta(minutes=2)})
        response=self.call(root,{'job_ids':[first,second]})
        self.assertEqual(response.json(),{'removed':[first],'in_progress':[second],'unavailable':[]})
        self.assertTrue(queue.job(uid,tid,first)['removedFromQueue'])
        self.assertEqual(queue.job(uid,tid,third)['state'],'review')
        self.repo.db.collection('distributionJobs').document(second).update({'leaseUntil':now()-timedelta(seconds=1)})
        self.repo.db.collection('distributionJobs').document(third).update({'state':'pending','dueAt':now()})
        queue.tick(tenant_id=tid,actor=uid)
        self.assertEqual(queue.job(uid,tid,second)['state'],'unknown')

    def test_three_groups_work_independently_and_expired_trial_preserves_state(self):
        self.pro()
        uid,tid=self.a['localId'],self.ta
        tenant=self.repo.db.collection('tenants').document(tid)
        root='/workspaces/'+tid
        self.operations.save_integration(uid,tid,models.Integration(provider='shopee',app_id='fixture',secret='simulated-only'))
        specs=[('Cozinha',5,'sales','frigideira','Panela de pressão'),
               ('Tecnologia',15,'commission','teclado','Teclado mecânico'),
               ('Moda',10,'relevance','blusa feminina','Blusa feminina de algodão')]
        groups=[]
        prefs={}
        for niche,interval,order,_,_ in specs:
            conn=PrivateBot(self.operations).save_connection(uid,tid,models.ChannelConnection(name='Simulador '+niche))
            group=Groups(self.operations).save(uid,tid,GroupInput(name=niche,connection_id=conn['id'],external_id='sandbox-offers',niche=niche))
            path=root+'/group-automations/'+group['id']
            payload={'niche':niche,'interval_minutes':interval,'order':order,'start':'00:00','end':'23:59',
                     'expected_revision':group['revision'],'template':'Oferta de '+niche+': {nome}\n{link}'}
            response=self.call(path,payload)
            self.assertEqual(response.status_code,200,response.text)
            groups.append(response.json())
            prefs[group['id']]=payload
            duplicate=self.call(path,{**payload,'expected_revision':response.json()['revision']})
            self.assertEqual(duplicate.status_code,400)
        path=root+'/group-automations'
        configured=self.call(path,method='GET').json()['items']
        self.assertEqual(len(configured),3)
        self.assertTrue(all(row['registered'] and row['mode']=='stopped' for row in configured))
        self.login(self.b)
        self.assertEqual(self.call(path,method='GET').status_code,404)
        self.login(self.a)
        for group in groups:
            response=self.call(root+'/groups/'+group['id']+'/operation',{'mode':'automated','expected_revision':group['revision']},'PUT')
            self.assertEqual(response.status_code,200,response.text)
            group.update(response.json())
        feeds={search:[node(index*10+j,productName=name+' '+str(j)) for j in (1,2)]
               for index,(_,_,_,search,name) in enumerate(specs,1)}
        asset=self.operations.upload(uid,tid,self.image())
        def lookup(_uid,_tid,url,**_):
            raw=next(item for feed in feeds.values() for item in feed if item['offerLink']==url)
            item={**candidate(raw),'source':'shopee','photo_asset':asset,'verifiedAt':now()}
            sid=uuid4().hex
            tenant.collection('productSnapshots').document(sid).set(item)
            return {**item,'verification_id':sid}
        automations=Automations(self.operations)
        distribution=Distribution(self.operations)
        def catalogue(term,*_):
            if term=='panela cozinha':raise shopee.CatalogueError('graphql',10000)
            return {'nodes':feeds.get(term,[]),'has_next':False}
        with (
            patch('server.shopee.search',side_effect=catalogue) as provider,
            patch.object(self.operations,'lookup',side_effect=lookup),
        ):
            for _ in groups:self.assertTrue(automations.tick(tenant_id=tid))
            self.assertTrue(3<=provider.call_count<=9)
        kitchen=groups[0]['id']
        kitchen_schedule=self.repo.db.collection('automationSchedules').document(key(tid+':'+key('group-automation:'+kitchen)[:32]))
        kitchen_run=kitchen_schedule.get().get('lastResult')
        self.assertEqual(kitchen_run['catalogue_error'],{'kind':'graphql','code':10000})
        self.assertEqual((kitchen_run['eligible'],kitchen_run['queued']),(2,2))
        before=distribution.page(uid,tid,destination_id=kitchen,workflow='automated',upcoming=True)['items']
        changed=self.call(path+'/'+kitchen,{**prefs[kitchen],'expected_revision':groups[0]['revision'],'minimum_cents':1},'PUT')
        self.assertEqual(changed.status_code,200,changed.text)
        groups[0].update(changed.json())
        latest=tenant.collection('destinations').document(kitchen).get().to_dict()
        self.assertTrue(all(not distribution.destination_matches(job,latest) for job in before))
        self.assertTrue(all(distribution.may_rebind_automatic(job,latest) for job in before))
        shuffle=root+'/distribution/automated/'+kitchen+'/shuffle'
        response=self.call(shuffle,{})
        self.assertEqual((response.status_code,response.json().get('reordered')),(200,2))
        after=distribution.page(uid,tid,destination_id=kitchen,workflow='automated',upcoming=True)['items']
        self.assertEqual([job['id'] for job in after],list(reversed([job['id'] for job in before])))
        self.assertEqual({job['id']:(job['dueAt'],job['calendarAt'],job['fence']) for job in before},
                         {job['id']:(job['dueAt'],job['calendarAt'],job['fence']) for job in after})
        self.assertEqual(distribution.schedule(uid,tid,kitchen,'automated')['next_id'],after[0]['id'])
        self.login(self.b)
        self.assertEqual(self.call(shuffle,{}).status_code,404)
        self.login(self.a)
        pick=after[1]['id']
        expedited=self.call(root+'/distribution/'+pick+'/expedite',{})
        self.assertEqual(expedited.status_code,200,expedited.text)
        self.assertEqual(self.call(root+'/distribution/'+after[0]['id']+'/expedite',{}).status_code,400)
        self.assertEqual(distribution.schedule(uid,tid,kitchen,'automated')['next_id'],pick)
        for group,(niche,interval,*_) in zip(groups,specs):
            jobs=distribution.page(uid,tid,destination_id=group['id'],workflow='automated')['items']
            self.assertEqual(len(jobs),2)
            self.assertTrue(all(job['state']=='pending' and job['snapshot']['niche']==niche and niche in job['message'] for job in jobs))
            schedule=distribution.schedule(uid,tid,group['id'],'automated')
            slots=sorted(schedule['slots'].values())
            self.assertEqual((slots[1]-slots[0]).total_seconds(),interval*60)
        for _ in groups:self.assertTrue(distribution.tick(tenant_id=tid,actor=uid))
        self.assertFalse(distribution.tick(tenant_id=tid,actor=uid))
        self.assertEqual(distribution.job(uid,tid,pick)['state'],'simulated')
        self.assertEqual(distribution.job(uid,tid,after[0]['id'])['state'],'pending')
        visible=self.call(root+'/operational-logs?group='+kitchen,method='GET').json()['items']
        trace=[event for event in visible if event.get('job')==pick]
        self.assertEqual({event['code'] for event in trace},{'queued','expedited','reserved','simulated','message_ai'})
        self.assertEqual(next(event['details']['reason'] for event in trace if event['code']=='message_ai'),'ai_native')
        self.assertEqual(len({event['correlation'] for event in trace}),1)
        stopped=self.call(root+'/groups/'+groups[0]['id']+'/operation',{'mode':'stopped','expected_revision':groups[0]['revision']},'PUT').json()
        edit=self.call(path+'/'+groups[0]['id'],{**prefs[groups[0]['id']],'expected_revision':stopped['revision'],'interval_minutes':30},'PUT')
        self.assertEqual(edit.status_code,200,edit.text)
        rows={row['id']:row for row in self.call(path,method='GET').json()['items']}
        self.assertEqual([rows[g['id']]['mode'] for g in groups],['stopped','automated','automated'])
        self.assertEqual([rows[g['id']]['settings']['interval_minutes'] for g in groups],[30,15,10])
        self.assertTrue(all(rows[g['id']]['simulated']==1 for g in groups))
        clock=now()+timedelta(minutes=10,seconds=5)
        with patch('server.distribution.now',return_value=clock),patch('server.destinations.now',return_value=clock):
            self.assertTrue(distribution.tick(tenant_id=tid,actor=uid))
            self.assertFalse(distribution.tick(tenant_id=tid,actor=uid))
        summary=self.call(root+'/overview',method='GET').json()
        self.assertEqual((summary['enabled_automations'],summary['paused_automations']),(2,1))
        self.assertEqual(len(distribution.page(uid,tid,destination_id=groups[2]['id'],state='simulated')['items']),2)
        Billing(self.repo).subscription(tid).update({'trial_end':now()-timedelta(seconds=1)})
        self.assertEqual(self.call(path,method='GET').status_code,404)
        overview=self.call(root+'/overview',method='GET').json()
        self.assertEqual((overview['enabled_automations'],overview['paused_automations']),(0,3))
        clock=now()+timedelta(minutes=16)
        with patch('server.distribution.now',return_value=clock):
            self.assertFalse(distribution.tick(tenant_id=tid,actor=uid))
        tech=distribution.page(uid,tid,destination_id=groups[1]['id'],workflow='automated')['items']
        self.assertEqual(sorted(job['state'] for job in tech),['pending','simulated'])
        for group in groups[1:]:
            aid=key('group-automation:'+group['id'])[:32]
            self.repo.db.collection('automationSchedules').document(key(tid+':'+aid)).update({'dueAt':now()})
        for _ in groups[1:]:self.assertTrue(automations.tick(tenant_id=tid))
        for group in groups:
            self.assertEqual(tenant.collection('destinations').document(group['id']).get().to_dict()['operationMode'],'stopped')
            self.assertEqual(len(distribution.page(uid,tid,destination_id=group['id'])['items']),2)

    def test_quota_and_removal_keep_group_and_hide_only_the_routine(self):
        self.pro()
        uid,tid=self.a['localId'],self.ta
        tenant=self.repo.db.collection('tenants').document(tid)
        tenant.update({'limits.automations':1})
        root='/workspaces/'+tid
        group_service=Groups(self.operations)
        groups=[]
        for n in range(2):
            conn=PrivateBot(self.operations).save_connection(uid,tid,models.ChannelConnection(name=f'Simulador {n}'))
            groups.append(group_service.save(uid,tid,GroupInput(name=f'Cozinha {n}',connection_id=conn['id'],external_id='sandbox-offers',niche='Cozinha')))
        path=root+'/group-automations/'
        data={'niche':'Cozinha','interval_minutes':5,'start':'08:00','end':'22:00'}
        first=self.call(path+groups[0]['id'],{**data,'expected_revision':groups[0]['revision']})
        self.assertEqual(first.status_code,200,first.text)
        second=self.call(path+groups[1]['id'],{**data,'expected_revision':groups[1]['revision']})
        self.assertEqual(second.status_code,400,second.text)
        removed=self.call(path+groups[0]['id']+'/remove',{'expected_revision':first.json()['revision']})
        self.assertEqual(removed.status_code,200,removed.text)
        self.assertEqual(tenant.collection('destinations').document(groups[0]['id']).get().to_dict()['status'],'active')
        self.assertEqual(self.call(path+groups[1]['id'],{**data,'expected_revision':groups[1]['revision']}).status_code,200)
