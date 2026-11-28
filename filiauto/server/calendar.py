"""Bounded calendar merging queue tasks with explicitly human-assisted reminders."""
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
import base64
import json
from google.cloud import firestore
from . import models
from .operations import identifier
from .repository import now,key,AccessDenied
from .destinations import Destinations,evaluate
from .distribution import Distribution


def cursor_encode(at,rid):
    return base64.urlsafe_b64encode(json.dumps([at.isoformat(),rid],separators=(',',':')).encode()).decode().rstrip('=')


def cursor_decode(cursor):
    try:
        if len(cursor)>200:raise ValueError
        at,rid=json.loads(base64.urlsafe_b64decode(cursor+'='*((-len(cursor))%4)))
        value=datetime.fromisoformat(at)
        if value.tzinfo is None:raise ValueError
        return value,identifier(rid)
    except (ValueError,TypeError,UnicodeError,json.JSONDecodeError):raise ValueError('Página do calendário inválida.') from None


class Calendar:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db;self.dest=Destinations(op)
    def tenant(self,uid,tid,write=False,tx=None):
        self.p.require(uid,tid,'calendar',write=write,tx=tx)
        return self.db.collection('tenants').document(tid)
    def migrate(self):
        """One bounded migration, not a collection scan on every calendar request."""
        marker=self.db.collection('platform').document('calendar-index-v1')
        state=marker.get().to_dict() or {}
        if state.get('ready'):return True
        query=self.db.collection('distributionJobs').order_by('__name__')
        if state.get('cursor'):query=query.start_after({'__name__':self.db.collection('distributionJobs').document(state['cursor'])})
        rows=list(query.limit(100).get());batch=self.db.batch()
        for row in rows:
            data=row.to_dict()
            if 'calendarAt' not in data:
                scheduled=data.get('request',{}).get('scheduled_at')
                at=datetime.fromisoformat(scheduled) if scheduled else data['createdAt']
                batch.update(row.reference,{'calendarAt':at})
        batch.set(marker,{'cursor':rows[-1].id if rows else state.get('cursor'),'ready':len(rows)<100})
        batch.commit();return len(rows)<100
    def view(self,uid,tid,start,end,before='',destination_id='',niche='',state='',kind='all',size=30):
        tenant=self.tenant(uid,tid)
        if start.tzinfo is None or end.tzinfo is None or not timedelta(0)<end-start<=timedelta(days=43):raise ValueError('Escolha um período de até 43 dias com fuso horário.')
        if not (self.db.collection('platform').document('calendar-index-v1').get().to_dict() or {}).get('ready'):
            from fastapi import HTTPException
            raise HTTPException(503,'Preparando o calendário histórico. As tarefas estão preservadas. Tente em instantes.',headers={'Retry-After':'2'})
        cursor=cursor_decode(before) if before else None
        if cursor and not start<=cursor[0]<end:raise ValueError('A página não pertence ao período selecionado.')
        items=[]
        for col,entry_kind in [(self.db.collection('distributionJobs'),'queue'),(tenant.collection('calendarReminders'),'assisted')]:
            if kind!='all' and kind!=entry_kind:continue
            q=col
            if entry_kind=='queue':q=q.where(filter=firestore.FieldFilter('tenantId','==',tid))
            q=q.where(filter=firestore.FieldFilter('calendarAt','>=',start)).where(filter=firestore.FieldFilter('calendarAt','<',end))
            if destination_id:q=q.where(filter=firestore.FieldFilter('destinationId','==',identifier(destination_id)))
            if niche:q=q.where(filter=firestore.FieldFilter('snapshot.niche','==',niche))
            if state:q=q.where(filter=firestore.FieldFilter('state','==',state))
            q=q.order_by('calendarAt').order_by('__name__')
            if cursor:q=q.start_after({'calendarAt':cursor[0],'__name__':col.document(cursor[1])})
            for row in q.limit(size+1).stream():items.append({'id':row.id,'kind':entry_kind,**row.to_dict()})
        items.sort(key=lambda item:(item['calendarAt'],item['id']))
        selected=items[:size]
        names={r.id:(r.to_dict() or {}).get('name','Destino indisponível') for r in self.db.get_all([tenant.collection('destinations').document(did) for did in {r['destinationId'] for r in selected}])} if selected else {}
        for row in selected:row['destination_name']=names.get(row['destinationId'],'Destino indisponível')
        return {'items':selected,'next_cursor':cursor_encode(items[size-1]['calendarAt'],items[size-1]['id']) if len(items)>size else None,
            'notice':'Fila: somente simulação. Lembrete assistido exige ação humana; concluir não comprova envio ou entrega.'}
    def reminder(self,uid,tid,data):
        tenant=self.tenant(uid,tid,True)
        if not now()-timedelta(minutes=5)<=data.scheduled_at<=now()+timedelta(days=366):raise ValueError('Escolha um horário futuro dentro de um ano.')
        did=identifier(data.destination_id);oid=identifier(data.offer_id)
        rid=key(tid+':'+did+':'+oid+':'+data.scheduled_at.isoformat())[:32]
        ref=tenant.collection('calendarReminders').document(rid)
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,tx)
            destination=self.dest.get(uid,tid,did,tx)
            self.p.require(uid,tid,'offers',write=True,tx=tx)
            offer=tenant.collection('offers').document(oid).get(transaction=tx).to_dict()
            previous=ref.get(transaction=tx).to_dict()
            if previous:return {'id':rid,'kind':'assisted',**previous}
            if not offer or destination['status']=='archived':raise AccessDenied
            usage=tenant.collection('usage').document('calendar-'+now().strftime('%Y-%m-%d'))
            count=(usage.get(transaction=tx).to_dict() or {}).get('requests',0)
            if count>=self.p.features(tid,tx)['limits'].get('calendar_reminders_day',100):raise ValueError('Limite diário de lembretes atingido.')
            for mid in {offer.get('photo_asset'),offer.get('logo_asset')}-{None}:
                meta=tenant.collection('media').document(mid).get(transaction=tx).to_dict()
                if not meta or meta.get('state','active')!='active':raise ValueError('Mídia indisponível.')
            value={'tenantId':tid,'actor':uid,'destinationId':did,'offerId':oid,'calendarAt':data.scheduled_at,
                'snapshot':offer,'state':'planned','note':data.note,'createdAt':now(),'real_delivery':False}
            tx.set(usage,{'requests':count+1});tx.create(ref,value)
            for mid in {offer.get('photo_asset'),offer.get('logo_asset')}-{None}:
                tx.set(tenant.collection('media').document(mid).collection('references').document('calendar-'+rid),{'tenantId':tid,'kind':'assisted_reminder','reminderId':rid})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'calendar.reminder.created','resource':rid,'at':now()})
            return {'id':rid,'kind':'assisted',**value}
        return save(self.db.transaction())
    def entry(self,uid,tid,kind,rid,tx=None):
        tenant=self.tenant(uid,tid,tx=tx)
        if kind=='queue':return Distribution(self.op).job(uid,tid,rid,tx=tx)
        if kind!='assisted':raise AccessDenied
        value=tenant.collection('calendarReminders').document(identifier(rid)).get(transaction=tx).to_dict()
        if not value:raise AccessDenied
        return value
    def reschedule(self,uid,tid,kind,rid,at):
        tenant=self.tenant(uid,tid,True)
        if not now()-timedelta(minutes=5)<=at<=now()+timedelta(days=366):raise ValueError('Escolha um horário futuro dentro de um ano.')
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,tx)
            value=self.entry(uid,tid,kind,rid,tx)
            if value['state'] not in {'pending','review','planned'}:raise ValueError('Somente tarefas pendentes/revisão ou lembretes planejados podem ser reagendados.')
            destination=self.dest.get(uid,tid,value['destinationId'],tx)
            if destination['status']=='archived':raise ValueError('Destino arquivado.')
            ref=self.db.collection('distributionJobs').document(rid) if kind=='queue' else tenant.collection('calendarReminders').document(rid)
            changes={'calendarAt':at,'updatedAt':now()}
            if kind=='queue':
                self.p.require(uid,tid,'distribution',write=True,tx=tx)
                self.p.require(uid,tid,'offers',write=True,tx=tx)
                request={**value['request'],'scheduled_at':at.isoformat(),'expires_at':(at+timedelta(hours=24)).isoformat()}
                changes.update({'dueAt':at,'expiresAt':at+timedelta(hours=24),'request':request,'fence':__import__('secrets').token_hex(16),'state':'review'})
            tx.update(ref,changes)
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'calendar.rescheduled.'+kind,'resource':rid,'at':now()})
        save(self.db.transaction());return {'status':'rescheduled','review_required':kind=='queue'}
    def action(self,uid,tid,rid,action):
        tenant=self.tenant(uid,tid,True)
        @firestore.transactional
        def update(tx):
            self.tenant(uid,tid,True,tx)
            value=self.entry(uid,tid,'assisted',rid,tx)
            if value['state']!='planned':raise ValueError('O lembrete já foi encerrado.')
            state='cancelled' if action=='cancel' else 'completed_assisted'
            tx.update(tenant.collection('calendarReminders').document(rid),{'state':state,'updatedAt':now(),'completedBy':uid,'real_delivery':False})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'calendar.reminder.'+action,'resource':rid,'at':now()})
            return {'state':state,'real_delivery':False}
        return update(self.db.transaction())
    def detail(self,uid,tid,kind,rid):
        tenant=self.tenant(uid,tid);entry=self.entry(uid,tid,kind,rid);did=entry['destinationId']
        destination=self.dest.get(uid,tid,did)
        at=entry['calendarAt'];zone=ZoneInfo(destination['timezone']);local=at.astimezone(zone)
        start=datetime(local.year,local.month,local.day,tzinfo=zone);end=start+timedelta(days=1)
        conflicts=[];count=0
        for col,source in [(self.db.collection('distributionJobs'),'queue'),(tenant.collection('calendarReminders'),'assisted')]:
            query=col
            if source=='queue':query=query.where(filter=firestore.FieldFilter('tenantId','==',tid))
            query=query.where(filter=firestore.FieldFilter('destinationId','==',did)).where(filter=firestore.FieldFilter('state','in',(['pending','review','running','simulated'] if source=='queue' else ['planned','completed_assisted'])))
            count+=query.where(filter=firestore.FieldFilter('calendarAt','>=',start)).where(filter=firestore.FieldFilter('calendarAt','<',end)).count().get()[0][0].value
            gap=timedelta(minutes=destination['interval_minutes'])
            rows=query.where(filter=firestore.FieldFilter('calendarAt','>',at-gap)).where(filter=firestore.FieldFilter('calendarAt','<',at+gap)).order_by('calendarAt').limit(4).get()
            conflicts.extend({'id':r.id,'kind':source,'at':r.to_dict()['calendarAt']} for r in rows if not (source==kind and r.id==rid))
        notices=[]
        if conflicts:notices.append('Há outras tarefas/lembretes dentro do intervalo mínimo do destino.')
        if count>destination['daily_limit']:notices.append('Quantidade planejada para este dia supera o limite diário do destino.')
        check=self.dest.check(uid,tid,did,entry['offerId'],at=at)
        current=self.op.draft(uid,tid,entry['offerId'])
        return {'id':rid,'kind':kind,**entry,'destination':{'name':destination['name'],'timezone':destination['timezone']},
            'current_offer':current,'offer_changed':current.get('updatedAt')!=entry['snapshot'].get('updatedAt'),
            'conflicts':conflicts,'planned_day_count':count,'planning_warnings':notices,'compatibility':check,
            'notice':'Conflitos são de planejamento; a fila revalida regras e reservas na execução. Lembretes nunca são enviados automaticamente.'}


