"""Single, atomic customer configuration over existing internal group entities."""
import secrets
from typing import Literal
from datetime import timedelta
from time import time
from fastapi import Depends
from google.cloud import firestore
from pydantic import Field
from . import models
from .repository import AccessDenied,key,now
from .operations import identifier
from .presentation import normalized
from .group_operation import automation_access, has_automation, mode, visible_mode
from .config import data_directory
from .scout_niches import known as known_niche


class GroupInput(models.Command):
    local_sending: bool = False
    automation_configured: bool = False
    manual_count: int | None = Field(default=None,ge=1,le=500)
    manual_continuous: bool = False
    manual_interval_minutes: int | None = Field(default=None,ge=1,le=10080)
    manual_start: str | None = Field(default=None,pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')
    manual_end: str | None = Field(default=None,pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')
    manual_daily_limit: int | None = Field(default=None,ge=1,le=10000)
    offer_mode: Literal['manual','queue','scout','separate'] | None = None
    minimum_rate_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    minimum_discount_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    order: models.ScoutOrder = 'relevance'
    repeat_min_delta_cents: int | None = Field(default=None,ge=1,le=100000000)
    repeat_min_delta_percent: float | None = Field(default=None,gt=0,le=100,allow_inf_nan=False)
    connection_id:str
    external_id:str
    name:models.Text
    niche:models.Text
    interval_minutes:int=Field(default=30,ge=1,le=10080)
    daily_limit:int=Field(default=10,ge=1,le=10000)
    start:str=Field(default='08:00',pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')
    end:str=Field(default='22:00',pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')
    all_day:bool=False
    minimum_cents:int=Field(default=0,ge=0,le=100000000)
    maximum_cents:int=Field(default=100000000,ge=1,le=100000000)
    minimum_commission_cents:int=Field(default=0,ge=0,le=100000000)
    message_template:str=Field(default=models.Destination(name='Padrão').message_template,max_length=2000)
    image:bool=False
    approval:bool=False
    enabled:bool=False
    collect:bool|None=None
    prepared:bool=False
    consent:bool=False
    expected_revision:str|None=None


class OperationInput(models.Command):
    mode: Literal['stopped','manual','automated']
    expected_revision: str
    replace: bool = False
    continuous: bool = False
    request_key: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$')
    count: int | None = Field(default=None,ge=1,le=500)


class AutomationPreferences(models.Command):
    expected_revision:str
    niche:models.Text
    interval_minutes:int=Field(ge=1,le=10080)
    start:str
    end:str
    all_day:bool=False
    minimum_cents:int=Field(default=0,ge=0,le=100000000)
    maximum_cents:int=Field(default=100000000,ge=1,le=100000000)
    minimum_rate_percent:float=Field(default=0,ge=0,le=100,allow_inf_nan=False)
    minimum_commission_cents:int=Field(default=0,ge=0,le=100000000)
    minimum_discount_percent:float=Field(default=0,ge=0,le=100,allow_inf_nan=False)
    order:models.ScoutOrder='relevance'
    image:bool=False
    template:str | None=Field(default=None,max_length=2000)


class GroupRevision(models.Command):
    expected_revision:str


class Groups:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=op.db
    def eligible(self,uid,tid,cid,tx=None):
        from .private_bot import PrivateBot
        self.p.require(uid,tid,'integrations',owner=True,tx=tx)
        connection=PrivateBot(self.op).connection(uid,tid,cid,tx)
        if connection['provider']=='whatsapp_web':
            from .web_whatsapp import WebWhatsApp
            state=WebWhatsApp(self.op).view(tid,cid,connection,include_qr=True)
            return [{'id':g['id'],'name':g['name'],'simulated':False,'real_group':True} for g in state.get('groups',[])]
        if connection['provider']!='simulation' or connection['status']!='connected_simulation':return []
        return [{'id':'sandbox-offers','name':'Grupo demonstrativo local','simulated':True,'real_group':False}]
    def save(self,uid,tid,data,did=None,*,operation=None,preferences=None,deferred=False,automation_action=None,template=None):
        self.p.require(uid,tid,'destinations',owner=True,write=True)
        if data.offer_mode is not None and data.offer_mode!='separate':
            data = data.model_copy(update={
                'enabled': data.offer_mode=='scout' and data.enabled,
                'collect': data.offer_mode=='scout' and data.enabled,
                'prepared': data.offer_mode=='queue' and data.prepared,
            })
        if data.enabled and data.prepared:raise ValueError('Escolha apenas um modo de envio para este grupo.')
        if (not data.all_day and data.start==data.end) or (data.manual_start and data.manual_start==data.manual_end) or data.minimum_cents>data.maximum_cents:raise ValueError('Revise os horários e a faixa de preço.')
        collect=data.enabled if data.collect is None else data.collect
        split=data.offer_mode=='separate'
        if (data.enabled or collect or data.prepared or data.local_sending) and not data.consent:raise ValueError('Confirme a autorização das rotinas deste grupo.')
        tenant=self.db.collection('tenants').document(tid)
        binding=tenant.collection('groupBindings').document(key(data.connection_id+':'+data.external_id)[:32])
        did=identifier(did) if did else key('group:'+data.connection_id+':'+data.external_id)[:32]
        pid=key('group-scout:'+did)[:32];aid=key('group-automation:'+did)[:32];nid=key('group-niche:'+did)[:32]
        library_id=key('group-prepared:'+did)[:32]
        ref=tenant.collection('destinations').document(did);revision=secrets.token_hex(16)
        @firestore.transactional
        def save(tx):
            self.p.require(uid,tid,'destinations',owner=True,write=True,tx=tx)
            old=ref.get(transaction=tx).to_dict()
            if old and old.get('status')=='archived':raise ValueError('Este grupo foi removido.')
            previous_niche=((old or {}).get('groupConfig') or {}).get('niche')
            if not known_niche(data.niche) and data.niche!=previous_niche:
                raise ValueError('Selecione um nicho da lista.')
            registered=has_automation(old or {})
            if automation_action:
                if not old or not old.get('groupConfig'):raise AccessDenied
                if (automation_action=='create')==registered:
                    raise ValueError('Este grupo já tem automação.' if registered else 'Crie a automação deste grupo primeiro.')
            prospective=data.automation_configured or data.enabled
            registry=tenant.collection('settings').document('automationRegistry')
            registry_version=None
            if (prospective and not registered) or automation_action=='remove':
                snapshot=registry.get(transaction=tx).to_dict() or {}
                registry_version=snapshot.get('version',0)+1
            operating = {}
            if operation is not None:
                before = visible_mode(self.db,tid,did,old or {},tx)
                if before == operation.mode and operation.mode != 'stopped':
                    raise ValueError('Este modo já está em andamento neste grupo.')
                if operation.mode != 'stopped' and before in {'manual','automated'} and before != operation.mode and not operation.replace:
                    raise ValueError('Confirme a troca de modo para este grupo.')
                if operation.mode != 'stopped' and before != operation.mode:
                    query=self.db.collection('distributionJobs')
                    for field,value in [('tenantId',tid),('destinationId',did),('state','running')]:
                        query=query.where(filter=firestore.FieldFilter(field,'==',value))
                    if list(query.where(filter=firestore.FieldFilter('leaseUntil','>',now())).limit(1).stream(transaction=tx)):
                        raise ValueError('Aguarde o envio em andamento antes de trocar de modo.')
                operating={'operationMode':operation.mode,'operationStartedAt':now(),'operationRun':operation.request_key if operation.mode=='manual' and not operation.continuous else None,
                           'manualPaused':False}
            elif old and old.get('operationMode') in {'manual','automated'} and not data.local_sending and old.get('channel')=='whatsapp_group':
                operating={'operationMode':'stopped','operationRun':None}
            if preferences is not None:operating['operationPreferences']=preferences
            previous=(old or {}).get('groupConfig') or {}
            if split:
                data_manual = {
                    'manual_start': data.manual_start or previous.get('manual_start') or previous.get('start') or data.start,
                    'manual_end': data.manual_end or previous.get('manual_end') or previous.get('end') or data.end,
                }
                if data.all_day and data_manual['manual_start']==data_manual['manual_end']:
                    data_manual={'manual_start':'08:00','manual_end':'22:00'}
            else:
                data_manual = {}
            same_binding=(previous.get('connection_id'),previous.get('external_id'))==(data.connection_id,data.external_id)
            activation = (operation is not None and operation.mode!='stopped') or ((data.enabled and not previous.get('enabled')) or
                          (data.prepared and not previous.get('prepared')) or
                          (collect and not previous.get('collect')))
            if (not same_binding or activation) and not any(
                g['id']==data.external_id for g in self.eligible(uid,tid,data.connection_id,tx)
            ):raise ValueError('Selecione um grupo elegível e confira a conexão.')
            from .private_bot import PrivateBot
            connection=PrivateBot(self.op).connection(uid,tid,data.connection_id,tx)
            real=connection['provider']=='whatsapp_web'
            if real and (activation or data.enabled or data.prepared) and not data.local_sending:raise ValueError('Autorize os envios locais deste grupo antes de ativar a rotina.')
            bound=binding.get(transaction=tx).to_dict()
            if old and old.get('revision')!=data.expected_revision:raise ValueError('O grupo mudou. Reabra a configuração antes de salvar.')
            if not old and data.expected_revision:raise AccessDenied
            if bound and bound['destinationId']!=did:raise ValueError('Este grupo já está cadastrado nesta operação.')
            features=self.p.features(tid,tx)
            if automation_action or (prospective and not registered):
                if not automation_access(features['features']):raise AccessDenied
            if prospective and not registered:
                destinations=tenant.collection('destinations').where(filter=firestore.FieldFilter('status','==','active'))
                limit=features['limits'].get('automations')
                if limit is not None and sum(has_automation(row.to_dict()) for row in destinations.stream(transaction=tx))>=limit:
                    raise ValueError('Limite de automações configurado para o plano atingido.')
            control_ref=tenant.collection('settings').document('distribution')
            control=control_ref.get(transaction=tx).to_dict()
            if data.enabled or data.prepared:self.p.require(uid,tid,'automations',owner=True,write=True,tx=tx)
            if data.enabled or collect:self.p.require(uid,tid,'scout_automatic',owner=True,write=True,tx=tx)
            standard=models.Destination(name='Padrão').message_template
            if not features['features'].get('custom_messages',True) and data.message_template!=standard and data.message_template!=(old or {}).get('message_template'):raise ValueError('Personalização de mensagens exige Pro.')
            for collection,quota,maximum,rid in [('destinations','destinations',100,did),('scoutProfiles','scout_profiles',100,pid),('niches',None,100,nid)]:
                exists=tenant.collection(collection).document(rid).get(transaction=tx).exists
                count=tenant.collection(collection).count().get(transaction=tx)[0][0].value
                if not exists and count>=features['limits'].get(quota,maximum):raise ValueError('Limite de configurações deste plano atingido.')
            library_ref=tenant.collection('automations').document(library_id)
            library_exists=library_ref.get(transaction=tx).exists
            if data.prepared and not library_exists:
                count=tenant.collection('automations').count().get(transaction=tx)[0][0].value
                existing_scout=tenant.collection('automations').document(aid).get(transaction=tx).exists
                if count+(0 if existing_scout else 1)>=features['limits'].get('automations',20):raise ValueError('Limite de rotinas deste plano atingido.')
            if data.message_template!=standard and data.message_template!=(old or {}).get('message_template'):
                from .message_preferences import validate_body
                validate_body(data.message_template)
            destination=models.Destination(name=data.name,address=data.external_id if real else '',channel='whatsapp_group' if real else 'simulation',status='active',niche_ids=[nid],
                timezone=(old or {}).get('timezone','America/Sao_Paulo'),
                repeat_min_delta_cents=data.repeat_min_delta_cents,repeat_min_delta_percent=data.repeat_min_delta_percent,
                interval_minutes=data.interval_minutes,daily_limit=(old or {}).get('daily_limit',10),minimum_cents=data.minimum_cents,maximum_cents=data.maximum_cents,
                minimum_commission_cents=data.minimum_commission_cents,minimum_rate_percent=data.minimum_rate_percent,minimum_discount_percent=data.minimum_discount_percent,message_template=data.message_template,
                windows=[] if data.all_day else [models.TimeWindow(weekdays=list(range(7)),start=data.start,end=data.end)])
            profile=models.ScoutProfile(name=data.name,niche=data.niche,keywords=[data.niche],destination_id=did,
                minimum_cents=data.minimum_cents,maximum_cents=data.maximum_cents,minimum_commission_cents=data.minimum_commission_cents,
                minimum_rate_percent=data.minimum_rate_percent,minimum_discount_percent=data.minimum_discount_percent,order=data.order,
                automatic=collect,interval_minutes=max(15,data.interval_minutes))
            automation=models.Automation(name=data.name,source='scout',scout_profile_id=pid,destination_ids=[did],enabled=data.enabled,
                consent=data.consent,require_review=data.approval and not split,art=data.image and not split,interval_minutes=max(15,data.interval_minutes))
            library=models.Automation(name=data.name[:95]+' · ofertas preparadas',source='library',destination_ids=[did],niches=[data.niche],enabled=data.prepared,
                consent=data.consent,require_review=data.approval and not split,art=data.image and not split,interval_minutes=max(15,data.manual_interval_minutes or data.interval_minutes))
            # All reads precede all writes; no partially configured group becomes executable.
            common={'actor':uid,'updatedAt':now(),'revision':revision}
            config={**data.model_dump(exclude={'expected_revision','daily_limit','manual_daily_limit'}),**data_manual}
            # Retain the old revision input for queued jobs. It no longer limits publications.
            if 'manual_daily_limit' in previous:
                config['manual_daily_limit']=previous['manual_daily_limit']
            same_split = split and previous.get('offer_mode')=='separate' and same_binding
            scout_fields = ('enabled','collect','consent','local_sending','niche','minimum_cents','maximum_cents','minimum_rate_percent',
                            'minimum_commission_cents','minimum_discount_percent','order','interval_minutes','start','end','all_day','image','approval','message_template')
            manual_fields = ('prepared','consent','local_sending','manual_interval_minutes','manual_start','manual_end')
            refresh_scout = not same_split or any(previous.get(field)!=config.get(field) for field in scout_fields)
            refresh_manual = not same_split or any(previous.get(field)!=config.get(field) for field in manual_fields)
            auto_schedule=self.db.collection('automationSchedules').document(key(tid+':'+aid))
            old_schedule=(auto_schedule.get(transaction=tx).to_dict() or {}) if refresh_scout else {}
            from .distribution import publication_waiting_jobs,wake_publication_jobs
            timing_changed=any(previous.get(field,False if field=='all_day' else None)!=config[field]
                               for field in ('start','end','all_day','interval_minutes'))
            starting=operation is not None and operation.mode=='automated'
            waiting=(publication_waiting_jobs(self.db,tid,did,tx,resuming=starting) if data.enabled and (timing_changed or starting) else [])
            if template is not None:
                from .message_preferences import validate_body
                self.p.require(uid,tid,'custom_messages',owner=True,tx=tx)
                if template:validate_body(template)
                operating['automationMessageTemplate']=template or None
            tx.set(ref,{**(old or {}),**destination.model_dump(),**common,**operating,'groupConfig':config,'scout_profile_id':pid})
            wake_publication_jobs(tx,waiting,common['updatedAt'])
            if registry_version is not None:tx.set(registry,{'version':registry_version})
            if deferred and operating.get('operationRun'):
                tx.create(tenant.collection('queueCommands').document(operating['operationRun']),{
                    'state':'queued','deferred':True,'actor':uid,'tenantId':tid,'destinationId':did,
                    'workflow':'manual','count':operation.count,'workAt':now(),
                })
            tx.set(tenant.collection('niches').document(nid),{'name':data.niche,'keywords':[data.niche],'active':True,**common})
            tx.set(tenant.collection('nicheNames').document(key(normalized(data.niche))),{'id':nid})
            if refresh_scout:
                tx.set(tenant.collection('scoutProfiles').document(pid),{**profile.model_dump(),**common})
                tx.set(tenant.collection('automations').document(aid),{**automation.model_dump(),**common,'collectOnRun':collect,'rankedSelection':data.offer_mode in {'scout','separate'},'sendPhoto':split and data.image})
            tx.set(binding,{'destinationId':did,'connectionId':data.connection_id,'externalId':data.external_id})
            for collection,resource in [('scoutSchedules',{'profileId':pid,'page':1,'keyword_index':0}),('automationSchedules',{'automationId':aid,'cursor':None})]:
                if not refresh_scout:continue
                schedule_data={'tenantId':tid,'actor':uid,'enabled':collect and not split if collection=='scoutSchedules' else data.enabled,
                    'dueAt':now(),'revision':revision,'fence':secrets.token_hex(16),**resource}
                if collection=='automationSchedules' and old_schedule:
                    if 'lastResult' in old_schedule:schedule_data['lastResult']=old_schedule['lastResult']
                    if 'lastSearch' in old_schedule:schedule_data['lastSearch']=old_schedule['lastSearch']
                    wait=old_schedule.get('phase')
                    if data.enabled and wait in {'shopee_rate','plan_quota','run_quota'} and old_schedule.get('dueAt',now())>now():
                        schedule_data.update(dueAt=old_schedule['dueAt'],phase=wait)
                    if all(previous.get(field)==config.get(field) for field in ('niche','minimum_cents','maximum_cents','minimum_rate_percent',
                        'minimum_commission_cents','minimum_discount_percent','order')):
                        if old_schedule.get('scan'):schedule_data['scan']=old_schedule['scan']
                tx.set(self.db.collection(collection).document(key(tid+':'+(pid if collection=='scoutSchedules' else aid))),schedule_data)
            if refresh_manual and (data.prepared or library_exists):
                tx.set(library_ref,{**library.model_dump(),**common,'queueOnly':data.offer_mode in {'queue','separate'}})
                tx.set(self.db.collection('automationSchedules').document(key(tid+':'+library_id)),{'tenantId':tid,'actor':uid,'automationId':library_id,'enabled':data.prepared,'dueAt':now(),'revision':revision,'fence':secrets.token_hex(16),'cursor':None})
            if (data.enabled or data.prepared) and (control is None or 'paused' not in control):tx.set(control_ref,{'paused':False,'updatedAt':now(),'actor':uid},merge=True)
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'group.saved.sandbox','resource':did,'at':firestore.SERVER_TIMESTAMP})
            return {'id':did,'revision':revision,**operating,'groupConfig':config,'simulated':not real,'real_delivery':False}
        return save(self.db.transaction())

    def configure_automation(self,uid,tid,did,data,action):
        from .destinations import Destinations
        group=Destinations(self.op).get(uid,tid,did)
        config=group.get('groupConfig')
        if not config:raise AccessDenied
        current=mode(group)
        changes=data.model_dump(exclude={'template'})
        changes.update(automation_configured=action!='remove')
        operation=None
        if action=='remove' and current=='automated':
            operation=OperationInput(mode='stopped',expected_revision=data.expected_revision)
        if action=='remove':
            changes.update(enabled=False,collect=False)
        if action=='create':changes.update(enabled=False,collect=False,approval=False)
        if action!='remove' and current not in {'manual','conflict'}:
            changes.update(offer_mode='separate',approval=False)
        values=GroupInput(**{**config,**changes})
        return self.save(uid,tid,values,did,operation=operation,automation_action=action,template=getattr(data,'template',None))

    def operate(self,uid,tid,did,operation,*,deferred=False):
        from .distribution import Distribution
        self.p.require(uid,tid,'destinations',owner=True,write=True)
        distribution=Distribution(self.op)
        group=distribution.dest.get(uid,tid,did)
        config=group.get('groupConfig')
        if not config:raise ValueError('Cadastre novamente a conexão deste grupo para usar o controle de envio.')
        if operation.mode=='manual':
            operation=operation.model_copy(update={'continuous':config.get('manual_continuous',False),'count':config.get('manual_count')})
        finite=operation.mode=='manual' and not operation.continuous
        if finite and not operation.request_key:raise ValueError('Atualize a tela e tente iniciar novamente.')
        if group.get('operationRun')==operation.request_key and finite and group.get('operationMode')=='manual':
            result={'id':did,'revision':group['revision'],'groupConfig':config,'operationMode':'manual'}
        else:
            data=GroupInput(**{**config,'offer_mode':'separate','enabled':operation.mode=='automated',
                'approval':False if operation.mode=='automated' else config.get('approval',False),
                'collect':operation.mode=='automated','prepared':operation.mode=='manual' and operation.continuous,
                'automation_configured':has_automation(group) or operation.mode=='automated',
                'consent':config.get('consent') or group['channel']=='simulation','expected_revision':operation.expected_revision})
            result=self.save(uid,tid,data,did,operation=operation,deferred=deferred)
        if finite:
            if deferred:return {**result,'preparing':True}
            try:
                outcome=distribution.release(uid,tid,models.QueueRelease(
                    destination_id=did,count=operation.count,request_key=operation.request_key,workflow='manual'))
                result['released']=sum(row['state']=='released' for row in outcome['results'])
            except (ValueError,AccessDenied):
                distribution.finish_group_command(uid,tid,did,operation.request_key)
                raise
        return result

    def archive(self, uid, tid, did):
        self.p.require(uid,tid,'destinations',owner=True,write=True)
        tenant=self.db.collection('tenants').document(tid)
        ref=tenant.collection('destinations').document(identifier(did))
        @firestore.transactional
        def save(tx):
            self.p.require(uid,tid,'destinations',owner=True,write=True,tx=tx)
            group=ref.get(transaction=tx).to_dict()
            if not group:raise AccessDenied
            config=group.get('groupConfig') or {}
            revision=secrets.token_hex(16)
            resources=[('scoutSchedules',key('group-scout:'+did)[:32]),
                       ('automationSchedules',key('group-automation:'+did)[:32]),
                       ('automationSchedules',key('group-prepared:'+did)[:32])]
            refs=[self.db.collection(collection).document(key(tid+':'+rid)) for collection,rid in resources]
            existing=[ref for ref in refs if ref.get(transaction=tx).exists]
            automations=tenant.collection('automations')
            existing_automations=[candidate for candidate in (automations.document(rid) for _,rid in resources[1:]) if candidate.get(transaction=tx).exists]
            tx.update(ref,{'status':'archived','revision':revision,'operationMode':'stopped','operationRun':None,
                           'groupConfig':{**config,'enabled':False,'prepared':False,'collect':False}})
            for schedule in existing:
                tx.update(schedule,{'enabled':False,'fence':secrets.token_hex(16),'revision':revision})
            for automation in existing_automations:
                tx.update(automation,{'enabled':False,'revision':revision})
        save(self.db.transaction())
        return {'status':'archived'}


def install(app,current_session):
    from fastapi import HTTPException,Response
    def service():return Groups(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/group-automations')
    def group_automations(tid:str,session=Depends(current_session)):
        from .distribution import Distribution
        s=service()
        uid=session['uid']
        s.p.require(uid,tid,'destinations')
        features=s.p.features(tid)['features']
        if not automation_access(features):raise AccessDenied
        tenant=s.db.collection('tenants').document(tid)
        q=tenant.collection('destinations').where(filter=firestore.FieldFilter('status','==','active'))
        rows=[]
        distribution=Distribution(s.op)
        for item in q.stream():
            group=item.to_dict()
            config=group.get('groupConfig')
            if not config:continue
            registered=has_automation(group)
            row={'id':item.id,'name':group['name'],'revision':group['revision'],'channel':group['channel'],
                 'mode':visible_mode(s.db,tid,item.id,group),'registered':registered}
            if registered:
                jobs=distribution.group_queue(tid,item.id,'automated')
                row.update(template=group.get('automationMessageTemplate'),
                    pending=jobs.where(filter=firestore.FieldFilter('state','in',['pending','running'])).count().get()[0][0].value,
                    sent=jobs.where(filter=firestore.FieldFilter('state','==','sent')).count().get()[0][0].value,
                    simulated=jobs.where(filter=firestore.FieldFilter('state','==','simulated')).count().get()[0][0].value)
            row['settings']={field:config[field] for field in AutomationPreferences.model_fields if field in config}
            rows.append(row)
        return {'items':sorted(rows,key=lambda row:(row['name'].casefold(),row['id']))}
    @app.post('/api/v1/workspaces/{tid}/group-automations/{did}')
    def create_automation(tid:str,did:str,data:AutomationPreferences,session=Depends(current_session)):
        return service().configure_automation(session['uid'],tid,identifier(did),data,'create')
    @app.put('/api/v1/workspaces/{tid}/group-automations/{did}')
    def edit_automation(tid:str,did:str,data:AutomationPreferences,session=Depends(current_session)):
        return service().configure_automation(session['uid'],tid,identifier(did),data,'edit')
    @app.post('/api/v1/workspaces/{tid}/group-automations/{did}/remove')
    def remove_automation(tid:str,did:str,data:GroupRevision,session=Depends(current_session)):
        return service().configure_automation(session['uid'],tid,identifier(did),data,'remove')
    def group_connection(uid,tid,group):
        from .web_whatsapp import WebWhatsApp
        config=group.get('groupConfig') or {}
        cid=config.get('connection_id')
        if group['channel']!='whatsapp_group' or not cid or group.get('status')!='active':return None
        try:
            web=WebWhatsApp(app.state.operations)
            conn=web.ref(uid,tid,cid).get().to_dict() or {}
            if conn.get('provider')!='whatsapp_web':return None
            state=web.view(tid,cid,conn,include_qr=True)
            match=next((row for row in state['groups'] if row['id']==config.get('external_id')==group.get('address')),None)
            if match:return web.runtime(tid,cid,conn).get('photos',{}).get(match['id']),match['name'],state.get('number')
        except (AccessDenied,ValueError):return None
    @app.get('/api/v1/workspaces/{tid}/channels/{cid}/eligible-groups')
    def eligible(tid:str,cid:str,session=Depends(current_session)):
        items=service().eligible(session['uid'],tid,cid)
        return {'items':items,'real_groups_available':any(g.get('real_group') for g in items)}
    @app.post('/api/v1/workspaces/{tid}/groups')
    def create(tid:str,data:GroupInput,session=Depends(current_session)):return service().save(session['uid'],tid,data)
    @app.put('/api/v1/workspaces/{tid}/groups/{did}')
    def save(tid:str,did:str,data:GroupInput,session=Depends(current_session)):return service().save(session['uid'],tid,data,did)
    @app.put('/api/v1/workspaces/{tid}/groups/{did}/operation')
    def operate(tid:str,did:str,data:OperationInput,session=Depends(current_session)):
        return service().operate(session['uid'],tid,did,data,deferred=True)
    @app.get('/api/v1/workspaces/{tid}/groups/{did}/operation')
    def status(tid:str,did:str,session=Depends(current_session)):
        from .distribution import Distribution
        from .destinations import Destinations
        from .local_delivery import authorize,DispatchRejected
        uid=session['uid']
        group=Destinations(app.state.operations).get(session['uid'],tid,did)
        db=app.state.operations.db
        current=visible_mode(db,tid,did,group)
        blocker=None
        if current in {'manual','automated'}:
            config=group.get('groupConfig') or {}
            if group['channel']=='whatsapp_group' and not(config.get('consent') and config.get('local_sending')):
                blocker='Autorize os envios locais em Meus grupos.'
            elif group['channel']!='simulation':
                try:authorize(app.state.operations,uid,tid,group,group_id=did)
                except DispatchRejected as error:blocker=str(error)
                except (ValueError,AccessDenied):blocker='WhatsApp desconectado ou grupo indisponível na conexão.'
            if not blocker and current=='automated' and not db.collection('tenants').document(tid).collection('connections').document('shopee').get().exists:
                blocker='Conecte a Shopee para começar a buscar produtos.'
            elif not blocker and (current=='automated' or not group.get('operationRun')) and Distribution(app.state.operations).control(uid,tid).get('paused',True):
                blocker='Envios pausados na operação.'
            elif not blocker and app.state.repository.profile.name=='development':
                try:worker_ready=time()-(data_directory()/'worker.heartbeat').stat().st_mtime<90
                except OSError:worker_ready=False
                if not worker_ready:blocker='Serviço de automação indisponível. A fila será retomada quando ele voltar.'
        batch=None
        if group.get('operationRun'):
            command=db.collection('tenants').document(tid).collection('queueCommands').document(group['operationRun']).get().to_dict() or {}
            if command.get('deferred'):
                batch={field:command.get(field) for field in ('state','releasedCount')}
        return {'mode':current,'revision':group['revision'],'blocker':blocker,'batch':batch}
    @app.get('/api/v1/workspaces/{tid}/groups/{did}/identity')
    def identity(tid:str,did:str,session=Depends(current_session)):
        from .destinations import Destinations
        uid=session['uid']
        group=Destinations(app.state.operations).get(uid,tid,did)
        connection=group_connection(uid,tid,group)
        return {'name':connection[1] if connection else group['name'],
                'number':connection[2] if connection else None,'has_photo':bool(connection and connection[0]),
                'connected':bool(connection),'mode':visible_mode(app.state.operations.db,tid,did,group)}
    @app.get('/api/v1/workspaces/{tid}/groups/{did}/avatar')
    def avatar(tid:str,did:str,session=Depends(current_session)):
        from .destinations import Destinations
        from .group_photos import group_thumbnail
        uid=session['uid']
        group=Destinations(app.state.operations).get(uid,tid,did)
        connection=group_connection(uid,tid,group)
        if connection and connection[0]:
            result=group_thumbnail(tid,connection[0])
            if result:return Response(result,media_type='image/png',headers={'Cache-Control':'private, no-store'})
        raise HTTPException(status_code=404,detail='Foto de grupo indisponível.')
    @app.delete('/api/v1/workspaces/{tid}/groups/{did}')
    def remove(tid:str,did:str,session=Depends(current_session)):return service().archive(session['uid'],tid,did)
    @app.get('/api/v1/workspaces/{tid}/groups/{did}/activity')
    def activity(tid:str,did:str,session=Depends(current_session)):
        from .distribution import Distribution
        from .automations import Automations
        from .shopee_gate import availability
        distribution=Distribution(app.state.operations)
        tenant=distribution.tenant(session['uid'],tid)
        destination=distribution.dest.get(session['uid'],tid,did)
        jobs=distribution.db.collection('distributionJobs')
        for field,value in [('tenantId',tid),('destinationId',did),('workflow','automated')]:
            jobs=jobs.where(filter=firestore.FieldFilter(field,'==',value))
        profile=key('group-scout:'+did)[:32]
        aid=key('group-automation:'+did)[:32]
        schedule=distribution.db.collection('automationSchedules').document(key(tid+':'+aid)).get().to_dict() or {}
        coverage=Automations(app.state.operations).coverage(tid,did,destination,schedule)
        recent=schedule.get('lastResult') or {}
        phase=schedule.get('phase') if schedule.get('enabled') else 'not_scheduled' if mode(destination)=='automated' else 'paused'
        if phase in {'searching','analyzing','preparing'} and schedule.get('leaseUntil',now())<=now():phase='waiting'
        search_schedule=distribution.db.collection('scoutSchedules').document(key(tid+':'+profile)).get().to_dict() or {}
        confirmed=jobs.where(filter=firestore.FieldFilter('state','==','sent'))
        last_sent=next(iter(confirmed.order_by('completedAt',direction='DESCENDING').limit(1).stream()),None)
        return {
            'found':recent.get('found',recent.get('matched',0)),
            'eligible':recent.get('eligible',max(0,recent.get('matched',0)-recent.get('duplicates',0))),
            'queued':jobs.where(filter=firestore.FieldFilter('state','in',['pending','running'])).count().get()[0][0].value,
            'sent':confirmed.count().get()[0][0].value,
            'simulated':jobs.where(filter=firestore.FieldFilter('state','==','simulated')).count().get()[0][0].value,
            'review':jobs.where(filter=firestore.FieldFilter('state','==','review')).count().get()[0][0].value,
            'last_at':recent.get('at'),
            'matched':recent.get('matched') if recent else None,
            'prepared':recent.get('prepared'),
            'last_search':schedule.get('lastSearch'),
            'coverage':coverage,
            'integration_capacity':availability(tenant,now()),
            'last_sent':last_sent.get('completedAt') if last_sent else None,
            'next_search':schedule.get('dueAt') if schedule.get('enabled') else None,
            'phase':phase,
            'last':{k:recent.get(k,0) for k in ('queued','duplicates','rejected','errors','attempted')},
            'search_status':search_schedule.get('lastStatus'),
            'reasons':recent.get('reasons',{}),
            'rate_evidence':recent.get('rate_evidence') if phase=='shopee_rate' else None,
            'catalogue_error':recent.get('catalogue_error'),
        }
