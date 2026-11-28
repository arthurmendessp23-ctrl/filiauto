"""Durable simulated and local distribution. Transport acceptance is not delivery."""
from datetime import timedelta
from zoneinfo import ZoneInfo
from .group_operation import automation_access,permits,visible_mode
import secrets
from random import SystemRandom
from google.cloud import firestore
from google.api_core.exceptions import FailedPrecondition,GoogleAPICallError
from . import models
from .destinations import Destinations,evaluate,message,publication_capacity,workflow_settings
from .publication_schedule import after_interval,local_time,next_publication,open_window,timing_hold
from .operations import identifier
from .repository import now,key,AccessDenied
from .local_delivery import DispatchRejected, DispatchWindowClosed, PhotoDispatchRejected, POSTING_HOLDS, allowed,authorize
from .scout_niches import classify,known as known_niche
from .shopee import RequestWait
from .operational_logs import job_event
from .offer_media import MEDIA_WAIT, PhotoUnavailable, automatic_message, required as photo_required, stored_photo


def publication_key(offer):
    from .shopee import product_ids
    try:identity='shopee:'+':'.join(product_ids(offer.get('resolved_url') or offer.get('url','')))
    except ValueError:identity='manual:'+(offer.get('url') or offer.get('id') or offer.get('name',''))
    return key(identity)[:32]


def repeat_allowed(previous,offer,destination):
    if not previous:return True
    if previous.get('state') in {'running','unknown'}:return False
    old=previous.get('price_cents');new=offer['price_cents']
    if old is None or not previous.get('verified') or offer.get('source')!='shopee' or offer.get('verifiedAt',now()-timedelta(days=1))<now()-timedelta(minutes=15):return False
    delta=abs(new-old)
    minimum=destination.get('repeat_min_delta_cents');percent=destination.get('repeat_min_delta_percent')
    from decimal import Decimal
    return bool(delta and (minimum is not None or percent is not None) and (minimum is None or delta>=minimum) and (percent is None or Decimal(delta*100)>=Decimal(old)*Decimal(str(percent))))


def simulate_transport(job):
    return {'id':'sim-'+job['id'],'state':'simulated','real_delivery':False}

def manual_order(job, jid):
    return job.get('manualOrderAt') or job['createdAt'], job['createdAt'], jid


def automatic_order(job, jid, instant):
    position=job.get('automaticOrderAt')
    return (max(job['dueAt'],instant), not bool(job.get('expeditedAt')), position is None,
            position or job['dueAt'], -job.get('priority',0), job['createdAt'], jid)


def forecast_slot(earliest, expires, rules, timezone, usage):
    return next_publication(earliest,expires,rules.get('windows',[]),timezone,
                            lambda day:publication_capacity(rules,lambda:usage(day)))

def publication_waiting_jobs(db,tid,did,tx,*,resuming=False):
    query=db.collection('distributionJobs')
    for field,value in [('tenantId',tid),('destinationId',did),('workflow','automated'),('state','pending')]:
        query=query.where(filter=firestore.FieldFilter(field,'==',value))
    rows=[]
    for row in query.limit(100).stream(transaction=tx):
        job=row.to_dict();blocked=job.get('blocked')
        if not job.get('dispatchAttemptedAt') and (timing_hold(blocked) or (resuming and blocked=='mode_paused')):
            rows.append(row)
    return rows


def wake_publication_jobs(tx,rows,instant):
    for row in rows:
        job=row.to_dict()
        if job['expiresAt']<=instant:continue
        planned=job.get('calendarAt',instant) if job.get('request',{}).get('scheduled_at') else instant
        tx.update(row.reference,{'dueAt':max(instant,planned),'blocked':firestore.DELETE_FIELD})