def install(app,current_session):
    from fastapi import Depends,Query
    def service():return Calendar(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/calendar')
    def view(tid:str,start:datetime,end:datetime,before:str='',destination_id:str='',niche:str=Query('',max_length=60),
             state:str=Query('',pattern='^(|pending|review|running|simulated|cancelled|failed|unknown|expired|planned|completed_assisted)$'),
             kind:str=Query('all',pattern='^(all|queue|assisted)$'),size:int=Query(30,ge=1,le=50),session=Depends(current_session)):
        return service().view(session['uid'],tid,start,end,before,destination_id,niche,state,kind,size)
    @app.post('/api/v1/workspaces/{tid}/calendar/reminders')
    def reminder(tid:str,data:models.CalendarReminder,session=Depends(current_session)):return service().reminder(session['uid'],tid,data)
    @app.get('/api/v1/workspaces/{tid}/calendar/{kind}/{rid}')
    def detail(tid:str,kind:str,rid:str,session=Depends(current_session)):return service().detail(session['uid'],tid,kind,rid)
    @app.put('/api/v1/workspaces/{tid}/calendar/{kind}/{rid}/schedule')
    def reschedule(tid:str,kind:str,rid:str,data:models.CalendarReschedule,session=Depends(current_session)):
        return service().reschedule(session['uid'],tid,kind,rid,data.scheduled_at)
    @app.post('/api/v1/workspaces/{tid}/calendar/assisted/{rid}/action')
    def action(tid:str,rid:str,data:models.ReminderAction,session=Depends(current_session)):
        return service().action(session['uid'],tid,rid,data.action)
