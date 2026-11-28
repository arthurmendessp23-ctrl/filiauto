"""Private audit-derived notifications with bounded projection and member read state."""
from datetime import timedelta
import secrets
from google.cloud import firestore
from google.api_core.exceptions import AlreadyExists
from .repository import AccessDenied,now,key
from .operations import identifier

EVENTS={
    'ai.limit':('limit','Limite de IA atingido','O texto sem IA continua disponível. Confira os limites definidos para a integração.','integrations','owner'),
    'art.completed':('art','Arte disponível','Sua arte foi gerada. Abra a oferta para conferir e baixar.','composer','team'),
    'art.failed':('failure','Não foi possível gerar a arte','Confira imagem, permissões e dados da oferta.','composer','team'),
    'offer.review_required':('review','Oferta precisa de revisão','A consulta encontrou alteração ou não retornou o produto. Confira as condições antes de continuar.','composer','team'),
    'integration.failed':('integration','Falha na consulta da integração','Confira a configuração e tente novamente. Nenhum resultado foi inventado.','integrations','owner'),
    'channel.disconnected':('connection','Conexão desativada','A conexão de teste foi desativada pelo proprietário.','private_bot','owner'),
    'distribution.simulated':('task','Simulação concluída','A tarefa terminou no simulador local. Não houve envio real.','distribution','team'),
    'distribution.failed':('failure','Tarefa com falha','Confira o diagnóstico antes de tentar novamente.','distribution','team'),
    'distribution.unknown':('failure','Resultado incerto','Não repita a tarefa: a situação precisa de verificação.','distribution','team'),
    'csv.completed':('import','Importação concluída','Confira o progresso, duplicidades e erros por linha.','results','owner'),
    'support.replied':('support','Resposta no chamado','A equipe administrativa respondeu ao atendimento.','support','owner'),
}


