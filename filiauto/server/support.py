"""Tenant support tickets. Platform responses require owner MFA, never vault access."""
import re
from datetime import timedelta
from google.cloud import firestore
from . import models
from .operations import identifier
from .repository import AccessDenied,now,key


def safe_text(text):
    text=text.strip()
    if re.search(r'(?:sk-[a-zA-Z0-9_-]{15,}|AIza[\w-]{20,}|Bearer\s+\S+|oobCode=|(?:password|senha|secret|api.?key|token)\s*[:=]\s*\S+)',text,re.I):raise ValueError('Remova senhas, chaves, tokens e links de acesso do texto antes de enviar.')
    if not text:raise ValueError('Escreva uma mensagem para o atendimento.')
    return text


class Support:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db
    def tenant(self,uid,tid,write=False,tx=None):
        self.p.require(uid,tid,'support',write=write,owner=True,tx=tx)
        return self.db.collection('tenants').document(tid)
    def ticket(self,tid,rid,tx=None):
        ref=self.db.collection('supportTickets').document(identifier(rid));value=ref.get(transaction=tx).to_dict()
        if not value or value['tenantId']!=tid:raise AccessDenied
        return ref,value
    def create(self,uid,tid,data):
        tenant=self.tenant(uid,tid,True);rid=key(tid+':'+data.request_key)[:32];ref=self.db.collection('supportTickets').document(rid)
        subject=safe_text(data.subject);message=safe_text(data.message)
        @firestore.transactional
        def create(tx):
            self.tenant(uid,tid,True,tx)
            previous=ref.get(transaction=tx).to_dict()
            if previous:
                if previous['tenantId']!=tid or previous['actor']!=uid:raise AccessDenied
                return {'id':rid,**previous}
            usage=tenant.collection('usage').document('support-'+now().strftime('%Y-%m-%d'))
            count=(usage.get(transaction=tx).to_dict() or {}).get('count',0)
            if count>=self.p.features(tid,tx)['limits'].get('support_tickets_day',10):raise ValueError('Limite diário de chamados atingido. Continue um chamado existente.')
            value={'tenantId':tid,'actor':uid,'subject':subject,'category':data.category,'status':'open','revision':1,'createdAt':now(),'updatedAt':now()}
            tx.create(ref,value);tx.create(ref.collection('messages').document(data.request_key),{'author':'customer','actor':uid,'message':message,'at':now(),'sequence':1})
            tx.set(usage,{'count':count+1})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'support.created','resource':rid,'at':now()})
            return {'id':rid,**value}
        return create(self.db.transaction())
    def page(self,uid,tid,before='',status='',admin=False):
        if admin:self.p.require_admin(admin)
        if not admin:self.tenant(uid,tid)
        query=self.db.collection('supportTickets')
        if tid:query=query.where(filter=firestore.FieldFilter('tenantId','==',tid))
        if status:query=query.where(filter=firestore.FieldFilter('status','==',status))
        query=query.order_by('updatedAt',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=self.db.collection('supportTickets').document(identifier(before)).get()
            if not cursor.exists or (tid and cursor.to_dict()['tenantId']!=tid):raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}
    def detail(self,uid,tid,rid,before=0,admin=False):
        if admin:self.p.require_admin(admin)
        if not admin:self.tenant(uid,tid)
        ref,value=self.ticket(tid,rid)
        rows=list(ref.collection('messages').where(filter=firestore.FieldFilter('sequence','>',before)).order_by('sequence').limit(31).stream())
        return {'ticket':{'id':rid,**value},'messages':[r.to_dict() for r in rows[:30]],'next_sequence':rows[29].to_dict()['sequence'] if len(rows)>30 else None}
    def reply(self,uid,tid,rid,data,admin=False):
        if admin:self.p.require_admin(admin)
        message=safe_text(data.message)
        if not admin:self.tenant(uid,tid,True)
        tenant=self.db.collection('tenants').document(tid)
        @firestore.transactional
        def reply(tx):
            if not admin:self.tenant(uid,tid,True,tx)
            ref,value=self.ticket(tid,rid,tx)
            previous=ref.collection('messages').document(data.request_key).get(transaction=tx).to_dict()
            if previous:
                if previous['actor']!=uid:raise AccessDenied
                return {'revision':value['revision'],'reused':True}
            if value['revision']!=data.expected_revision:raise ValueError('O chamado mudou. Atualize a conversa antes de responder.')
            if value['revision']>=200:raise ValueError('Este chamado atingiu o limite de mensagens. Abra um novo atendimento e mencione o anterior.')
            if value['status']=='closed':raise ValueError('Reabra o chamado antes de responder.')
            status=(data.status or 'waiting_customer') if admin else 'open'
            if not admin and data.status is not None:raise ValueError('A resposta do cliente reabre o atendimento; altere o status pela ação apropriada.')
            revision=value['revision']+1
            tx.create(ref.collection('messages').document(data.request_key),{'author':'admin' if admin else 'customer','actor':uid,'message':message,'at':now(),'sequence':revision})
            tx.update(ref,{'status':status,'updatedAt':now(),'revision':revision})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'support.replied' if admin else 'support.customer_replied','resource':rid,'at':firestore.SERVER_TIMESTAMP})
            return {'revision':revision,'reused':False}
        return reply(self.db.transaction())
    def status(self,uid,tid,rid,data,admin=False):
        if admin:self.p.require_admin(admin)
        @firestore.transactional
        def update(tx):
            if not admin:self.tenant(uid,tid,True,tx)
            ref,value=self.ticket(tid,rid,tx)
            if value['revision']!=data.expected_revision:raise ValueError('O chamado mudou. Atualize antes de alterar o status.')
            tx.update(ref,{'status':data.status,'revision':value['revision']+1,'updatedAt':now()})
            tx.create(self.db.collection('tenants').document(tid).collection('audit').document(),{'actor':uid,'action':'support.status.'+data.status,'resource':rid,'at':now()})
        update(self.db.transaction());return {'status':data.status}
    def notice(self,uid,tid,data,session):
        self.p.require_admin(session)
        tenant=self.db.collection('tenants').document(tid)
        if not tenant.get().exists:raise AccessDenied
        title=safe_text(data.title);message=safe_text(data.message);nid=key(tid+':notice:'+data.request_key)[:32]
        @firestore.transactional
        def create(tx):
            ref=tenant.collection('notifications').document(nid)
            if ref.get(transaction=tx).exists:return
            tx.create(ref,{'kind':'admin','title':title,'message':message,'module':'support','resource':'','visibility':'owner','at':firestore.SERVER_TIMESTAMP})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'admin.notice','resource':nid,'at':now()})
        create(self.db.transaction());return {'id':nid}


