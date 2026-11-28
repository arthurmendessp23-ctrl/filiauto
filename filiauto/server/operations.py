"""Tenant-scoped drafts, media and durable rendering work."""
from datetime import timedelta
from io import BytesIO
import os
from pathlib import Path
import re
import secrets
import json
import sqlite3
from google.api_core.exceptions import GoogleAPICallError

from google.cloud import firestore

from . import art, shopee
from .config import data_directory
from .repository import AccessDenied, key, now
from .search_index import SearchIndex
from .storage import Storage,StorageLimitReached


def identifier(value):
    if not re.fullmatch(r"[a-f0-9]{32}", value or ""):
        raise AccessDenied
    return value


def reais(cents):
    return f"R$ {cents/100:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")

def promotional_price(data):
    minimum = data['price_cents']
    maximum = data.get('maximum_price_cents')
    conditions = data.get('conditions') or {}
    previous = conditions.get('previous_price_cents') if conditions.get('confirmed') else None
    price_line = ('Por a partir de' if maximum and maximum > minimum else 'Por') + f' *{reais(minimum)}*'
    if previous and previous > minimum:
        price_line = f'De ~{reais(previous)}~\n' + price_line
    return price_line


PRICE_NOTICE="⚠️ Preço e disponibilidade podem mudar a qualquer momento."


def promotional_message(data):
    price_line=promotional_price(data)
    return (
        f"🔥 *Olha esse achado da Shopee!*\n🛍️ *{data['name']}*\n\n{price_line}\n\n"
        f"🛒 *COMPRE AQUI*\n{data.get('url','')}\n\n"
        + PRICE_NOTICE
    )



