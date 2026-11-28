"""Durable per-link processing. No transport, shared credential or browser worker."""
from datetime import timedelta
from pydantic import AwareDatetime
import secrets
from fastapi import Depends
from google.cloud import firestore
from pydantic import Field
from . import models
from .operations import identifier
from .repository import AccessDenied, key, now
from .short_links import validate


class Submit(models.Command):
    urls: list[str] = Field(min_length=1, max_length=200)
    request_key: str = Field(pattern=r'^[a-f0-9]{32}$')
    destination_id: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$')


class Correct(models.Command):
    expected_fence: str = Field(pattern=r'^[a-f0-9]{32}$')
    expected_revision: AwareDatetime | None = None
    product: models.Draft

class FromOffer(models.Command):
    offer_id: str = Field(pattern=r'^[a-f0-9]{32}$')


class Links:
    def __init__(self, op):
        self.op = op
        self.p = op.platform
        self.db = op.db
        self.items = self.db.collection('linkIngestItems')

    def tenant(self, uid, tid, tx=None, write=False):
        self.p.require(uid, tid, 'offers', write=write, tx=tx)
        return self.db.collection('tenants').document(tid)

    def get(self, uid, tid, iid, tx=None):
        self.tenant(uid, tid, tx)
        ref = self.items.document(identifier(iid))
        value = ref.get(transaction=tx).to_dict()
        if not value or value['tenantId'] != tid:raise AccessDenied
        return ref, value

    def submit(self, uid, tid, data):
        tenant = self.tenant(uid, tid, write=True)
        ref = tenant.collection('linkBatches').document(key(uid + ':' + data.request_key)[:32])
        fingerprint = key(__import__('json').dumps([data.urls,data.destination_id], ensure_ascii=False))
        @firestore.transactional
        def save(tx):
            self.tenant(uid, tid, tx, True)
            previous = ref.get(transaction=tx).to_dict()
            if previous:
                if previous['fingerprint'] != fingerprint:raise ValueError('Esta solicitação já foi usada para outros links.')
                return previous
            maximum = min(50, self.p.features(tid, tx)['limits'].get('drafts', 1000))
            control=tenant.collection('settings').document('linkIngestion')
            latch=control.get(transaction=tx).to_dict() or {}
            niche=''
            if data.destination_id:
                from .destinations import Destinations
                destination=Destinations(self.op).get(uid,tid,data.destination_id,tx)
                niche=destination.get('groupConfig',{}).get('niche','')
            query = self.items.where(filter=firestore.FieldFilter('tenantId', '==', tid)).where(filter=firestore.FieldFilter('state', 'in', ['pending', 'running', 'needs_input']))
            waiting = query.count().get(transaction=tx)[0][0].value
            available = max(0, maximum - waiting)
            results = []
            accepted = []
            seen = set()
            for index, url in enumerate(data.urls):
                reason = ''
                try:validate(url)
                except ValueError:reason = 'Link inválido: use um endereço HTTPS da Shopee.'
                if not reason and url in seen:reason = 'Link repetido neste lote.'
                if not reason and len(accepted) >= available:reason = 'Limite de links em processamento atingido. Tente após concluir os pendentes.'
                seen.add(url)
                iid = key(ref.id + ':' + str(index))[:32]
                results.append({'index': index, 'url': url, 'id': iid if not reason else None, 'accepted': not bool(reason), 'reason': reason})
                if not reason:
                    prior=list(tenant.collection('pendingOffers').where(filter=firestore.FieldFilter('url','==',url)).where(filter=firestore.FieldFilter('state','==','pending')).limit(1).stream(transaction=tx))
                    accepted.append((iid, url, prior[0].id if prior else None))
            tx.set(control,{'revision':latch.get('revision',0)+1})
            for iid, url, legacy_pending in accepted:
                tx.create(self.items.document(iid), {'tenantId': tid, 'actor': uid, 'url': url, 'batchId': ref.id,
                    'state': 'pending', 'origin':'manual_link', 'niche':niche,'legacyPendingId':legacy_pending,'createdAt': now(), 'dueAt': now(), 'attempts': 0, 'fence': secrets.token_hex(16)})
            value = {'fingerprint': fingerprint, 'results': results, 'limit': maximum, 'createdAt': now()}
            tx.create(ref, value)
            return value
        return save(self.db.transaction())

    def page(self, uid, tid, before=''):
        tenant = self.tenant(uid, tid)
        query = self.items.where(filter=firestore.FieldFilter('tenantId', '==', tid)).order_by('createdAt', direction='DESCENDING').order_by('__name__')
        if before:
            ref, _ = self.get(uid, tid, before)
            query = query.start_after(ref.get())
        rows = list(query.limit(31).stream())
        visible = [(row.id, value) for row in rows[:30] if (value:=row.to_dict()).get('state') != 'discarded']
        ids = {identifier(value['offerId']) for _, value in visible if value.get('offerId')}
        offers = tenant.collection('offers')
        products = {offer.id: {**offer.to_dict(), 'id': offer.id}
                    for offer in self.db.get_all([offers.document(oid) for oid in ids]) if offer.exists} if ids else {}
        items = []
        for iid, value in visible:
            oid = value.get('offerId')
            product = products.get(oid)
            if oid and product is None:
                value.update(state='missing_offer', error='Esta oferta foi removida. Processe o link novamente para recriá-la.')
            retry_at = value.get('dueAt') if value['state'] == 'pending' and value.get('error') else None
            items.append({'id': iid, **{k: value.get(k) for k in ('url','state','createdAt','attempts','fence','error','offerId','niche','origin')},
                          'product': product,'retry_at': retry_at})
        return {'items': items, 'next_cursor': rows[29].id if len(rows)>30 else None}

    def discard(self, uid, tid, iid):
        @firestore.transactional
        def update(tx):
            self.tenant(uid, tid, tx, True)
            ref, _ = self.get(uid, tid, iid, tx)
            tx.update(ref, {'state': 'discarded', 'fence': secrets.token_hex(16)})
        update(self.db.transaction())
        return {'state': 'discarded'}

    def retry(self, uid, tid, iid):
        @firestore.transactional
        def update(tx):
            self.tenant(uid, tid, tx, True)
            ref, value = self.get(uid, tid, iid, tx)
            if value['state'] != 'needs_input':raise ValueError('Aguarde o processamento ou corrija os dados da oferta.')
            tx.update(ref, {'state': 'pending', 'actor': uid, 'dueAt': now(), 'error': None, 'fence': secrets.token_hex(16)})
        update(self.db.transaction())
        return {'state': 'pending'}

    def adopt(self,uid,tid,oid):
        tenant=self.tenant(uid,tid,write=True)
        ref=self.items.document(key(tid+':offer:'+identifier(oid))[:32])
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,tx,True)
            offer=tenant.collection('offers').document(oid).get(transaction=tx).to_dict()
            existing=ref.get(transaction=tx).to_dict()
            if not offer:raise AccessDenied
            if offer.get('origin')=='auto_scout':
                raise ValueError('Esta oferta pertence à Automação. Escolha o produto pelo Garimpo manual para prepará-lo.')
            if not existing:tx.create(ref,{'tenantId':tid,'actor':uid,'url':offer['url'],'offerId':oid,'origin':offer.get('origin','unknown'),'state':'ready','createdAt':now(),'attempts':0,'fence':secrets.token_hex(16)})
        save(self.db.transaction());return {'id':ref.id}

    def correct(self, uid, tid, iid, data):
        ref, value = self.get(uid, tid, iid)
        if data.product.url != value['url']:raise ValueError('Preserve o link original desta oferta.')
        if value.get('offerId') and data.expected_revision is None:raise ValueError('Atualize a oferta antes de editar.')
        def guard(tx):
            _, current = self.get(uid, tid, iid, tx)
            waiting = current['state']=='pending' and current.get('error') and current.get('dueAt',now())>now()
            if current['fence'] != data.expected_fence or (current['state'] not in {'ready','needs_input'} and not waiting):
                raise ValueError('Esta oferta mudou. Atualize a lista antes de salvar.')
        self.p.actor_active(uid)
        product = data.product.model_copy(update={'original_url': value['url'], 'import_key': 'links:'+iid,'pending_id':value.get('legacyPendingId')})
        def commit(tx, oid):
            tx.update(ref, {'state': 'ready', 'offerId': oid, 'error': None, 'fence': secrets.token_hex(16)})
        return self.op.save_draft(uid, tid, product, value.get('offerId'), expected_revision=data.expected_revision, guard=guard, commit=commit, origin=value.get('origin') or ('manual_link' if not value.get('offerId') else None))

    def tick(self, *, tenant_id=None, actor=None):
        query = self.items.where(filter=firestore.FieldFilter('state','in',['pending','running'])).where(filter=firestore.FieldFilter('dueAt','<=',now())).order_by('dueAt')
        if tenant_id:query=query.where(filter=firestore.FieldFilter('tenantId','==',tenant_id))
        if actor:query=query.where(filter=firestore.FieldFilter('actor','==',actor))
        rows = list(query.limit(1).stream())
        if not rows:return False
        ref = rows[0].reference
        original = rows[0].to_dict()
        uid, tid = original['actor'], original['tenantId']
        token = secrets.token_hex(16)
        try:self.p.actor_active(uid)
        except AccessDenied:
            @firestore.transactional
            def revoke(tx):
                current=ref.get(transaction=tx).to_dict() or {}
                if current.get('fence')==original['fence']:tx.update(ref,{'state':'needs_input','error':'Acesso do solicitante indisponível.','fence':token})
            revoke(self.db.transaction());return True
        @firestore.transactional
        def claim(tx):
            value=ref.get(transaction=tx).to_dict() or {}
            self.tenant(uid, tid, tx, True)
            if value.get('state') not in {'pending','running'} or value['dueAt']>now():return None
            tx.update(ref,{'state':'running','fence':token,'dueAt':now()+timedelta(minutes=3),'attempts':value['attempts']+1,'error':None})
            return value
        try:
            value=claim(self.db.transaction())
            if not value:return False
            item=self.op.lookup(uid,tid,value['url'])
            # Inherit only this tenant's saved identity, never another customer's.
            brand=self.db.collection('tenants').document(tid).collection('settings').document('brand').get().to_dict() or {}
            allowed={k:v for k,v in {**item,**brand}.items() if k in models.Draft.model_fields}
            product=models.Draft(**{**allowed,'message':'','niche':value.get('niche',''),'url':value['url'],'original_url':value['url'],'import_key':'links:'+ref.id,'pending_id':value.get('legacyPendingId')})
            self.p.actor_active(uid)
            def guard(tx):
                current=ref.get(transaction=tx).to_dict() or {}
                if current.get('state')!='running' or current.get('fence')!=token:raise ValueError('Processamento substituído.')
            def commit(tx, oid):tx.update(ref,{'state':'ready','offerId':oid,'error':None,'fence':secrets.token_hex(16)})
            self.op.save_draft(uid,tid,product,guard=guard,commit=commit,origin='manual_link')
        except (ValueError,AccessDenied) as error:
            from .lookup_errors import LookupError
            from .shopee import ProductNotReturned,RequestWait
            reason=str(error) if isinstance(error,LookupError) else ('A API Shopee não retornou este produto para sua conta. Tente outro link ou informe os dados manualmente.' if isinstance(error,ProductNotReturned) else 'Não foi possível confirmar o produto. Confira a integração, tente novamente ou informe os dados.')
            @firestore.transactional
            def fail(tx):
                current=ref.get(transaction=tx).to_dict() or {}
                if isinstance(error,RequestWait) and current.get('fence')==token:
                    tx.update(ref,{'state':'pending','dueAt':max(now()+timedelta(seconds=2),error.retry_at),
                                   'error':str(error),'fence':secrets.token_hex(16)})
                elif current.get('fence')==token or current.get('fence')==original['fence']:
                    tx.update(ref,{'state':'needs_input','error':reason,'fence':secrets.token_hex(16)})
            fail(self.db.transaction())
        return True


def install(app,current_session):
    def service():return Links(app.state.operations)
    @app.post('/api/v1/workspaces/{tid}/links')
    def submit(tid:str,data:Submit,session=Depends(current_session)):return service().submit(session['uid'],tid,data)
    @app.get('/api/v1/workspaces/{tid}/links')
    def page(tid:str,before:str='',session=Depends(current_session)):return service().page(session['uid'],tid,before)
    @app.post('/api/v1/workspaces/{tid}/links/from-offer')
    def adopt(tid:str,data:FromOffer,session=Depends(current_session)):return service().adopt(session['uid'],tid,data.offer_id)
    @app.post('/api/v1/workspaces/{tid}/links/{iid}/retry')
    def retry(tid:str,iid:str,session=Depends(current_session)):return service().retry(session['uid'],tid,iid)
    @app.delete('/api/v1/workspaces/{tid}/links/{iid}')
    def discard(tid:str,iid:str,session=Depends(current_session)):return service().discard(session['uid'],tid,iid)
    @app.put('/api/v1/workspaces/{tid}/links/{iid}')
    def correct(tid:str,iid:str,data:Correct,session=Depends(current_session)):return service().correct(session['uid'],tid,iid,data)
