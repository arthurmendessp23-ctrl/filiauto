"""Sandbox subscriptions/invoices; entitlement changes require authoritative PSP state."""
import calendar
from datetime import timedelta
import hashlib
import hmac
import json
import secrets
import random,time
from google.api_core.exceptions import Aborted
from google.cloud import firestore
from . import billing_models as models
from .operations import identifier
from .payments import Simulator
from .repository import AccessDenied,now,key

def term_end(start,interval):
    month=start.month+1 if interval=='monthly' else start.month
    year=start.year+(month>12)+(interval=='annual');month=(month-1)%12+1
    return start.replace(year=year,month=month,day=min(start.day,calendar.monthrange(year,month)[1]))

def effective(subscription,at):
    """Time-based enforcement never waits for the housekeeping worker."""
    sub=subscription or {};plan=sub.get('plan_snapshot',{})
    if sub.get('status')=='suspended':return False,plan
    future=sub.get('next_term')
    if future and future['start']<=at<future['end']:return True,future['plan_snapshot']
    if sub.get('status') in {'refunded','cancelled'}:return False,plan
    if sub.get('period_end') and at<sub['period_end']:return True,plan
    if sub.get('status')=='trialing' and sub.get('trial_end') and at<sub['trial_end']:return True,plan
    grace=sub.get('grace_end') or (sub.get('period_end')+timedelta(days=sub.get('grace_days',0)) if sub.get('period_end') else None)
    return bool(grace and at<grace and not sub.get('cancel_at_end')),plan