def install(app,current_session):
    from fastapi import Depends,Query
    def service():return Support(app.state.operations)
    def admin(session=Depends(current_session)):
        app.state.repository.require_admin(session);return session
    @app.get('/api/v1/workspaces/{tid}/support/tickets')
    def page(tid:str,before:str='',status:str=Query('',pattern='^(|open|waiting_customer|resolved|closed)$'),session=Depends(current_session)):return service().page(session['uid'],tid,before,status)
    @app.post('/api/v1/workspaces/{tid}/support/tickets')
    def create(tid:str,data:models.SupportTicket,session=Depends(current_session)):return service().create(session['uid'],tid,data)
    @app.get('/api/v1/workspaces/{tid}/support/tickets/{rid}')
    def detail(tid:str,rid:str,before:int=Query(0,ge=0),session=Depends(current_session)):return service().detail(session['uid'],tid,rid,before)
    @app.post('/api/v1/workspaces/{tid}/support/tickets/{rid}/reply')
    def reply(tid:str,rid:str,data:models.SupportReply,session=Depends(current_session)):return service().reply(session['uid'],tid,rid,data)
    @app.patch('/api/v1/workspaces/{tid}/support/tickets/{rid}')
    def status(tid:str,rid:str,data:models.SupportStatus,session=Depends(current_session)):return service().status(session['uid'],tid,rid,data)
    @app.get('/api/v1/platform/support/tickets')
    def admin_page(before:str='',status:str=Query('',pattern='^(|open|waiting_customer|resolved|closed)$'),session=Depends(admin)):return service().page(session['uid'],'',before,status,session)
    @app.get('/api/v1/platform/support/{tid}/tickets/{rid}')
    def admin_detail(tid:str,rid:str,before:int=Query(0,ge=0),session=Depends(admin)):return service().detail(session['uid'],tid,rid,before,session)
    @app.post('/api/v1/platform/support/{tid}/tickets/{rid}/reply')
    def admin_reply(tid:str,rid:str,data:models.SupportReply,session=Depends(admin)):return service().reply(session['uid'],tid,rid,data,session)
    @app.patch('/api/v1/platform/support/{tid}/tickets/{rid}')
    def admin_status(tid:str,rid:str,data:models.SupportStatus,session=Depends(admin)):return service().status(session['uid'],tid,rid,data,session)
    @app.post('/api/v1/platform/support/{tid}/notice')
    def admin_notice(tid:str,data:models.AdminNotice,session=Depends(admin)):return service().notice(session['uid'],tid,data,session)