class Distribution:
    def repair_publication_waits(self,*,tenant_id=None):
        schedules=self.db.collection('automationSchedules').where(filter=firestore.FieldFilter('enabled','==',True))
        if tenant_id:schedules=schedules.where(filter=firestore.FieldFilter('tenantId','==',tenant_id))
        for row in schedules.stream():
            schedule=row.to_dict()
            tid,aid=schedule['tenantId'],schedule['automationId']
            tenant=self.db.collection('tenants').document(tid)
            rule=tenant.collection('automations').document(aid).get().to_dict() or {}
            targets=rule.get('destination_ids',[])
            if len(targets)!=1 or aid!=key('group-automation:'+targets[0])[:32]:continue
            did=targets[0]
            @firestore.transactional
            def repair(tx):
                dest_ref=tenant.collection('destinations').document(did)
                group=dest_ref.get(transaction=tx).to_dict() or {}
                state=row.reference.get(transaction=tx).to_dict() or {}
                if group.get('operationMode')!='automated' or not state.get('enabled'):return
                instant=now()
                if not open_window(group.get('windows',[]),local_time(instant,group['timezone'])):return
                lane=dest_ref.collection('settings').document('dispatch').get(transaction=tx).to_dict() or {}
                confirmed=lane.get('confirmedAt')
                cadence=after_interval(instant,confirmed,group['interval_minutes'])
                jobs=publication_waiting_jobs(self.db,tid,did,tx)
                for job_ref in jobs:
                    job=job_ref.to_dict()
                    planned=job.get('calendarAt',instant) if job.get('request',{}).get('scheduled_at') else instant
                    slot=next_publication(max(cadence,planned),job['expiresAt'],group.get('windows',[]),group['timezone'],lambda _:True)
                    if slot and job['dueAt']>slot:
                        tx.update(job_ref.reference,{'dueAt':slot,'blocked':firestore.DELETE_FIELD})
            repair(self.db.transaction())

    def ensure_publication_history(self,uid,tid):
        tenant=self.tenant(uid,tid,True);marker=tenant.collection('settings').document('publicationHistory')
        state=marker.get().to_dict() or {}
        if state.get('ready'):return True
        query=tenant.collection('audit').where(filter=firestore.FieldFilter('action','in',['distribution.simulated','distribution.unknown'])).order_by('at').order_by('__name__')
        if state.get('cursor'):
            cursor=tenant.collection('audit').document(state['cursor']).get()
            if cursor.exists:query=query.start_after(cursor)
        rows=list(query.limit(50).stream())
        for event in rows:
            info=event.to_dict();jid=info.get('resource','')
            try:identifier(jid)
            except AccessDenied:continue
            job=self.db.collection('distributionJobs').document(jid).get().to_dict() or {}
            if job.get('tenantId')!=tid or job.get('state') not in {'simulated','unknown'} or not job.get('snapshot'):continue
            ref=tenant.collection('destinations').document(identifier(job['destinationId'])).collection('productPublications').document(publication_key(job['snapshot']))
            @firestore.transactional
            def project(tx):
                self.tenant(uid,tid,True,tx=tx);old=ref.get(transaction=tx).to_dict() or {}
                at=info.get('at') or job['createdAt']
                if old.get('state')=='running' or (old.get('at') and old['at']>=at):return
                tx.set(ref,{'state':job['state'],'price_cents':job['snapshot']['price_cents'],'verified':job['snapshot'].get('source')=='shopee','jobId':jid,'at':at,'real_delivery':False})
            project(self.db.transaction())
        @firestore.transactional
        def advance(tx):
            self.tenant(uid,tid,True,tx=tx);current=marker.get(transaction=tx).to_dict() or {}
            if current.get('ready'):return True
            if current.get('cursor')!=state.get('cursor'):return False
            ready=len(rows)<50
            tx.set(marker,{'ready':ready,'cursor':rows[-1].id if rows else state.get('cursor'),'updatedAt':now()})
            return ready
        return advance(self.db.transaction())
    def __init__(self,op,transport=None):self.op=op;self.p=op.platform;self.db=self.p.db;self.dest=Destinations(op);self.transport=transport
    def automation_guard(self,uid,tid,aid,tx=None):
        if not aid:return
        self.p.require(uid,tid,'automations',write=True,tx=tx)
        config=self.db.collection('tenants').document(tid).collection('automations').document(identifier(aid)).get(transaction=tx).to_dict() or {}
        if not config.get('enabled') or not config.get('consent'):raise AccessDenied
        if config.get('source')=='scout':self.p.require(uid,tid,'scout_automatic',write=True,tx=tx)
    def tenant(self,uid,tid,write=False,owner=False,tx=None):
        self.p.require(uid,tid,'distribution',write=write,owner=owner,tx=tx)
        return self.db.collection('tenants').document(tid)
    def control(self,uid,tid):
        return self.tenant(uid,tid).collection('settings').document('distribution').get().to_dict() or {'paused':True}
    def edit(self,uid,tid,jid,data):
        ref=self.db.collection('distributionJobs').document(identifier(jid))
        if data.scheduled_at and not now()-timedelta(minutes=5)<=data.scheduled_at<=now()+timedelta(days=366):raise ValueError('Programe até um ano à frente.')
        @firestore.transactional
        def save(tx):
            job=self.job(uid,tid,jid,True,tx)
            if job['state'] not in {'pending','review'} or job['fence']!=data.expected_fence:raise ValueError('A tarefa mudou ou já está sendo processada. Atualize a fila.')
            self.dest.get(uid,tid,job['destinationId'],tx)
            if job.get('automationId'):self.p.require(uid,tid,'automations',write=True,tx=tx)
            changes={'fence':secrets.token_hex(16),'state':'review','updatedAt':now()}
            if data.message is not None:
                link=job['snapshot'].get('url','')
                if link and link not in data.message:raise ValueError('Preserve o link de afiliado original na mensagem.')
                changes.update({'message':data.message,'operatorMessage':data.message})
            if data.priority is not None:changes['priority']=data.priority
            if data.scheduled_at:
                at=data.scheduled_at
                changes.update({'dueAt':at,'calendarAt':at,'expiresAt':at+timedelta(hours=24),'request':{**job['request'],'scheduled_at':at.isoformat(),'expires_at':(at+timedelta(hours=24)).isoformat()}})
            tx.update(ref,changes)
            return {'state':'review','fence':changes['fence']}
        return save(self.db.transaction())
    def release(self,uid,tid,data,*,deferred=False):
        tenant=self.tenant(uid,tid,True,True);ref=tenant.collection('queueCommands').document(data.request_key)
        @firestore.transactional
        def select(tx):
            self.tenant(uid,tid,True,True,tx)
            old=ref.get(transaction=tx).to_dict()
            if old:
                if old['count']!=data.count or old.get('destinationId')!=data.destination_id or old.get('workflow')!=data.workflow:raise ValueError('Esta referência já foi usada com outra quantidade ou grupo.')
                if old.get('deferred') and not deferred:raise ValueError('O lote está sendo preparado pelo Filiauto.')
                if old['state']!='queued':return old
            q=self.db.collection('distributionJobs').where(filter=firestore.FieldFilter('tenantId','==',tid)).where(filter=firestore.FieldFilter('state','in',['pending','review'])).order_by('dueAt').limit(500)
            managed=False
            if data.destination_id:
                destination=self.dest.get(uid,tid,data.destination_id,tx)
                managed='operationMode' in destination
                if managed and not permits(destination,{'workflow':'manual','manualReleaseKey':data.request_key}):
                    raise ValueError('O modo de envio deste grupo mudou. Atualize a tela.')
                q=q.where(filter=firestore.FieldFilter('destinationId','==',data.destination_id))
            if data.workflow:q=q.where(filter=firestore.FieldFilter('workflow','==',data.workflow))
            eligible = [j for j in q.stream(transaction=tx) if not j.to_dict().get('automationId') or (data.workflow=='manual' and j.to_dict().get('workflow')=='manual')]
            jobs = sorted(eligible, key=lambda j: manual_order(j.to_dict(),j.id) if data.workflow=='manual' else
                          (-j.to_dict().get('priority', 0), j.to_dict()['dueAt'], j.id))[:500 if managed else (data.count or 500)]
            value={**(old or {}),'ids':[j.id for j in jobs],'count':data.count,'destinationId':data.destination_id,'workflow':data.workflow,'state':'selected'}
            if old:tx.set(ref,value)
            else:tx.create(ref,value)
            return value
        command=select(self.db.transaction());outcomes=[]
        if command.get('deferred') and not deferred:
            raise ValueError('O lote está sendo preparado pelo Filiauto.')
        if deferred and command['state']!='selected':return
        offset=command.get('offset',0) if deferred else 0
        ids=command['ids'][offset:offset+8] if deferred else command['ids']
        released=command.get('releasedCount',0) if deferred else 0
        for jid in ids:
            @firestore.transactional
            def approve(tx):
                job=self.job(uid,tid,jid,True,tx)
                if job.get('manualReleaseKey')==data.request_key:return 'released'
                if job['state'] not in {'pending','review'} or (data.workflow and job.get('workflow')!=data.workflow):return 'skipped'
                dest=self.dest.get(uid,tid,job['destinationId'],tx)
                if not permits(dest,{'workflow':'manual','manualReleaseKey':data.request_key}) or dest.get('manualPaused'):return 'blocked'
                offer=tenant.collection('offers').document(job['offerId']).get(transaction=tx).to_dict() or {}
                if offer.get('updatedAt')!=job['offerRevision'] or job['expiresAt']<=now():return 'blocked'
                if not self.destination_matches(job,dest) and (not self.queue_binding(dest) or job.get('groupBinding')!=self.queue_binding(dest)):return 'blocked'
                if not allowed(self.op,uid,tid,dest,tx):return 'connection'
                if not self.dest.check(uid,tid,job['destinationId'],job['offerId'],tx=tx,workflow=job.get('workflow'))['rules_accepted']:return 'blocked'
                tx.update(self.db.collection('distributionJobs').document(jid),{'state':'pending','automationId':None,'manualReleaseKey':data.request_key,'destinationRevision':dest['revision'],'workflowRevision':self.workflow_revision(dest,job.get('workflow')),'manualReleased':True,'actor':uid,'fence':secrets.token_hex(16),
                    'dueAt':max(now().replace(second=0,microsecond=0),job.get('calendarAt') or now()),'blocked':firestore.DELETE_FIELD})
                return 'released'
            state=approve(self.db.transaction())
            if deferred and state=='connection':break
            outcomes.append({'id':jid,'state':state})
            released+=int(state=='released')
            if data.count is not None and released>=data.count:break
        if deferred:
            @firestore.transactional
            def progress(tx):
                previous=ref.get(transaction=tx).to_dict() or {}
                if previous.get('state')!='selected' or previous.get('offset',0)!=offset:return
                next_offset=offset+len(outcomes)
                complete=next_offset>=len(command['ids']) or (data.count is not None and released>=data.count)
                tx.update(ref,{'offset':next_offset,'releasedCount':released,'state':'complete' if complete else 'selected',
                    'workAt':now()+timedelta(seconds=15 if len(outcomes)<len(ids) and not complete else 0)})
            progress(self.db.transaction())
            return
        self.finish_group_command(uid,tid,data.destination_id,data.request_key)
        return {'results':outcomes,'real_delivery':False,'batch_limit':500,'notice':'Somente tarefas manuais selecionadas foram liberadas. Horários, intervalos, limites e deduplicação continuam válidos. Até 500 por comando; repita para lotes adicionais.'}

    def tick_group_release(self,*,tenant_id=None):
        commands=self.db.collection('tenants').document(tenant_id).collection('queueCommands') if tenant_id else self.db.collection_group('queueCommands')
        rows=commands.where(filter=firestore.FieldFilter('deferred','==',True)).where(
            filter=firestore.FieldFilter('state','in',['queued','selected'])).where(
            filter=firestore.FieldFilter('workAt','<=',now())).order_by('workAt').limit(1).get()
        if not rows:return False
        row=rows[0]
        command=row.to_dict()
        uid,tid,did=command['actor'],command['tenantId'],command['destinationId']
        try:
            self.p.actor_active(uid)
            group=self.dest.get(uid,tid,did)
            if not permits(group,{'workflow':'manual','manualReleaseKey':row.id}):
                raise ValueError('Operação pausada ou substituída.')
            if not allowed(self.op,uid,tid,group):
                row.reference.update({'workAt':now()+timedelta(seconds=15)})
                return True
            self.release(uid,tid,models.QueueRelease(destination_id=did,request_key=row.id,
                         count=command['count'],workflow='manual'),deferred=True)
        except (AccessDenied,ValueError):
            @firestore.transactional
            def cancel(tx):
                current=row.reference.get(transaction=tx).to_dict() or {}
                if current.get('state') in {'queued','selected'}:tx.update(row.reference,{'state':'aborted'})
            cancel(self.db.transaction())
        return True

    def finish_group_command(self,uid,tid,did,request_key):
        tenant=self.tenant(uid,tid,True,True)
        @firestore.transactional
        def finish(tx):
            self.tenant(uid,tid,True,True,tx)
            group=self.dest.get(uid,tid,did,tx) if did else {}
            command=tenant.collection('queueCommands').document(request_key)
            existing=command.get(transaction=tx).to_dict()
            if existing and existing.get('deferred'):return
            if existing:
                tx.update(command,{'state':'complete'})
            elif group.get('operationRun')==request_key:
                tx.set(command,{'state':'complete','destinationId':did,'workflow':'manual','ids':[],'count':None})
            if 'operationMode' not in group and existing:
                tx.set(tenant.collection('settings').document('distribution'),{'manualOverride':True,'manualOnlyReleased':True,'actor':uid,'updatedAt':now()},merge=True)
        finish(self.db.transaction())

    def pause_manual(self, uid, tid, did, paused):
        tenant = self.tenant(uid, tid, True, True)
        @firestore.transactional
        def update(tx):
            self.tenant(uid, tid, True, True, tx)
            self.dest.get(uid, tid, did, tx)
            tx.update(tenant.collection('destinations').document(did), {'manualPaused': paused})
        update(self.db.transaction())
        return {'paused': paused}

    def promote_group_queue(self, uid, tid, did, aid, guard, limit):
        """Release only this group's explicitly queued jobs. Never scan the offer library."""
        tenant = self.tenant(uid, tid, True)
        query = self.db.collection('distributionJobs')
        for field, value in [('tenantId', tid), ('destinationId', did), ('state', 'review'), ('workflow', 'manual')]:
            query = query.where(filter=firestore.FieldFilter(field, '==', value))
        rows = sorted(query.order_by('dueAt').limit(100).stream(), key=lambda row: -row.to_dict().get('priority', 0))
        released = 0
        for row in rows:
            @firestore.transactional
            def promote(tx):
                guard(tx)
                job = self.job(uid, tid, row.id, True, tx)
                dest = self.dest.get(uid, tid, did, tx)
                if job['state'] != 'review' or job.get('automationId') not in {None, aid} or job.get('workflow')!='manual' or job['expiresAt'] <= now():return False
                if (dest.get('groupConfig') or {}).get('offer_mode')=='separate' and job.get('origin') not in {'manual_link','manual_scout'}:
                    return False
                if job.get('state') == 'review' and job.get('error'):return False
                if not permits(dest,{'workflow':'manual'}):return False
                binding = self.queue_binding(dest)
                if job.get('destinationRevision') != dest['revision'] and (not binding or job.get('groupBinding') != binding):return False
                if not allowed(self.op, uid, tid, dest, tx):return False
                offer = tenant.collection('offers').document(job['offerId']).get(transaction=tx).to_dict() or {}
                if offer.get('updatedAt') != job['offerRevision']:return False
                if not self.dest.check(uid,tid,did,job['offerId'],tx=tx,workflow='manual')['rules_accepted']:return False
                tx.update(row.reference, {'state':'pending','actor':uid,'automationId':aid,
                                           'destinationRevision':dest['revision'],'workflowRevision':self.workflow_revision(dest,'manual'),'fence':secrets.token_hex(16)})
                return True
            if promote(self.db.transaction()):released += 1
            if released >= limit:break
        return released

    @staticmethod
    def queue_binding(destination):
        config = destination.get('groupConfig') or {}
        if config.get('connection_id') and config.get('external_id'):
            return key(json_key(destination['channel'], config['connection_id'], config['external_id']))
        return None
    @staticmethod
    def workflow_revision(dest, workflow):
        config = dest.get('groupConfig') or {}
        if not workflow or config.get('offer_mode') != 'separate':return None
        shared = [Distribution.queue_binding(dest), dest.get('status'),
                  dest.get('repeat_min_delta_cents'), dest.get('repeat_min_delta_percent'), config.get('local_sending'),
                  config.get('consent'), dest.get('timezone')]
        if workflow == 'manual':
            shared += [config.get('manual_interval_minutes') or 30, config.get('manual_start'),
                       config.get('manual_end'), config.get('manual_daily_limit')]
        else:
            shared += [dest.get('windows'),dest.get('daily_limit')]
            shared += [config.get(field) for field in ('interval_minutes','niche','minimum_cents','maximum_cents',
                       'minimum_rate_percent','minimum_commission_cents','minimum_discount_percent','order','approval','image','message_template')]
        return key(json_key(*shared))

    @classmethod
    def destination_matches(cls, job, dest):
        revision = cls.workflow_revision(dest, job.get('workflow'))
        return (revision is not None and revision == job.get('workflowRevision')) or dest['revision'] == job['destinationRevision']

    @classmethod
    def may_rebind_automatic(cls, job, dest):
        binding=cls.queue_binding(dest)
        return bool(binding and binding==job.get('groupBinding') and job.get('workflow')=='automated'
                    and dest.get('operationMode')=='automated' and job.get('state')=='pending'
                    and job.get('automationId')==key('group-automation:'+job['destinationId'])[:32]
                    and not job.get('dispatchAttemptedAt') and not job.get('attempts',0))

    def set_control(self,uid,tid,paused):
        tenant=self.tenant(uid,tid,True,True)
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,True,tx)
            tx.set(tenant.collection('settings').document('distribution'),{'paused':paused,'actor':uid,'updatedAt':now()})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'distribution.paused' if paused else 'distribution.resumed','resource':tid,'at':now()})
        save(self.db.transaction())
        return {'paused':paused,'notice':'Somente grupos com autorização explícita executam. Retomada pode levar até um minuto.'}
    def job(self,uid,tid,jid,write=False,tx=None):
        self.tenant(uid,tid,write,tx=tx)
        data=self.db.collection('distributionJobs').document(identifier(jid)).get(transaction=tx).to_dict()
        if not data or data['tenantId']!=tid:raise AccessDenied
        return data
    def page(self,uid,tid,before='',destination_id='',state='',workflow='',upcoming=False):
        self.tenant(uid,tid)
        if upcoming and destination_id and workflow in {'manual','automated'}:
            states=['pending','review','running'] if workflow=='manual' else ['pending','running']
            pending=self.group_queue(tid,identifier(destination_id),workflow).where(
                filter=firestore.FieldFilter('state','in',states))
            rows=pending.order_by('createdAt').limit(500).get()
            instant=now()
            rows.sort(key=lambda row:manual_order(row.to_dict(),row.id) if workflow=='manual'
                      else automatic_order(row.to_dict(),row.id,instant))
            if before:
                index=next((i for i,row in enumerate(rows) if row.id==before),None)
                if index is None:raise ValueError('A fila mudou. Atualize a lista para continuar.')
                rows=rows[index+1:]
            return {'items':[{'id':row.id,**row.to_dict()} for row in rows[:20]],
                    'next_cursor':rows[19].id if len(rows)>20 else None}
        query=self.db.collection('distributionJobs').where(filter=firestore.FieldFilter('tenantId','==',tid))
        if destination_id:query=query.where(filter=firestore.FieldFilter('destinationId','==',identifier(destination_id)))
        legacy_review = workflow=='unclassified'
        if legacy_review:
            query=query.where(filter=firestore.FieldFilter('state','in',['review','pending','running']))
        elif workflow:
            query=query.where(filter=firestore.FieldFilter('workflow','==',workflow))
        if state:query=query.where(filter=firestore.FieldFilter('state','==',state))
        query=query.order_by('createdAt',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=self.db.collection('distributionJobs').document(identifier(before)).get()
            if not cursor.exists or cursor.to_dict().get('tenantId')!=tid:raise AccessDenied
            if destination_id and cursor.to_dict()['destinationId']!=destination_id:raise AccessDenied
            if state and cursor.to_dict()['state']!=state:raise AccessDenied
            if workflow and not legacy_review and cursor.to_dict().get('workflow')!=workflow:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        # No credentials, recipient numbers or provider response bodies are persisted here.
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20] if not legacy_review or not r.to_dict().get('workflow')],'next_cursor':rows[19].id if len(rows)>20 else None}
    def group_queue(self,tid,did,workflow):
        query=self.db.collection('distributionJobs')
        for field,value in [('tenantId',tid),('destinationId',did),('workflow',workflow)]:
            query=query.where(filter=firestore.FieldFilter(field,'==',value))
        return query

    @staticmethod
    def dismissed(group,offer,instant,tx=None):
        marker=group.collection('queueDismissals').document(publication_key(offer)).get(transaction=tx).to_dict() or {}
        return marker.get('until',instant)>instant

    def removal_options(self,uid,tid,did,workflow):
        self.tenant(uid,tid,True)
        self.dest.get(uid,tid,did)
        states=['pending','review'] if workflow=='manual' else ['pending']
        query=self.group_queue(tid,did,workflow).where(filter=firestore.FieldFilter('state','in',states))
        rows=query.order_by('createdAt').limit(501).get()
        if len(rows)>500:raise ValueError('Há mais de 500 ofertas. Retire itens individuais antes de usar a seleção em lote.')
        return {'items':[{'id':row.id,'name':job['snapshot']['name'],'price_cents':job['snapshot']['price_cents'],
                          'photo_asset':job['snapshot'].get('photo_asset')}
                         for row in rows if not (job:=row.to_dict()).get('dispatchAttemptedAt')]}

    def remove_pending(self,uid,tid,did,workflow,job_ids):
        tenant=self.tenant(uid,tid,True)
        self.dest.get(uid,tid,did)
        refs=[self.db.collection('distributionJobs').document(identifier(jid)) for jid in dict.fromkeys(job_ids)]
        def scoped(job):
            return job and (job.get('tenantId'),job.get('destinationId'),job.get('workflow'))==(tid,did,workflow)
        if any(not scoped(row.to_dict()) for row in self.db.get_all(refs)):raise AccessDenied
        result={'removed':[],'in_progress':[],'unavailable':[]}
        group=tenant.collection('destinations').document(did)
        lane_ref=group.collection('settings').document('dispatch')
        schedule_ref=self.db.collection('automationSchedules').document(key(tid+':'+key('group-automation:'+did)[:32]))
        eligible={'pending','review'} if workflow=='manual' else {'pending'}
        for offset in range(0,len(refs),50):
            @firestore.transactional
            def remove(tx):
                self.tenant(uid,tid,True,tx=tx)
                self.dest.get(uid,tid,did,tx)
                lane=lane_ref.get(transaction=tx).to_dict() or {}
                schedule=(schedule_ref.get(transaction=tx).to_dict() or {}) if workflow=='automated' else {}
                rows=list(self.db.get_all(refs[offset:offset+50],transaction=tx))
                outcome={name:[] for name in result}
                instant=now()
                for row in rows:
                    job=row.to_dict()
                    if not scoped(job):raise AccessDenied
                    if job['state']=='running' or (job['state'] in eligible and job.get('dispatchAttemptedAt')):
                        outcome['in_progress'].append(row.id)
                        continue
                    if job['state'] not in eligible:
                        outcome['unavailable'].append(row.id)
                        continue
                    tx.update(row.reference,{'state':'cancelled','removedFromQueue':True,'cancelledAt':instant,
                                             'fence':secrets.token_hex(16),'blocked':firestore.DELETE_FIELD})
                    if workflow=='automated':
                        marker=group.collection('queueDismissals').document(publication_key(job['snapshot']))
                        tx.set(marker,{'until':instant+timedelta(minutes=30),'removedAt':instant,'jobId':row.id})
                    outcome['removed'].append(row.id)
                if outcome['removed']:
                    expedited={key:firestore.DELETE_FIELD for key in ('expeditedJobId','autoExpeditedJobId') if lane.get(key) in outcome['removed']}
                    if expedited:tx.update(lane_ref,expedited)
                    if schedule.get('enabled') and schedule.get('leaseUntil',instant)<=instant and schedule.get('phase') in {None,'stocked','refilling','empty','waiting'}:
                        tx.update(schedule_ref,{'dueAt':instant,'refilling':True})
                    tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'distribution.removed_from_queue',
                              'resource':did,'workflow':workflow,'jobs':outcome['removed'],'at':firestore.SERVER_TIMESTAMP})
                return outcome
            for name,ids in remove(self.db.transaction()).items():result[name].extend(ids)
        return result

    def reorder_manual(self,uid,tid,did,*,first=None):
        return self.reorder(uid,tid,did,'manual',first=first)

    def reorder(self,uid,tid,did,workflow,*,first=None):
        tenant=self.tenant(uid,tid,True)
        @firestore.transactional
        def reorder(tx):
            self.tenant(uid,tid,True,tx=tx)
            dest=self.dest.get(uid,tid,did,tx)
            if dest['status']!='active':raise ValueError('Escolha um grupo ativo.')
            run=dest.get('operationRun')
            if run:
                command=tenant.collection('queueCommands').document(run).get(transaction=tx).to_dict() or {}
                if command.get('deferred') and command.get('state') in {'queued','selected'}:
                    raise ValueError('Aguarde a preparação do lote antes de reordenar.')
            settings=tenant.collection('destinations').document(did).collection('settings')
            lane=settings.document('dispatch').get(transaction=tx).to_dict() or {}
            manual=workflow=='manual'
            if not manual:
                self.p.require(uid,tid,'automations',write=True,tx=tx)
                self.p.require(uid,tid,'scout_automatic',write=True,tx=tx)
                if not dest.get('groupConfig'):raise AccessDenied
            tail_ref=settings.document('manualOrder')
            tail=(tail_ref.get(transaction=tx).to_dict() or {}) if manual else {}
            states=['pending','review'] if manual else ['pending']
            queue=self.group_queue(tid,did,workflow).where(filter=firestore.FieldFilter('state','in',states))
            instant=now()
            candidates=[]
            rows=queue.order_by('createdAt').limit(501).get(transaction=tx)
            if len(rows)>500:raise ValueError('Há mais de 500 ofertas na fila. Conclua parte dela antes de alterar a ordem.')
            for row in rows:
                job=row.to_dict()
                if (job.get('expiresAt',instant)<=instant or job.get('dispatchAttemptedAt') or job['request'].get('scheduled_at')
                        or (job.get('artJobId') and not job.get('mediaId')) or row.id==lane.get('expeditedJobId')
                        or (not manual and job.get('expeditedAt'))):
                    continue
                candidates.append((row,manual_order(job,row.id) if manual else automatic_order(job,row.id,instant)))
            ordered=sorted(candidates,key=lambda entry:entry[1])
            rows=[row for row,_ in ordered]
            if not first and len(rows)<2:return {'reordered':len(rows)}
            if first:
                selected=next((row for row in rows if row.id==first),None)
                if selected is None:raise ValueError('Esta oferta não pode ser reordenada.')
                rows.remove(selected)
                rows.insert(0,selected)
            elif len(rows)>1:
                original=rows.copy()
                SystemRandom().shuffle(rows)
                if rows==original:rows=rows[1:]+rows[:1]
            # Position timestamps are independent of scheduled times or transport state.
            previous=None
            for index,(row,(_,position)) in enumerate(zip(rows,ordered)):
                if manual:
                    at=max(position[0],previous+timedelta(microseconds=1)) if previous else position[0]
                else:
                    at=instant+timedelta(microseconds=index)
                tx.update(row.reference,{'manualOrderAt' if manual else 'automaticOrderAt':at})
                previous=at
            if manual and previous and previous>tail.get('lastAt',previous-timedelta(microseconds=1)):
                tx.set(tail_ref,{'lastAt':previous})
            return {'reordered':len(rows)}
        return reorder(self.db.transaction())

    def next_manual_due(self,tid,did,destination,instant,*,tx=None,actor=None):
        query=self.group_queue(tid,did,'manual').where(filter=firestore.FieldFilter('state','==','pending')).order_by('createdAt').limit(500)
        candidates=[]
        for row in query.stream(transaction=tx):
            job=row.to_dict()
            planned=job.get('calendarAt',job['createdAt']) if job.get('request',{}).get('scheduled_at') else job['createdAt']
            if (not actor or job.get('actor')==actor) and job.get('expiresAt',instant)>instant and planned<=instant and permits(destination,job):
                candidates.append(row)
        return min(candidates,key=lambda row:manual_order(row.to_dict(),row.id),default=None)

    def ordered_automated_due(self,tid,did,instant,actor=None):
        query=self.group_queue(tid,did,'automated').where(filter=firestore.FieldFilter('state','==','pending'))
        if actor:query=query.where(filter=firestore.FieldFilter('actor','==',actor))
        rows=query.where(filter=firestore.FieldFilter('dueAt','<=',instant)).order_by('dueAt').limit(500).get()
        live=[row for row in rows if row.to_dict().get('expiresAt',instant)>instant]
        return iter(sorted(live,key=lambda row:automatic_order(row.to_dict(),row.id,instant)))

    def active_reservation(self,lane,tid,did,destination,instant,tx=None,*,actor=None,workflow='manual'):
        jid=lane.get('expeditedJobId' if workflow=='manual' else 'autoExpeditedJobId')
        if not jid:return None
        row=self.db.collection('distributionJobs').document(jid).get(transaction=tx)
        job=row.to_dict() or {}
        if (job.get('tenantId')==tid and job.get('destinationId')==did and
                (not actor or job.get('actor')==actor) and job.get('state')=='pending' and job.get('workflow')==workflow and
                job.get('expiresAt',instant)>instant and permits(destination,job)):
            return row
        return None
    @staticmethod
    def paused(control,destination,job):
        manual=not job.get('automationId')
        released=manual and job.get('manualReleased')
        override=released and (control.get('manualOverride') or
            bool(destination.get('operationRun') and destination['operationRun']==job.get('manualReleaseKey')))
        return bool((control.get('paused',True) and not override) or
                    (manual and (destination.get('manualPaused') or
                     ('operationMode' not in destination and control.get('manualOnlyReleased') and not released))))
    def schedule(self,uid,tid,did,workflow):
        tenant=self.tenant(uid,tid)
        destination=self.dest.get(uid,tid,did)
        rules=workflow_settings(destination,workflow)
        current=now()
        interval=timedelta(minutes=rules['interval_minutes'])
        timezone=ZoneInfo(rules['timezone'])
        output={'server_time':current,'interval_minutes':rules['interval_minutes'],'timezone':rules['timezone'],
                'status':'empty','slots':{},'next_id':None,'advance_ids':[],'advance_blockers':{}}
        if visible_mode(self.db,tid,did,destination)!=workflow:return {**output,'status':'paused'}
        if destination['channel']!='simulation':
            try:authorize(self.op,uid,tid,destination,group_id=did)
            except DispatchRejected as error:return {**output,'status':error.code}
            except (ValueError,AccessDenied):return {**output,'status':'disconnected'}
        if self.preparing(tenant,destination):return {**output,'status':'preparing'}
        group=tenant.collection('destinations').document(did)
        lane=group.collection('settings').document('dispatch').get().to_dict() or {}
        if lane.get('leaseUntil',current)>current:
            running=self.db.collection('distributionJobs').document(lane['jobId']).get().to_dict() or {}
            sending=running.get('state')=='running'
            return {**output,'status':'sending' if sending else 'waiting_transport',
                    'reservation_until':lane['leaseUntil'],'previous_uncertain':running.get('state')=='unknown'}
        control=tenant.collection('settings').document('distribution').get().to_dict() or {}
        root=self.group_queue(tid,did,workflow)
        pending=root.where(filter=firestore.FieldFilter('state','==','pending')).order_by('dueAt').order_by('priority',direction='DESCENDING').limit(500).get()
        reservation=self.active_reservation(lane,tid,did,destination,current,workflow=workflow)
        reserved=reservation.id if reservation else None
        output['expedited_id']=reserved
        if workflow=='manual':
            def planned_order(row):
                job=row.to_dict()
                explicit=job.get('request',{}).get('scheduled_at')
                date=job.get('calendarAt',current) if explicit else current
                return row.id!=reserved,max(date,current),manual_order(job,row.id)
            pending.sort(key=planned_order)
        else:
            pending.sort(key=lambda row:(row.id!=reserved,automatic_order(row.to_dict(),row.id,current)))
        refs={row.get('offerId'):tenant.collection('offers').document(row.get('offerId')) for row in pending}
        offers={row.id:row.to_dict() for row in self.db.get_all(list(refs.values())) if row.exists} if refs else {}
        publications=group.collection('productPublications')
        ledger_refs=[publications.document(oid) for oid in {publication_key(offer) for offer in offers.values()}]
        ledger={row.id:row.to_dict() for row in self.db.get_all(ledger_refs) if row.exists} if ledger_refs else {}
        niche_refs=[tenant.collection('niches').document(nid) for nid in rules.get('niche_ids',[])]
        niches=[row.to_dict() for row in self.db.get_all(niche_refs) if row.exists] if niche_refs else []
        review=root.where(filter=firestore.FieldFilter('state','==','review')).limit(1).get() if workflow=='manual' else []
        days={}
        def daily(day):
            if day not in days:days[day]=group.collection('usage').document(day).get().to_dict() or {}
            return days[day]
        consumed={}
        def usage(day):return daily(day).get('count',0)+consumed.get(day,0)
        local=local_time(current,timezone)
        inside_window=open_window(rules.get('windows',[]),local)
        today=local.date().isoformat()
        last=lane.get('confirmedAt') or daily(today).get('lastAt')
        earliest=after_interval(current,last,rules['interval_minutes'])
        may_advance=((workflow=='manual' or earliest<=current) and inside_window
                     and publication_capacity(rules,lambda:usage(today)))
        output['status']='approval' if review else 'empty'
        authorized={}
        for row in pending:
            job=row.to_dict()
            if not permits(destination,job) or not (self.destination_matches(job,destination) or self.may_rebind_automatic(job,destination)):
                output['advance_blockers'][row.id]='A oferta ainda precisa ser liberada ou revisada neste grupo.'
                continue
            if self.paused(control,destination,job):
                if not output['slots']:output['status']='paused'
                continue
            aid=job.get('automationId')
            if aid not in authorized:
                try:self.automation_guard(uid,tid,aid);authorized[aid]=True
                except AccessDenied:authorized[aid]=False
            if not authorized[aid]:continue
            expiry=job.get('expiresAt',current)
            if expiry<=current:continue
            offer=offers.get(job['offerId'])
            if not offer or offer.get('updatedAt')!=job['offerRevision'] or offer.get('status','draft')!='draft':
                output['advance_blockers'][row.id]='Revise os dados atuais da oferta.'
                continue
            check=evaluate(rules,offer,niches,at=current)
            if not check['rules_accepted']:
                output['advance_blockers'][row.id]=check['rejected_reasons'][0]
                continue
            niche=(destination.get('groupConfig') or {}).get('niche','')
            if workflow=='automated' and (destination.get('operationMode')=='automated' or known_niche(niche)) and classify(niche,offer)!='compatible':
                output['advance_blockers'][row.id]='Tipo de produto incompatível ou não confirmado para o nicho.'
                continue
            if not repeat_allowed(ledger.get(publication_key(offer)),offer,destination):
                output['advance_blockers'][row.id]='Produto já publicado ou com resultado incerto.'
                continue
            waiting_for_price=job.get('blocked') in {'price_verification','shopee_rate','shopee_busy','plan_quota','photo_unavailable'}
            if workflow=='manual' and reserved and reserved!=row.id:
                output['advance_blockers'][row.id]='Há outra oferta antecipada neste grupo.'
            elif may_advance and not job.get('dispatchAttemptedAt') and not (waiting_for_price and job['dueAt']>current):
                output['advance_ids'].append(row.id)
            elif workflow=='manual':
                output['advance_blockers'][row.id]='A oferta já tem uma tentativa registrada.' if job.get('dispatchAttemptedAt') else 'Aguarde o horário permitido e a disponibilidade do grupo.'
            slot=forecast_slot(max(earliest,job['dueAt']),expiry,rules,timezone,usage)
            if slot is None:
                if not output['slots']:output['status']='no_slot' if inside_window else 'window'
                continue
            output['slots'][row.id]=slot
            if output['next_id'] is None:
                output['next_id']=row.id
                output['status']='scheduled' if inside_window else 'window'
                if workflow=='automated' and output['status']=='scheduled' and waiting_for_price:
                    output.update(status=job['blocked'],retry_at=job['dueAt'])
            day=slot.astimezone(timezone).date().isoformat()
            consumed[day]=consumed.get(day,0)+1
            earliest=slot+interval
        if workflow=='automated' and output['status']=='empty' and output['advance_blockers']:
            output['status']='review'
        return output
    @staticmethod
    def preparing(tenant,group,tx=None):
        run=group.get('operationRun')
        if not run:return False
        command=tenant.collection('queueCommands').document(run).get(transaction=tx).to_dict() or {}
        return bool(command.get('deferred') and command.get('state')!='complete')
    def expedite(self,uid,tid,jid):
        tenant=self.tenant(uid,tid,True,owner=True)
        self.p.actor_active(uid)
        ref=self.db.collection('distributionJobs').document(identifier(jid))
        @firestore.transactional
        def prioritize(tx):
            self.tenant(uid,tid,True,owner=True,tx=tx)
            job=self.job(uid,tid,jid,True,tx)
            instant=now()
            if job.get('state')!='pending' or job.get('workflow') not in {'manual','automated'} or job.get('dispatchAttemptedAt') or job['expiresAt']<=instant:
                raise ValueError('Só é possível antecipar ofertas pendentes e liberadas.')
            did=job['destinationId']
            dest=self.dest.get(uid,tid,did,tx)
            control=tenant.collection('settings').document('distribution').get(transaction=tx).to_dict() or {}
            if not permits(dest,job) or self.paused(control,dest,job) or self.preparing(tenant,dest,tx):
                raise ValueError('Inicie este modo de envio no grupo antes de antecipar uma oferta.')
            self.automation_guard(uid,tid,job.get('automationId'),tx)
            if dest['channel']!='simulation':authorize(self.op,uid,tid,dest,tx,group_id=did)
            group=tenant.collection('destinations').document(did)
            lane_ref=group.collection('settings').document('dispatch')
            lane=lane_ref.get(transaction=tx).to_dict() or {}
            if lane.get('leaseUntil',instant)>instant:raise ValueError('Aguarde a publicação em andamento.')
            offer=tenant.collection('offers').document(job['offerId']).get(transaction=tx).to_dict()
            check=self.dest.check(uid,tid,did,job['offerId'],at=instant,tx=tx,workflow=job.get('workflow'))
            if not offer or offer['updatedAt']!=job['offerRevision'] or not (self.destination_matches(job,dest) or self.may_rebind_automatic(job,dest)) or not check['rules_accepted']:
                raise ValueError('A oferta ou as regras mudaram. Revise antes de enviar.')
            if job.get('blocked') in {'price_verification','shopee_rate','shopee_busy','plan_quota','photo_unavailable'} and job['dueAt']>instant:
                raise ValueError('Aguarde a confirmação dos dados pela Shopee antes de antecipar a oferta.')
            if (offer.get('source')=='shopee' and 'operationMode' not in dest and job.get('workflow')!='automated' and
                    offer.get('verifiedAt',instant-timedelta(days=1))<instant-timedelta(minutes=15)):
                raise ValueError('Consulta comercial vencida. Revalide a oferta antes de enviar.')
            previous=group.collection('productPublications').document(publication_key(offer)).get(transaction=tx).to_dict()
            if not repeat_allowed(previous,offer,dest):raise ValueError('Produto já publicado ou com resultado incerto.')
            workflow=job['workflow']
            reservation=self.active_reservation(lane,tid,did,dest,instant,tx,workflow=workflow)
            if reservation:
                if reservation.id==jid:return {'state':'pending','due_at':job['dueAt'],'timezone':dest['timezone']}
                raise ValueError('Há outra oferta antecipada neste grupo.')
            rules=workflow_settings(dest,workflow)
            def usage(day):
                return (group.collection('usage').document(day).get(transaction=tx).to_dict() or {}).get('count',0)
            current_usage=group.collection('usage').document(check['date_key']).get(transaction=tx).to_dict() or {}
            confirmed=lane.get('confirmedAt') or current_usage.get('lastAt')
            earliest=after_interval(instant,confirmed,rules['interval_minutes'])
            if job.get('request',{}).get('scheduled_at'):earliest=max(earliest,job.get('calendarAt',earliest))
            due=forecast_slot(earliest,job['expiresAt'],rules,dest['timezone'],usage)
            if due is None:raise ValueError('A oferta vence antes do próximo horário permitido.')
            field='expeditedJobId' if workflow=='manual' else 'autoExpeditedJobId'
            tx.set(lane_ref,{field:jid},merge=True)
            tx.update(ref,{'dueAt':due,'expeditedAt':instant,'blocked':firestore.DELETE_FIELD})
            job_event(self.db,'expedited',{'id':jid,**job},tx,due_at=due,timezone=dest['timezone'],confirmed_at=confirmed)
            return {'state':'pending','due_at':due,'timezone':dest['timezone']}
        return prioritize(self.db.transaction())
    def refresh_queued_price(self,ref,job):
        uid,tid=job['actor'],job['tenantId']
        offer_ref=self.db.collection('tenants').document(tid).collection('offers').document(job['offerId'])
        original=offer_ref.get().to_dict() or {}
        terms=('price_cents','maximum_price_cents','rate_percent','commission_cents','discount_percent')
        verified=None
        wait=None
        try:
            self.p.actor_active(uid)
            self.automation_guard(uid,tid,job.get('automationId'))
            fresh=self.op.lookup(uid,tid,original['url'],catalogue_url=original.get('resolved_url'),include_photo=False)
            if (publication_key(fresh)==publication_key(original) and not (original.get('conditions') or {}).get('confirmed')
                    and (job.get('workflow')!='automated' or not job.get('managedNiche') or classify(job['managedNiche'],fresh)=='compatible')
                    and all(fresh.get(k)==original.get(k) for k in terms)):
                verified=fresh['verifiedAt']
        except RequestWait as error:
            wait=error
        except (KeyError,ValueError,AccessDenied):
            pass
        @firestore.transactional
        def confirm(tx):
            self.tenant(uid,tid,True,tx=tx)
            self.automation_guard(uid,tid,job.get('automationId'),tx)
            current=ref.get(transaction=tx).to_dict() or {}
            offer=offer_ref.get(transaction=tx).to_dict() or {}
            if (current.get('state')!='pending' or current.get('fence')!=job['fence'] or
                    offer.get('updatedAt')!=job['offerRevision']):return
            if verified:
                tx.update(offer_ref,{'verifiedAt':verified})
                tx.update(ref,{'dueAt':job['dueAt'],'blocked':firestore.DELETE_FIELD})
            elif wait:
                tx.update(ref,{'dueAt':max(now()+timedelta(seconds=2),wait.retry_at),'blocked':wait.code})
            else:
                tx.update(ref,{'state':'review','error':'Os dados comerciais mudaram ou não puderam ser confirmados. Revise a oferta.'})
        try:confirm(self.db.transaction())
        except AccessDenied:pass
    def enqueue(self,uid,tid,data,*,guard=None,automation_id=None,correlation=None,require_photo=False):
        tenant=self.tenant(uid,tid,True)
        did=identifier(data.destination_id);oid=identifier(data.offer_id)
        if data.scheduled_at and data.scheduled_at>now()+timedelta(days=366):raise ValueError('Agende no máximo um ano à frente.')
        base=max(now(),data.scheduled_at or now());expires=data.expires_at or base+timedelta(hours=24)
        if expires<=base or expires>base+timedelta(days=7):raise ValueError('A validade deve terminar após o agendamento e em até sete dias.')
        workflow = 'manual'
        if automation_id:
            automation=tenant.collection('automations').document(identifier(automation_id)).get().to_dict() or {}
            if automation.get('source')!='library':workflow='automated'
        check=self.dest.check(uid,tid,did,oid,workflow=workflow)
        dest=self.dest.get(uid,tid,did)
        if data.stage_only and (not data.require_review or automation_id):
            raise ValueError('Preparar a fila não libera uma publicação.')
        if not allowed(self.op,uid,tid,dest) and not (data.stage_only and self.queue_binding(dest)):raise ValueError('Conecte o WhatsApp e autorize envios locais nas configurações deste grupo.')
        if not check['rules_accepted']:raise ValueError('Revise a oferta: '+'; '.join(check['rejected_reasons']))
        offer=self.op.draft(uid,tid,oid,write=True)
        # Same offer revision + destination + day + scheduled instant cannot create duplicate work.
        stamp=(data.scheduled_at or now()).isoformat() if data.scheduled_at else now().date().isoformat()
        identity=[tid,did,oid,str(offer['updatedAt']),stamp,data.art,data.format]
        if workflow=='automated' and dest.get('operationMode')=='automated' and not data.require_review:
            # A new explicit start can prepare a fresh task without releasing an old review.
            identity.append(str(dest.get('operationStartedAt')))
        jid=key(json_key(*identity))[:32]
        ref=self.db.collection('distributionJobs').document(jid)
        suggested=None
        styled_copy=None
        ai_evidence={}
        trace={'operation':tid,'group':did,'automation':automation_id,'offer':oid,'correlation':correlation}
        if require_photo and workflow=='automated' and offer.get('source')=='shopee' and not ref.get().exists:
            from .ai import AI
            from .message_preferences import MessagePreferences
            preferences=MessagePreferences(self.p)
            standard=models.Destination(name='Padrão').message_template
            legacy=dest.get('message_template')
            _,style=preferences.resolve(tid,group=did,legacy_body=legacy if legacy!=standard else None)
            explicit_template=preferences.enabled(tid) and (dest.get('automationMessageTemplate') or dest.get('message_template_id'))
            if style and not explicit_template:
                copy,revision,stats=AI(self.p).styled_copy(uid,tid,offer,style,trace=trace)
                ai_evidence=stats.get('evidence',{})
                if copy:styled_copy=(style,copy,revision)
            elif not style and not explicit_template:
                suggested=AI(self.p).automatic_title(uid,tid,offer,trace=trace,evidence=ai_evidence)
        @firestore.transactional
        def create(tx):
            self.tenant(uid,tid,True,tx=tx)
            if guard:guard(tx)
            self.automation_guard(uid,tid,automation_id,tx)
            current=self.dest.get(uid,tid,did,tx)
            if automation_id and not permits(current,{'workflow':workflow}):raise ValueError('Este grupo está usando outro modo de envio.')
            canonical=tenant.collection('offers').document(oid).get(transaction=tx).to_dict()
            previous=ref.get(transaction=tx).to_dict()
            self.p.require(uid,tid,'offers',write=True,tx=tx)
            if previous:return {'id':jid,**previous}
            if not canonical or canonical['updatedAt']!=offer['updatedAt'] or current['revision']!=dest['revision']:raise ValueError('Oferta ou destino mudou. Revise a solicitação.')
            if workflow=='automated' and self.dismissed(tenant.collection('destinations').document(did),canonical,now(),tx):
                raise ValueError('Produto retirado recentemente da fila deste grupo.')
            if workflow=='manual' and canonical.get('origin')=='auto_scout':
                raise ValueError('Selecione o produto pelo Garimpo manual para adicioná-lo a este fluxo.')
            # Re-evaluate all content/niches in the transaction; timing is respected at execution.
            if not self.dest.check(uid,tid,did,oid,tx=tx,workflow=workflow)['rules_accepted']:raise ValueError('Regras alteradas. Revise a oferta.')
            day=tenant.collection('usage').document('distribution-'+now().strftime('%Y-%m-%d'))
            usage=day.get(transaction=tx).to_dict() or {}
            if usage.get('requests',0)>=self.p.features(tid,tx)['limits'].get('distribution_requests_day',1000):raise ValueError('Limite diário de tarefas atingido.')
            from .templates import Templates
            message_name=None
            active_copy=None
            if suggested or styled_copy:
                advisor=tenant.collection('settings').document('offerAdvisor').get(transaction=tx).to_dict() or {}
                if self.p.features(tid,tx)['features'].get('ai') and advisor.get('uses',{}).get('messages'):
                    if suggested and advisor.get('revision')==suggested[1]:message_name=suggested[0]
                    if styled_copy and advisor.get('revision')==styled_copy[2]:active_copy=styled_copy
            snapshot=Templates(self.op).presentation(uid,tid,canonical,current,tx,group=did,
                message_name=message_name,styled_copy=active_copy)
            ai_applied=snapshot.pop('aiCopyApplied',False)
            automation_template=current.get('automationMessageTemplate') if workflow=='automated' else None
            if automation_template and self.p.features(tid,tx)['features'].get('custom_messages'):
                from .templates import render_message
                snapshot.pop('messageProductName',None)
                snapshot['message']=render_message(automation_template,canonical)
            explicit=not automation_id and canonical.get('message') and not canonical.get('messageGenerated')
            if explicit:
                snapshot.pop('messageProductName',None)
                snapshot['message']=canonical['message']
            for mid in {snapshot.get('photo_asset'),snapshot.get('logo_asset')}-{None}:
                meta=tenant.collection('media').document(mid).get(transaction=tx).to_dict()
                if not meta or meta.get('state','active')!='active':raise ValueError('Mídia indisponível.')
            value={'tenantId':tid,'destinationId':did,'offerId':oid,'actor':uid,'createdAt':now(),
                'state':'review' if data.require_review else 'pending','dueAt':max(now().replace(second=0,microsecond=0),data.scheduled_at or now().replace(second=0,microsecond=0)),
                'priority':data.priority,'snapshot':snapshot,'offerRevision':offer['updatedAt'],'destinationRevision':current['revision'],
                'request':data.model_dump(mode='json'),'message':snapshot['message'],
                'simulated':dest['channel']=='simulation','real_delivery':False,'fence':secrets.token_hex(16),'attempts':0,'automationId':automation_id,
                **({'operatorMessage':canonical['message']} if explicit else {})}
            value['expiresAt']=expires
            value['groupBinding']=self.queue_binding(current)
            value['workflow']=workflow
            if require_photo and workflow=='automated':value['photoRequired']=True
            if photo_required(value):
                value['message']=snapshot['message']=automatic_message(snapshot,value['message'])
            if correlation:value['correlation']=correlation
            value['workflowRevision']=self.workflow_revision(current,workflow)
            value['origin']=canonical.get('origin','unknown')
            if workflow=='automated' and current.get('operationMode')=='automated':
                value['managedNiche']=(current.get('groupConfig') or {}).get('niche','')
            value['calendarAt']=value['dueAt']
            if workflow=='manual':
                tail_ref=tenant.collection('destinations').document(did).collection('settings').document('manualOrder')
                tail=tail_ref.get(transaction=tx).to_dict() or {}
                position=value['createdAt']
                if tail.get('lastAt') and tail['lastAt']>=position:
                    position=tail['lastAt']+timedelta(microseconds=1)
                value['manualOrderAt']=position
                tx.set(tail_ref,{'lastAt':position})
            tx.set(day,{'requests':usage.get('requests',0)+1})
            tx.create(ref,value)
            job_event(self.db,'queued',{'id':jid,**value},tx,photo=bool(snapshot.get('photo_asset')),
                      affiliate_link=bool(snapshot.get('url') and snapshot.get('source')=='shopee'),
                      message_ready=bool(value['message']),due_at=value['dueAt'],simulated=value['simulated'])
            if require_photo and workflow=='automated':
                applied=ai_applied and not (automation_template or explicit)
                source=('ai_cache' if not ai_evidence.get('calls') else 'ai_completed') if applied else (
                    'ai_fallback' if ai_evidence else 'ai_native')
                job_event(self.db,'message_ai',{'id':jid,**value},tx,
                    **{'task':'copy','outcome':'not_requested',**ai_evidence,'reason':source})
            for mid in {snapshot.get('photo_asset'),snapshot.get('logo_asset')}-{None}:
                tx.set(tenant.collection('media').document(mid).collection('references').document('distribution-'+jid),{'tenantId':tid,'kind':'distribution','jobId':jid})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'distribution.queued.simulation','resource':jid,'at':now()})
            return {'id':jid,**value}
        return create(self.db.transaction())
    def action(self,uid,tid,jid,action):
        ref=self.db.collection('distributionJobs').document(identifier(jid))
        @firestore.transactional
        def update(tx):
            data=self.job(uid,tid,jid,True,tx)
            if action=='cancel':
                if data.get('dispatchAttemptedAt') and data['state']=='running':raise ValueError('Envio já iniciado. Aguarde o resultado; não é possível desfazer pelo cancelamento.')
                if data['state'] in {'simulated','sent','cancelled','unknown'}:return data['state']
                tx.update(ref,{'state':'cancelled','fence':secrets.token_hex(16),'cancelledAt':now()})
            else:
                if data.get('expiresAt',now()+timedelta(days=1))<=now():raise ValueError('Tarefa expirada. Crie uma nova solicitação após revisar a oferta.')
                if data['state']=='unknown':raise ValueError('Resultado incerto: repetição bloqueada para evitar duplicidade. Revise o registro.')
                if data['state'] not in {'review','failed','cancelled'}:raise ValueError('Esta tarefa não está aguardando aprovação ou nova tentativa.')
                if action=='retry' and data['state']!='failed':raise ValueError('A nova tentativa exige falha comprovadamente anterior ao transporte.')
                dest=self.dest.get(uid,tid,data['destinationId'],tx)
                if data.get('groupBinding') and data['groupBinding'] != self.queue_binding(dest):
                    raise ValueError('O vínculo do grupo mudou. Prepare uma nova tarefa com o destino correto.')
                if not allowed(self.op,uid,tid,dest,tx):raise ValueError('Transporte local não autorizado ou desconectado.')
                automation_id = data.get('automationId')
                stored = dest.get('groupConfig') or {}
                if not automation_id and stored.get('offer_mode') in {'queue','separate'} and stored.get('prepared') and data.get('workflow')=='manual':
                    automation_id = key('group-prepared:'+data['destinationId'])[:32]
                    self.automation_guard(uid,tid,automation_id,tx)
                check=self.dest.check(uid,tid,data['destinationId'],data['offerId'],tx=tx,workflow=data.get('workflow'))
                if not check['rules_accepted']:raise ValueError('Revise a oferta: '+'; '.join(check['rejected_reasons']))
                offer=self.op.collection(uid,tid,'offers').document(data['offerId']).get(transaction=tx).to_dict()
                from .templates import Templates
                snapshot=Templates(self.op).presentation(uid,tid,offer,dest,tx,group=data['destinationId'])
                if data['offerRevision']==offer['updatedAt']:
                    snapshot['message']=data.get('operatorMessage') or data['message']
                    if data['snapshot'].get('messageProductName'):
                        snapshot['messageProductName']=data['snapshot']['messageProductName']
                retry_count=data.get('retries',0)+int(action=='retry')
                due=max(now().replace(second=0,microsecond=0),__import__('datetime').datetime.fromisoformat(data['request']['scheduled_at']) if data['request'].get('scheduled_at') else now().replace(second=0,microsecond=0))
                if action=='retry':due=max(due,now()+timedelta(seconds=min(900,30*2**min(retry_count-1,5))))
                for mid in {snapshot.get('photo_asset'),snapshot.get('logo_asset')}-{None}:
                    meta=self.tenant(uid,tid,tx=tx).collection('media').document(mid).get(transaction=tx).to_dict()
                    if not meta or meta.get('state','active')!='active':raise ValueError('Mídia indisponível.')
                tx.update(ref,{'state':'pending','actor':uid,'fence':secrets.token_hex(16),'dueAt':due,'retries':retry_count,
                    'automationId':automation_id,
                    'snapshot':snapshot,'message':snapshot['message'],'offerRevision':offer['updatedAt'],
                    'destinationRevision':dest['revision'],'workflowRevision':self.workflow_revision(dest,data.get('workflow')),'approvedBy':uid,'error':firestore.DELETE_FIELD,'artJobId':firestore.DELETE_FIELD,'mediaId':firestore.DELETE_FIELD})
                for mid in {snapshot.get('photo_asset'),snapshot.get('logo_asset')}-{None}:
                    tx.set(self.db.collection('tenants').document(tid).collection('media').document(mid).collection('references').document('distribution-'+jid),{'tenantId':tid,'kind':'distribution','jobId':jid})
            tx.create(self.db.collection('tenants').document(tid).collection('audit').document(),{'actor':uid,'action':'distribution.'+action,'resource':jid,'at':now()})
            return 'cancelled' if action=='cancel' else 'pending'
        return update(self.db.transaction())
    def ensure_photo(self,ref,job):
        """Repair the reserved snapshot's photo without changing price, link or message."""
        from .shopee import product_ids
        uid,tid=job['actor'],job['tenantId']
        snapshot=job['snapshot']
        try:
            stored_photo(self.op,uid,tid,snapshot.get('photo_asset'))
            return job
        except PhotoUnavailable as missing:
            job_event(self.db,'offer_photo_failure',job,reason=missing.code)
        if snapshot.get('source')!='shopee':
            raise PhotoDispatchRejected('photo_missing')
        try:
            url=snapshot.get('resolved_url') or snapshot['url']
            expected=':'.join(product_ids(url))
            if snapshot.get('product_key',expected)!=expected:raise PhotoUnavailable('photo_invalid')
            refreshed=self.op.lookup(uid,tid,snapshot['url'],catalogue_url=url,require_photo=True,
                                     photo_event=lambda stage,reason:job_event(self.db,'offer_photo_'+stage,job,reason=reason))
            if refreshed.get('product_key')!=expected:raise PhotoUnavailable('photo_invalid')
            asset=refreshed.get('photo_asset')
            stored_photo(self.op,uid,tid,asset)
        except RequestWait as wait:
            raise PhotoDispatchRejected('photo_temporary',wait.retry_at) from None
        except PhotoUnavailable as error:
            raise PhotoDispatchRejected(error.code) from None
        except (KeyError,ValueError,OSError):
            raise PhotoDispatchRejected('photo_missing') from None
        @firestore.transactional
        def save(tx):
            current=ref.get(transaction=tx).to_dict() or {}
            tenant=self.tenant(uid,tid,True,tx=tx)
            self.automation_guard(uid,tid,current.get('automationId'),tx)
            media=tenant.collection('media').document(asset)
            meta=media.get(transaction=tx).to_dict() or {}
            if (current.get('state')!='running' or current.get('fence')!=job['fence']
                    or current.get('dispatchAttemptedAt') or meta.get('state')!='active'):
                raise PhotoDispatchRejected('photo_missing')
            tx.set(media.collection('references').document('distribution-'+ref.id),{'tenantId':tid,'kind':'distribution','jobId':ref.id})
            tx.update(ref,{'snapshot.photo_asset':asset})
        save(self.db.transaction())
        return {**job,'snapshot':{**snapshot,'photo_asset':asset}}

    def tick(self,*,tenant_id=None,actor=None,recent_manual=False):
        root=self.db.collection('distributionJobs')
        if tenant_id is not None or actor is not None:
            if not tenant_id or not actor:raise AccessDenied
            self.p.require(actor,tenant_id,'distribution',write=True)
            root=root.where(filter=firestore.FieldFilter('tenantId','==',tenant_id)).where(filter=firestore.FieldFilter('actor','==',actor))
        expired=root.where(filter=firestore.FieldFilter('state','in',['pending','review'])).where(filter=firestore.FieldFilter('expiresAt','<=',now())).limit(10).get()
        for row in expired:
            @firestore.transactional
            def expire_request(tx):
                value=row.reference.get(transaction=tx).to_dict() or {}
                if value.get('state') in {'pending','review'} and value.get('expiresAt',now()+timedelta(days=1))<=now():tx.update(row.reference,{'state':'expired','fence':secrets.token_hex(16),'error':'Validade da tarefa encerrada. Revise a oferta antes de criar outra.'})
            expire_request(self.db.transaction())
        stale_runs=root.where(filter=firestore.FieldFilter('state','==','running')).where(
            filter=firestore.FieldFilter('leaseUntil','<=',now())).limit(10).get()
        for row in stale_runs:
            @firestore.transactional
            def expire_run(tx):
                value=row.reference.get(transaction=tx).to_dict() or {}
                if value.get('state')=='running' and value.get('leaseUntil',now())<=now():
                    tx.update(row.reference,{'state':'unknown','fence':secrets.token_hex(16),'error':'Execução interrompida; resultado incerto. Sem repetição automática.'})
                    tx.create(self.db.collection('tenants').document(value['tenantId']).collection('audit').document(),
                              {'actor':value['actor'],'action':'distribution.unknown','resource':row.id,'at':firestore.SERVER_TIMESTAMP})
                    job_event(self.db,'recovered',{'id':row.id,**value},tx,lease_until=value.get('leaseUntil'))
            expire_run(self.db.transaction())
        # Query bounded due-work only. Tenant/actor authorization never comes from the browser.
        instant=now()
        due=root.where(filter=firestore.FieldFilter('state','==','pending')).where(
            filter=firestore.FieldFilter('dueAt','<=',instant))
        jobs=[]
        if recent_manual:
            manual=due.where(filter=firestore.FieldFilter('workflow','==','manual'))
            # Alternate with FIFO discovery across groups; each group's order and guards still apply.
            for field in ('expeditedAt','createdAt'):
                jobs=manual.where(filter=firestore.FieldFilter(field,'>=',instant-timedelta(minutes=15))).order_by('dueAt').limit(10).get()
                if jobs:break
        if not jobs:
            jobs=due.order_by('dueAt').order_by('priority',direction='DESCENDING').limit(10).get()
        if not jobs:return False
        considered=set()
        group_heads={}
        automatic_heads={}
        for probe in jobs:
            row=probe
            value=probe.to_dict()
            if value.get('workflow')=='manual':
                tid,did=value['tenantId'],value['destinationId']
                if (tid,did) not in group_heads:
                    group=self.db.collection('tenants').document(tid).collection('destinations').document(did)
                    destination=group.get().to_dict() or {}
                    lane=group.collection('settings').document('dispatch').get().to_dict() or {}
                    instant=now()
                    group_heads[tid,did]=(self.active_reservation(lane,tid,did,destination,instant,actor=actor)
                        or self.next_manual_due(tid,did,destination,instant,actor=actor)) if destination else None
                row=group_heads[tid,did] or probe
                if row.get('dueAt')>now():
                    # A blocked head should not occupy every global due-work slot.
                    if row.id!=probe.id:
                        try:
                            probe.reference.update({'dueAt':min(row.get('dueAt'),now()+timedelta(seconds=15))},
                                                   option=self.db.write_option(last_update_time=probe.update_time))
                        except FailedPrecondition:
                            pass  # A newer reservation or queue transition has priority.
                    continue
            elif value.get('workflow')=='automated':
                group_key=(value['tenantId'],value['destinationId'])
                if group_key not in automatic_heads:
                    automatic_heads[group_key]=self.ordered_automated_due(*group_key,now(),actor)
                row=next(automatic_heads[group_key],None)
                if row is None:continue
            if row.id in considered:continue
            considered.add(row.id)
            token=secrets.token_hex(16);ref=row.reference
            automatic_position=row.to_dict().get('automaticOrderAt')
            @firestore.transactional
            def claim(tx):
                job=ref.get(transaction=tx).to_dict() or {}
                if job.get('state')!='pending' or job.get('dueAt',now())>now():return None
                job['id']=row.id
                if job.get('workflow')=='automated' and job.get('automaticOrderAt')!=automatic_position:
                    return None
                uid,tid=job['actor'],job['tenantId']
                if job.get('workflow')=='automated' and job.get('automationId')==key('group-automation:'+job['destinationId'])[:32]:
                    self.p.require(uid,tid,write=True,tx=tx)
                    if not automation_access(self.p.features(tid,tx)['features']):
                        tx.update(ref,{'dueAt':now()+timedelta(minutes=5),'blocked':'Aguardando acesso ao plano Pro.'})
                        return None
                tenant=self.tenant(uid,tid,True,tx=tx)
                dest=self.dest.get(uid,tid,job['destinationId'],tx)
                if not permits(dest,job):
                    tx.update(ref,{'dueAt':now()+timedelta(minutes=1),'blocked':'mode_paused'})
                    return None
                if self.preparing(tenant,dest,tx):
                    tx.update(ref,{'dueAt':now()+timedelta(seconds=3),'blocked':'batch_preparing'})
                    return None
                if not job.get('workflow') and not job.get('manualReleased'):
                    tx.update(ref,{'state':'review','error':'Origem histórica indefinida. Revise antes de publicar.'})
                    return None
                if 'automationId' not in job and not self.p.features(tid,tx)['features'].get('automations',True):
                    tx.update(ref,{'state':'review','error':'Tarefa anterior sem origem identificada. Revise e libere manualmente; automações Pro não continuam no Gratuito.'});return None
                if job.get('automationId') == key('group-prepared:'+job['destinationId'])[:32] and job.get('groupBinding'):
                    current_group = self.dest.get(uid,tid,job['destinationId'],tx)
                    settings = current_group.get('groupConfig') or {}
                    if settings.get('offer_mode') is not None and (
                        not settings.get('prepared') or not self.destination_matches(job,current_group)
                    ):
                        tx.update(ref,{'state':'review','automationId':None,'fence':secrets.token_hex(16)})
                        return None
                self.automation_guard(uid,tid,job.get('automationId'),tx)
                control=tenant.collection('settings').document('distribution').get(transaction=tx).to_dict() or {'paused':True}
                manually_released=not job.get('automationId') and job.get('manualReleased') and (control.get('manualOverride') or dest.get('operationRun')==job.get('manualReleaseKey') and bool(dest.get('operationRun')))
                if control.get('paused',True) and not manually_released:tx.update(ref,{'dueAt':now()+timedelta(minutes=1),'blocked':'global_pause'});return None
                if 'operationMode' not in dest and not job.get('automationId') and control.get('manualOnlyReleased') and not job.get('manualReleased'):
                    tx.update(ref,{'dueAt':now()+timedelta(minutes=1),'blocked':'Aguardando comando manual para liberar esta oferta.'});return None
                dest=self.dest.get(uid,tid,job['destinationId'],tx)
                if not job.get('automationId') and dest.get('manualPaused'):
                    tx.update(ref,{'dueAt':now()+timedelta(minutes=1),'blocked':'Envio manual pausado neste grupo.'});return None
                offer=tenant.collection('offers').document(job['offerId']).get(transaction=tx).to_dict()
                if not offer:
                    tx.update(ref,{'state':'review','error':'Oferta removida. Retire este item e prepare a oferta novamente.'})
                    return None
                check=self.dest.check(uid,tid,job['destinationId'],job['offerId'],tx=tx,workflow=job.get('workflow'))
                group=tenant.collection('destinations').document(job['destinationId'])
                lane_ref=group.collection('settings').document('dispatch')
                lane=lane_ref.get(transaction=tx).to_dict() or {}
                if job.get('workflow')=='manual':
                    did=job['destinationId']
                    instant=now()
                    head=self.active_reservation(lane,tid,did,dest,instant,tx,actor=actor) or self.next_manual_due(tid,did,dest,instant,tx=tx,actor=actor)
                    if head is not None and head.id!=row.id:return None
                matches=self.destination_matches(job,dest)
                if not check['rules_accepted'] or not (matches or self.may_rebind_automatic(job,dest)) or offer['updatedAt']!=job['offerRevision']:
                    tx.update(ref,{'state':'review','error':'Oferta, regras ou capacidade mudaram. Revisão necessária.'});return None
                niche=(dest.get('groupConfig') or {}).get('niche','')
                if job.get('workflow')=='automated' and (dest.get('operationMode')=='automated' or known_niche(niche)):
                    if classify(niche,offer)!='compatible':
                        tx.update(ref,{'state':'review','error':'Tipo de produto incompatível ou não confirmado para o nicho.'})
                        return None
                instant=now()
                if dest['channel']!='simulation':
                    try:authorize(self.op,uid,tid,dest,tx,group_id=job['destinationId'])
                    except (ValueError,AccessDenied) as error:
                        reason=error.code if isinstance(error,DispatchRejected) else 'channel_unavailable'
                        tx.update(ref,{'dueAt':instant+timedelta(seconds=60 if reason in POSTING_HOLDS else 15),'blocked':reason})
                        if job.get('blocked')!=reason:
                            job_event(self.db,'waiting_connection',job,tx,connected=False,reason=reason)
                        return None
                if lane.get('leaseUntil',instant)>instant:
                    tx.update(ref,{'dueAt':min(lane['leaseUntil'],instant+timedelta(seconds=10))})
                    return None
                if check['timing_reasons']:
                    rules=workflow_settings(dest,job.get('workflow'))
                    day_usage=group.collection('usage').document(check['date_key']).get(transaction=tx).to_dict() or {}
                    confirmed=lane.get('confirmedAt') or day_usage.get('lastAt')
                    earliest=after_interval(instant,confirmed,rules['interval_minutes'])
                    def usage(day):
                        data=day_usage if day==check['date_key'] else group.collection('usage').document(day).get(transaction=tx).to_dict() or {}
                        return data.get('count',0)
                    slot=forecast_slot(earliest,job['expiresAt'],rules,rules['timezone'],usage)
                    tx.update(ref,{'dueAt':slot or job['expiresAt'],'blocked':'publication_timing'})
                    if job.get('blocked')!='publication_timing' or slot!=job.get('dueAt'):
                        window=next(iter(rules.get('windows',[])),{})
                        job_event(self.db,'timing',job,tx,due_at=slot,confirmed_at=confirmed,server_time=instant,
                                  timezone=rules['timezone'],interval=rules['interval_minutes'],**{k:window[k] for k in ('start','end') if k in window})
                    return None
                publication=group.collection('productPublications').document(publication_key(offer))
                last=publication.get(transaction=tx).to_dict()
                stale=offer.get('source')=='shopee' and offer.get('verifiedAt',now()-timedelta(days=1))<now()-timedelta(minutes=15)
                if stale and (job.get('workflow')=='automated' or 'operationMode' in dest):
                    tx.update(ref,{'dueAt':instant+timedelta(minutes=2),'blocked':'price_verification'})
                    job_event(self.db,'price_check',job,tx)
                    return {**job,'refresh_price':True}
                if not repeat_allowed(last,offer,dest):
                    tx.update(ref,{'state':'review','error':'Repetição bloqueada: exige mudança relevante de preço verificada e limite configurado. Resultado incerto também impede repetição.'});return None
                if stale:
                    tx.update(ref,{'state':'review','error':'Consulta comercial vencida. Revalide a oferta no editor antes de aprovar novamente.'});return None
                if job['request']['art'] and not job.get('mediaId') and not photo_required(job):
                    # Art preparation happens outside this transaction and never dispatches.
                    return {'id':row.id,**job,'prepare_art':True}
                usage=group.collection('usage').document(check['date_key'])
                previous=usage.get(transaction=tx).to_dict() or {}
                lease_until=instant+timedelta(minutes=2)
                bound={} if matches else {'destinationRevision':dest['revision'],
                    'workflowRevision':self.workflow_revision(dest,job['workflow'])}
                tx.set(publication,{'state':'running','jobId':row.id,'fence':token,'previous':last,'price_cents':offer['price_cents']})
                tx.set(usage,{'count':previous.get('count',0)+1,'simulated':dest['channel']=='simulation'},merge=True)
                tx.set(lane_ref,{'jobId':row.id,'fence':token,'leaseUntil':lease_until},merge=True)
                clear_photo_error={'error':firestore.DELETE_FIELD} if job.get('blocked')=='photo_unavailable' else {}
                tx.update(ref,{'state':'running','fence':token,'leaseUntil':lease_until,'attempts':job.get('attempts',0)+1,'blocked':firestore.DELETE_FIELD,**bound,**clear_photo_error})
                job_event(self.db,'reserved',job,tx,due_at=job['dueAt'],lease_until=lease_until,
                          queue_delay_seconds=round(max(0,(instant-job['dueAt']).total_seconds()),3),
                          permitted=True,connected=True,simulated=job.get('simulated',True))
                return {'id':row.id,**job,**bound,'fence':token}
            try:
                self.p.actor_active(row.to_dict()['actor'])
                if not self.ensure_publication_history(row.to_dict()['actor'],row.to_dict()['tenantId']):continue
                job=claim(self.db.transaction())
            except AccessDenied:
                @firestore.transactional
                def deny(tx):
                    value=ref.get(transaction=tx).to_dict() or {}
                    if value.get('state')=='pending':
                        tx.update(ref,{'state':'failed','error':'Acesso revogado ou operação suspensa.'})
                        job_event(self.db,'access_denied',{'id':row.id,**value},tx)
                deny(self.db.transaction());continue
            except GoogleAPICallError:
                job_event(self.db,'database_error',{'id':row.id,**row.to_dict()})
                raise
            if not job:continue
            if job.get('refresh_price'):
                self.refresh_queued_price(ref,job)
                return True
            if job.get('prepare_art'):
                try:
                    jid=job.get('artJobId')
                    if not jid:
                        def guard(tx):
                            self.tenant(job['actor'],job['tenantId'],True,tx=tx)
                            current=ref.get(transaction=tx).to_dict() or {}
                            if current.get('fence')!=job['fence'] or current.get('state')!='pending':raise ValueError('Tarefa alterada ou cancelada.')
                        jid=self.op.queue_art(job['actor'],job['tenantId'],job['offerId'],models.ArtRequest(format=job['request']['format']),presentation=job['snapshot'],guard=guard)
                    art_job=self.db.collection('jobs').document(identifier(jid)).get().to_dict()
                    if not art_job or art_job.get('tenantId')!=job['tenantId'] or art_job.get('actor')!=job['actor']:raise AccessDenied
                    @firestore.transactional
                    def prepared(tx):
                        current=ref.get(transaction=tx).to_dict() or {}
                        self.tenant(job['actor'],job['tenantId'],True,tx=tx)
                        if current.get('fence')!=job['fence'] or current.get('state')!='pending':return
                        if art_job['state']=='completed':
                            media=self.db.collection('tenants').document(job['tenantId']).collection('media').document(art_job['mediaId'])
                            meta=media.get(transaction=tx).to_dict() or {}
                            if meta.get('state')!='active':raise ValueError('Arte indisponível.')
                            tx.set(media.collection('references').document('distribution-'+row.id),{'tenantId':job['tenantId'],'kind':'distribution','jobId':row.id})
                            tx.update(ref,{'artJobId':jid,'mediaId':art_job['mediaId'],'dueAt':now()})
                        elif art_job['state'] in {'failed','cancelled'}:
                            tx.update(ref,{'state':'failed','error':'Geração de arte não concluída.'})
                            tx.create(self.db.collection('tenants').document(job['tenantId']).collection('audit').document(),{'actor':job['actor'],'action':'distribution.failed','resource':row.id,'at':firestore.SERVER_TIMESTAMP})
                        else:tx.update(ref,{'artJobId':jid,'dueAt':now()+timedelta(seconds=3)})
                    prepared(self.db.transaction())
                except (ValueError,AccessDenied):
                    @firestore.transactional
                    def fail_art(tx):
                        current=ref.get(transaction=tx).to_dict() or {}
                        if current.get('fence')==job['fence'] and current.get('state')=='pending':
                            tx.update(ref,{'state':'failed','error':'Não foi possível preparar a arte.'})
                            tx.create(self.db.collection('tenants').document(job['tenantId']).collection('audit').document(),{'actor':job['actor'],'action':'distribution.failed','resource':row.id,'at':firestore.SERVER_TIMESTAMP})
                    fail_art(self.db.transaction())
                return True
            try:
                self.p.actor_active(job['actor'])
                self.automation_guard(job['actor'],job['tenantId'],job.get('automationId'))
                if photo_required(job):job=self.ensure_photo(ref,job)
                if job.get('simulated',True):receipt=simulate_transport(job)
                elif self.transport:receipt=self.transport(job)
                else:raise ValueError('Transporte local indisponível.')
                self.p.actor_active(job['actor'])
                @firestore.transactional
                def finish(tx):
                    current=ref.get(transaction=tx).to_dict() or {}
                    self.tenant(job['actor'],job['tenantId'],True,tx=tx)
                    self.automation_guard(job['actor'],job['tenantId'],job.get('automationId'),tx)
                    dest=self.dest.get(job['actor'],job['tenantId'],job['destinationId'],tx)
                    control=self.db.collection('tenants').document(job['tenantId']).collection('settings').document('distribution').get(transaction=tx).to_dict() or {'paused':True}
                    check=self.dest.check(job['actor'],job['tenantId'],job['destinationId'],job['offerId'],tx=tx,workflow=job.get('workflow'))
                    offer=self.db.collection('tenants').document(job['tenantId']).collection('offers').document(job['offerId']).get(transaction=tx).to_dict()
                    if current.get('state')!='running' or current.get('fence')!=token:return
                    manually_released=not job.get('automationId') and job.get('manualReleased') and (control.get('manualOverride') or dest.get('operationRun')==job.get('manualReleaseKey') and bool(dest.get('operationRun')))
                    if not permits(dest,job) or (control.get('paused',True) and not manually_released) or (not job.get('automationId') and dest.get('manualPaused')) or not self.destination_matches(job,dest) or offer['updatedAt']!=job['offerRevision'] or not check['rules_accepted']:
                        simulated = job.get('simulated', True)
                        error = 'Pausa ou conteúdo alterados durante a simulação.' if simulated else 'Resultado incerto após alteração de pausa ou conteúdo. Sem repetição automática.'
                        tx.update(ref, {'state': 'review' if simulated else 'unknown', 'error': error})
                        job_event(self.db,'uncertain',{'id':row.id,**current},tx)
                        return
                    group=self.db.collection('tenants').document(job['tenantId']).collection('destinations').document(job['destinationId'])
                    publication=group.collection('productPublications').document(publication_key(offer))
                    ledger=publication.get(transaction=tx).to_dict() or {}
                    lane_ref=group.collection('settings').document('dispatch')
                    lane=lane_ref.get(transaction=tx).to_dict() or {}
                    if ledger.get('jobId')!=row.id or ledger.get('fence')!=token or lane.get('fence')!=token:raise ValueError('Reserva da publicação mudou.')
                    if receipt['state']!='simulated' and (receipt['state']!='sent' or not receipt.get('transport_accepted')):
                        raise ValueError('O transporte não confirmou a aceitação.')
                    confirmed=now()
                    tx.set(lane_ref,{'confirmedAt':confirmed})
                    tx.set(publication,{'state':receipt['state'],'price_cents':offer['price_cents'],'verified':offer.get('source')=='shopee','jobId':row.id,'at':confirmed,'real_delivery':False})
                    tx.update(ref,{'state':receipt['state'],'receipt':receipt,'completedAt':confirmed,'real_delivery':False})
                    mid=(current.get('snapshot') or {}).get('photo_asset')
                    if (receipt['state']=='sent' and mid and current.get('workflow')=='automated'
                            and current.get('origin')=='auto_scout'):
                        tenant=self.db.collection('tenants').document(job['tenantId'])
                        tx.set(tenant.collection('media').document(mid),{'autoCleanupAt':confirmed+timedelta(minutes=1),
                            'autoCleanupActor':job['actor'],'autoCleanupJob':row.id},merge=True)
                    tx.create(self.db.collection('tenants').document(job['tenantId']).collection('audit').document(),{'actor':job['actor'],'action':'distribution.'+receipt['state'],'resource':row.id,'at':firestore.SERVER_TIMESTAMP})
                    job_event(self.db,receipt['state'],{'id':row.id,**current},tx,confirmed_at=confirmed,simulated=receipt['state']=='simulated')
                finish(self.db.transaction())
            except DispatchRejected as error:
                reason=str(error)
                @firestore.transactional
                def reject(tx):
                    current=ref.get(transaction=tx).to_dict() or {}
                    if current.get('state')!='running' or current.get('fence')!=token:return
                    tenant=self.db.collection('tenants').document(current['tenantId'])
                    group=tenant.collection('destinations').document(current['destinationId'])
                    lane_ref=group.collection('settings').document('dispatch')
                    publication=group.collection('productPublications').document(publication_key(current['snapshot']))
                    lane=lane_ref.get(transaction=tx).to_dict() or {}
                    ledger=publication.get(transaction=tx).to_dict() or {}
                    if lane.get('jobId')!=row.id or lane.get('fence')!=token or ledger.get('jobId')!=row.id or ledger.get('fence')!=token:
                        return
                    tx.update(lane_ref,{'jobId':firestore.DELETE_FIELD,'fence':firestore.DELETE_FIELD,'leaseUntil':firestore.DELETE_FIELD})
                    if ledger.get('previous'):tx.set(publication,ledger['previous'])
                    else:tx.delete(publication)
                    reconnecting=error.code in {'disconnected','transport_unavailable','inventory_unavailable'}
                    deferred=isinstance(error,DispatchWindowClosed) or reconnecting or error.code in POSTING_HOLDS
                    changes={'dispatchAttemptedAt':firestore.DELETE_FIELD}
                    if isinstance(error,PhotoDispatchRejected):
                        count=current.get('photoRecoveryAttempts',0)+1
                        due=max(now()+timedelta(seconds=90),error.retry_at or now())
                        can_retry=count<2 and current['expiresAt']>due
                        changes.update(state='pending' if can_retry else 'failed',dueAt=due,
                                       blocked='photo_unavailable',error=MEDIA_WAIT if can_retry else 'Imagem indisponível após a recuperação.',
                                       photoRecoveryAttempts=count,attempts=max(0,current.get('attempts',1)-1))
                        job_event(self.db,'offer_photo_failure',{'id':row.id,**current},tx,
                                  reason=error.code if can_retry else 'photo_recovery_exhausted')
                    elif deferred:
                        wait=60 if error.code in POSTING_HOLDS else 15 if reconnecting else 0
                        changes.update(state='pending',dueAt=now()+timedelta(seconds=wait),
                                       blocked=error.code,attempts=max(0,current.get('attempts',1)-1))
                    else:
                        changes.update(state='review',error=reason)
                    tx.update(ref,changes)
                    tx.create(tenant.collection('audit').document(),{'actor':current['actor'],'action':'distribution.rejected','resource':row.id,'at':firestore.SERVER_TIMESTAMP})
                    job_event(self.db,'rejected',{'id':row.id,**current},tx,reason=error.code)
                reject(self.db.transaction())
            except (ValueError,AccessDenied,OSError):
                @firestore.transactional
                def uncertain(tx):
                    current=ref.get(transaction=tx).to_dict() or {}
                    if current.get('state')=='running' and current.get('fence')==token:
                        tx.update(ref,{'state':'unknown','error':'Resultado incerto. Sem repetição automática.'})
                        tx.create(self.db.collection('tenants').document(job['tenantId']).collection('audit').document(),{'actor':job['actor'],'action':'distribution.unknown','resource':row.id,'at':firestore.SERVER_TIMESTAMP})
                        job_event(self.db,'uncertain',{'id':row.id,**current},tx,reason='not_confirmed')
                uncertain(self.db.transaction())
            return True
        return False