class Billing:
    def __init__(self,platform):self.p=platform;self.db=platform.db;self.provider=Simulator(platform)
    def tenant(self,uid,tid,tx=None):
        scope=self.p.tenant_context(uid,tid,tx)
        if scope.role!='owner':raise AccessDenied
        return self.db.collection('tenants').document(tid)
    def subscription(self,tid):return self.db.collection('tenants').document(tid).collection('billing').document('subscription')
    def policy(self,tx=None):
        value=self.p.control.document('billingPolicy').get(transaction=tx).to_dict() or {}
        return models.BillingPolicy.model_validate(value).model_dump()
    def catalog(self,uid,tid):
        self.tenant(uid,tid)
        rows=list(self.db.collection('plans').where(filter=firestore.FieldFilter('active','==',True)).order_by('name').limit(100).stream())
        # Keep the explicitly seeded sandbox examples discoverable even after many
        # test plans have accumulated; no full collection read or price overwrite.
        seed=self.p.control.document('seed-filiauto2-v1').get().to_dict() or {}
        priority=[r for r in self.db.get_all([self.db.collection('plans').document(pid) for pid in seed.get('plan_ids',[])[:3]]) if r.exists and r.to_dict().get('active')] if seed.get('plan_ids') else []
        ordered={r.id:r for r in [*priority,*rows]}
        from .product_policy import policy
        product=policy(self.p)
        if product:
            ids=[product['free_plan_id'],product['pro_plan_id']]
            sub=self.subscription(tid).get().to_dict() or {}
            previous=(sub.get('plan_snapshot') or {}).get('id')
            if previous and previous not in ids:ids.append(previous)
            ordered={r.id:r for r in self.db.get_all([self.db.collection('plans').document(pid) for pid in ids]) if r.exists and r.to_dict().get('active')}
            if previous and previous not in ordered:
                old=self.db.collection('plans').document(previous).get()
                if old.exists:ordered[previous]=old
        return {'provider':'simulation','real_charge':False,'methods':list(self.provider.methods),'plans':[{'id':r.id,**r.to_dict()} for r in ordered.values()],
            'notice':'Preços cadastrados pelo administrador. Pix, cartão e boleto são cenários simulados, sem instrumento financeiro real.'}
    def invoice(self,uid,tid,iid,tx=None):
        self.tenant(uid,tid,tx)
        value=self.db.collection('billingInvoices').document(identifier(iid)).get(transaction=tx).to_dict()
        if not value or value['tenantId']!=tid:raise AccessDenied
        return {'id':iid,**value}
    def audit(self,tx,tid,actor,action,resource):
        tx.create(self.db.collection('tenants').document(tid).collection('billingHistory').document(),{'actor':actor,'action':action,'resource':resource,'at':firestore.SERVER_TIMESTAMP,'simulation':True})
    def schedule(self,tx,tid,sub):
        dates=[sub.get('trial_end') if sub.get('status')=='trialing' else None,
            sub.get('period_end') if sub.get('status')=='active' else None,
            sub.get('grace_end') if sub.get('status')=='past_due' else None,
            (sub.get('next_term') or {}).get('start'),sub.get('checkout_expires')]
        dates=[d for d in dates if d and d>now()]
        tx.set(self.db.collection('billingSchedules').document(tid),{'state':'active' if dates else 'idle','dueAt':min(dates) if dates else now(),'tenantId':tid})
    def checkout(self,uid,tid,data):
        tenant=self.tenant(uid,tid);iid=key(tid+':'+uid+':'+data.request_key)[:32]
        ref=self.db.collection('billingInvoices').document(iid);subref=self.subscription(tid)
        fingerprint=key(json.dumps(data.model_dump(),sort_keys=True))
        @firestore.transactional
        def create(tx):
            self.tenant(uid,tid,tx)
            existing=ref.get(transaction=tx).to_dict()
            if existing:
                if existing['fingerprint']!=fingerprint:raise ValueError('Referência do checkout já utilizada com outras opções.')
                return {'id':iid,**existing}
            sub=subref.get(transaction=tx).to_dict() or {}
            if sub.get('pending_invoice'):raise ValueError('Existe checkout em aberto. Conclua ou cancele a tentativa atual.')
            if sub.get('next_term'):raise ValueError('O próximo período já está pago. Confira sua assinatura antes de trocar novamente.')
            plan=self.db.collection('plans').document(data.plan_id).get(transaction=tx).to_dict()
            from .product_policy import policy
            product=policy(self.p,tx)
            acquired=(sub.get('plan_snapshot') or {}).get('id')==data.plan_id
            if not plan or (not plan.get('active') and not acquired) or plan.get('version')!=data.plan_version:raise ValueError('O plano mudou ou não está disponível. Atualize a seleção.')
            if product and data.plan_id not in {product['free_plan_id'],product['pro_plan_id']} and not acquired:raise ValueError('Este plano não está disponível para novas contratações.')
            if plan.get('access_type')=='free':raise ValueError('O Gratuito não exige checkout ou pagamento. Continue no painel.')
            amount=plan.get('monthly_cents' if data.interval=='monthly' else 'annual_cents')
            if amount is None:raise ValueError('O preço deste período ainda não foi definido pelo administrador.')
            policy=self.policy(tx);coupon_ref=None;coupon=None;discount=0
            if data.coupon:
                coupon_ref=self.p.control.document('billingCoupons').collection('items').document(key(data.coupon.upper())[:32])
                coupon=coupon_ref.get(transaction=tx).to_dict()
                if not coupon or not coupon['active'] or coupon['expires_at']<=now() or (coupon['plan_ids'] and data.plan_id not in coupon['plan_ids']):raise ValueError('Cupom indisponível para este plano.')
                if coupon.get('used',0)+coupon.get('reserved',0)>=coupon['max_redemptions']:raise ValueError('O limite de utilização deste cupom foi atingido.')
                discount=min(amount,coupon['discount_cents'] or amount*coupon['percent_bps']//10000)
            start=now()
            if data.timing=='next_period':
                if not sub.get('period_end') or sub['period_end']<=now():raise ValueError('Não existe período ativo para agendar esta alteração.')
                start=sub['period_end']
            expires=now()+timedelta(minutes=policy['checkout_minutes'])
            trial_end=sub.get('trial_end')
            if not sub.get('trial_used') and plan.get('trial_days',0) and not sub.get('period_end'):
                trial_end=now()+timedelta(days=plan['trial_days'])
            current={**sub,'managed':True,'actor':uid,'revision':sub.get('revision',0)+1,'pending_invoice':iid,'checkout_expires':expires,
                'grace_days':policy['grace_days'],'updatedAt':now()}
            if not sub.get('period_end'):
                current.update({'status':'trialing' if trial_end and trial_end>now() else 'pending','trial_end':trial_end,
                    'trial_used':bool(sub.get('trial_used') or trial_end),'plan_snapshot':{'id':data.plan_id,**plan},'interval':data.interval})
            elif sub['period_end']<=now():
                current.update({'status':'pending','plan_snapshot':{'id':data.plan_id,**plan},'interval':data.interval,'grace_end':None})
            value={'tenantId':tid,'actor':uid,'plan_snapshot':{'id':data.plan_id,**plan},'interval':data.interval,'method':data.method,
                'base_cents':amount,'discount_cents':discount,'amount_cents':amount-discount,'currency':'BRL','provider':'simulation','real_charge':False,
                'payment_id':iid,'status':'pending','refunded_cents':0,'provider_version':0,'fingerprint':fingerprint,
                'start':start,'expiresAt':expires,'createdAt':now(),'coupon_id':coupon_ref.id if coupon_ref else None,'coupon_state':'reserved' if coupon else None}
            tx.create(ref,value)
            tx.create(self.db.collection('paymentSimulator').document(iid),{'invoiceId':iid,'tenantId':tid,'amount_cents':amount-discount,'currency':'BRL','status':'pending','refunded_cents':0,'version':1,'createdAt':now()})
            if coupon_ref:tx.update(coupon_ref,{'reserved':coupon.get('reserved',0)+1})
            tx.set(subref,current);tx.update(tenant,{'billingManaged':True,**({'freeEligible':True} if product and data.plan_id==product['pro_plan_id'] else {})});self.schedule(tx,tid,current)
            self.audit(tx,tid,uid,'checkout.created',iid)
            return {'id':iid,**value}
        # SDK retries conflicting commits; a bounded jittered retry also handles
        # emulator lock timeouts. The same invoice key makes an uncertain retry safe.
        for attempt in range(3):
            try:return create(self.db.transaction())
            except ValueError as error:
                if not isinstance(error.__cause__,Aborted):raise
                if attempt==2:raise Aborted('Checkout concorrente; tente novamente com a mesma referência.') from None
                time.sleep(random.uniform(.05,.2)*(attempt+1))
    def reconcile(self,payment_id):
        ref=self.db.collection('billingInvoices').document(identifier(payment_id))
        @firestore.transactional
        def apply(tx):
            payment=self.provider.get(payment_id,tx);invoice=ref.get(transaction=tx).to_dict()
            if not invoice or payment['invoiceId']!=ref.id or payment['tenantId']!=invoice['tenantId'] or payment['amount_cents']!=invoice['amount_cents'] or payment['currency']!='BRL':raise AccessDenied
            if payment['version']<=invoice['provider_version']:return False
            tid=invoice['tenantId'];subref=self.subscription(tid);sub=subref.get(transaction=tx).to_dict() or {}
            coupon_ref=self.p.control.document('billingCoupons').collection('items').document(invoice['coupon_id']) if invoice.get('coupon_id') else None
            coupon=coupon_ref.get(transaction=tx).to_dict() if coupon_ref else None
            totals_ref=self.p.control.document('billingTotals');totals=totals_ref.get(transaction=tx).to_dict() or {}
            was_paid=invoice.get('collected_cents',0)
            paid=invoice['amount_cents'] if payment['status'] in {'paid','partially_refunded','refunded'} else 0
            changes={'status':payment['status'],'provider_version':payment['version'],'refunded_cents':payment['refunded_cents'],'collected_cents':paid,'updatedAt':now()}
            if payment['status'] in {'paid','partially_refunded'} and not was_paid and invoice['status'] not in {'paid','partially_refunded'}:
                valid=sub.get('pending_invoice')==ref.id and sub.get('status')!='cancelled' and payment.get('paidAt',now())<=invoice['expiresAt'] and invoice['status']=='pending'
                if valid:
                    term={'invoice_id':ref.id,'start':max(now(),invoice['start']),'plan_snapshot':invoice['plan_snapshot'],'interval':invoice['interval']}
                    term['end']=term_end(term['start'],term['interval'])
                    if term['start']>now():sub['next_term']=term;sub['cancel_at_end']=False
                    else:sub.update({'status':'active','period_start':term['start'],'period_end':term['end'],'current_invoice':ref.id,'plan_snapshot':term['plan_snapshot'],'interval':term['interval'],'cancel_at_end':False,'grace_end':None})
                    sub.update({'pending_invoice':None,'checkout_expires':None,'revision':sub.get('revision',0)+1})
                else:changes['status']='paid_review';changes['review_required']=True
            if payment['status']=='refunded':
                if sub.get('pending_invoice')==ref.id:sub.update({'pending_invoice':None,'checkout_expires':None,'revision':sub.get('revision',0)+1})
                if sub.get('current_invoice')==ref.id:sub.update({'status':'refunded','revision':sub.get('revision',0)+1})
                if (sub.get('next_term') or {}).get('invoice_id')==ref.id:sub.pop('next_term');sub.update({'cancel_at_end':True,'revision':sub.get('revision',0)+1})
            if payment['status'] in {'failed','cancelled'} and sub.get('pending_invoice')==ref.id:
                sub.update({'pending_invoice':None,'checkout_expires':None,'revision':sub.get('revision',0)+1})
            if coupon and invoice.get('coupon_state')=='reserved' and payment['status']!='pending':
                consumed=payment['status'] in {'paid','partially_refunded','refunded'}
                tx.update(coupon_ref,{'reserved':max(0,coupon.get('reserved',0)-1),'used':coupon.get('used',0)+int(consumed)})
                changes['coupon_state']='consumed' if consumed else 'released'
            tx.update(ref,changes);tx.set(subref,sub);self.schedule(tx,tid,sub)
            tx.set(totals_ref,{'collected_cents':totals.get('collected_cents',0)+paid-was_paid,
                'refunded_cents':totals.get('refunded_cents',0)+payment['refunded_cents']-invoice.get('refunded_cents',0),'simulation':True})
            ledger_id=key(payment_id+':'+str(payment['version']))[:32]
            tx.create(self.db.collection('billingLedger').document(ledger_id),{'tenantId':tid,'invoiceId':ref.id,'version':payment['version'],
                'collected_delta_cents':paid-was_paid,'refunded_delta_cents':payment['refunded_cents']-invoice.get('refunded_cents',0),'at':firestore.SERVER_TIMESTAMP,'simulation':True})
            self.audit(tx,tid,'provider:simulation','invoice.'+changes['status'],ref.id)
            return True
        return apply(self.db.transaction())
    def action(self,uid,tid,data):
        self.tenant(uid,tid);ref=self.subscription(tid)
        @firestore.transactional
        def change(tx):
            self.tenant(uid,tid,tx);sub=ref.get(transaction=tx).to_dict() or {}
            if sub.get('revision')!=data.expected_revision:raise ValueError('A assinatura mudou. Atualize antes de continuar.')
            if data.action not in {'cancel_at_end','resume'}:raise ValueError('Use a ação do checkout para renovar ou cancelar a tentativa.')
            if not sub.get('period_end') or sub['period_end']<=now():
                if data.action!='cancel_at_end':raise ValueError('Renove pelo checkout para recuperar sua assinatura.')
                invoice_ref=self.db.collection('billingInvoices').document(sub['pending_invoice']) if sub.get('pending_invoice') else None
                invoice=invoice_ref.get(transaction=tx).to_dict() if invoice_ref else None
                payment=self.provider.get(invoice['payment_id'],tx) if invoice else None
                coupon_ref=self.p.control.document('billingCoupons').collection('items').document(invoice['coupon_id']) if invoice and invoice.get('coupon_state')=='reserved' and invoice.get('coupon_id') else None
                coupon=coupon_ref.get(transaction=tx).to_dict() if coupon_ref else None
                if payment and payment['status'] in {'paid','partially_refunded','refunded'}:raise ValueError('Há resultado financeiro a conferir. Atualize a fatura antes de cancelar.')
                if invoice:
                    tx.update(invoice_ref,{'status':'cancelled','coupon_state':'released' if coupon else None})
                    tx.update(self.db.collection('paymentSimulator').document(invoice['payment_id']),{'status':'cancelled','version':payment['version']+1})
                if coupon:tx.update(coupon_ref,{'reserved':max(0,coupon.get('reserved',0)-1)})
                sub.update({'status':'cancelled','trial_end':now(),'pending_invoice':None,'checkout_expires':None,'cancel_at_end':True,'grace_end':None,'revision':sub['revision']+1})
                tx.set(ref,sub);self.schedule(tx,tid,sub);self.audit(tx,tid,uid,'subscription.cancelled',tid)
                return sub
            if sub.get('next_term') and data.action=='cancel_at_end':raise ValueError('O próximo período já está pago. Solicite conferência do reembolso ao administrador.')
            sub.update({'cancel_at_end':data.action=='cancel_at_end','revision':sub['revision']+1,'updatedAt':now()})
            tx.set(ref,sub);self.schedule(tx,tid,sub);self.audit(tx,tid,uid,'subscription.'+data.action,tid)
            return sub
        return change(self.db.transaction())
    def tick(self):
        for event in self.db.collection('paymentEvents').where(filter=firestore.FieldFilter('state','==','pending')).order_by('createdAt').limit(10).stream():
            self.reconcile(event.to_dict()['paymentId']);event.reference.update({'state':'processed','processedAt':now()})
        for row in self.db.collection('billingSchedules').where(filter=firestore.FieldFilter('state','==','active')).where(filter=firestore.FieldFilter('dueAt','<=',now())).order_by('dueAt').limit(10).stream():
            self.advance(row.id)
    def advance(self,tid):
        ref=self.subscription(tid)
        @firestore.transactional
        def update(tx):
            sub=ref.get(transaction=tx).to_dict() or {};original=dict(sub)
            invoice_ref=self.db.collection('billingInvoices').document(sub['pending_invoice']) if sub.get('pending_invoice') else None
            invoice=invoice_ref.get(transaction=tx).to_dict() if invoice_ref else None
            provider=self.provider.get(invoice['payment_id'],tx) if invoice else None
            coupon_ref=self.p.control.document('billingCoupons').collection('items').document(invoice['coupon_id']) if invoice and invoice.get('coupon_id') else None
            coupon=coupon_ref.get(transaction=tx).to_dict() if coupon_ref else None
            if invoice and invoice['status']=='pending' and invoice['expiresAt']<=now() and provider['status'] in {'pending','failed','cancelled'}:
                tx.update(invoice_ref,{'status':'expired','coupon_state':'released' if coupon else None})
                if coupon and invoice.get('coupon_state')=='reserved':tx.update(coupon_ref,{'reserved':max(0,coupon.get('reserved',0)-1)})
                sub.update({'pending_invoice':None,'checkout_expires':None})
            future=sub.get('next_term')
            if future and future['start']<=now():
                sub.update({'status':'active','period_start':future['start'],'period_end':future['end'],'current_invoice':future['invoice_id'],'plan_snapshot':future['plan_snapshot'],'interval':future['interval'],'cancel_at_end':False,'grace_end':None})
                sub.pop('next_term')
            if sub.get('status')=='trialing' and sub.get('trial_end') and sub['trial_end']<=now():sub['status']='expired'
            if sub.get('status')=='active' and sub.get('period_end') and sub['period_end']<=now():
                sub.update({'status':'cancelled' if sub.get('cancel_at_end') else 'past_due','grace_end':sub['period_end']+timedelta(days=sub.get('grace_days',0))})
            if sub.get('status')=='past_due' and sub.get('grace_end',now())<=now():sub['status']='expired'
            if sub!=original:
                sub.update({'revision':sub.get('revision',0)+1,'updatedAt':now()});tx.set(ref,sub)
                self.audit(tx,tid,'system','subscription.'+sub['status'],tid)
            self.schedule(tx,tid,sub)
        update(self.db.transaction())
    def portal(self,uid,tid,before='',admin=None):
        if admin:
            self.p.require_admin(admin);tenant=self.db.collection('tenants').document(tid)
            if not tenant.get().exists:raise AccessDenied
        else:tenant=self.tenant(uid,tid)
        sub=self.subscription(tid).get().to_dict()
        query=self.db.collection('billingInvoices').where(filter=firestore.FieldFilter('tenantId','==',tid)).order_by('createdAt',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=self.db.collection('billingInvoices').document(identifier(before)).get()
            if not cursor.exists or cursor.to_dict()['tenantId']!=tid:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream());history=tenant.collection('billingHistory').order_by('at',direction='DESCENDING').limit(30).get()
        usage={}
        for name in ('storage','arts-'+now().strftime('%Y-%m-%d'),'arts-month-'+now().strftime('%Y-%m'),'distribution-'+now().strftime('%Y-%m-%d')):
            usage[name]=(tenant.collection('usage').document(name).get().to_dict() or {})
        usage['drafts']=tenant.collection('offers').count().get()[0][0].value
        if not admin:self.tenant(uid,tid)
        from .product_policy import free_plan
        fallback=free_plan(self.p,tenant.get().to_dict() or {},sub) if not effective(sub,now())[0] else {}
        return {'free_fallback':fallback or None,'subscription':sub,'administrative_exception':(tenant.get().to_dict() or {}).get('billingOverride'),'entitlements':self.p.features(tid),'usage':usage,'invoices':[{'id':r.id,**r.to_dict()} for r in rows[:20]],
            'history':[r.to_dict() for r in history],'next_cursor':rows[19].id if len(rows)>20 else None,'simulation':True,'real_charge':False,
            'notice':'Checkout simulado. Renovação exige confirmação do provedor no backend. Novo período imediato cobra o ciclo integral simulado, sem crédito proporcional automático; próximo período preserva o atual.'}
    def history(self,uid,tid,before=''):
        col=self.tenant(uid,tid).collection('billingHistory');query=col.order_by('at',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=col.document(identifier(before)).get()
            if not cursor.exists:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(31).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:30]],'next_cursor':rows[29].id if len(rows)>30 else None}
    def webhook_secret(self):
        ref=self.p.control.document('billingWebhook')
        @firestore.transactional
        def get(tx):
            data=ref.get(transaction=tx).to_dict()
            if data:return self.p.vault.decrypt('billing:webhook',data['encrypted'])
            secret=secrets.token_hex(32);tx.create(ref,{'encrypted':self.p.vault.encrypt('billing:webhook',secret)})
            return secret
        return get(self.db.transaction())
    def webhook(self,raw,signature):
        digest=hmac.new(self.webhook_secret().encode(),raw,hashlib.sha256).hexdigest()
        if not hmac.compare_digest(digest,signature or ''):raise AccessDenied
        try:event=models.PaymentWebhook.model_validate_json(raw)
        except ValueError:raise ValueError('Evento financeiro inválido.') from None
        self.provider.get(event.payment_id)
        ref=self.db.collection('paymentEvents').document(event.event_id)
        @firestore.transactional
        def enqueue(tx):
            old=ref.get(transaction=tx).to_dict()
            if old:
                if old['paymentId']!=event.payment_id:raise AccessDenied
                return
            tx.create(ref,{'paymentId':event.payment_id,'state':'pending','createdAt':now(),'provider':'simulation'})
        enqueue(self.db.transaction());return {'accepted':True,'simulation':True}
    def coupon(self,session,data):
        self.p.require_admin(session)
        for pid in data.plan_ids:identifier(pid)
        if data.expires_at<=now():raise ValueError('O cupom deve ter validade futura.')
        ref=self.p.control.document('billingCoupons').collection('items').document(key(data.code.upper())[:32])
        @firestore.transactional
        def save(tx):
            old=ref.get(transaction=tx).to_dict() or {}
            if old.get('used',0)+old.get('reserved',0)>data.max_redemptions:raise ValueError('O novo limite é menor que as utilizações e reservas atuais.')
            tx.set(ref,{**data.model_dump(),'code':data.code.upper(),'used':old.get('used',0),'reserved':old.get('reserved',0)})
            tx.create(self.db.collection('platformAudit').document(),{'actor':session['uid'],'action':'billing.coupon.saved','target':ref.id,'at':now()})
        save(self.db.transaction());return {'id':ref.id}