class Notifications:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db
    def tenant(self,uid,tid,tx=None):
        scope=self.p.require(uid,tid,'notifications',tx=tx)
        return self.db.collection('tenants').document(tid),scope
    def page(self,uid,tid,before='',kind='',unread=False):
        tenant,scope=self.tenant(uid,tid)
        if scope.role=='owner':self.check_limits(uid,tid)
        source=self.db.collection('notificationSources').document(tid)
        if not source.get().exists:
            try:source.create({'dueAt':now()})
            except AlreadyExists:pass
        query=tenant.collection('notifications').order_by('at',direction='DESCENDING').order_by('__name__')
        if scope.role!='owner':query=query.where(filter=firestore.FieldFilter('visibility','==','team'))
        if kind:query=query.where(filter=firestore.FieldFilter('kind','==',kind))
        if before:
            cursor=tenant.collection('notifications').document(identifier(before)).get()
            if not cursor.exists or (scope.role!='owner' and cursor.to_dict()['visibility']!='team'):raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream());selected=rows[:20]
        read_refs=[tenant.collection('members').document(uid).collection('notificationReads').document(r.id) for r in selected]
        reads={r.id for r in self.db.get_all(read_refs) if r.exists} if read_refs else set()
        watermark=(tenant.collection('members').document(uid).get().to_dict() or {}).get('notificationsReadThrough')
        if watermark:reads.update(r.id for r in selected if r.to_dict().get('projectedAt',r.to_dict()['at'])<=watermark)
        self.tenant(uid,tid)
        return {'items':[{'id':r.id,**r.to_dict(),'read':r.id in reads} for r in selected if not unread or r.id not in reads],
            'next_cursor':rows[19].id if len(rows)>20 else None,'notice':'Notificações históricas são preparadas em lotes. O filtro de não lidas é aplicado a esta página; continue pelas anteriores.'}
    def check_limits(self,uid,tid):
        tenant,_=self.tenant(uid,tid);limits=self.p.features(tid)['limits'];day=now().strftime('%Y-%m-%d')
        checks=[('storage','bytes',limits.get('storage_mb',250)*1024*1024,'Armazenamento','storage'),
            ('arts-'+day,'count',limits.get('arts_per_day',1000),'Artes do dia','composer'),
            ('distribution-'+day,'requests',limits.get('distribution_requests_day',1000),'Tarefas do dia','distribution')]
        for name,field,budget,title,module in checks:
            data=tenant.collection('usage').document(name).get().to_dict() or {}
            if data.get(field,0)<budget:continue
            nid=key('limit:'+name+':'+str(budget))[:32];ref=tenant.collection('notifications').document(nid)
            @firestore.transactional
            def create(tx):
                self.tenant(uid,tid,tx)
                if ref.get(transaction=tx).exists:return
                tx.create(ref,{'kind':'limit','title':title+': limite atingido','message':'Confira o consumo e as condições do plano. Nenhuma cobrança foi realizada.','module':module,'resource':'','visibility':'owner','at':firestore.SERVER_TIMESTAMP})
            create(self.db.transaction())
    def read(self,uid,tid,nid):
        nid=identifier(nid)
        @firestore.transactional
        def mark(tx):
            tenant,scope=self.tenant(uid,tid,tx)
            value=tenant.collection('notifications').document(nid).get(transaction=tx).to_dict()
            if not value or (value['visibility']=='owner' and scope.role!='owner'):raise AccessDenied
            tx.set(tenant.collection('members').document(uid).collection('notificationReads').document(nid),{'at':now()})
        mark(self.db.transaction());return {'read':True}
    def read_all(self,uid,tid):
        @firestore.transactional
        def mark(tx):
            tenant,_=self.tenant(uid,tid,tx)
            tx.update(tenant.collection('members').document(uid),{'notificationsReadThrough':firestore.SERVER_TIMESTAMP})
        mark(self.db.transaction());return {'read':True}
    def tick(self,tid=None):
        if tid:
            sources=[self.db.collection('notificationSources').document(tid).get()]
        else:sources=list(self.db.collection('notificationSources').where(filter=firestore.FieldFilter('dueAt','<=',now())).order_by('dueAt').limit(1).stream())
        for source in sources:
            if not source.exists:continue
            tenant=self.db.collection('tenants').document(source.id);token=secrets.token_hex(16)
            @firestore.transactional
            def claim(tx):
                state=source.reference.get(transaction=tx).to_dict()
                if not state or state.get('leaseUntil',now())>now():return None
                tx.update(source.reference,{'leaseUntil':now()+timedelta(minutes=2),'token':token})
                return state
            state=claim(self.db.transaction())
            if state is None:continue
            current_tenant=tenant.get().to_dict() or {}
            if current_tenant.get('status')!='active' or not self.p.features(source.id)['features'].get('notifications'):
                source.reference.update({'leaseUntil':now(),'dueAt':now()+timedelta(minutes=5)})
                continue
            # Notify-producing audits use commit timestamps. Ignore unrelated audits
            # so a producer clock or delayed transaction cannot move this cursor past them.
            query=tenant.collection('audit').where(filter=firestore.FieldFilter('action','in',list(EVENTS))).order_by('at').order_by('__name__').limit(50)
            if state.get('cursor'):query=query.start_after({'at':state['at'],'__name__':tenant.collection('audit').document(state['cursor'])})
            rows=list(query.stream());events=[]
            for row in rows:
                data=row.to_dict();event=EVENTS.get(data.get('action'))
                if event:
                    kind,title,message,module,visibility=event
                    # No copied text, phone, credentials or arbitrary URLs from source records.
                    events.append((key(row.id)[:32],{'kind':kind,'title':title,'message':message,'module':module,'visibility':visibility,'resource':data.get('resource',''),'at':data['at']}))
            @firestore.transactional
            def finish(tx):
                current=source.reference.get(transaction=tx).to_dict() or {}
                if current.get('token')!=token:return
                records=[(tenant.collection('notifications').document(nid),event) for nid,event in events]
                existing=[ref.get(transaction=tx).to_dict() for ref,_ in records]
                for (ref,event),old in zip(records,existing):tx.set(ref,{**event,'projectedAt':old.get('projectedAt',old.get('at')) if old else firestore.SERVER_TIMESTAMP})
                changes={'leaseUntil':now(),'dueAt':now()+(timedelta(0) if len(rows)==50 else timedelta(seconds=30))}
                if rows:changes.update({'cursor':rows[-1].id,'at':rows[-1].to_dict()['at']})
                tx.update(source.reference,changes)
            finish(self.db.transaction())
        return len(sources)


def install(app,current_session):
    from fastapi import Depends,Query
    def service():return Notifications(app.state.operations)
    @app.post('/api/v1/workspaces/{tid}/notifications/read-all')
    def read_all(tid:str,session=Depends(current_session)):return service().read_all(session['uid'],tid)
    @app.get('/api/v1/workspaces/{tid}/notifications')
    def page(tid:str,before:str='',kind:str=Query('',pattern='^(|art|failure|review|integration|connection|task|import|support|limit|admin)$'),unread:bool=False,session=Depends(current_session)):
        return service().page(session['uid'],tid,before,kind,unread)
    @app.post('/api/v1/workspaces/{tid}/notifications/{nid}/read')
    def read(tid:str,nid:str,session=Depends(current_session)):return service().read(session['uid'],tid,nid)
