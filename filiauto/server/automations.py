"""Opt-in preparation schedules; publication remains with the distribution worker."""
from datetime import timedelta
from math import ceil
import secrets
from google.cloud import firestore
from . import models,shopee
from .distribution import Distribution,automatic_order,publication_key
from .publication_schedule import after_interval,next_publication
from .group_operation import automation_access, mode, permits
from .local_delivery import allowed
from .destinations import Destinations
from .scout import Scout,explain,ranking
from .scout_niches import classify,known as known_niche,terms as niche_terms
from .presentation import normalized
from .operations import identifier
from .repository import now,key,AccessDenied
from .operational_logs import record
from .scout_niches import policy as niche_policy
from .offer_selection import evaluate as evaluate_offer, fingerprint, order as order_offers
from .offer_prices import histories
from .offer_media import MEDIA_WAIT, MEDIA_STORAGE_WAIT

SEARCH_PAGES_PER_ROUND=3
DETAIL_CHECKS_PER_ROUND=5
REFILL_SECONDS=30
CONTINUE_SECONDS=2
PROVIDER_RETRY_MINUTES=10
QUEUE_CAP=30
LEGACY_GROUP_QUOTA='Limite diário da rotina atingido'
CATALOGUE_QUOTA='Orçamento diário de consultas atingido'
WAIT_REASONS={'plan_quota':'Limite diário de consultas do plano ou da operação',
              'shopee_rate':'Limitação informada pela Shopee','shopee_busy':'Controle temporário de frequência do Filiauto'}
PREPARATION_REASONS={
    'product_not_returned':'Consulta de detalhe não retornou o produto',
    'lookup_credentials':'Integração Shopee ausente durante a confirmação do produto',
    'lookup_redirect':'Endereço do produto não pôde ser confirmado',
    'lookup_provider':'Consulta de detalhe não confirmou os dados comerciais',
    'candidate_invalid':'Produto deixou de atender aos critérios de preparação',
}


def wait_for(result,code,retry_at,evidence=None):
    result.update(status=code,retry_at=retry_at)
    result['reasons'][WAIT_REASONS[code]]=1
    if evidence:result['rate_evidence']=evidence