def install(app,current_session):
    from fastapi import Depends,Query,Request
    def service():return Billing(app.state.repository)
    def admin(session=Depends(current_session)):app.state.repository.require_admin(session);return session
    @app.get('/api/v1/workspaces/{tid}/billing/catalog')
    def catalog(tid:str,session=Depends(current_session)):return service().catalog(session['uid'],tid)
    @app.get('/api/v1/workspaces/{tid}/billing')
    def portal(tid:str,before:str='',session=Depends(current_session)):return service().portal(session['uid'],tid,before)
    @app.get('/api/v1/workspaces/{tid}/billing/history')
    def history(tid:str,before:str='',session=Depends(current_session)):return service().history(session['uid'],tid,before)
    @app.post('/api/v1/workspaces/{tid}/billing/checkout')
    def checkout(tid:str,data:models.Checkout,session=Depends(current_session)):return service().checkout(session['uid'],tid,data)
    @app.post('/api/v1/workspaces/{tid}/billing/action')
    def action(tid:str,data:models.SubscriptionAction,session=Depends(current_session)):return service().action(session['uid'],tid,data)
    @app.get('/api/v1/workspaces/{tid}/billing/invoices/{iid}')
    def invoice(tid:str,iid:str,session=Depends(current_session)):return service().invoice(session['uid'],tid,iid)
    @app.get('/api/v1/workspaces/{tid}/billing/invoices/{iid}/document')
    def document(tid:str,iid:str,session=Depends(current_session)):
        from html import escape
        from decimal import Decimal
        from fastapi.responses import HTMLResponse
        value=service().invoice(session['uid'],tid,iid)
        price=f"{Decimal(value['amount_cents'])/100:.2f}".replace('.',',')
        return HTMLResponse('<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Fatura de teste</title><body><main><h1>Filiauto · Fatura de teste</h1><p>Simulação sem cobrança real. Não é documento fiscal.</p><dl><dt>Referência</dt><dd>'+iid+'</dd><dt>Plano</dt><dd>'+escape(value['plan_snapshot']['name'])+'</dd><dt>Situação</dt><dd>'+escape(value['status'])+'</dd><dt>Total</dt><dd>R$ '+price+'</dd><dt>Criada em</dt><dd>'+escape(value['createdAt'].isoformat())+'</dd></dl></main></body></html>',headers={'Cache-Control':'no-store','Content-Disposition':'attachment; filename="fatura-teste-'+iid+'.html"'})
    @app.post('/api/v1/workspaces/{tid}/billing/invoices/{iid}/simulate')
    def simulate(tid:str,iid:str,data:models.SimulatePayment,session=Depends(current_session)):
        s=service();s.invoice(session['uid'],tid,iid);s.provider.transition(iid,data.status);s.reconcile(iid);return s.invoice(session['uid'],tid,iid)
    @app.post('/api/v1/workspaces/{tid}/billing/invoices/{iid}/reconcile')
    def reconcile(tid:str,iid:str,session=Depends(current_session)):
        s=service();s.invoice(session['uid'],tid,iid);s.reconcile(iid);return s.invoice(session['uid'],tid,iid)
    @app.post('/api/v1/webhooks/payments/simulation')
    async def webhook(request:Request):return service().webhook(await request.body(),request.headers.get('x-filiauto-signature',''))
    @app.get('/api/v1/platform/billing')
    def overview(session=Depends(admin),before:str=''):
        s=service();query=s.db.collection('tenants').order_by('__name__')
        if before:query=query.start_after({'__name__':s.db.collection('tenants').document(before)})
        rows=list(query.limit(21).stream());items=[]
        for row in rows[:20]:
            sub=s.subscription(row.id).get().to_dict();items.append({'id':row.id,'name':row.to_dict()['displayName'],'account_status':row.to_dict()['status'],'subscription':sub})
        return {'items':items,'next_cursor':rows[19].id if len(rows)>20 else None,'totals':s.p.control.document('billingTotals').get().to_dict() or {'collected_cents':0,'refunded_cents':0,'simulation':True},
            'coupons':[{'id':r.id,**r.to_dict()} for r in s.p.control.document('billingCoupons').collection('items').limit(100).stream()],'policy':s.policy(),'simulation':True}
    @app.get('/api/v1/platform/billing/{tid}/portal')
    def admin_portal(tid:str,before:str='',session=Depends(admin)):return service().portal(session['uid'],tid,before,admin=session)
    @app.put('/api/v1/platform/billing/policy')
    def policy(data:models.BillingPolicy,session=Depends(admin)):
        app.state.repository.control.document('billingPolicy').set(data.model_dump());app.state.repository.audit(session['uid'],'billing.policy','billing');return {'saved':True}
    @app.post('/api/v1/platform/billing/coupons')
    def coupon(data:models.Coupon,session=Depends(admin)):return service().coupon(session,data)
    @app.post('/api/v1/platform/billing/{tid}/invoices/{iid}/refund')
    def refund(tid:str,iid:str,data:models.Refund,session=Depends(admin)):
        s=service();value=s.db.collection('billingInvoices').document(identifier(iid)).get().to_dict()
        if not value or value['tenantId']!=tid:raise AccessDenied
        s.provider.transition(iid,'refund',data.total_refunded_cents);s.reconcile(iid);s.p.audit(session['uid'],'billing.refund',iid,data.reason);return {'simulation':True,'refunded':True}
    @app.post('/api/v1/platform/billing/{tid}/override')
    def override(tid:str,data:models.SubscriptionOverride,session=Depends(admin)):
        if not now()<data.until<=now()+timedelta(days=366):raise ValueError('Configure uma vigência futura de até 366 dias.')
        ref=app.state.repository.db.collection('tenants').document(tid)
        if not ref.get().exists:raise AccessDenied
        ref.update({'billingOverride':data.model_dump()});app.state.repository.audit(session['uid'],'billing.override',tid,data.reason);return {'saved':True}