def json_key(*values):
    import json
    return json.dumps(values,ensure_ascii=False,separators=(',',':'))


def install(app,current_session):
    from fastapi import Depends,Query
    def service():return Distribution(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/distribution/control')
    def control(tid:str,session=Depends(current_session)):return service().control(session['uid'],tid)
    @app.put('/api/v1/workspaces/{tid}/distribution/control')
    def update_control(tid:str,data:models.Enabled,session=Depends(current_session)):return service().set_control(session['uid'],tid,not data.enabled)
    @app.post('/api/v1/workspaces/{tid}/distribution')
    def enqueue(tid:str,data:models.DistributionRequest,session=Depends(current_session)):return service().enqueue(session['uid'],tid,data)
    @app.get('/api/v1/workspaces/{tid}/distribution')
    def page(tid:str,before:str='',destination_id:str='',state:str=Query('',pattern='^(|pending|review|running|simulated|sent|cancelled|failed|unknown|expired)$'),workflow:str=Query('',pattern='^(|manual|automated|unclassified)$'),upcoming:bool=False,session=Depends(current_session)):
        return service().page(session['uid'],tid,before,destination_id,state,workflow,upcoming)
    @app.post('/api/v1/workspaces/{tid}/distribution/manual/{did}/shuffle')
    def shuffle(tid:str,did:str,session=Depends(current_session)):
        return service().reorder_manual(session['uid'],tid,identifier(did))
    @app.post('/api/v1/workspaces/{tid}/distribution/manual/{did}/prioritize/{jid}')
    def manual_priority(tid:str,did:str,jid:str,session=Depends(current_session)):
        return service().reorder_manual(session['uid'],tid,identifier(did),first=identifier(jid))
    @app.post('/api/v1/workspaces/{tid}/distribution/automated/{did}/shuffle')
    def shuffle_automated(tid:str,did:str,session=Depends(current_session)):
        return service().reorder(session['uid'],tid,identifier(did),'automated')
    @app.post('/api/v1/workspaces/{tid}/distribution/automated/{did}/prioritize/{jid}')
    def automatic_priority(tid:str,did:str,jid:str,session=Depends(current_session)):
        return service().reorder(session['uid'],tid,identifier(did),'automated',first=identifier(jid))
    @app.get('/api/v1/workspaces/{tid}/distribution/schedule')
    def schedule(tid:str,destination_id:str,workflow:str=Query(pattern='^(manual|automated)$'),session=Depends(current_session)):
        return service().schedule(session['uid'],tid,destination_id,workflow)
    @app.get('/api/v1/workspaces/{tid}/distribution/removal/{did}')
    def removal_options(tid:str,did:str,workflow:str=Query(pattern='^(manual|automated)$'),session=Depends(current_session)):
        return service().removal_options(session['uid'],tid,identifier(did),workflow)
    @app.post('/api/v1/workspaces/{tid}/distribution/removal/{did}')
    def remove_pending(tid:str,did:str,data:models.QueueRemoval,workflow:str=Query(pattern='^(manual|automated)$'),session=Depends(current_session)):
        return service().remove_pending(session['uid'],tid,identifier(did),workflow,data.job_ids)
    @app.post('/api/v1/workspaces/{tid}/distribution/{jid}/expedite')
    def expedite(tid:str,jid:str,session=Depends(current_session)):
        return service().expedite(session['uid'],tid,jid)
    @app.get('/api/v1/workspaces/{tid}/distribution/{jid}')
    def job(tid:str,jid:str,session=Depends(current_session)):return service().job(session['uid'],tid,jid)
    @app.post('/api/v1/workspaces/{tid}/distribution/{jid}/action')
    def action(tid:str,jid:str,data:models.DistributionAction,session=Depends(current_session)):return {'state':service().action(session['uid'],tid,jid,data.action)}
    @app.patch('/api/v1/workspaces/{tid}/distribution/{jid}')
    def edit(tid:str,jid:str,data:models.QueueEdit,session=Depends(current_session)):return service().edit(session['uid'],tid,jid,data)
    @app.post('/api/v1/workspaces/{tid}/queue/release')
    def release(tid:str,data:models.QueueRelease,session=Depends(current_session)):return service().release(session['uid'],tid,data)
    @app.put('/api/v1/workspaces/{tid}/queue/{did}/pause')
    def pause(tid:str,did:str,data:models.Enabled,session=Depends(current_session)):
        return service().pause_manual(session['uid'],tid,identifier(did),data.enabled)
