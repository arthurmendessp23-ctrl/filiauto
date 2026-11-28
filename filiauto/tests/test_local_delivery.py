"""Canonical queue + mocked transport. No external WhatsApp messages."""
from unittest.mock import Mock,patch
from datetime import timedelta
import unittest
from tests import test_web_whatsapp as web_harness
from server import models
from server.groups import Groups, GroupInput
from server.distribution import Distribution
from server.local_delivery import DispatchRejected, GROUP_PERMISSION_PROBE_VERSION, prepare, authorize
from server.repository import AccessDenied, now


class LocalDeliveryTest(unittest.TestCase):
    setUpClass=classmethod(web_harness.WebWhatsAppTest.setUpClass.__func__)
    setUp=web_harness.WebWhatsAppTest.setUp
    account=web_harness.WebWhatsAppTest.account;login=web_harness.WebWhatsAppTest.login;call=web_harness.WebWhatsAppTest.call;image=web_harness.WebWhatsAppTest.image
    service=web_harness.WebWhatsAppTest.service;connect=web_harness.WebWhatsAppTest.connect;event=web_harness.WebWhatsAppTest.event

    def tearDown(self):
        from google.cloud import firestore
        for row in self.repo.db.collection('automationSchedules').where(filter=firestore.FieldFilter('tenantId','==',self.ta)).stream():row.reference.update({'enabled':False})
        web_harness.WebWhatsAppTest.tearDown(self)

    def fixture(self, enabled=True):
        uid=self.a['localId'];connection=self.connect()
        self.event(connection,state='connected',number='+5500000000000',groups=[{'id':'123456789@g.us','name':'Fixture'}])
        group=Groups(self.operations).save(uid,self.ta,GroupInput(connection_id=connection['id'],external_id='123456789@g.us',name='Fixture',niche='Casa',local_sending=enabled,consent=enabled,start='00:00',end='23:59',interval_minutes=1))
        oid=self.operations.save_draft(uid,self.ta,models.Draft(name='Produto fixture',price_cents=1990,url='https://shopee.com.br/product/1/2',niche='Casa'))['id']
        return uid,connection,group,oid

    def queue(self,group,oid,transport):
        distribution=Distribution(self.operations,transport=transport)
        job=distribution.enqueue(self.a['localId'],self.ta,models.DistributionRequest(offer_id=oid,destination_id=group['id'],require_review=False))
        distribution.set_control(self.a['localId'],self.ta,False)
        return distribution,job

    def test_opt_in_and_tenant_bound_connection(self):
        uid,conn,group,oid=self.fixture(False)
        with self.assertRaises(ValueError):self.queue(group,oid,Mock())
        destination=self.repo.db.collection('tenants').document(self.ta).collection('destinations').document(group['id']).get().to_dict()
        destination['groupConfig'].update(local_sending=True,consent=True)
        with self.assertRaises(AccessDenied):authorize(self.operations,self.b['localId'],self.tb,destination)
        self.service().ref(uid,self.ta,conn['id']).update({'observedAt':now()-timedelta(minutes=2)})
        with self.assertRaises(ValueError):authorize(self.operations,uid,self.ta,destination)

    def test_manual_batch_preparation_is_durable_and_pause_does_not_publish(self):
        from server.groups import OperationInput
        uid,connection,group,_=self.fixture()
        did=group['id']
        groups=Groups(self.operations)
        transport=Mock(return_value={'id':'fixture','state':'sent','transport_accepted':True,'real_delivery':False})
        dist=Distribution(self.operations,transport=transport)
        for index in range(10):
            offer=self.operations.save_draft(uid,self.ta,models.Draft(
                name='Oferta do lote '+str(index),price_cents=1990,
                url='https://shopee.com.br/product/1/'+str(index+10),niche='Casa'))
            dist.enqueue(uid,self.ta,models.DistributionRequest(
                offer_id=offer['id'],destination_id=did,require_review=True,stage_only=True))
            if index==0:
                self.repo.db.collection('tenants').document(self.ta).collection('offers').document(offer['id']).delete()
        request=OperationInput(mode='manual',expected_revision=group['revision'],request_key='e'*32)
        began=groups.operate(uid,self.ta,did,request,deferred=True)
        self.assertTrue(began['preparing'])
        self.assertTrue(groups.operate(uid,self.ta,did,request,deferred=True)['preparing'])
        self.assertEqual(dist.schedule(uid,self.ta,did,'manual')['status'],'preparing')
        # Connection passes the initial check and drops inside the release stage.
        command=self.repo.db.collection('tenants').document(self.ta).collection('queueCommands').document(request.request_key)
        with patch('server.distribution.allowed',side_effect=[True,False]):
            self.assertTrue(dist.tick_group_release(tenant_id=self.ta))
        self.assertLessEqual(command.get().to_dict()['offset'],1)  # Only the removed offer may be skipped.
        self.assertEqual(command.get().to_dict()['releasedCount'],0)
        self.assertGreater(command.get().to_dict()['workAt'],now())
        command.update({'workAt':now()-timedelta(seconds=1)})
        self.assertTrue(dist.tick_group_release(tenant_id=self.ta))
        dist.tick(tenant_id=self.ta,actor=uid)
        transport.assert_not_called()
        stopped=groups.operate(uid,self.ta,did,OperationInput(mode='stopped',expected_revision=began['revision']),deferred=True)
        self.assertTrue(dist.tick_group_release(tenant_id=self.ta))
        self.assertEqual(dist.schedule(uid,self.ta,did,'manual')['status'],'paused')
        transport.assert_not_called()
        self.event(connection,state='connected',number='+5500000000000',groups=[{'id':'123456789@g.us','name':'Fixture'}])
        resumed=OperationInput(mode='manual',expected_revision=stopped['revision'],request_key='f'*32)
        groups.operate(uid,self.ta,did,resumed,deferred=True)
        self.assertTrue(dist.tick_group_release(tenant_id=self.ta))
        dist=Distribution(self.operations,transport=transport)
        self.assertTrue(dist.tick_group_release(tenant_id=self.ta))
        slots=dist.schedule(uid,self.ta,did,'manual')['slots']
        self.assertEqual(len(slots),9)
        first=next(iter(slots))
        self.assertEqual(dist.expedite(uid,self.ta,first)['state'],'pending')
        dist.tick(tenant_id=self.ta,actor=uid)
        self.assertEqual(dist.job(uid,self.ta,first)['state'],'sent')
        transport.assert_called_once()

    def test_group_queue_mode_promotes_only_explicitly_staged_jobs(self):
        from server.automations import Automations
        from server.repository import key
        uid, _, group, oid = self.fixture()
        queue = Distribution(self.operations)
        self.operations.save_draft(uid,self.ta,models.Draft(name='Oferta sem grupo',price_cents=2990,niche='Casa'))
        request = models.DistributionRequest(offer_id=oid,destination_id=group['id'],stage_only=True)
        task = queue.enqueue(uid,self.ta,request)
        config = GroupInput(**{**group['groupConfig'],'offer_mode':'queue','prepared':True,'expected_revision':group['revision']})
        Groups(self.operations).save(uid,self.ta,config,group['id'])
        aid = key('group-prepared:'+group['id'])[:32]
        result = Automations(self.operations).run(uid,self.ta,aid)
        self.assertEqual(result['queued'],1)
        updated=queue.job(uid,self.ta,task['id'])
        self.assertEqual(updated['state'],'pending')
        self.assertEqual(updated['automationId'],aid)
        self.assertEqual(len(queue.page(uid,self.ta,destination_id=group['id'])['items']),1)

    def test_managed_operation_switch_is_exclusive_and_keeps_both_queues(self):
        from server.groups import OperationInput
        from server.group_operation import permits,visible_mode
        from server.repository import key
        uid, _, group, _ = self.fixture()
        groups=Groups(self.operations)
        desired={**group['groupConfig'],'offer_mode':'separate','automation_configured':True,'manual_count':1,'expected_revision':group['revision']}
        initial=groups.save(uid,self.ta,GroupInput(**desired),group['id'])
        queue=Distribution(self.operations)
        did=group['id']
        manual_offer=self.operations.save_draft(uid,self.ta,models.Draft(name='Manual',price_cents=1000),origin='manual_link')['id']
        request=models.DistributionRequest(offer_id=manual_offer,destination_id=did,stage_only=True)
        manual_job=queue.enqueue(uid,self.ta,request)
        key_one='1'*32
        manual=groups.operate(uid,self.ta,did,OperationInput(mode='manual',expected_revision=initial['revision'],request_key=key_one))
        self.assertEqual(visible_mode(self.repo.db,self.ta,did,queue.dest.get(uid,self.ta,did)),'manual')
        with self.assertRaises(ValueError):
            groups.operate(uid,self.ta,did,OperationInput(mode='automated',expected_revision=manual['revision']))
        with self.assertRaises(ValueError):
            groups.operate(uid,self.ta,did,OperationInput(mode='automated',expected_revision=initial['revision'],replace=True))
        job_ref=self.repo.db.collection('distributionJobs').document(manual_job['id'])
        job_ref.update({'state':'running','leaseUntil':now()+timedelta(minutes=1)})
        with self.assertRaisesRegex(ValueError,'Aguarde o envio'):
            groups.operate(uid,self.ta,did,OperationInput(mode='automated',expected_revision=manual['revision'],replace=True))
        job_ref.update({'state':'pending'})
        automatic=groups.operate(uid,self.ta,did,OperationInput(mode='automated',expected_revision=manual['revision'],replace=True))
        self.assertTrue(automatic['groupConfig']['enabled'])
        self.assertFalse(automatic['groupConfig']['prepared'])
        self.assertFalse(permits(queue.dest.get(uid,self.ta,did),queue.job(uid,self.ta,manual_job['id'])))
        auto_offer=self.operations.save_draft(uid,self.ta,models.Draft(name='Automática',price_cents=1000,niche='Casa'),origin='auto_scout')['id']
        aid=key('group-automation:'+did)[:32]
        auto_job=queue.enqueue(uid,self.ta,models.DistributionRequest(offer_id=auto_offer,destination_id=did),automation_id=aid)
        self.assertEqual(len(queue.page(uid,self.ta,destination_id=did,workflow='automated')['items']),1)
        self.assertEqual(len(queue.page(uid,self.ta,destination_id=did,workflow='manual')['items']),1)
        self.assertEqual(queue.job(uid,self.ta,auto_job['id'])['state'],'review')
        stopped=groups.operate(uid,self.ta,did,OperationInput(mode='stopped',expected_revision=automatic['revision']))
        self.assertEqual(stopped['operationMode'],'stopped')
        self.assertFalse(permits(queue.dest.get(uid,self.ta,did),queue.job(uid,self.ta,auto_job['id'])))

    def test_scout_mode_filters_and_gives_preferred_product_queue_priority(self):
        from unittest.mock import patch
        from uuid import uuid4
        from server.automations import Automations
        from server.groups import OperationInput
        from server.repository import key
        from server.scout import candidate
        from server.distribution import publication_key
        from tests.test_scout import node

        uid, _, group, _ = self.fixture()
        self.operations.save_integration(uid,self.ta,models.Integration(provider='shopee',app_id='fixture',secret='simulated-only'))
        config = GroupInput(**{**group['groupConfig'],'offer_mode':'scout','enabled':True,'approval':True,
                               'minimum_rate_percent':5,'order':'sales','expected_revision':group['revision']})
        groups=Groups(self.operations)
        configured=groups.save(uid,self.ta,config,group['id'])
        nodes = [node(12,sales=10,productName='Panela de indução'),node(13,sales=50,productName='Air fryer digital'),
                 node(14,sales=900,commissionRate='0.01',productName='Liquidificador portátil'),
                 node(19,productName='Panela elétrica Termocera para depilação')]
        published=node(15,productName='Kit de panelas')
        outside=node(16,productName='Tênis com tecnologia de amortecimento')
        pricey=node(17,priceMin='9999.00',productName='Forno elétrico')

        asset=self.operations.upload(uid,self.ta,self.image())
        def lookup(_uid,_tid,url,*,catalogue_url,include_photo=True,**_):
            product = next(value for value in nodes if value['offerLink']==url)
            self.assertEqual(catalogue_url,'https://shopee.com.br/product/1/'+str(product['itemId']))
            snapshot = {**candidate(product),'source':'shopee','photo_asset':asset,'verifiedAt':now()}
            sid = uuid4().hex
            self.repo.db.collection('tenants').document(self.ta).collection('productSnapshots').document(sid).set(snapshot)
            return {**snapshot,'verification_id':sid}

        aid = key('group-automation:'+group['id'])[:32]
        tenant=self.repo.db.collection('tenants').document(self.ta)
        ledger=tenant.collection('destinations').document(group['id']).collection('productPublications')
        def feed(keyword,page,_credentials):
            if keyword=='Casa':return {'nodes':nodes,'has_next':False}
            if (keyword,page)==('panela cozinha',1):return {'nodes':[published,outside,pricey],'has_next':True}
            if (keyword,page)==('panela cozinha',2):return {'nodes':nodes,'has_next':False}
            return {'nodes':[],'has_next':False}
        with patch('server.shopee.search',side_effect=feed) as search, patch.object(self.operations,'lookup',side_effect=lookup):
            legacy = Automations(self.operations).run(uid,self.ta,aid)
            self.assertEqual(legacy['queued'],2)
            stopped=groups.operate(uid,self.ta,group['id'],OperationInput(mode='stopped',expected_revision=configured['revision']))
            saved=groups.save(uid,self.ta,GroupInput(**{**stopped['groupConfig'],'maximum_cents':25000,'expected_revision':stopped['revision']}),group['id'])
            started=groups.operate(uid,self.ta,group['id'],OperationInput(mode='automated',expected_revision=saved['revision']))
            self.assertFalse(started['groupConfig']['approval'])
            from server.message_preferences import MessagePreferences,DraftTemplate
            MessagePreferences(self.repo).save(uid,self.ta,group['id'],DraftTemplate(body='Automação da cozinha: {nome}\n{link}'))
            ledger.document(publication_key(candidate(published))).set({'state':'sent','price_cents':10000,'verified':True})
            process = Automations(self.operations).run(uid,self.ta,aid)
            self.assertEqual([call.args[:2] for call in search.call_args_list[1:]],[('panela cozinha',1),('panela cozinha',2),('frigideira',1)])
            self.assertGreaterEqual(process['rejected'],2)
        tasks = Distribution(self.operations).page(uid,self.ta,destination_id=group['id'])['items']
        historical=[task for task in tasks if task['state']=='review']
        self.assertEqual(len(historical),2)
        tasks=[task for task in tasks if task['state']=='pending']
        self.assertEqual(process['queued'],2)
        self.assertEqual(process['matched'],3)
        ordered = sorted(tasks,key=lambda job:-job['priority'])
        self.assertEqual([job['snapshot']['sales'] for job in ordered],[50,10])
        self.assertTrue(all('Automação da cozinha:' in job['message'] for job in ordered))
        schedule=self.repo.db.collection('automationSchedules').document(key(self.ta+':'+aid))
        self.assertLessEqual((schedule.get().to_dict()['dueAt']-now()).total_seconds(),30)
        position=schedule.get().to_dict()['scan']
        self.assertEqual(position,{'page':1,'keyword_index':2})
        with patch('server.automations.QUEUE_CAP',2),patch('server.shopee.search') as provider:
            self.assertEqual(Automations(self.operations).run(uid,self.ta,aid)['status'],'stocked')
            provider.assert_not_called()
        self.assertEqual(schedule.get().to_dict()['scan'],position)
        for result in tenant.collection('scoutCandidates').stream():
            result.reference.update({'profileRevision':'historical'})
        for job in tasks:self.repo.db.collection('distributionJobs').document(job['id']).delete()
        with patch('server.scout.Scout.search',side_effect=ValueError('Consulta temporariamente indisponível')) as failed:
            recovered=Automations(self.operations).run(uid,self.ta,aid)
            self.assertEqual(failed.call_args.args[3:5],(1,2))
        self.assertEqual(recovered['queued'],2)
        dist=Distribution(self.operations,transport=Mock(return_value={'id':'local-fixture','state':'sent','transport_accepted':True,'real_delivery':False}))
        first=max(dist.page(uid,self.ta,destination_id=group['id'],state='pending')['items'],key=lambda job:job['priority'])
        offer=tenant.collection('offers').document(first['offerId'])
        offer.update({'verifiedAt':now()-timedelta(minutes=45),'resolved_url':first['snapshot']['url']})
        with patch.object(self.operations,'lookup',side_effect=lookup) as verify:
            self.assertTrue(dist.tick(tenant_id=self.ta,actor=uid))
            self.assertFalse(verify.call_args.kwargs['include_photo'])
        self.assertEqual(dist.job(uid,self.ta,first['id'])['state'],'pending')
        self.assertTrue(dist.tick(tenant_id=self.ta,actor=uid))
        self.assertEqual(dist.job(uid,self.ta,first['id'])['state'],'sent')
        # The second offer is still pending when the next catalogue cycle tops up.
        self.assertEqual(Automations(self.operations).active_jobs(self.ta,group['id']).count().get()[0][0].value,1)
        replacement=node(18,productName='Kit de talheres inox')
        nodes.append(replacement)
        def refill(keyword,page,_credentials):
            return {'nodes':[replacement] if (keyword,page)==('kit talheres',1) else [],'has_next':False}
        with patch('server.shopee.search',side_effect=refill),patch.object(self.operations,'lookup',side_effect=lookup):
            cycle=Automations(self.operations).run(uid,self.ta,aid)
        self.assertEqual(cycle['queued'],1)
        self.assertEqual(cycle['status'],'refilling')
        self.assertEqual(Automations(self.operations).active_jobs(self.ta,group['id']).count().get()[0][0].value,2)
        dist.tick(tenant_id=self.ta,actor=uid)
        self.assertEqual(dist.transport.call_count,1)
        position=schedule.get().to_dict()['scan']
        tenant.update({'limits.scout_requests_day':1})
        with patch('server.shopee.search') as provider:
            limited=Automations(self.operations).run(uid,self.ta,aid)
            provider.assert_not_called()
        self.assertEqual(limited['status'],'plan_quota')
        self.assertEqual(schedule.get().to_dict()['scan'],position)
        groups.operate(uid,self.ta,group['id'],OperationInput(mode='stopped',expected_revision=started['revision']))
        with patch('server.shopee.search') as provider,self.assertRaises(ValueError):
            Automations(self.operations).run(uid,self.ta,aid)
        provider.assert_not_called()

    def test_simulated_kitchen_refills_past_legacy_limit(self):
        from uuid import uuid4
        from server.automations import Automations
        from server.groups import OperationInput
        from server.private_bot import PrivateBot
        from server.repository import key
        from server.scout import candidate
        from tests.test_scout import node

        uid = self.a['localId']
        tenant = self.repo.db.collection('tenants').document(self.ta)
        connection = PrivateBot(self.operations).save_connection(uid,self.ta,models.ChannelConnection(name='Simulador cozinha'))
        self.operations.save_integration(uid,self.ta,models.Integration(provider='shopee',app_id='fixture',secret='simulated-only'))
        groups = Groups(self.operations)
        group = groups.save(uid,self.ta,GroupInput(connection_id=connection['id'],external_id='sandbox-offers',
            name='Cozinha de teste',niche='Cozinha',consent=True,start='00:00',end='23:59',
            minimum_cents=500,maximum_cents=15000,order='relevance',interval_minutes=5))
        group = groups.operate(uid,self.ta,group['id'],OperationInput(mode='automated',expected_revision=group['revision']))
        did = group['id']
        aid = key('group-automation:'+did)[:32]
        tenant.collection('destinations').document(did).update({'daily_limit':2,'groupConfig.daily_limit':2})
        tenant.collection('automations').document(aid).update({'daily_tasks':2})
        items = [node(201,productName='Panela de indução',priceMin='55.00'),
                 node(202,productName='Chaleira elétrica',priceMin='90.00'),
                 node(203,productName='Aquecedor Panela De Cera Quente Panela Elétrica Depilação Termocera 110v ou 220v',priceMin='70.00'),
                 node(204,productName='Air fryer digital',priceMin='299.00'),
                 node(205,productName='Kit de talheres inox',priceMin='31.00')]
        asset=self.operations.upload(uid,self.ta,self.image())
        def lookup(_uid,_tid,url,**kwargs):
            product = next(value for value in items if value['offerLink']==url)
            snapshot = {**candidate(product),'source':'shopee','photo_asset':asset,'verifiedAt':now()}
            sid = uuid4().hex
            tenant.collection('productSnapshots').document(sid).set(snapshot)
            return {**snapshot,'verification_id':sid}

        automation = Automations(self.operations)
        distribution = Distribution(self.operations)
        from server.automations import CATALOGUE_QUOTA, LEGACY_GROUP_QUOTA
        schedule = self.repo.db.collection('automationSchedules').document(key(self.ta+':'+aid))
        tomorrow = now()+timedelta(days=1)
        schedule.update({'phase':'shopee_rate','dueAt':tomorrow,'lastResult':{'rate_evidence':'http_429'}})
        automation.restore_legacy_group_quota(tenant_id=self.ta)
        self.assertEqual(schedule.get().to_dict()['dueAt'],tomorrow)
        schedule.update({'phase':'quota','lastResult':{'reasons':{LEGACY_GROUP_QUOTA:1,CATALOGUE_QUOTA:1}}})
        automation.restore_legacy_group_quota(tenant_id=self.ta)
        self.assertEqual(schedule.get().to_dict()['phase'],'waiting')
        self.assertLess(schedule.get().to_dict()['dueAt'],tomorrow)
        pid=key('group-scout:'+did)[:32]
        tenant.collection('scoutProfiles').document(pid).update({'daily_requests':1})
        tenant.collection('usage').document('scout-'+now().strftime('%Y-%m-%d')).set({'requests':1000,'profiles':{pid:20}})
        phase = 1
        def feed(keyword,page,_credentials):
            if phase==1 and (keyword,page)==('panela cozinha',1):
                return {'nodes':items[:4]+[node(206,productName='Artigo multifuncional premium')],'has_next':True}
            if phase==2 and (keyword,page)==('kit talheres',1):
                return {'nodes':[items[0],items[4]],'has_next':False}
            return {'nodes':[],'has_next':False}

        with patch('server.shopee.search',side_effect=feed) as search, patch.object(self.operations,'lookup',side_effect=lookup):
            manual=self.call('/workspaces/'+self.ta+'/scout/discover',{'niche':'Cozinha','minimum_cents':500,
                'maximum_cents':15000,'order':'relevance'}).json()
            self.assertEqual(manual['keyword'],'panela cozinha')
            self.assertEqual({item['url'] for item in manual['items']},{items[0]['offerLink'],items[1]['offerLink']})
            first = automation.run(uid,self.ta,aid)
            self.assertEqual(first['queued'],2)
            self.assertGreaterEqual(first['rejected'],2)
            self.assertEqual(sum(call.args[:2]==('panela cozinha',1) for call in search.call_args_list),1)
            phase = 2
            later = automation.run(uid,self.ta,aid)
            self.assertEqual(later['queued'],1)
            self.assertGreater(len({(call.args[0],call.args[1]) for call in search.call_args_list}),1)
        self.assertEqual(automation.active_jobs(self.ta,did).count().get()[0][0].value,3)
        clock = now()
        with patch('server.distribution.now',side_effect=lambda:clock), patch('server.destinations.now',side_effect=lambda:clock):
            for index in range(3):
                for _ in range(4):
                    distribution.tick(tenant_id=self.ta,actor=uid)
                simulated = distribution.page(uid,self.ta,destination_id=did,state='simulated')['items']
                self.assertEqual(len(simulated),index+1)
                self.assertTrue(all(not job.get('real_delivery',False) for job in simulated))
                self.assertTrue(all(job['snapshot']['url'] in job['message'] for job in simulated))
                clock += timedelta(minutes=5,seconds=2)
        urls = {job['snapshot']['url'] for job in simulated}
        self.assertEqual(urls, {items[index]['offerLink'] for index in (0,1,4)})
        from server.shopee import RequestWait
        retry_at=now()+timedelta(minutes=2)
        with patch('server.scout.Scout.search',side_effect=RequestWait('shopee_rate',retry_at,'graphql_10030')):
            limited=automation.run(uid,self.ta,aid)
        self.assertEqual(limited['status'],'shopee_rate')
        self.assertEqual(limited['rate_evidence'],'graphql_10030')
        self.assertEqual(schedule.get().to_dict()['dueAt'],retry_at)

    def test_fenced_dispatch_receipt_and_no_duplicate(self):
        uid,conn,group,oid=self.fixture();commands=[]
        def transport(job):
            commands.append(prepare(self.operations,job))
            with self.assertRaises(ValueError):prepare(self.operations,job)
            return {'state':'sent','real_delivery':False,'transport_accepted':True}
        dist,job=self.queue(group,oid,transport)
        dist.tick(tenant_id=self.ta,actor=uid)
        stored=dist.job(uid,self.ta,job['id'])
        self.assertEqual(stored['state'],'sent');self.assertFalse(stored['real_delivery'])
        self.assertEqual(commands[0]['recipient'],'123456789@g.us')
        self.assertIn('https://shopee.com.br/product/1/2',commands[0]['message'])
        self.assertEqual(dist.action(uid,self.ta,job['id'],'cancel'),'sent')
        dist.tick(tenant_id=self.ta,actor=uid);self.assertEqual(len(commands),1)

    def test_revocation_between_claim_and_dispatch_and_uncertainty(self):
        uid,conn,group,oid=self.fixture()
        def transport(job):
            ref=self.repo.db.collection('tenants').document(self.ta).collection('destinations').document(group['id'])
            ref.update({'groupConfig.local_sending':False})
            return prepare(self.operations,job)
        dist,job=self.queue(group,oid,transport);dist.tick(tenant_id=self.ta,actor=uid)
        self.assertEqual(dist.job(uid,self.ta,job['id'])['state'],'unknown')
        with self.assertRaises(ValueError):dist.action(uid,self.ta,job['id'],'retry')

    def test_pause_before_ipc_does_not_reserve_attempt(self):
        uid,conn,group,oid=self.fixture()
        def transport(job):
            dist.set_control(uid,self.ta,True)
            with self.assertRaises(ValueError):prepare(self.operations,job)
            raise ValueError('Paused before transport')
        dist,job=self.queue(group,oid,transport);dist.tick(tenant_id=self.ta,actor=uid)
        self.assertNotIn('dispatchAttemptedAt',dist.job(uid,self.ta,job['id']))

    def test_gateway_rejection_releases_group_for_a_different_offer(self):
        uid, _, group, oid = self.fixture()
        reason = 'O grupo não estava disponível para publicação.'

        def transport(job):
            prepare(self.operations, job)
            if job['offerId'] == oid:
                raise DispatchRejected(reason)
            return {'state': 'sent', 'transport_accepted': True}

        dist, job = self.queue(group, oid, transport)
        self.assertTrue(dist.tick(tenant_id=self.ta, actor=uid))
        rejected = dist.job(uid, self.ta, job['id'])
        self.assertEqual((rejected['state'], rejected['error']), ('review', reason))
        self.assertNotIn('dispatchAttemptedAt', rejected)
        group_ref = self.repo.db.collection('tenants').document(self.ta).collection('destinations').document(group['id'])
        self.assertNotIn('leaseUntil', group_ref.collection('settings').document('dispatch').get().to_dict())
        self.assertEqual(list(group_ref.collection('productPublications').stream()), [])
        second = self.operations.save_draft(uid, self.ta, models.Draft(
            name='Outra oferta', price_cents=1590, url='https://shopee.com.br/product/1/3', niche='Casa'))
        next_job = dist.enqueue(uid, self.ta, models.DistributionRequest(
            offer_id=second['id'], destination_id=group['id'], require_review=False))
        self.assertTrue(dist.tick(tenant_id=self.ta, actor=uid))
        self.assertEqual(dist.job(uid, self.ta, next_job['id'])['state'], 'sent')

    def test_prepared_automation_creates_local_job_after_explicit_consent(self):
        from server.automations import Automations
        from server.repository import key
        uid,conn,group,oid=self.fixture()
        data=GroupInput(**{**group['groupConfig'],'prepared':True,'expected_revision':group['revision']})
        Groups(self.operations).save(uid,self.ta,data,group['id'])
        dist=Distribution(self.operations,transport=lambda job:({'state':'sent','real_delivery':False,'transport_accepted':True} if prepare(self.operations,job) else None))
        dist.set_control(uid,self.ta,False)
        aid=key('group-prepared:'+group['id'])[:32]
        result=Automations(self.operations).run(uid,self.ta,aid)
        self.assertEqual(result['queued'],1)
        dist.tick(tenant_id=self.ta,actor=uid)
        page=dist.page(uid,self.ta,destination_id=group['id'])
        self.assertEqual(page['items'][0]['state'],'sent')
        self.assertEqual(page['items'][0]['automationId'],aid)
        # No schedule from this synthetic operation remains enabled.
        self.repo.db.collection('automationSchedules').document(key(self.ta+':'+aid)).update({'enabled':False})

    def test_stale_transport_and_inventory_failures_hold_without_sending(self):
        uid,connection,group,offer=self.fixture()
        transport=Mock(return_value={'state':'sent','transport_accepted':True})
        distribution,job=self.queue(group,offer,transport)
        ref=self.service().ref(uid,self.ta,connection['id'])
        job_ref=self.repo.db.collection('distributionJobs').document(job['id'])
        ref.update({'observedAt':now()-timedelta(seconds=45)})
        self.assertFalse(distribution.tick(tenant_id=self.ta,actor=uid))
        self.assertEqual(job_ref.get().to_dict()['blocked'],'transport_unavailable')
        self.event(connection,state='connected',inventory_error=True)
        job_ref.update({'dueAt':now()})
        self.assertFalse(distribution.tick(tenant_id=self.ta,actor=uid))
        self.assertEqual(job_ref.get().to_dict()['blocked'],'inventory_unavailable')
        transport.assert_not_called()

    def test_read_only_group_holds_task_without_trying_transport(self):
        uid,connection,group,offer=self.fixture()
        transport=Mock(return_value={'state':'sent','transport_accepted':True})
        distribution,job=self.queue(group,offer,transport)
        probe=self.repo.db.collection('tenants').document(self.ta).collection('destinations').document(
            group['id']).collection('settings').document('whatsappProbe')
        probe.set({'status':'read_only','at':now(),'revision':connection['revision']})
        stored_group=probe.parent.parent.get().to_dict()
        authorize(distribution.op,uid,self.ta,stored_group,group_id=group['id'])
        job_ref=self.repo.db.collection('distributionJobs').document(job['id'])
        for hold in ('read_only','permission_unverified'):
            probe.update({'status':hold,'version':GROUP_PERMISSION_PROBE_VERSION})
            job_ref.update({'dueAt':now()})
            self.assertFalse(distribution.tick(tenant_id=self.ta,actor=uid))
            queued=distribution.job(uid,self.ta,job['id'])
            self.assertEqual((queued['state'],queued['blocked']),('pending',hold))
            transport.assert_not_called()
        probe.update({'status':'ready'})
        job_ref.update({'dueAt':now()})
        self.assertTrue(distribution.tick(tenant_id=self.ta,actor=uid))
        self.assertEqual(distribution.job(uid,self.ta,job['id'])['state'],'sent')
        transport.assert_called_once()

    def test_pause_after_dispatch_acceptance_is_unknown_and_cannot_retry(self):
        uid, _, group, oid = self.fixture()

        def transport(job):
            prepare(self.operations, job)
            distribution.set_control(uid, self.ta, True)
            return {'state': 'sent', 'real_delivery': False}

        distribution, job = self.queue(group, oid, transport)
        distribution.tick(tenant_id=self.ta, actor=uid)
        self.assertEqual(distribution.job(uid, self.ta, job['id'])['state'], 'unknown')
        self.assertEqual(distribution.action(uid, self.ta, job['id'], 'cancel'), 'unknown')
        with self.assertRaises(ValueError):
            distribution.action(uid, self.ta, job['id'], 'approve')