class Operations:
    def __init__(self, platform):
        self.platform = platform
        self.db = platform.db
        self.files = data_directory() / "assets"
        self.search = SearchIndex(self.db)
        self.storage = Storage(platform)

    def project(self,ref,event):
        try:
            self.search.apply(ref,event)
        except (sqlite3.Error,GoogleAPICallError):
            # Canonical commit succeeded; durable outbox is retried by the worker.
            return False
        return True

    def collection(self, uid, tid, name, feature="offers", write=False, owner=False):
        self.platform.require(uid, tid, feature, write, owner)
        return self.db.collection("tenants").document(tid).collection(name)

    def history(self, uid, tid, action, resource):
        self.db.collection("tenants").document(tid).collection("audit").document().create({
            "actor": uid, "action": action, "resource": resource, "at": firestore.SERVER_TIMESTAMP,
        })

    def integrations(self, uid, tid):
        col = self.collection(uid, tid, "connections", "integrations", owner=True)
        return [{"provider": row.id, "configured": True, "updated_at": row.to_dict()["updatedAt"],
                 "status": row.to_dict().get("status", "saved")} for row in col.stream()]

    def save_integration(self, uid, tid, data):
        col = self.collection(uid, tid, "connections", "integrations", write=True, owner=True)
        if data.provider == "shopee" and not data.app_id.strip():
            raise ValueError("Informe o App ID da Shopee.")
        col.document(data.provider).set({
            "encrypted": self.platform.vault.encrypt(tid + ":" + data.provider,
                __import__("json").dumps({"app_id": data.app_id, "secret": data.secret})),
            "updatedAt": now(), "status": "saved",
        })
        self.history(uid, tid, "integration.saved", data.provider)

    def delete_integration(self, uid, tid, provider):
        if provider not in {"shopee", "openai", "gemini"}:
            raise AccessDenied
        self.collection(uid, tid, "connections", "integrations", write=True, owner=True).document(provider).delete()

    def upload(self, uid, tid, content):
        self.collection(uid, tid, "media", write=True)
        photo = art.product_image(content)
        result = BytesIO()
        photo.save(result, format="PNG")
        media_id = secrets.token_hex(16)
        self.write_file(uid,tid, media_id, result.getvalue(),'product')
        self.db.collection('tenants').document(tid).collection('media').document(media_id).update({'state':'active'})
        return media_id

    def write_file(self, uid, tid, media_id, content, kind='art'):
        folder = self.files / tid
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (identifier(media_id) + ".png")
        temporary = path.with_suffix(".tmp-" + secrets.token_hex(8))
        self.storage.reserve(uid,tid,media_id,len(content),kind,temporary.name)
        try:
            temporary.write_bytes(content)
            os.replace(temporary, path)
        except OSError:
            self.storage.remove(uid,tid,media_id,failed_write=True)
            raise

    def file(self, uid, tid, media_id):
        ref = self.collection(uid, tid, "media").document(identifier(media_id))
        metadata=ref.get().to_dict()
        if not metadata or metadata.get('state','active')!='active':
            raise AccessDenied
        path = self.files / tid / (media_id + ".png")
        if not path.is_file():
            raise ValueError("A imagem não está disponível. Gere novamente ou restaure o backup.")
        return path

    def lookup(self, uid, tid, url, *, catalogue_url=None, include_photo=True, reserve=None,
               require_photo=False, photo_sources=(), photo_event=None):
        from .lookup_errors import LookupError
        self.collection(uid, tid, "connections", "integrations", write=True)
        ref = self.db.collection("tenants").document(tid).collection("connections").document("shopee")
        connection = ref.get().to_dict()
        if not connection:
            raise LookupError('credentials')
        credentials = __import__("json").loads(self.platform.vault.decrypt(tid + ":shopee", connection["encrypted"]))
        from .short_links import resolve
        try:resolved = resolve(catalogue_url or url)
        except ValueError:raise LookupError('redirect') from None
        from .shopee_gate import request_slot
        try:
            with request_slot(self.platform,uid,tid,connection['encrypted'],reserve=reserve):
                item = shopee.lookup(resolved, credentials)
        except (shopee.ProductNotReturned,shopee.RequestWait):raise
        except ValueError:
            self.history(uid,tid,'integration.failed','shopee')
            raise LookupError('provider') from None
        item.update({'original_url':url,'resolved_url':resolved,'url':url})
        image_url = item.pop("image_url", None)
        image_urls=item.pop('image_urls',[])
        item["photo_asset"] = None
        if require_photo:
            from .offer_media import PhotoUnavailable, download
            raw=download([image_url,*image_urls,*photo_sources],photo_event or (lambda *_:None))
            try:
                # Persist the bounded transport-ready PNG without a second normalization.
                media_id=secrets.token_hex(16)
                self.write_file(uid,tid,media_id,raw,'product')
                self.db.collection('tenants').document(tid).collection('media').document(media_id).update({'state':'active'})
                item['photo_asset']=media_id
            except StorageLimitReached:
                if photo_event:photo_event('failure','photo_storage_full')
                raise PhotoUnavailable('photo_storage_full') from None
            except (ValueError,OSError):
                if photo_event:photo_event('failure','photo_upload_failed')
                raise PhotoUnavailable('photo_upload_failed') from None
        elif image_url and include_photo:
            try:item["photo_asset"] = self.upload(uid, tid, shopee.fetch_image(image_url))
            except ValueError:
                # The catalogue can confirm a product even when its photo is unavailable.
                pass
        item["brand"] = self.platform.tenant_context(uid, tid).display_name
        from .message_preferences import MessagePreferences
        item["message"] = MessagePreferences(self.platform).render(tid,item)
        item["verifiedAt"] = now()
        verified_id = secrets.token_hex(16)
        self.platform.actor_active(uid)
        @firestore.transactional
        def complete(tx):
            self.platform.require(uid,tid,'integrations',write=True,tx=tx)
            current=ref.get(transaction=tx).to_dict() or {}
            if current.get('encrypted')!=connection['encrypted']:raise ValueError('A credencial mudou durante a consulta. Tente novamente.')
            from .offer_prices import record
            tenant=self.db.collection('tenants').document(tid)
            record(tenant.collection('offerPrices'),item,item['verifiedAt'],tx)
            tx.create(tenant.collection('productSnapshots').document(verified_id),item)
            tx.update(ref,{'status':'verified','updatedAt':now()})
        complete(self.db.transaction())
        item["verification_id"] = verified_id
        return item

    def save_draft(self, uid, tid, data, draft_id=None, *, expected_revision=None, commercial=None, guard=None, commit=None, origin=None):
        col = self.collection(uid, tid, "offers", write=True)
        self.search.ensure(tid)
        if data.photo_asset:
            self.file(uid, tid, data.photo_asset)
        if data.logo_asset:
            self.file(uid, tid, data.logo_asset)
        new_id = key(data.import_key)[:32] if data.import_key else secrets.token_hex(16)
        ref = col.document(identifier(draft_id) if draft_id else new_id)
        value = data.model_dump()
        value.pop('pending_id',None)
        manual_reviewed=value.pop('manual_reviewed',False)
        value.pop("import_key", None)
        value["source"] = "manual"
        value.pop("maximum_price_cents", None)
        if origin is not None:value["origin"]=origin
        verification = value.pop("verification_id", None)
        if verification:
            snapshot = self.db.collection("tenants").document(tid).collection("productSnapshots").document(
                identifier(verification)).get().to_dict()
            if snapshot and all(value.get(k) == snapshot.get(k) for k in ("name", "price_cents", "url", "photo_asset",'commission_cents','rate_percent','rating','sales','discount_percent')):
                value["source"] = "shopee"
                value["verification_id"] = verification
                value['verifiedAt'] = snapshot.get('verifiedAt',now())
                value['maximum_price_cents']=snapshot.get('maximum_price_cents')
                for field in ('product_key','price_scope','variant_key','equivalence_key','rating_count'):
                    if snapshot.get(field) is not None:value[field]=snapshot[field]
                if snapshot.get('nicheEvidence'):
                    value['nicheEvidence']=snapshot['nicheEvidence']
        supplied_message=value['message']
        value["updatedAt"] = now()
        value["status"] = "draft"
        if commercial is not None:value['commercial']=commercial
        event_ref = self.db.collection('searchEvents').document()
        event = self.search.event(tid,ref.id)
        reused = False
        @firestore.transactional
        def save(tx):
            nonlocal reused
            reused = False
            self.platform.require(uid, tid, "offers", write=True, tx=tx)
            if guard:guard(tx)
            effective_limit = self.platform.features(tid, tx)["limits"].get("drafts", 1000)
            previous = ref.get(transaction=tx).to_dict()
            pending_ref=self.db.collection('tenants').document(tid).collection('pendingOffers').document(identifier(data.pending_id)) if data.pending_id else None
            pending=pending_ref.get(transaction=tx).to_dict() if pending_ref else None
            if pending_ref and (not pending or pending['url']!=value['url']):raise ValueError('O link pendente não corresponde à oferta desta operação.')
            existing = previous is not None
            if existing and data.import_key and not draft_id:
                reused = True
                if commit:commit(tx,ref.id)
                return
            if draft_id and not existing:
                raise AccessDenied
            if expected_revision is not None and (previous or {}).get('updatedAt')!=expected_revision:
                raise ValueError('A oferta foi alterada durante a revisão. Abra os dados atuais.')
            if not existing and not data.art_template_id and 'art_config' not in data.model_fields_set:
                from .models import ArtConfig
                defaults=self.db.collection('tenants').document(tid).collection('settings').document('composition').get(transaction=tx).to_dict() or {}
                value['art_config']=ArtConfig(**defaults.get('config',{})).model_dump()
            from .templates import Templates
            for field,kind in (('art_template_id','arts'),('message_template_id','messages')):
                if value.get(field):
                    retained=(previous or {}).get(field)==value[field]
                    if kind=='messages' and not retained:self.platform.require(uid,tid,'custom_messages',write=True,tx=tx)
                    Templates(self).get(uid,tid,kind,value[field],tx,allow_archived=retained)
            for asset in {value.get('photo_asset'),value.get('logo_asset')}-{None}:
                meta=self.db.collection('tenants').document(tid).collection('media').document(asset).get(transaction=tx).to_dict()
                if not meta or meta.get('state','active')!='active':raise ValueError('O arquivo não está disponível para uso.')
            value['status']=(previous or {}).get('status','draft') if draft_id else 'draft'
            if previous and commercial is None:
                if manual_reviewed:
                    value['source']='manual';value['verification_id']=None
                    value['commercial']={'state':'manual_reviewed','review_required':False,'approvedAt':now(),'actor':uid}
                elif any(previous.get(k)!=value.get(k) for k in (('price_cents','url','name','photo_asset') if previous.get('source')=='shopee' else ('price_cents','url'))):
                    value['commercial']={'state':'manual_changes','review_required':True,'checkedAt':now()}
            count = col.count().get(transaction=tx)[0][0].value if not existing else 0
            if not existing and count >= effective_limit:
                raise ValueError("O limite de rascunhos desta operação foi atingido.")
            if not existing:value['createdAt']=value['updatedAt']
            elif previous.get('createdAt'):value['createdAt']=previous['createdAt']
            from .message_preferences import MessagePreferences
            generated=MessagePreferences(self.platform).render(tid,value,tx)
            if not supplied_message:
                value.update(message=generated,messageGenerated=True)
            elif previous and supplied_message==previous.get('message'):
                value.update(message=supplied_message,messageGenerated=previous.get('messageGenerated',False))
            else:
                value.update(message=supplied_message,messageGenerated=not existing and supplied_message in {generated,promotional_message(value)})
            stored={**value}
            if value['source']!='shopee' or not value.get('nicheEvidence'):
                stored['nicheEvidence']=firestore.DELETE_FIELD
            if value['source']!='shopee':
                stored.update({'verification_id':firestore.DELETE_FIELD,'verifiedAt':firestore.DELETE_FIELD,'maximum_price_cents':firestore.DELETE_FIELD})
                value.pop('verification_id',None);value.pop('verifiedAt',None)
            if commit:commit(tx,ref.id)
            tx.set(ref, stored, merge=True)
            if pending_ref:tx.update(pending_ref,{'state':'completed','offerId':ref.id,'completedAt':now()})
            tx.create(ref.collection('versions').document(),{'snapshot':value,'actor':uid,'at':now(),'tenantId':tid})
            tx.create(event_ref,event)
            tx.create(self.db.collection("tenants").document(tid).collection("audit").document(), {
                "actor": uid, "action": "draft.saved", "resource": ref.id, "at": now(),
            })
        save(self.db.transaction())
        if not reused:self.project(event_ref,event)
        return {"id": ref.id, **ref.get().to_dict()}

    def list_drafts(self, uid, tid, size=100):
        rows = list(self.collection(uid, tid, "offers").where(filter=firestore.FieldFilter('status','==','draft')).order_by("updatedAt", direction="DESCENDING").limit(size).stream())
        col=self.db.collection('tenants').document(tid).collection('members').document(uid).collection('favorites')
        favorites={row.id for row in self.db.get_all([col.document(row.id) for row in rows]) if row.exists} if rows else set()
        return [{"id": row.id, **row.to_dict(), "favorite": row.id in favorites} for row in rows]

    def draft(self, uid, tid, draft_id, write=False):
        data = self.collection(uid, tid, "offers", write=write).document(identifier(draft_id)).get().to_dict()
        if not data:
            raise AccessDenied
        return data

    def favorite(self, uid, tid, draft_id, enabled):
        self.draft(uid, tid, draft_id)
        ref = self.db.collection("tenants").document(tid).collection("members").document(uid).collection("favorites").document(draft_id)
        event_ref = self.db.collection('searchEvents').document()
        event = self.search.event(tid,draft_id,uid)
        @firestore.transactional
        def update(tx):
            self.platform.require(uid,tid,'offers',tx=tx)
            if enabled: tx.set(ref,{'at':now()})
            else: tx.delete(ref)
            tx.create(event_ref,event)
        update(self.db.transaction())
        self.project(event_ref,event)

    def bulk(self,uid,tid,command):
        from .models import Draft
        self.collection(uid,tid,'offers',write=True)
        ids = list(dict.fromkeys(command.ids))
        records = {oid:self.draft(uid,tid,oid,write=True) for oid in ids}
        self.search.ensure(tid)
        results = []
        for oid in ids:
            try:
                if command.action == 'duplicate':
                    payload = {k:v for k,v in records[oid].items() if k in Draft.model_fields}
                    payload['verification_id'] = None
                    payload['source'] = 'manual'
                    value = self.save_draft(uid,tid,Draft(**payload))
                    self.history(uid,tid,'draft.duplicated',value['id'])
                    results.append({'id':oid,'created_id':value['id'],'status':'done'})
                    continue
                ref = self.db.collection('tenants').document(tid).collection('offers').document(oid)
                event_ref = self.db.collection('searchEvents').document()
                event = self.search.event(tid,oid)
                @firestore.transactional
                def change(tx):
                    self.platform.require(uid,tid,'offers',write=True,tx=tx)
                    if not ref.get(transaction=tx).exists: raise AccessDenied
                    status = 'archived' if command.action=='archive' else 'draft'
                    tx.update(ref,{'status':status,'updatedAt':now()})
                    tx.create(event_ref,event)
                    tx.create(self.db.collection('tenants').document(tid).collection('audit').document(),
                              {'actor':uid,'action':'draft.'+command.action,'resource':oid,'at':now()})
                change(self.db.transaction())
                self.project(event_ref,event)
                results.append({'id':oid,'status':'done'})
            except ValueError as error:
                results.append({'id':oid,'status':'failed','error':str(error)})
        return {'results':results}

    def queue_art(self, uid, tid, draft_id, request, *, presentation=None, guard=None):
        self.collection(uid, tid, "offers", "arts", write=True)
        item = self.draft(uid, tid, draft_id, write=True)
        if presentation:
            item={**item,**{k:v for k,v in presentation.items() if k in {'brand','color','secondary_color','logo_asset','art_config','headline'}}}
        if item.get('status')=='archived':
            raise ValueError('Restaure a oferta antes de gerar uma nova arte.')
        if item.get('commercial',{}).get('review_required'):
            raise ValueError('Revise os dados comerciais antes de gerar uma nova arte.')
        if not item.get("photo_asset"):
            raise ValueError("Adicione uma foto do produto antes de gerar a arte.")
        job_id = secrets.token_hex(16)
        value = {
            "tenantId": tid, "actor": uid, "draftId": draft_id, "snapshot": item,
            "request": request.model_dump(), "state": "pending", "createdAt": now(),"renderVersion":art.RENDER_VERSION,
        }
        usage = self.db.collection("tenants").document(tid).collection("usage").document("arts-" + now().strftime("%Y-%m-%d"))
        monthly=self.db.collection('tenants').document(tid).collection('usage').document('arts-month-'+now().strftime('%Y-%m'))
        canonical = {k: item.get(k) for k in ("name", "headline", "price_cents", "photo_asset", "brand", "color", "secondary_color", "logo_asset", "url", "message",'art_config','conditions','art_template_id')}
        fingerprint = key(json.dumps([uid, draft_id, canonical, request.model_dump(), art.RENDER_VERSION], sort_keys=True))
        slot = self.db.collection("tenants").document(tid).collection("artKeys").document(fingerprint)
        @firestore.transactional
        def enqueue(tx):
            self.platform.require(uid, tid, "arts", write=True, tx=tx)
            if guard:guard(tx)
            latest=self.db.collection('tenants').document(tid).collection('offers').document(draft_id).get(transaction=tx).to_dict()
            if not latest or latest.get('updatedAt')!=item.get('updatedAt'):
                raise ValueError('A oferta mudou durante a solicitação. Confira os dados e gere novamente.')
            for asset in {item.get('photo_asset'),item.get('logo_asset')}-{None}:
                meta=self.db.collection('tenants').document(tid).collection('media').document(asset).get(transaction=tx).to_dict()
                if not meta or meta.get('state','active')!='active':raise ValueError('A imagem não está mais disponível.')
            previous = slot.get(transaction=tx).to_dict()
            if previous:
                job = self.db.collection("jobs").document(previous["jobId"]).get(transaction=tx).to_dict()
                if job and job.get("state") in {"pending", "running", "completed"}:
                    return previous["jobId"]
            limits=self.platform.features(tid,tx)['limits']
            maximum = limits.get("arts_per_day", 1000)
            used = (usage.get(transaction=tx).to_dict() or {}).get("count", 0)
            month_used=(monthly.get(transaction=tx).to_dict() or {}).get('count',0)
            if limits.get('arts_per_month') is not None and month_used>=limits['arts_per_month']:raise ValueError('O limite de solicitações de arte do mês foi atingido.')
            if used >= maximum:
                raise ValueError("O limite de artes do dia foi atingido.")
            tx.set(usage, {"count": used + 1, "dateTimezone": "UTC"})
            tx.set(monthly,{'count':month_used+1,'dateTimezone':'UTC'})
            tx.create(self.db.collection("jobs").document(job_id), value)
            tx.set(slot, {"jobId": job_id})
            return job_id
        effective_id = enqueue(self.db.transaction())
        if effective_id != job_id:
            return effective_id
        self.history(uid, tid, "art.requested", draft_id)
        return job_id

    def revalidate(self,uid,tid,oid):
        from .models import Draft
        item=self.draft(uid,tid,oid,write=True)
        original=item.get('original_url') or item.get('url')
        if not original:raise ValueError('Adicione um link Shopee para consultar as condições atuais.')
        try:
            current=self.lookup(uid,tid,original)
        except shopee.ProductNotReturned:
            current=None
        metadata={'checkedAt':now(),'review_required':True,'state':'not_returned'}
        if current:
            same_photo=current.get('photo_asset')==item.get('photo_asset')
            if not same_photo and current.get('photo_asset') and item.get('photo_asset'):
                same_photo=self.file(uid,tid,current['photo_asset']).read_bytes()==self.file(uid,tid,item['photo_asset']).read_bytes()
            changed=any(current.get(k)!=item.get(k) for k in ('name','price_cents','url')) or not same_photo
            metadata.update({'state':'changed' if changed else 'verified','review_required':changed,
                             'proposed':{k:v for k,v in current.items() if k in Draft.model_fields}})
        ref=self.db.collection('tenants').document(tid).collection('offers').document(oid)
        event_ref=self.db.collection('searchEvents').document()
        event=self.search.event(tid,oid)
        @firestore.transactional
        def record(tx):
            self.platform.require(uid,tid,'offers',write=True,tx=tx)
            latest=ref.get(transaction=tx).to_dict()
            if not latest or latest.get('updatedAt')!=item.get('updatedAt'):
                raise ValueError('A oferta foi editada durante a consulta. Consulte novamente.')
            tx.update(ref,{'commercial':metadata,'updatedAt':now()})
            tx.create(event_ref,event)
            tx.create(self.db.collection('tenants').document(tid).collection('audit').document(),
                      {'actor':uid,'action':'offer.review_required' if metadata['review_required'] else 'offer.revalidated','resource':oid,'at':firestore.SERVER_TIMESTAMP})
        record(self.db.transaction())
        self.project(event_ref,event)
        return {'id':oid,**self.draft(uid,tid,oid)}

    def review(self,uid,tid,oid,accept):
        from .models import Draft
        item=self.draft(uid,tid,oid,write=True)
        commercial=item.get('commercial',{})
        if not accept:
            self.history(uid,tid,'offer.review.rejected',oid)
            return {'id':oid,**item}
        proposed=commercial.get('proposed')
        if not proposed or commercial.get('state') not in {'changed','verified'}:
            raise ValueError('Consulte novamente um produto retornado pela API antes de aprovar.')
        if commercial.get('checkedAt',now()-timedelta(days=1))<now()-timedelta(minutes=15):
            raise ValueError('A consulta venceu. Revalide novamente antes de aprovar.')
        payload={k:v for k,v in item.items() if k in Draft.model_fields}
        payload.update(proposed)
        # Preserve customer identity and editable title; regenerate copy with the approved price.
        for k in ('brand','color','secondary_color','logo_asset','headline','niche'):
            if k in item:payload[k]=item[k]
        old_price=f"{item['price_cents']/100:.2f}"
        if item['price_cents']!=payload['price_cents'] and (re.search(r'R\$|%',payload.get('headline',''),re.I) or old_price in payload.get('headline','') or old_price.replace('.',',') in payload.get('headline','')):
            payload['headline']=''
        payload['message']=''
        self.save_draft(uid,tid,Draft(**payload),oid,expected_revision=item.get('updatedAt'),
                        commercial={'state':'verified','review_required':False,'checkedAt':commercial['checkedAt'],'approvedAt':now()})
        self.history(uid,tid,'offer.review.accepted',oid)
        return {'id':oid,**self.draft(uid,tid,oid)}

    def cancel_art(self, uid, tid, job_id):
        ref = self.db.collection("jobs").document(identifier(job_id))
        @firestore.transactional
        def cancel(tx):
            self.platform.require(uid, tid, write=True, tx=tx)
            data = ref.get(transaction=tx).to_dict()
            if not data or data.get("tenantId") != tid or data.get("actor") != uid:
                raise AccessDenied
            if data["state"] in {"pending", "running"}:
                tx.update(ref, {"state": "cancelled", "fence": secrets.token_hex(16), "cancelledAt": now()})
                tx.create(self.db.collection("tenants").document(tid).collection("audit").document(),
                          {"actor": uid, "action": "art.cancelled", "resource": job_id, "at": now()})
                return "cancelled"
            return data["state"]
        return cancel(self.db.transaction())

    def process_one(self,*,tenant_id=None,actor=None):
        root=self.db.collection('jobs')
        if tenant_id is not None or actor is not None:
            if not tenant_id or not actor:raise AccessDenied
            self.platform.require(actor,tenant_id,'arts',write=True)
            root=root.where(filter=firestore.FieldFilter('tenantId','==',tenant_id)).where(filter=firestore.FieldFilter('actor','==',actor))
        rows = root.where(filter=firestore.FieldFilter("state", "==", "pending")).limit(1).get()
        if not rows:
            rows = root.where(filter=firestore.FieldFilter("state", "==", "running")).limit(20).get()
            rows = [row for row in rows if row.to_dict().get("leaseUntil", now()) < now()][:1]
        if not rows:
            return False
        ref = rows[0].reference
        fence = secrets.token_hex(16)

        @firestore.transactional
        def claim(tx):
            data = ref.get(transaction=tx).to_dict()
            if data["state"] not in {"pending", "running"} or (data["state"] == "running" and data.get("leaseUntil", now()) >= now()):
                return None
            tx.update(ref, {"state": "running", "fence": fence, "leaseUntil": now() + timedelta(minutes=3)})
            return data

        job = claim(self.db.transaction())
        if not job:
            return False
        media_id = None
        try:
            self.platform.actor_active(job['actor'])
            if job.get('renderVersion',art.RENDER_VERSION)!=art.RENDER_VERSION:raise ValueError('A versão do compositor mudou. Gere novamente.')
            self.platform.require(job["actor"], job["tenantId"], "arts", write=True)
            item = job["snapshot"]
            photo = art.product_image(self.file(job["actor"], job["tenantId"], item["photo_asset"]).read_bytes(),stored=True)
            item = dict(item)
            if item.get("logo_asset"):
                item["_logo"] = art.product_image(self.file(job["actor"], job["tenantId"], item["logo_asset"]).read_bytes(),stored=True)
            png = art.render(item, photo, job["request"]["format"], job["request"]["remove_background"])
            media_id = secrets.token_hex(16)
            self.write_file(job['actor'],job["tenantId"], media_id, png)
            self.platform.actor_active(job['actor'])
            @firestore.transactional
            def finish(tx):
                current = ref.get(transaction=tx).to_dict()
                self.platform.require(job["actor"], job["tenantId"], "arts", write=True, tx=tx)
                if current.get("fence") != fence or current.get("state") != "running":
                    return False
                media_ref = self.db.collection("tenants").document(job["tenantId"]).collection("media").document(media_id)
                meta=media_ref.get(transaction=tx).to_dict() or {}
                if meta.get('state')!='reserved':return False
                tx.update(media_ref,{'state':'active'})
                tx.update(ref, {"state": "completed", "mediaId": media_id, "completedAt": now()})
                tx.create(self.db.collection('tenants').document(job['tenantId']).collection('audit').document(),{'actor':job['actor'],'action':'art.completed','resource':job['draftId'],'at':firestore.SERVER_TIMESTAMP})
                return True
            if not finish(self.db.transaction()):
                self.storage.remove(job['actor'],job['tenantId'],media_id,failed_write=True)
        except (ValueError, AccessDenied, OSError):
            if media_id:
                metadata=self.db.collection('tenants').document(job['tenantId']).collection('media').document(media_id).get().to_dict() or {}
                if metadata.get('state')=='reserved':self.storage.remove(job['actor'],job['tenantId'],media_id,failed_write=True)
            @firestore.transactional
            def fail(tx):
                current = ref.get(transaction=tx).to_dict()
                if current.get("fence") == fence:
                    tx.update(ref, {"state": "failed", "error": "Não foi possível gerar a arte. Confira imagem, acesso e permissões."})
                    tx.create(self.db.collection('tenants').document(job['tenantId']).collection('audit').document(),{'actor':job['actor'],'action':'art.failed','resource':job['draftId'],'at':firestore.SERVER_TIMESTAMP})
            fail(self.db.transaction())
        return True
