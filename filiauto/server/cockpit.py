"""Bounded administrative metadata; no tenant membership or credential impersonation."""
from pathlib import Path
import os,re,time
from google.cloud import firestore
from .config import data_directory
from .repository import AccessDenied

class Cockpit:
    def __init__(self,platform):self.p=platform;self.db=platform.db
    def client_details(self,session,tid):
        self.p.require_admin(session)
        if not re.fullmatch(r'[a-f0-9]{64}',tid):raise AccessDenied
        tenant=self.db.collection('tenants').document(tid);value=tenant.get().to_dict()
        if not value:raise AccessDenied
        owners=tenant.collection('members').where(filter=firestore.FieldFilter('role','==','owner')).limit(2).get()
        # Metadata only: never return vault entries, tokens, membership documents or messages.
        owner=None
        if len(owners)==1:
            profile=self.db.collection('users').document(owners[0].id).get().to_dict() or {}
            owner={'name':profile.get('displayName'),'email':profile.get('email') or owners[0].to_dict().get('email')}
        connections=[]
        for provider in ('shopee','openai','gemini'):
            saved=tenant.collection('connections').document(provider).get().to_dict()
            connections.append({'provider':provider,'configured':bool(saved),'status':saved.get('status','saved') if saved else 'not_configured'})
        from .repository import now
        usage={}
        for label,document in [('arts_month','arts-month-'+now().strftime('%Y-%m')),('storage','storage')]:
            saved=tenant.collection('usage').document(document).get().to_dict() or {}
            usage[label]=saved.get('bytes' if label=='storage' else 'count',0)
        usage['drafts']=tenant.collection('offers').where(filter=firestore.FieldFilter('status','==','draft')).count().get()[0][0].value
        usage['members']=tenant.collection('members').where(filter=firestore.FieldFilter('active','==',True)).count().get()[0][0].value
        usage['destinations']=tenant.collection('destinations').where(filter=firestore.FieldFilter('status','!=','archived')).count().get()[0][0].value
        activity=[{'action':r.to_dict().get('action'),'at':r.to_dict().get('at')} for r in tenant.collection('audit').order_by('at',direction='DESCENDING').limit(10).get()]
        history=[{'action':r.to_dict().get('action'),'at':r.to_dict().get('at'),'reason':r.to_dict().get('reason')} for r in self.db.collection('platformAudit').where(filter=firestore.FieldFilter('target','==',tid)).order_by('at',direction='DESCENDING').limit(10).get()]
        self.p.require_admin(session)
        return {'created_at':value.get('createdAt'),'owner':owner,'usage':usage,'limits':self.p.features(tid)['limits'],
            'connections':connections,'last_activity':activity[0]['at'] if activity else None,'activity':activity,'admin_history':history,
            'notice':'Metadados administrativos; sem acesso aos arquivos ou segredos. Atividade é o último evento registrado, não comprovação de usuário online. E-mail vem do cadastro Auth ou da membership; cadastros antigos podem exigir novo login para atualizar esse metadado.'}
    def page(self,session,before=''):
        self.p.require_admin(session)
        if before and not re.fullmatch(r'[a-f0-9]{64}',before):raise AccessDenied
        query=self.db.collection('tenants').order_by('__name__')
        if before:query=query.start_after({'__name__':self.db.collection('tenants').document(before)})
        rows=list(query.limit(11).stream());items=[]
        for row in rows[:10]:
            value=row.to_dict();tenant=row.reference;connections=[]
            for provider in ('shopee','openai','gemini'):
                stored=tenant.collection('connections').document(provider).get()
                if stored.exists:connections.append({'provider':provider,'configured':True,'status':stored.to_dict().get('status','saved')})
            channels=[{'status':r.to_dict()['status'],'provider':r.to_dict()['provider']} for r in tenant.collection('channelConnections').limit(20).get()]
            storage=tenant.collection('usage').document('storage').get().to_dict() or {}
            owner=tenant.collection('members').where(filter=firestore.FieldFilter('role','==','owner')).limit(1).get()
            errors=[]
            if owner:
                for name in ('jobs','distributionJobs','privateJobs'):
                    failed=self.db.collection(name).where(filter=firestore.FieldFilter('tenantId','==',row.id)).where(filter=firestore.FieldFilter('actor','==',owner[0].id)).where(filter=firestore.FieldFilter('state','in',['failed','unknown'])).limit(3).get()
                    errors.extend({'type':name,'state':r.to_dict()['state']} for r in failed)
            activity=[{'action':r.to_dict()['action'],'at':r.to_dict().get('at')} for r in tenant.collection('audit').order_by('at',direction='DESCENDING').limit(3).get()]
            items.append({'id':row.id,'name':value['displayName'],'status':value['status'],'connections':connections,'channels':channels,
                'storage_bytes':storage.get('bytes',0),'entitlements':self.p.features(row.id),'operational_errors_owner_sample':errors,'recent_activity':activity,
                'subscription':(tenant.collection('billing').document('subscription').get().to_dict() or {}).get('status','unmanaged'),
                'open_tickets':self.db.collection('supportTickets').where(filter=firestore.FieldFilter('tenantId','==',row.id)).where(filter=firestore.FieldFilter('status','in',['open','waiting_customer'])).count().get()[0][0].value})
        tenants=self.db.collection('tenants')
        billing=self.db.collection_group('billing')
        counts={status:billing.where(filter=firestore.FieldFilter('status','==',status)).count().get()[0][0].value for status in ('active','trialing','cancelled','expired')}
        active=list(billing.where(filter=firestore.FieldFilter('status','==','active')).limit(201).stream())
        from decimal import Decimal,ROUND_HALF_UP
        recurring=None
        if len(active)<=200:
            amounts=[]
            for sub in active:
                s=sub.to_dict();plan=s.get('plan_snapshot',{});annual=s.get('interval')=='annual';amount=plan.get('annual_cents' if annual else 'monthly_cents')
                if amount is None:break
                amounts.append(Decimal(amount)/(12 if annual else 1))
            if len(amounts)==len(active):recurring=int(sum(amounts,Decimal(0)).quantize(Decimal(1),rounding=ROUND_HALF_UP))
        return {'items':items,'next_cursor':rows[9].id if len(rows)>10 else None,'total_clients':tenants.count().get()[0][0].value,
            'subscription_counts':counts,'estimated_mrr_cents':recurring,'mrr_note':'Estimativa sandbox pelos snapshots ativos: anual / 12, arredondamento em centavos. Sem ajuste por cupons, reembolsos ou expiração ainda não processada; não equivale a recebimentos. Indisponível acima de 200 assinaturas ativas.',
            'suspended_clients':tenants.where(filter=firestore.FieldFilter('status','==','suspended')).count().get()[0][0].value,
            'pending_invoices':self.db.collection('billingInvoices').where(filter=firestore.FieldFilter('status','==','pending')).count().get()[0][0].value,
            'open_tickets':self.db.collection('supportTickets').where(filter=firestore.FieldFilter('status','in',['open','waiting_customer'])).count().get()[0][0].value,
            'active_clients':tenants.where(filter=firestore.FieldFilter('status','==','active')).count().get()[0][0].value,
            'financial':self.p.control.document('billingTotals').get().to_dict() or {'collected_cents':0,'refunded_cents':0,'simulation':True},'simulation':True,
            'notice':'Contagens do sandbox incluem fixtures. Erros são amostra de até três por tipo do proprietário, não inventário completo. Credencial salva/canal cadastrado não comprova integração real.'}
    def health(self,session):
        self.p.require_admin(session);root=data_directory();heartbeat=root/'worker.heartbeat'
        age=max(0,time.time()-heartbeat.stat().st_mtime) if heartbeat.exists() else None
        rss=None
        if Path('/proc/self/status').exists():
            for line in Path('/proc/self/status').read_text().splitlines():
                if line.startswith('VmRSS:'):rss=int(line.split()[1])*1024
        self.db.collection('platform').document('health').get()
        return {'api':'ready','firestore':'responding','worker_age_seconds':round(age,1) if age is not None else None,'worker_healthy':age is not None and age<90,
            'backend_process_rss_bytes':rss,'environment':self.p.profile.name,'production_locked':True,'real_delivery':False,
            'notice':'RSS do processo API, não memória total dos containers. Para CPU/RAM completos use o comando docker stats documentado. Sem garantia de capacidade de VPS.'}

def install(app,current_session):
    from fastapi import Depends
    def service():return Cockpit(app.state.repository)
    @app.get('/api/v1/platform/cockpit')
    def page(before:str='',session=Depends(current_session)):return service().page(session,before)
    @app.get('/api/v1/platform/health')
    def health(session=Depends(current_session)):return service().health(session)
    @app.get('/api/v1/platform/clients/{tid}/details')
    def client_details(tid:str,session=Depends(current_session)):return service().client_details(session,tid)