def queue_coverage(jobs,destination,confirmed,instant,seconds,cap=QUEUE_CAP):
    minutes=destination['interval_minutes']
    lead=max(3*minutes,ceil((seconds or 0)/60)+2*minutes)
    minimum=max(6*minutes,lead+minutes)
    desired=min(cap,max(1,1440//minutes),max(12,ceil((minimum+3*minutes)/minutes)))
    goal=desired*minutes
    earliest=after_interval(instant,confirmed,minutes)
    ready=0
    first=None
    jobs=sorted(jobs,key=lambda job:automatic_order(job,job['id'],instant))
    for job in jobs:
        offer=job.get('snapshot') or {}
        expiry=job.get('expiresAt',instant)
        if (job.get('dispatchAttemptedAt') or job.get('blocked') in {'photo_unavailable','price_verification'}
                or expiry<=instant or not job.get('message')
                or not offer.get('photo_asset') or not offer.get('url')
                or offer.get('source')!='shopee' or (offer.get('price_cents') or 0)<=0
                or not permits(destination,job)):
            continue
        slot=next_publication(max(earliest,job.get('dueAt',instant)),expiry,
            destination.get('windows',[]),destination['timezone'],lambda _:True)
        if slot is None:continue
        first=first or slot
        ready+=1
        earliest=slot+timedelta(minutes=minutes)
    return {'ready':ready,'minutes':ready*minutes,'minimum_minutes':min(goal,minimum),
            'target_minutes':goal,'critical_minutes':min(goal,lead),'average_refill_seconds':seconds,
            'next_publication':first,'target_count':desired}


class Automations:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db;self.queue=Distribution(op)
    def tenant(self,uid,tid,write=False,owner=False,tx=None):
        self.p.require(uid,tid,'automations',write=write,owner=owner,tx=tx)
        return self.db.collection('tenants').document(tid)
    def get(self,uid,tid,aid,tx=None):
        value=self.tenant(uid,tid,tx=tx).collection('automations').document(identifier(aid)).get(transaction=tx).to_dict()
        if not value:raise AccessDenied
        return value
    def save(self,uid,tid,data,aid=None):
        tenant=self.tenant(uid,tid,True,True)
        aid=identifier(aid) if aid else secrets.token_hex(16)
        ref=tenant.collection('automations').document(aid)
        schedule=self.db.collection('automationSchedules').document(key(tid+':'+aid))
        if data.enabled and not data.consent:raise ValueError('Confirme a autorização para preparar ofertas automaticamente no simulador.')
        if data.minimum_cents>data.maximum_cents:raise ValueError('Preço mínimo maior que o máximo.')
        if data.source=='scout' and not data.scout_profile_id:raise ValueError('Escolha o perfil de garimpo.')
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,True,tx)
            previous=ref.get(transaction=tx).to_dict()
            count=tenant.collection('automations').count().get(transaction=tx)[0][0].value
            if not previous and count>=min(100,self.p.features(tid,tx)['limits'].get('automations',20)):raise ValueError('Limite de automações atingido.')
            for did in set(data.destination_ids):
                dest=Destinations(self.op).get(uid,tid,identifier(did),tx)
                if dest.get('groupConfig'):
                    raise ValueError('Use a central Automações para configurar uma rotina deste grupo.')
                if data.enabled and (not allowed(self.op,uid,tid,dest,tx) or dest['status']!='active'):raise ValueError('Ative somente com um grupo conectado e envios locais autorizados, ou um destino demonstrativo ativo.')
            if data.scout_profile_id:Scout(self.op).profile(uid,tid,data.scout_profile_id,tx)
            value={**data.model_dump(),'actor':uid,'revision':secrets.token_hex(16),'updatedAt':now()}
            tx.set(ref,value)
            tx.set(schedule,{'tenantId':tid,'actor':uid,'automationId':aid,'enabled':data.enabled,'dueAt':now(),
                'revision':value['revision'],'fence':secrets.token_hex(16),'cursor':None})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'automation.saved.sandbox','resource':aid,'at':now()})
            return {'id':aid,**value}
        return save(self.db.transaction())
    def page(self,uid,tid,before=''):
        col=self.tenant(uid,tid).collection('automations');query=col.order_by('name').order_by('__name__')
        if before:
            cursor=col.document(identifier(before)).get()
            if not cursor.exists:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}

    def selection_context(self,tid,did):
        from .distribution import automatic_order
        instant=now()
        live=list(self.active_jobs(tid,did).limit(QUEUE_CAP+2).stream())
        recent=self.db.collection('distributionJobs').where(filter=firestore.FieldFilter('tenantId','==',tid)).where(
            filter=firestore.FieldFilter('destinationId','==',did)).where(
            filter=firestore.FieldFilter('state','in',['simulated','sent'])).where(
            filter=firestore.FieldFilter('completedAt','>=',instant-timedelta(days=1))).order_by('completedAt',direction='DESCENDING').limit(8)
        completed=list(recent.stream())
        live.sort(key=lambda row:automatic_order(row.to_dict(),row.id,instant))
        return [fingerprint(row.get('snapshot')) for row in [*reversed(completed),*live] if row.to_dict().get('snapshot')]

    def diversify(self,rows,niche,context,history,rules,weights,hints):
        remaining={row.id:row for row in rows}
        items={identifier:row.to_dict() for identifier,row in remaining.items()}
        ties={identifier:ranking(item,rules.order) for identifier,item in items.items()}
        instant=now()
        revision=-1
        ranked=iter(())
        while remaining:
            if revision!=len(context):
                revision=len(context)
                ranked=iter(order_offers(((identifier,items[identifier]) for identifier in remaining),niche,context,history,instant,weights,hints,ties))
            identifier, decision=next(ranked)
            yield remaining.pop(identifier),decision

    def run(self,uid,tid,aid,scheduled=False):
        self.p.actor_active(uid)
        tenant=self.tenant(uid,tid,True,True)
        config=self.get(uid,tid,aid)
        if not config['enabled'] or not config['consent']:raise ValueError('Ative e autorize a automação antes de executar.')
        if self.queue.control(uid,tid).get('paused',True):raise ValueError('A operação está com todas as automações de distribuição pausadas. Retome na Fila de teste.')
        schedule=self.db.collection('automationSchedules').document(key(tid+':'+aid));fence=secrets.token_hex(16)
        ranked=config.get('rankedSelection') and config['source']=='scout'
        did=config['destination_ids'][0]
        managed=ranked and len(config['destination_ids'])==1 and not config['require_review']
        target=Destinations(self.op).get(uid,tid,did) if managed else None
        managed=bool(managed and target.get('operationMode')=='automated')
        interval=(target or {}).get('interval_minutes',1)
        group_routine = aid in {key('group-automation:'+did)[:32], key('group-prepared:'+did)[:32]}
        desired=min(QUEUE_CAP,QUEUE_CAP if group_routine else config['daily_tasks'],max(1,1440//interval))
        @firestore.transactional
        def claim(tx):
            self.tenant(uid,tid,True,True,tx)
            current=self.get(uid,tid,aid,tx)
            state=schedule.get(transaction=tx).to_dict() or {}
            control=tenant.collection('settings').document('distribution').get(transaction=tx).to_dict() or {'paused':True}
            if not current['enabled'] or not current['consent'] or current['revision']!=config['revision'] or control.get('paused',True):raise ValueError('Automação ou consentimento alterado. Revise a configuração.')
            if state.get('leaseUntil',now())>now():raise ValueError('A automação já está em execução.')
            if scheduled and (not state.get('enabled') or state.get('dueAt',now())>now()):
                return None,'waiting'
            if config.get('queueOnly') or config.get('rankedSelection'):
                workflow='manual' if config.get('queueOnly') else 'automated'
                for did in config['destination_ids']:
                    destination=Destinations(self.op).get(uid,tid,did,tx)
                    if not permits(destination,{'workflow':workflow}):
                        raise ValueError('Este grupo está usando outro modo.')
            if managed:
                target_now=Destinations(self.op).get(uid,tid,did,tx)
                coverage=self.coverage(tid,did,target_now,state,tx,cap=desired)
                refilling=state.get('refilling',False)
                phase=('disconnected' if not allowed(self.op,uid,tid,target_now,tx) else
                       'stocked' if coverage['minutes']>=coverage['target_minutes'] or
                         (coverage['minutes']>coverage['minimum_minutes'] and not refilling) else None)
                if phase:
                    tx.set(schedule,{**state,'phase':phase,'dueAt':now()+timedelta(seconds=REFILL_SECONDS),
                                     'leaseUntil':now(),'refilling':False if phase=='stocked' else refilling,
                                     'refillStartedAt':None if phase=='stocked' else state.get('refillStartedAt')})
                    return None,phase
            usage=tenant.collection('usage').document('automation-'+now().strftime('%Y-%m-%d'))
            day=usage.get(transaction=tx).to_dict() or {}
            run_limit=self.p.features(tid,tx)['limits'].get('automation_runs_day')
            if run_limit is not None and day.get('runs',0)>=run_limit:
                midnight=(now()+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
                tx.update(schedule,{'dueAt':midnight,'phase':'run_quota'})
                return None,'run_quota'
            tx.set(usage,{**day,'runs':day.get('runs',0)+1})
            tx.set(schedule,{**state,'fence':fence,'leaseUntil':now()+timedelta(minutes=5),'refilling':managed,
                             **({'refillStartedAt':state.get('refillStartedAt') or now()} if managed else {}),
                             'dueAt':now()+timedelta(minutes=5 if managed else config['interval_minutes'])})
            return (state.get('cursor'),coverage if managed else None),None
        cursor,idle=claim(self.db.transaction())
        if idle:return {'status':idle,'queued':0,'real_delivery':False}
        cursor,coverage=cursor
        correlation=secrets.token_hex(16)
        trace={'operation':tid,'automation':aid,'group':did,'correlation':correlation}
        group_settings=(target or {}).get('groupConfig',{})
        niche=group_settings.get('niche','')
        matching=niche_policy(niche)
        record(self.db,'scout_started',**trace,niche=matching.aliases[0] if matching else 'variedades' if known_niche(niche) else 'personalizado',
               price_min=group_settings.get('minimum_cents'),price_max=group_settings.get('maximum_cents'),
               commission_min=group_settings.get('minimum_commission_cents'),discount_min=group_settings.get('minimum_discount_percent'))
        def guard(tx):
            self.tenant(uid,tid,True,True,tx)
            current=self.get(uid,tid,aid,tx)
            state=schedule.get(transaction=tx).to_dict() or {}
            control=tenant.collection('settings').document('distribution').get(transaction=tx).to_dict() or {'paused':True}
            if not current['enabled'] or current['revision']!=config['revision'] or state.get('fence')!=fence or control.get('paused',True):raise ValueError('Automação pausada ou alterada durante a execução.')
        result={'at':now(),'automationId':aid,'actor':uid,'matched':0,'eligible':0,'prepared':0,'queued':0,'duplicates':0,'rejected':0,'errors':0,'attempted':0,'simulated':True,'real_delivery':False,'reasons':{}}
        def note(reason):
            result['reasons'][reason]=result['reasons'].get(reason,0)+1
        attempt_limit=config['max_per_run']
        next_delay=timedelta(minutes=config['interval_minutes'])
        consumed=None
        scanned_ids=set()
        scan_exhausted=False
        more_details=False
        try:
            if config.get('queueOnly'):
                if not config['require_review']:
                    result['queued']=self.queue.promote_group_queue(uid,tid,config['destination_ids'][0],aid,guard,config['max_per_run'])
                query=None
            elif config['source']=='scout':
                if managed:
                    attempt_limit=min(attempt_limit,max(0,coverage['target_count']-coverage['ready']))
                    next_delay=timedelta(seconds=REFILL_SECONDS)
                    if not allowed(self.op,uid,tid,target):
                        result['status']='disconnected'
                        attempt_limit=0
                    if attempt_limit:
                        scanned_ids,scan_exhausted=self.sweep(uid,tid,config,target,schedule,guard,result,note,attempt_limit,trace)
                elif config.get('collectOnRun',True):
                    try:
                        found=Scout(self.op).search(uid,tid,config['scout_profile_id'],automatic=True)
                    except shopee.RequestWait as error:
                        wait_for(result,error.code,error.retry_at,error.evidence)
                    except ValueError:
                        result['errors']+=1
                        note('Nova busca indisponível; verificando produtos já encontrados')
                    else:
                        result['rejected']+=found.get('rejected',0)
                        result['invalid']=found.get('invalid',0)
                        if found.get('rejected'):result['reasons']['Filtros da busca']=found['rejected']
                        if found.get('invalid'):result['reasons']['Dados incompletos da Shopee']=found['invalid']
                collection=tenant.collection('scoutCandidates')
                profile=Scout(self.op).profile(uid,tid,config['scout_profile_id'])
                query=collection.where(filter=firestore.FieldFilter('profileId','==',config['scout_profile_id'])).order_by('foundAt',direction='DESCENDING').order_by('__name__')
                if config.get('rankedSelection'):
                    query=collection.where(filter=firestore.FieldFilter('profileId','==',config['scout_profile_id'])).where(
                        filter=firestore.FieldFilter('niche','==',profile['niche'])).order_by('lastSeenAt',direction='DESCENDING').order_by('__name__')
            else:
                collection=tenant.collection('offers')
                query=collection.where(filter=firestore.FieldFilter('status','==','draft')).order_by('updatedAt',direction='DESCENDING').order_by('__name__')
            if query is not None and cursor and not ranked:
                snap=collection.document(cursor['id'] if isinstance(cursor,dict) else cursor).get()
                if snap.exists:query=query.start_at(snap) if isinstance(cursor,dict) and (cursor.get('offset') or cursor.get('resume')) else query.start_after(snap)
            rows=list(query.limit(50).stream()) if query is not None and attempt_limit else []
            if managed:
                missing_ids=scanned_ids.difference(row.id for row in rows)
                if missing_ids:
                    rows.extend(row for row in self.db.get_all(collection.document(cid) for cid in sorted(missing_ids)) if row.exists)
            if ranked:
                rules=models.ScoutProfile(**{k:profile[k] for k in models.ScoutProfile.model_fields if k in profile})
                rows.sort(key=lambda row:(-ranking(row.to_dict(),rules.order),row.id))
                if not isinstance(cursor,dict) or cursor.get('profile_revision')!=profile['revision']:cursor=None
                if cursor and not managed:
                    position=next((i for i,row in enumerate(rows) if row.id==cursor.get('id')),None)
                    if position is not None:rows=rows[position+(0 if cursor.get('resume') or cursor.get('offset') else 1):]+rows[:position]
            model=models.Automation(**{k:config[k] for k in models.Automation.model_fields if k in config})
            context=[]; histories_by_id={}; weights=None
            if managed and rows:
                context=self.selection_context(tid,did)
                histories_by_id=histories(self.db,tenant.collection('offerPrices'),[(row.id,row.to_dict()) for row in rows],now())
                weights=(self.p.control.document('offerSelection').get().to_dict() or {}).get('weights')
                from .selection_ai import automation_hints
                try:
                    hints=automation_hints(self.p,uid,tid,[(row.id,row.to_dict()) for row in rows],histories_by_id,context,profile['niche'],trace)
                except (ValueError, AccessDenied):
                    record(self.db,'scout_ai',**trace,reason='ai_fallback')
                    hints={}
                candidates=self.diversify(rows,profile['niche'],context,histories_by_id,rules,weights,hints)
            else:candidates=((row,None) for row in rows)
            @firestore.transactional
            def defer_candidate(tx,ref):
                guard(tx)
                tx.update(ref,{'detailRetryAt':now()+timedelta(seconds=REFILL_SECONDS)})
            for row, decision in candidates:
                self.p.actor_active(uid)
                consumed={'id':row.id,'offset':0};item=row.to_dict()
                _,failed=explain(item,model)
                outside_niche=config['niches'] and normalized(item.get('niche','')) not in {normalized(n) for n in config['niches']}
                if failed or outside_niche:
                    result['rejected']+=1
                    for reason in failed:note(reason)
                    if outside_niche:note('Nicho fora das preferências')
                    continue
                if config['source']=='scout':
                    niche=profile.get('niche','')
                    if (managed or known_niche(niche)) and (classify(niche,item)!='compatible' or not item.get('affiliate_link_provided')):
                        result['rejected']+=1
                        note('Tipo de produto ou link de afiliado não confirmado')
                        continue
                    if ranked and explain(item,rules)[1]:
                        result['rejected']+=1
                        note('Produto fora dos filtros atuais')
                        continue
                    result['matched']+=1
                    if ranked and len(config['destination_ids'])==1:
                        did=config['destination_ids'][0]
                        oid=key('scout-auto:'+item['profileId']+':'+item['product_key'])[:32]
                        jobs=self.db.collection('distributionJobs')
                        for field,value in [('tenantId',tid),('destinationId',did),('offerId',oid)]:
                            jobs=jobs.where(filter=firestore.FieldFilter(field,'==',value))
                        target=Destinations(self.op).get(uid,tid,did)
                        states=['pending','running'] if target.get('operationMode')=='automated' and not config['require_review'] else ['review','pending','running']
                        if jobs.where(filter=firestore.FieldFilter('state','in',states)).limit(1).get():
                            result['duplicates']+=1
                            note('Oferta já registrada na fila')
                            continue
                        candidate_offer={**item,'resolved_url':item.get('product_url')}
                        if self.queue.dismissed(tenant.collection('destinations').document(did),candidate_offer,now()):
                            result['duplicates']+=1
                            note('Produto retirado recentemente deste grupo')
                            continue
                        previous=tenant.collection('destinations').document(did).collection('productPublications').document(publication_key(candidate_offer)).get().to_dict()
                        # Only eliminate repeats that are blocked independently of a fresh lookup.
                        if self.known_repeat(previous,candidate_offer,target):
                            result['duplicates']+=1
                            note('Repetição bloqueada pelas regras do grupo')
                            continue
                    if managed and item.get('lastSeenAt',now()-timedelta(days=2))<now()-timedelta(days=1):
                        note('Produto antigo fora desta varredura')
                        continue
                    if managed and item.get('photoRetryAt',now())>now():
                        note(MEDIA_WAIT)
                        continue
                    if managed and item.get('detailRetryAt',now())>now():
                        continue
                    if decision and decision['status']!='elegível':
                        result['rejected']+=1
                        note('Seleção inteligente: '+decision['status'])
                        continue
                    if managed and result.get('verified',0)>=min(DETAIL_CHECKS_PER_ROUND,attempt_limit+2):
                        more_details=True
                        break
                    # Preparing a draft is allowed by this explicit automation consent;
                    # final simulation still waits for review when configured.
                    @firestore.transactional
                    def validate(tx):guard(tx)
                    validate(self.db.transaction())
                    result['eligible']+=1
                    record(self.db,'candidate_review',**trace,offer=oid if ranked and len(config['destination_ids'])==1 else None,
                           affiliate_link=item.get('affiliate_link_provided',False))
                    if managed:result['verified']=result.get('verified',0)+1
                    if managed and result['verified']==1:
                        @firestore.transactional
                        def preparing(tx):
                            guard(tx)
                            tx.update(schedule,{'phase':'preparing'})
                        preparing(self.db.transaction())
                    def photo_event(stage,reason):
                        record(self.db,'offer_photo_'+stage,**trace,offer=oid,reason=reason)
                    kwargs={'managed':True,'photo_event':photo_event} if managed else {}
                    approval=Scout(self.op).approve(uid,tid,[row.id],guard=guard,refresh=config.get('rankedSelection',False),**kwargs)['results'][0]
                    if approval['status']=='error':
                        result['errors']+=1
                        record(self.db,'candidate_rejected',**trace,offer=oid if ranked and len(config['destination_ids'])==1 else None,
                               reason=approval.get('reason') or approval.get('code'))
                        if approval.get('code')=='photo_unavailable':
                            note(MEDIA_STORAGE_WAIT if approval.get('reason')=='photo_storage_full' else MEDIA_WAIT)
                            continue
                        if approval.get('code') in WAIT_REASONS:
                            wait_for(result,approval['code'],approval['retry_at'],approval.get('evidence'))
                            break
                        if managed:defer_candidate(self.db.transaction(),row.reference)
                        note(PREPARATION_REASONS.get(approval.get('code'),'Produto não confirmado na preparação'))
                        continue
                    oid=approval['offer_id']
                    if managed:
                        verified=tenant.collection('offers').document(oid).get().to_dict() or {}
                        if (verified.get('source')!='shopee' or verified.get('product_key')!=item['product_key']
                                or verified.get('url')!=item['url'] or not verified.get('verifiedAt')
                                or not verified.get('photo_asset') or not verified.get('name') or not verified.get('price_cents')):
                            defer_candidate(self.db.transaction(),row.reference)
                            result['rejected']+=1
                            note('Identidade, link ou dados comerciais não confirmados')
                            record(self.db,'candidate_rejected',**trace,offer=oid,reason='product_unconfirmed')
                            continue
                        verdict=evaluate_offer(verified,profile['niche'],context,histories_by_id.get(row.id,()),now(),weights)
                        if verdict['status']!='elegível':
                            defer_candidate(self.db.transaction(),row.reference)
                            result['rejected']+=1
                            note('Confirmação comercial: '+verdict['status'])
                            reason={'qualidade':'product_quality','repetição':'product_repetition',
                                    'incompatível':'product_niche'}.get(verdict['status'],'product_unconfirmed')
                            record(self.db,'candidate_rejected',**trace,offer=oid,reason=reason)
                            continue
                        price=verdict['price']
                        record(self.db,'candidate_prepared',**trace,offer=oid,photo=bool(verified.get('photo_asset')),
                               affiliate_link=True,diversity_score=verdict['diversity'],price_samples=price['samples'],
                               price_change_percent=price['change_percent'])
                        result['prepared']+=1
                else:oid=row.id
                destination_ids=list(dict.fromkeys(config['destination_ids']))
                offset=cursor.get('offset',0) if isinstance(cursor,dict) and cursor.get('id')==row.id else 0
                exhausted=False
                for index,did in enumerate(destination_ids[offset:],start=offset):
                    usage=tenant.collection('usage').document('automation-'+now().strftime('%Y-%m-%d'))
                    @firestore.transactional
                    def reserve(tx):
                        guard(tx)
                        day=usage.get(transaction=tx).to_dict() or {};counts=day.get('tasks',{})
                        if counts.get(aid,0)>=config['daily_tasks']:return False
                        counts[aid]=counts.get(aid,0)+1;tx.set(usage,{**day,'tasks':counts});return True
                    if not group_routine and not reserve(self.db.transaction()):
                        note(LEGACY_GROUP_QUOTA)
                        if managed:result['quota']=True
                        consumed={'id':row.id,'offset':index,'resume':True};exhausted=True;break
                    result['attempted']+=1
                    try:
                        priority = 101 - result['attempted'] if config.get('rankedSelection') else config['priority']
                        task=self.queue.enqueue(uid,tid,models.DistributionRequest(offer_id=oid,destination_id=did,require_review=config['require_review'],
                            art=config['art'],send_photo=managed or config.get('sendPhoto',False),format=config['format'],priority=max(0,priority)),guard=guard,automation_id=aid,correlation=correlation,require_photo=managed)
                        if task.get('createdAt',now())<result['at']:
                            result['duplicates']+=1
                            note('Oferta já registrada na fila')
                        else:
                            result['queued']+=1
                            if managed:context.append(fingerprint(verified))
                    except ValueError:
                        result['errors']+=1
                        note('Fila indisponível para este produto ou grupo')
                        if managed:
                            record(self.db,'candidate_enqueue_failed',**trace,offer=oid,reason='queue_rejected')
                            defer_candidate(self.db.transaction(),row.reference)
                    if result['attempted']>=attempt_limit:
                        consumed={'id':row.id,'offset':index+1 if index+1<len(destination_ids) else 0};break
                if exhausted or result['attempted']>=attempt_limit:break
            if len(rows)<50 and consumed and consumed['id']==(rows[-1].id if rows else None) and consumed['offset']==0 and not consumed.get('resume'):consumed=None
            if ranked and consumed:consumed['profile_revision']=profile['revision']
        except (ValueError,AccessDenied):
            result['errors']+=1
            if managed:result.setdefault('status','error')
            note('Busca ou operação temporariamente indisponível')
        if managed:
            continuing=bool(attempt_limit and 'status' not in result
                            and (more_details or not scan_exhausted))
            if 'status' not in result:
                if result['queued']:result['status']='refilling'
                elif result.get('quota'):result['status']='quota'
                elif result.get('catalogue_error') and not result.get('last_search'):result['status']='catalogue_error'
                else:result['status']='searching' if continuing else 'empty'
            unavailable=(result.get('catalogue_error') or {}).get('kind') in {'http','network'}
            if unavailable:
                next_delay=timedelta(minutes=PROVIDER_RETRY_MINUTES)
            elif continuing and coverage['ready']+result['queued']<coverage['target_count']:
                next_delay=timedelta(seconds=CONTINUE_SECONDS)
        @firestore.transactional
        def finish(tx):
            state=schedule.get(transaction=tx).to_dict() or {}
            if state.get('fence')!=fence:return
            current=now()
            elapsed=max(1,round((current-(state.get('refillStartedAt') or result['at'])).total_seconds()))
            measured=state.get('refillSeconds')
            if managed and result['queued']:
                measured=round((3*measured+elapsed)/4) if measured else elapsed
            next_run=max(current+timedelta(seconds=2),result['retry_at']) if result.get('retry_at') else current+next_delay
            failures=0 if result.get('last_search') else state.get('catalogueFailures',0)
            if managed and (result.get('catalogue_error') or {}).get('code')==10000 and not result.get('last_search') and scan_exhausted and not result.get('retry_at'):
                next_run=current+timedelta(seconds=min(600,REFILL_SECONDS*2**failures))
                failures=min(5,failures+1)
            tx.update(schedule,{'leaseUntil':current,'lastAt':current,'lastResult':result,'cursor':consumed,
                               'phase':result.get('status'),'dueAt':next_run,
                               **({'refillSeconds':measured,'catalogueFailures':failures,
                                   'refillStartedAt':current if result['queued'] else state.get('refillStartedAt')} if managed else {}),
                               **({'lastSearch':result['last_search']} if result.get('last_search') else {})})
            tx.create(tenant.collection('automationRuns').document(secrets.token_hex(16)),result)
            record(self.db,'scout_finished' if result['queued'] else 'scout_wait',tx=tx,**trace,
                   found=result.get('found',result['matched']),matched=result['matched'],eligible=result['eligible'],
                   prepared=result['prepared'] if managed else None,queued=result['queued'],
                   errors=result['errors'],duplicates=result['duplicates'],rejected=result['rejected'],
                   reason=result.get('status'),provider_code=(result.get('catalogue_error') or {}).get('code'),next_search=next_run)
        finish(self.db.transaction())
        self.tenant(uid,tid)
        return result

    def active_jobs(self,tid,did):
        query=self.db.collection('distributionJobs')
        for field,value in [('tenantId',tid),('destinationId',did),('workflow','automated')]:
            query=query.where(filter=firestore.FieldFilter(field,'==',value))
        return query.where(filter=firestore.FieldFilter('state','in',['pending','running']))

    def coverage(self,tid,did,destination,schedule,tx=None,*,cap=QUEUE_CAP):
        group=self.db.collection('tenants').document(tid).collection('destinations').document(did)
        dispatch=group.collection('settings').document('dispatch').get(transaction=tx).to_dict() or {}
        instant=now()
        rows=self.active_jobs(tid,did).where(filter=firestore.FieldFilter('expiresAt','>',instant)).order_by(
            'expiresAt',direction='DESCENDING').select(['snapshot.source','snapshot.photo_asset','snapshot.price_cents','snapshot.url',
            'message','workflow','expiresAt','dueAt','dispatchAttemptedAt','expeditedAt','automaticOrderAt','priority','createdAt','blocked']
            ).limit(QUEUE_CAP*2).stream(transaction=tx)
        return queue_coverage(({'id':row.id,**row.to_dict()} for row in rows),destination,
                              dispatch.get('confirmedAt'),instant,schedule.get('refillSeconds'),cap)

    def sweep(self,uid,tid,config,target,schedule,guard,result,note,desired,trace):
        scout=Scout(self.op)
        pid=config['scout_profile_id']
        profile=scout.profile(uid,tid,pid)
        terms=niche_terms(profile.get('niche',''),profile['keywords'])
        tenant=self.db.collection('tenants').document(tid)
        did=config['destination_ids'][0]
        group=tenant.collection('destinations').document(did)
        ledger=group.collection('productPublications')
        queued={row.to_dict().get('offerId') for row in self.active_jobs(tid,did).limit(500).stream()}
        default={'page':1,'keyword_index':0}
        position=(schedule.get().to_dict() or {}).get('scan') or default
        if position.get('keyword_index',0)>=len(terms):position=default
        considered=set();available=set();families=set()
        scanned_ids=set()
        exhausted=False
        @firestore.transactional
        def progress(tx,phase,cursor):
            guard(tx)
            tx.update(schedule,{'phase':phase,'scan':cursor})
        for _ in range(SEARCH_PAGES_PER_ROUND):
            progress(self.db.transaction(),'searching',position)
            try:
                found=scout.search(uid,tid,pid,position['page'],position['keyword_index'],
                                   automatic=True,managed=True,guard=guard)
            except shopee.RequestWait as error:
                wait_for(result,error.code,error.retry_at,error.evidence)
                break
            except shopee.CatalogueError as error:
                result['errors']+=1
                result['catalogue_error']={'kind':error.kind,'code':error.code}
                if error.provider_category:result['catalogue_error']['category']=error.provider_category
                note(str(error))
                if error.kind=='graphql' and error.code==10000:
                    # One failed term must not pin this group's cursor. Provider waits
                    # are handled above and always stop the sweep.
                    position={'page':1,'keyword_index':(position['keyword_index']+1)%len(terms)}
                    progress(self.db.transaction(),'searching',position)
                    if position==default:
                        exhausted=True
                        break
                    continue
                result['status']='catalogue_error'
                break
            except ValueError:
                result['errors']+=1
                result['status']='error'
                note('A consulta não terminou devido à configuração ou ao estado da operação')
                break
            position=found['next'] or default
            exhausted=found['next'] is None
            record(self.db,'scout_response',**trace,page=found.get('page'),
                   found=len(found['items'])+found['rejected']+found['invalid'],rejected=found['rejected'])
            result['last_search']=found['queried_at']
            result['found']=result.get('found',0)+len(found['items'])+found['rejected']+found['invalid']
            progress(self.db.transaction(),'analyzing',position)
            result['rejected']+=found['rejected']
            for reason,count in found['relevance'].items():
                result['reasons'][reason]=result['reasons'].get(reason,0)+count
            if found['invalid']:result['reasons']['Dados incompletos da Shopee']=result['reasons'].get('Dados incompletos da Shopee',0)+found['invalid']
            for item in found['items']:
                scanned_ids.add(item['id'])
                product=item['product_key']
                if product in considered:continue
                considered.add(product)
                if max(item.get('photoRetryAt',now()),item.get('detailRetryAt',now()))>now():continue
                offer_id=key('scout-auto:'+pid+':'+product)[:32]
                candidate_offer={**item,'resolved_url':item['product_url']}
                previous=ledger.document(publication_key(candidate_offer)).get().to_dict()
                if offer_id in queued or self.known_repeat(previous,item,target) or self.queue.dismissed(group,candidate_offer,now()):continue
                available.add(product)
                families.add(fingerprint(item)['family'])
            if exhausted or (len(available)>=desired and len(families)>=min(3,desired)):break
        return scanned_ids,exhausted

    @staticmethod
    def known_repeat(previous,item,target):
        return previous and (previous.get('state') in {'running','unknown'} or
            not previous.get('verified') or
            item['price_cents']==previous.get('price_cents') or
            target.get('repeat_min_delta_cents') is None and target.get('repeat_min_delta_percent') is None)
    def request_run(self,uid,tid,aid):
        self.tenant(uid,tid,True,True)
        ref=self.db.collection('automationSchedules').document(key(tid+':'+identifier(aid)))
        @firestore.transactional
        def request(tx):
            self.tenant(uid,tid,True,True,tx)
            config=self.get(uid,tid,aid,tx)
            state=ref.get(transaction=tx).to_dict() or {}
            control=self.db.collection('tenants').document(tid).collection('settings').document('distribution').get(transaction=tx).to_dict() or {'paused':True}
            if not config['enabled'] or not config['consent'] or control.get('paused',True):raise ValueError('Ative a automação, autorize a preparação e retome o simulador antes de executar.')
            if state.get('leaseUntil',now())>now():raise ValueError('Automação em execução. Aguarde o resultado.')
            tx.update(ref,{'dueAt':now()})
        request(self.db.transaction());return {'status':'queued','simulated':True,'real_delivery':False}

    def restore_legacy_group_quota(self, *, tenant_id=None):
        """Resume old internal-quota deferrals while keeping explicit plan limits and provider waits."""
        query=self.db.collection('automationSchedules').where(filter=firestore.FieldFilter('phase','==','quota'))
        if tenant_id:
            query=query.where(filter=firestore.FieldFilter('tenantId','==',tenant_id))
        for row in query.stream():
            @firestore.transactional
            def restore(tx):
                current=row.reference.get(transaction=tx).to_dict() or {}
                reasons=(current.get('lastResult') or {}).get('reasons',{})
                instant=now()
                if (not current.get('enabled') or current.get('phase')!='quota' or
                        current.get('leaseUntil',instant)>instant or
                        not (reasons.get(LEGACY_GROUP_QUOTA) or reasons.get(CATALOGUE_QUOTA))):
                    return
                tid,aid=current['tenantId'],current['automationId']
                tenant=self.db.collection('tenants').document(tid)
                policy=tenant.collection('automations').document(aid).get(transaction=tx).to_dict() or {}
                targets=policy.get('destination_ids',[])
                if len(targets)==1 and aid==key('group-automation:'+targets[0])[:32]:
                    if reasons.get(CATALOGUE_QUOTA):
                        limit=self.p.features(tid,tx)['limits'].get('scout_requests_day')
                        usage=tenant.collection('usage').document('scout-'+instant.strftime('%Y-%m-%d')).get(transaction=tx).to_dict() or {}
                        if limit is not None and usage.get('requests',0)>=limit:
                            tx.update(row.reference,{'phase':'plan_quota'})
                            return
                    tx.update(row.reference,{'dueAt':instant,'phase':'waiting'})
            restore(self.db.transaction())

    def due(self,*,tenant_id=None,exclude=()):
        query=self.db.collection('automationSchedules').where(filter=firestore.FieldFilter('enabled','==',True))
        if tenant_id:query=query.where(filter=firestore.FieldFilter('tenantId','==',tenant_id))
        instant=now()
        rows=query.where(filter=firestore.FieldFilter('dueAt','<=',instant)).order_by('dueAt').limit(len(exclude)+16).get()
        return next((row for row in rows if row.id not in exclude and row.to_dict().get('leaseUntil',instant)<=instant),None)

    def restore_missing_group_schedules(self,*,tenant_id=None):
        rules=(self.db.collection('tenants').document(tenant_id).collection('automations') if tenant_id
               else self.db.collection_group('automations'))
        rules=rules.where(filter=firestore.FieldFilter('enabled','==',True))
        for row in rules.stream():
            rule=row.to_dict()
            targets=rule.get('destination_ids',[])
            if len(targets)!=1 or row.id!=key('group-automation:'+targets[0])[:32]:continue
            tenant=row.reference.parent.parent
            group=tenant.collection('destinations').document(targets[0])
            schedule=self.db.collection('automationSchedules').document(key(tenant.id+':'+row.id))
            @firestore.transactional
            def restore(tx):
                current=row.reference.get(transaction=tx).to_dict() or {}
                dest=group.get(transaction=tx).to_dict() or {}
                state=schedule.get(transaction=tx).to_dict() or {}
                if (not current.get('enabled') or not current.get('consent') or dest.get('status')!='active'
                        or mode(dest)!='automated' or not automation_access(self.p.features(tenant.id,tx)['features'])):return
                if state.get('enabled') and state.get('dueAt'):return
                tx.set(schedule,{'tenantId':tenant.id,'actor':current['actor'],'automationId':row.id,'enabled':True,
                    'revision':current['revision'],'dueAt':max(now(),state.get('dueAt') or now())},merge=True)
            restore(self.db.transaction())

    def tick(self,*,tenant_id=None,row=None):
        row=row if row is not None else self.due(tenant_id=tenant_id)
        if row is None:return False
        ref=row.reference;value=row.to_dict()
        try:self.run(value['actor'],value['tenantId'],value['automationId'],scheduled=True)
        except (ValueError,AccessDenied):
            @firestore.transactional
            def defer(tx):
                current=ref.get(transaction=tx).to_dict() or {}
                if (current.get('revision')!=value['revision'] or not current.get('enabled')
                        or current.get('leaseUntil',now())>now() or current.get('dueAt',now())>now()):return
                tid,aid=value['tenantId'],value['automationId']
                tenant=self.db.collection('tenants').document(tid)
                rule=tenant.collection('automations').document(aid)
                config=rule.get(transaction=tx).to_dict() or {}
                targets=config.get('destination_ids',[])
                if len(targets)==1 and aid==key('group-automation:'+targets[0])[:32] and not automation_access(self.p.features(tid,tx)['features']):
                    dest=tenant.collection('destinations').document(targets[0])
                    group=dest.get(transaction=tx).to_dict() or {}
                    if mode(group)=='automated':
                        revision=secrets.token_hex(16)
                        tx.update(dest,{'operationMode':'stopped','revision':revision,'groupConfig.enabled':False,
                            'groupConfig.collect':False,'groupConfig.automation_configured':True})
                        tx.update(rule,{'enabled':False,'revision':revision})
                        tx.update(ref,{'enabled':False,'revision':revision,'phase':'plan_paused','fence':revision})
                        return
                control=tenant.collection('settings').document('distribution').get(transaction=tx).to_dict() or {}
                phase='paused' if control.get('paused',True) else 'error'
                tx.update(ref,{'dueAt':now()+timedelta(seconds=REFILL_SECONDS),'phase':phase})
            defer(self.db.transaction())
        return True


def install(app,current_session):
    from fastapi import Depends
    def service():return Automations(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/automations')
    def page(tid:str,before:str='',session=Depends(current_session)):return service().page(session['uid'],tid,before)
    @app.post('/api/v1/workspaces/{tid}/automations')
    def create(tid:str,data:models.Automation,session=Depends(current_session)):return service().save(session['uid'],tid,data)
    @app.put('/api/v1/workspaces/{tid}/automations/{aid}')
    def save(tid:str,aid:str,data:models.Automation,session=Depends(current_session)):return service().save(session['uid'],tid,data,aid)
    @app.post('/api/v1/workspaces/{tid}/automations/{aid}/run')
    def run(tid:str,aid:str,session=Depends(current_session)):return service().request_run(session['uid'],tid,aid)
    @app.get('/api/v1/workspaces/{tid}/automations/{aid}/history')
    def history(tid:str,aid:str,before:str='',session=Depends(current_session)):
        s=service();s.get(session['uid'],tid,aid);col=s.tenant(session['uid'],tid).collection('automationRuns')
        query=col.where(filter=firestore.FieldFilter('automationId','==',aid)).order_by('at',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=col.document(identifier(before)).get()
            if not cursor.exists or cursor.to_dict()['automationId']!=aid:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}
