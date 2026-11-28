"""Tenant-scoped discovery, bounded feed cache and durable opt-in schedules.

No legacy imports, browser scraping, publication or delivery. Commission estimates
are price × returned rate, never confirmed earnings. Unknown metrics remain null.
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation, ROUND_DOWN
import json
import math
import secrets
from google.cloud import firestore
from . import models, shopee
from .lookup_errors import LookupError
from .operations import identifier
from .repository import AccessDenied, key, now
from .scout_niches import classify,evidence,known as known_niche,policy as niche_policy,presets,terms as niche_terms
from .shopee_gate import request_slot


class ScoutBudgetExhausted(shopee.RequestWait):
    def __init__(self):
        super().__init__('plan_quota',(now()+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0))


def number(value, maximum):
    if isinstance(value,bool):return None
    try:
        n=Decimal(str(value))
        return n if n.is_finite() and 0<=n<=maximum else None
    except (InvalidOperation,ValueError,TypeError):return None


def candidate(node):
    shop,item=str(node.get('shopId','')),str(node.get('itemId',''))
    price=number(node.get('priceMin'),1000000)
    name=node.get('productName')
    if not shop.isdigit() or not item.isdigit() or len(shop)>20 or len(item)>20 or not price or not isinstance(name,str) or not 2<=len(name)<=180:
        return None
    url=node.get('offerLink') or node.get('productLink')
    # Only affiliate/product links on the short-link resolver's fixed host list.
    from .short_links import validate
    try:validate(url)
    except (ValueError,TypeError,AttributeError):return None
    cents=int((price*100).to_integral_value(rounding=ROUND_DOWN))
    rate=number(node.get('commissionRate'),1)
    rating=number(node.get('ratingStar'),5)
    sales=number(node.get('sales'),1000000000)
    discount=number(node.get('priceDiscountRate'),100)
    maximum=number(node.get('priceMax'),1000000)
    reviews=number(node.get('ratingCount'),1000000000)
    variant=node.get('variantId')
    from .offer_selection import comparable_key
    from .offer_media import urls_from
    image=None
    try:
        if node.get('imageUrl'):shopee.image_url(node['imageUrl']);image=node['imageUrl']
    except ValueError:pass
    return {'product_key':shop+':'+item,'name':name,'price_cents':cents,'url':url,
            'price_scope':'range_min' if maximum and maximum>price else 'single' if maximum==price else 'unknown',
            'maximum_price_cents':int(maximum*100) if maximum and maximum>price else None,
            'equivalence_key':comparable_key(node),
            'variant_key':str(variant)[:80] if isinstance(variant,(str,int)) and not isinstance(variant,bool) else None,
            'rating_count':int(reviews) if reviews is not None else None,
            'image_url':image,'image_urls':urls_from(node),
            'rate_percent':float(rate*100) if rate is not None else None,
            'commission_cents':int((price*rate*100).to_integral_value(rounding=ROUND_DOWN)) if rate is not None else None,
            'rating':float(rating) if rating is not None else None,'sales':int(sales) if sales is not None else None,
            'discount_percent':float(discount) if discount is not None else None,
            'product_url':'https://shopee.com.br/product/'+shop+'/'+item,
            'affiliate_link_provided':bool(node.get('offerLink')),'nicheEvidence':evidence(node)}


def explain(item,profile):
    failed=[];passed=[]
    for label,field,minimum in [('preço mínimo','price_cents',profile.minimum_cents),
        ('comissão estimada mínima','commission_cents',profile.minimum_commission_cents),
        ('comissão percentual mínima','rate_percent',profile.minimum_rate_percent),
        ('avaliação mínima','rating',profile.minimum_rating),('vendas mínimas','sales',profile.minimum_sales),
        ('desconto mínimo','discount_percent',profile.minimum_discount_percent)]:
        if minimum<=0:continue
        value=item.get(field)
        if value is None:failed.append(label+': dado não informado pela API')
        elif value<minimum:failed.append(label+': abaixo do filtro')
        else:passed.append(label+': atende')
    if item['price_cents']>profile.maximum_cents:failed.append('preço máximo: acima do filtro')
    else:passed.append('preço: dentro da faixa')
    return passed,failed


def ranking(item,order):
    metrics={'commission':'commission_cents','sales':'sales','popularity':'sales','rate':'rate_percent',
             'discount':'discount_percent','rating':'rating','price':'price_cents'}
    if order in metrics:
        value=item.get(metrics[order])
        return (-value if order=='price' else value) if value is not None else float('-inf')
    return math.log1p(item.get('sales') or 0)*math.log1p(item.get('commission_cents') or 0)


class Scout:
    def __init__(self,operations):
        self.op=operations;self.p=operations.platform;self.db=self.p.db

    def tenant(self,uid,tid,write=False,owner=False,tx=None):
        self.p.require(uid,tid,'scout',write=write,owner=owner,tx=tx)
        return self.db.collection('tenants').document(tid)

    def image(self,uid,tid,cid):
        tenant=self.tenant(uid,tid);item=tenant.collection('scoutCandidates').document(identifier(cid)).get().to_dict()
        if not item or not item.get('image_url'):raise AccessDenied
        from .private_images import preview
        result=preview(tid,item['image_url'])
        self.tenant(uid,tid);return result

    def profile(self,uid,tid,pid,tx=None):
        data=self.tenant(uid,tid,tx=tx).collection('scoutProfiles').document(identifier(pid)).get(transaction=tx).to_dict()
        if not data:raise AccessDenied
        return data

    def save_profile(self,uid,tid,data,pid=None):
        tenant=self.tenant(uid,tid,True,True)
        pid=identifier(pid) if pid else secrets.token_hex(16)
        if data.minimum_cents>data.maximum_cents:raise ValueError('O preço mínimo deve ser menor que o máximo.')
        if data.destination_id:
            identifier(data.destination_id)
            dest=tenant.collection('destinations').document(data.destination_id).get().to_dict()
            if not dest or dest.get('status')=='archived':raise ValueError('Escolha um destino disponível desta operação.')
        ref=tenant.collection('scoutProfiles').document(pid)
        schedule=self.db.collection('scoutSchedules').document(key(tid+':'+pid))
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,True,tx)
            if data.automatic:self.p.require(uid,tid,'scout_automatic',write=True,owner=True,tx=tx)
            previous=ref.get(transaction=tx).to_dict()
            count=tenant.collection('scoutProfiles').count().get(transaction=tx)[0][0].value
            if not previous and count>=min(100,self.p.features(tid,tx)['limits'].get('scout_profiles',20)):raise ValueError('Limite de perfis atingido (máximo técnico: 100).')
            value={**data.model_dump(),'updatedAt':now(),'actor':uid,'revision':secrets.token_hex(16)}
            tx.set(ref,value)
            tx.set(schedule,{'tenantId':tid,'profileId':pid,'actor':uid,'enabled':data.automatic,
                'dueAt':now()+timedelta(minutes=data.interval_minutes),'revision':value['revision'],
                'page':1,'keyword_index':0,'fence':secrets.token_hex(16)})
            return {'id':pid,**value}
        value=save(self.db.transaction())
        self.op.history(uid,tid,'scout.profile.saved',pid)
        return value

    def profiles(self,uid,tid):
        return [{'id':s.id,**s.to_dict()} for s in self.tenant(uid,tid).collection('scoutProfiles').order_by('name').limit(100).stream()]

    def reserve_catalogue(self,tx,tid,tenant,pid):
        day=now().strftime('%Y-%m-%d')
        usage=tenant.collection('usage').document('scout-'+day)
        value=usage.get(transaction=tx).to_dict() or {}
        requests=value.get('requests',0)
        profiles=value.get('profiles',{})
        limit=self.p.features(tid,tx)['limits'].get('scout_requests_day')
        if limit is not None and requests>=limit:
            raise ScoutBudgetExhausted()
        profiles[pid]=profiles.get(pid,0)+1
        tx.set(usage,{'requests':requests+1,'profiles':profiles,'day':day})

    def cached_feed(self,uid,tid,pid,revision,connection,keyword,page,*,automatic=False,guard=None):
        tenant=self.tenant(uid,tid,True)
        cache=tenant.collection('scoutCache').document(key(json.dumps([keyword,page,key(connection['encrypted'])])))
        token=secrets.token_hex(16)
        @firestore.transactional
        def reserve(tx):
            self.tenant(uid,tid,True,tx=tx)
            self.p.require(uid,tid,'integrations',write=True,tx=tx)
            current=self.profile(uid,tid,pid,tx)
            if current['revision']!=revision:raise ValueError('O perfil mudou. Refaça a pesquisa.')
            cached=cache.get(transaction=tx).to_dict() or {}
            conn=tenant.collection('connections').document('shopee').get(transaction=tx).to_dict() or {}
            if conn.get('encrypted')!=connection['encrypted']:raise ValueError('A integração mudou. Refaça a pesquisa.')
            if cached.get('expiresAt',now())>now():return cached
            if cached.get('leaseUntil',now())>now():
                raise shopee.RequestWait('shopee_busy',min(cached['leaseUntil'],now()+timedelta(seconds=2)))
            tx.set(cache,{'leaseUntil':now()+timedelta(seconds=45),'token':token,'expiresAt':now()})
            return None
        feed=reserve(self.db.transaction())
        if feed is not None:
            return feed['feed'],True,feed.get('queriedAt') or feed['expiresAt']-timedelta(minutes=15)
        def admit(tx):
            if guard:guard(tx)
            if automatic:self.p.require(uid,tid,'scout_automatic',write=True,owner=True,tx=tx)
            self.reserve_catalogue(tx,tid,tenant,pid)
        try:
            credentials=json.loads(self.p.vault.decrypt(tid+':shopee',connection['encrypted']))
            with request_slot(self.p,uid,tid,connection['encrypted'],reserve=admit):
                feed=shopee.search(keyword,page,credentials)
        except (ValueError,AccessDenied):
            @firestore.transactional
            def release(tx):
                data=cache.get(transaction=tx).to_dict() or {}
                if data.get('token')==token:tx.delete(cache)
            release(self.db.transaction());raise
        queried_at=now()
        @firestore.transactional
        def complete(tx):
            self.tenant(uid,tid,True,tx=tx)
            if automatic:self.p.require(uid,tid,'scout_automatic',write=True,owner=True,tx=tx)
            self.p.require(uid,tid,'integrations',write=True,tx=tx)
            data=cache.get(transaction=tx).to_dict() or {}
            conn=tenant.collection('connections').document('shopee').get(transaction=tx).to_dict() or {}
            if data.get('token')!=token or conn.get('encrypted')!=connection['encrypted']:raise ValueError('A consulta perdeu a validade. Refaça a pesquisa.')
            tx.set(cache,{'feed':feed,'queriedAt':queried_at,'expiresAt':queried_at+timedelta(minutes=15),'leaseUntil':now(),'token':token})
        complete(self.db.transaction())
        return feed,False,queried_at

    def search(self,uid,tid,pid,page=1,keyword_index=0,*,automatic=False,managed=False,guard=None):
        self.p.actor_active(uid)
        if automatic:self.p.require(uid,tid,'scout_automatic',write=True,owner=True)
        tenant=self.tenant(uid,tid,True)
        value=self.profile(uid,tid,pid)
        profile=models.ScoutProfile(**{k:value[k] for k in models.ScoutProfile.model_fields if k in value})
        destination=None;destination_niches=[]
        if profile.destination_id:
            from .destinations import Destinations
            destination=Destinations(self.op).get(uid,tid,profile.destination_id)
            if automatic:
                from .group_operation import permits
                if not permits(destination,{'workflow':'automated'}):raise ValueError('Garimpo pausado neste grupo.')
            if destination.get('status')!='active':raise ValueError('O destino deste perfil está pausado ou arquivado.')
            destination_niches=[s.to_dict() for s in self.db.get_all([tenant.collection('niches').document(nid) for nid in destination.get('niche_ids',[])]) if s.exists] if destination.get('niche_ids') else []
        terms=list(dict.fromkeys(k.strip() for k in profile.keywords if k.strip())) or [profile.niche.strip()]
        if managed or (known_niche(profile.niche) and (not profile.keywords or automatic and profile.destination_id)):
            terms=niche_terms(profile.niche,terms)
        if keyword_index>=len(terms):raise ValueError('Escolha uma palavra-chave existente no perfil.')
        connection=tenant.collection('connections').document('shopee').get().to_dict()
        if not connection:raise ValueError('Configure a credencial Shopee de teste autorizada. O catálogo não contém resultados simulados.')
        feed,cached,queried_at=self.cached_feed(uid,tid,pid,value['revision'],connection,terms[keyword_index],page,automatic=automatic,guard=guard)
        self.p.actor_active(uid)
        items=[];rejected=0;invalid=0;duplicates=0;relevance={}
        strict_niche=managed or known_niche(profile.niche)
        parsed=[candidate(node) for node in feed['nodes']]
        hints={}
        if strict_niche:
            from .ai import AI
            ambiguous=[item for item in parsed if item and item['affiliate_link_provided'] and classify(profile.niche,item)=='uncertain' and not explain(item,profile)[1]]
            if ambiguous:hints=AI(self.p).niche_hints(uid,tid,ambiguous,niche=profile.niche)
        for item in parsed:
            if item is None:invalid+=1;continue
            if strict_niche:
                status=classify(profile.niche,item)
                if status!='compatible' or not item['affiliate_link_provided']:
                    reason='Sem link de afiliado' if not item['affiliate_link_provided'] else {
                        'uncertain':'Tipo de produto não confirmado','incompatible':'Produto de outro nicho'}[status]
                    hint=hints.get(item['product_key'])
                    policy=niche_policy(profile.niche)
                    if status=='uncertain' and hint and hint!='incerto' and policy and hint!=policy.aliases[0]:
                        reason='Tipo não confirmado; IA sugeriu outro nicho'
                    relevance[reason]=relevance.get(reason,0)+1
                    rejected+=1
                    continue
            passed,failed=explain(item,profile)
            if destination:
                from .destinations import evaluate
                compatible=evaluate(destination,{**item,'niche':profile.niche,'source':'shopee'},destination_niches)
                passed+=compatible['accepted_reasons'];failed+=compatible['rejected_reasons']
            if failed:rejected+=1;continue
            cid=key(pid+':'+item['product_key'])[:32]
            ref=tenant.collection('scoutCandidates').document(cid)
            @firestore.transactional
            def publish(tx):
                if guard:guard(tx)
                self.tenant(uid,tid,True,tx=tx)
                if automatic:self.p.require(uid,tid,'scout_automatic',write=True,owner=True,tx=tx)
                current=self.profile(uid,tid,pid,tx)
                conn=tenant.collection('connections').document('shopee').get(transaction=tx).to_dict() or {}
                if current['revision']!=value['revision'] or conn.get('encrypted')!=connection['encrypted']:raise ValueError('Perfil ou integração alterado durante a consulta.')
                if destination:
                    from .destinations import Destinations
                    dest=Destinations(self.op).get(uid,tid,profile.destination_id,tx)
                    if dest['revision']!=destination['revision']:raise ValueError('As regras do destino mudaram. Refaça a pesquisa.')
                old=ref.get(transaction=tx).to_dict() or {}
                result={**item,'profileId':pid,'niche':profile.niche,'destinationId':profile.destination_id,
                    'reasons':passed,'foundAt':old.get('foundAt',queried_at),'lastSeenAt':max(old.get('lastSeenAt',queried_at),queried_at),'apiPage':page,
                    'profileRevision':value['revision'],'rankScore':max(-1_000_000_000,ranking(item,profile.order)),
                    'keyword':terms[keyword_index],'status':old.get('status','pending'),'offerId':old.get('offerId')}
                for field in ('photoRetryAt','detailRetryAt'):
                    if old.get(field,now())>now():
                        result[field]=old[field]
                tx.set(ref,result)
                return result,bool(old)
            item,duplicate=publish(self.db.transaction())
            duplicates+=int(duplicate)
            items.append({'id':cid,**item})
        items.sort(key=lambda x:ranking(x,profile.order),reverse=True)
        run={'at':now(),'profileId':pid,'page':page,'keyword_index':keyword_index,'keyword':terms[keyword_index],
             'accepted':len(items),'rejected':rejected,'invalid':invalid,'duplicates':duplicates,'cached':cached,'queried_at':queried_at,
             'relevance':relevance,
             'has_next':bool(feed['has_next']),'actor':uid,'ranking':'local_page','order':profile.order}
        tenant.collection('scoutRuns').document(secrets.token_hex(16)).create(run)
        self.tenant(uid,tid) # Do not return data after a concurrent suspension.
        return {'items':items,**run,'next':{'page':page+1,'keyword_index':keyword_index} if feed['has_next'] and (managed or page<1000) else
                ({'page':1,'keyword_index':keyword_index+1} if keyword_index+1<len(terms) else None)}

    def page(self,uid,tid,collection,before='',profile_id='',favorite=False):
        tenant=self.tenant(uid,tid)
        if favorite:
            query=tenant.collection('members').document(uid).collection('scoutFavorites').order_by('at',direction='DESCENDING').order_by('__name__')
        else:
            query=tenant.collection(collection)
            if profile_id:query=query.where(filter=firestore.FieldFilter('profileId','==',identifier(profile_id)))
            query=query.order_by('at' if collection=='scoutRuns' else 'foundAt',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=(tenant.collection('members').document(uid).collection('scoutFavorites') if favorite else tenant.collection(collection)).document(identifier(before)).get()
            if not cursor.exists:raise AccessDenied
            if profile_id and cursor.to_dict().get('profileId')!=profile_id:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        if favorite:
            records={s.id:s.to_dict() for s in self.db.get_all([tenant.collection('scoutCandidates').document(r.id) for r in rows[:20]])} if rows else {}
            items=[{'id':r.id,**records[r.id],'favorite':True} for r in rows[:20] if records.get(r.id)]
        else:
            favcol=tenant.collection('members').document(uid).collection('scoutFavorites')
            favorites={s.id for s in self.db.get_all([favcol.document(r.id) for r in rows[:20]]) if s.exists} if rows else set()
            items=[{'id':r.id,**r.to_dict(),'favorite':r.id in favorites} for r in rows[:20]]
        return {'items':items,'next_cursor':rows[19].id if len(rows)>20 else None}

    def favorite(self,uid,tid,cid,enabled):
        tenant=self.tenant(uid,tid)
        ref=tenant.collection('scoutCandidates').document(identifier(cid))
        @firestore.transactional
        def update(tx):
            self.tenant(uid,tid,tx=tx)
            if not ref.get(transaction=tx).exists:raise AccessDenied
            fav=tenant.collection('members').document(uid).collection('scoutFavorites').document(cid)
            if enabled:tx.set(fav,{'at':now()})
            else:tx.delete(fav)
        update(self.db.transaction())

    def approve(self,uid,tid,ids,*,guard=None,refresh=False,managed=False,photo_event=None):
        from .offer_media import PhotoUnavailable, stored_photo
        tenant=self.tenant(uid,tid,True)
        self.p.require(uid,tid,'offers',write=True)
        # Validate the entire selection before doing any network or write operation.
        refs=[tenant.collection('scoutCandidates').document(identifier(cid)) for cid in dict.fromkeys(ids)]
        if any(not s.exists for s in self.db.get_all(refs)):raise AccessDenied
        results=[]
        for ref in refs:
            item=ref.get().to_dict()
            original_profile=self.profile(uid,tid,item['profileId'])
            confirm_type=managed or known_niche(original_profile.get('niche',''))
            import_key = ('scout-auto:'+item['profileId']+':' if guard else 'scout:')+item['product_key']
            oid=key(import_key)[:32]
            existing=tenant.collection('offers').document(oid).get().to_dict()
            existing_photo=True
            if managed and existing:
                try:stored_photo(self.op,uid,tid,existing.get('photo_asset'))
                except PhotoUnavailable:existing_photo=False
                existing_photo=existing_photo and existing.get('product_key')==item['product_key'] and existing.get('url')==item['url']
            if existing and existing_photo and (not refresh or (
                existing.get('verifiedAt',now()-timedelta(days=1)) > now()-timedelta(minutes=10)
                and existing.get('price_cents') == item['price_cents']
                and (not confirm_type or classify(original_profile.get('niche',''),existing)=='compatible')
            )):
                results.append({'id':ref.id,'offer_id':oid,'status':'existing'});continue
            try:
                # Re-query at approval time: discovery never proves a current price/photo.
                lookup_options={}
                if managed:
                    lookup_options.update(require_photo=True,photo_sources=tuple(item.get('image_urls') or [item.get('image_url')]),
                                          photo_event=photo_event)
                if self.p.features(tid)['limits'].get('scout_requests_day') is not None:
                    def reserve_detail(tx):
                        if guard:guard(tx)
                        self.reserve_catalogue(tx,tid,tenant,item['profileId'])
                    lookup_options['reserve']=reserve_detail
                # The authenticated product feed already binds the IDs to its affiliate link.
                # Query the canonical address without replacing the original affiliate URL.
                fresh=self.op.lookup(uid,tid,item['url'],catalogue_url=item.get('product_url'),**lookup_options)
                if managed:stored_photo(self.op,uid,tid,fresh.get('photo_asset'))
                self.tenant(uid,tid,True)
                p=self.profile(uid,tid,item['profileId'])
                if p['revision']!=original_profile['revision']:raise ValueError('O perfil mudou durante a aprovação. Revise os critérios.')
                current_profile=models.ScoutProfile(**{k:p[k] for k in models.ScoutProfile.model_fields if k in p})
                _,failures=explain(fresh,current_profile)
                if confirm_type and (classify(current_profile.niche,fresh)!='compatible' or not item.get('affiliate_link_provided')):
                    failures.append('Tipo de produto ou link de afiliado não confirmado')
                if failures:raise ValueError('Produto deixou de atender aos filtros: '+ '; '.join(failures))
                # Commercial price/rate filters must be reviewed if price changed.
                if not refresh and fresh['price_cents']!=item['price_cents']:raise ValueError('O preço mudou. Atualize a busca e revise os filtros antes de aprovar.')
                fields={k:fresh[k] for k in models.Draft.model_fields if k in fresh}
                brand=tenant.collection('settings').document('brand').get().to_dict() or {}
                fields.update({k:v for k,v in brand.items() if k in models.Brand.model_fields})
                fields.update({'niche':p.get('niche',''),'import_key':import_key,'message':existing.get('message','') if existing else ''})
                destination_revision=None
                if p.get('destination_id'):
                    from .destinations import Destinations,evaluate
                    dest=Destinations(self.op).get(uid,tid,p['destination_id'])
                    ns=[s.to_dict() for s in self.db.get_all([tenant.collection('niches').document(nid) for nid in dest.get('niche_ids',[])]) if s.exists] if dest.get('niche_ids') else []
                    check=evaluate(dest,fields,ns)
                    if not check['rules_accepted']:raise ValueError('Regras do destino: '+'; '.join(check['rejected_reasons']))
                    destination_revision=dest['revision']
                def validate_approval(tx):
                    if guard:guard(tx)
                    self.tenant(uid,tid,True,tx=tx)
                    current=self.profile(uid,tid,item['profileId'],tx)
                    if current['revision']!=p['revision']:raise ValueError('O perfil mudou. Revise os critérios.')
                    if p.get('destination_id'):
                        from .destinations import Destinations
                        dest=Destinations(self.op).get(uid,tid,p['destination_id'],tx)
                        if dest['status']!='active' or dest['revision']!=destination_revision:raise ValueError('As regras do destino mudaram. Revise a aprovação.')
                        ns=[]
                        for nid in dest.get('niche_ids',[]):
                            n=tenant.collection('niches').document(nid).get(transaction=tx).to_dict()
                            if n:ns.append(n)
                        if not evaluate(dest,fields,ns)['rules_accepted']:raise ValueError('O nicho ou os critérios do destino mudaram. Revise a aprovação.')
                offer=self.op.save_draft(
                    uid,tid,models.Draft(**fields),draft_id=oid if existing else None,
                    expected_revision=existing['updatedAt'] if existing else None,
                    commercial={'state':'verified','review_required':False} if refresh else None,
                    guard=validate_approval, origin='auto_scout' if guard else 'manual_scout',
                )
                @firestore.transactional
                def mark(tx):
                    self.tenant(uid,tid,True,tx=tx)
                    current=ref.get(transaction=tx).to_dict()
                    if not current:raise AccessDenied
                    tx.update(ref,{'status':'approved','offerId':offer['id'],'approvedAt':now()})
                mark(self.db.transaction())
                results.append({'id':ref.id,'offer_id':offer['id'],'status':'approved'})
            except shopee.RequestWait as error:
                results.append({'id':ref.id,'status':'error','code':error.code,'retry_at':error.retry_at,'detail':str(error),'evidence':error.evidence})
            except shopee.ProductNotReturned as error:
                results.append({'id':ref.id,'status':'error','code':'product_not_returned','detail':str(error)})
            except LookupError as error:
                results.append({'id':ref.id,'status':'error','code':'lookup_'+error.code,'detail':str(error)})
            except PhotoUnavailable as error:
                @firestore.transactional
                def defer_photo(tx):
                    if guard:guard(tx)
                    tx.update(ref,{'photoRetryAt':now()+timedelta(minutes=10)})
                defer_photo(self.db.transaction())
                results.append({'id':ref.id,'status':'error','code':'photo_unavailable','reason':error.code})
            except ValueError as error:results.append({'id':ref.id,'status':'error','code':'candidate_invalid','detail':str(error)})
        return {'results':results}

    def tick(self,tenant_id=None,actor=None):
        # Root query is a due-work index only; all execution requires tenant + actor.
        query=self.db.collection('scoutSchedules')
        if tenant_id or actor:
            if not tenant_id or not actor:raise AccessDenied
            self.tenant(actor,tenant_id,True,True)
            query=query.where(filter=firestore.FieldFilter('tenantId','==',tenant_id)).where(filter=firestore.FieldFilter('actor','==',actor))
        rows=query.where(filter=firestore.FieldFilter('enabled','==',True)).where(filter=firestore.FieldFilter('dueAt','<=',now())).order_by('dueAt').limit(1).get()
        if not rows:return
        ref=rows[0].reference;token=secrets.token_hex(16)
        @firestore.transactional
        def claim(tx):
            value=ref.get(transaction=tx).to_dict() or {}
            if not value.get('enabled') or value.get('dueAt',now()+timedelta(days=1))>now():return None
            self.tenant(value['actor'],value['tenantId'],True,True,tx)
            self.p.require(value['actor'],value['tenantId'],'scout_automatic',write=True,owner=True,tx=tx)
            profile=self.profile(value['actor'],value['tenantId'],value['profileId'],tx)
            if not profile.get('automatic') or profile['revision']!=value['revision']:return None
            if profile.get('destination_id'):
                from .destinations import Destinations
                destination=Destinations(self.op).get(value['actor'],value['tenantId'],profile['destination_id'],tx)
                if destination.get('operationMode')=='automated':
                    tx.update(ref,{'enabled':False,'lastStatus':'managed_by_automation'})
                    return None
            tx.update(ref,{'dueAt':now()+timedelta(minutes=2),'fence':token})
            return value
        try:value=claim(self.db.transaction())
        except AccessDenied:
            # A revoked/suspended actor cannot leave an endlessly hot schedule.
            @firestore.transactional
            def disable(tx):
                current=ref.get(transaction=tx).to_dict() or {}
                if current.get('revision')==rows[0].to_dict().get('revision'):
                    tx.update(ref,{'enabled':False,'lastStatus':'access_revoked'})
            disable(self.db.transaction());return
        if value is None:return
        status='completed';result=None;retry_at=None
        try:result=self.search(value['actor'],value['tenantId'],value['profileId'],value.get('page',1),value.get('keyword_index',0),automatic=True)
        except AccessDenied:status='access_revoked'
        except shopee.RequestWait as error:status=error.code;retry_at=error.retry_at
        except ValueError:status='provider_unavailable'
        @firestore.transactional
        def finish(tx):
            current=ref.get(transaction=tx).to_dict() or {}
            if current.get('fence')!=token:return
            profile=self.profile(value['actor'],value['tenantId'],value['profileId'],tx)
            nxt={} if retry_at else (result or {}).get('next') or {'page':1,'keyword_index':0}
            tx.update(ref,{'lastStatus':status,'lastAt':now(),'dueAt':retry_at or now()+timedelta(minutes=profile['interval_minutes']),**nxt})
        try:finish(self.db.transaction())
        except AccessDenied:pass


def install(app,current_session):
    from fastapi import Depends,Query
    from fastapi.responses import Response
    def scout():return Scout(app.state.operations)
    @app.get('/api/v1/scout/niches')
    def niche_presets(session=Depends(current_session)):
        return presets()

    @app.post('/api/v1/workspaces/{tid}/scout/discover')
    def discover(tid:str,data:models.ScoutDiscovery,session=Depends(current_session)):
        s=scout();uid=session['uid'];s.p.require(uid,tid,'scout',owner=True,write=True)
        pid=key('manual-discovery:'+uid)[:32]
        keyword=data.keyword.strip()
        if data.niche and not known_niche(data.niche):raise ValueError('Selecione um nicho da lista.')
        keywords=[keyword] if keyword else [term for term in niche_terms(data.niche,[]) if term]
        s.save_profile(uid,tid,models.ScoutProfile(name='Pesquisa manual',niche=data.niche,keywords=[keyword] if keyword else [],
            minimum_cents=data.minimum_cents,maximum_cents=data.maximum_cents,minimum_commission_cents=data.minimum_commission_cents,minimum_rate_percent=data.minimum_rate_percent,minimum_discount_percent=data.minimum_discount_percent,order=data.order),pid)
        index=data.keyword_index
        if keyword or index>=len(keywords):return s.search(uid,tid,pid,data.page,index)
        last_error=None
        for term_index in range(index,min(index+3,len(keywords))):
            try:return s.search(uid,tid,pid,data.page if term_index==index else 1,term_index)
            except shopee.CatalogueError as error:
                if error.kind!='graphql' or error.code!=10000:raise
                last_error=error
        raise last_error
    @app.get('/api/v1/workspaces/{tid}/scout/candidates/{cid}/image')
    def image(tid:str,cid:str,session=Depends(current_session)):return Response(scout().image(session['uid'],tid,cid),media_type='image/png')
    @app.get('/api/v1/workspaces/{tid}/scout/profiles')
    def profiles(tid:str,session=Depends(current_session)):return scout().profiles(session['uid'],tid)
    @app.post('/api/v1/workspaces/{tid}/scout/profiles')
    def create(tid:str,data:models.ScoutProfile,session=Depends(current_session)):return scout().save_profile(session['uid'],tid,data)
    @app.put('/api/v1/workspaces/{tid}/scout/profiles/{pid}')
    def edit(tid:str,pid:str,data:models.ScoutProfile,session=Depends(current_session)):return scout().save_profile(session['uid'],tid,data,pid)
    @app.post('/api/v1/workspaces/{tid}/scout/search')
    def search(tid:str,data:models.ScoutSearch,session=Depends(current_session)):return scout().search(session['uid'],tid,identifier(data.profile_id),data.page,data.keyword_index)
    @app.get('/api/v1/workspaces/{tid}/scout/candidates')
    def candidates(tid:str,before:str='',profile_id:str='',favorite:bool=False,session=Depends(current_session)):
        return scout().page(session['uid'],tid,'scoutCandidates',before,profile_id,favorite)
    @app.get('/api/v1/workspaces/{tid}/scout/history')
    def history(tid:str,before:str='',session=Depends(current_session)):return scout().page(session['uid'],tid,'scoutRuns',before)
    @app.put('/api/v1/workspaces/{tid}/scout/candidates/{cid}/favorite')
    def favorite(tid:str,cid:str,data:models.Enabled,session=Depends(current_session)):
        scout().favorite(session['uid'],tid,cid,data.enabled);return {'status':'updated'}
    @app.post('/api/v1/workspaces/{tid}/scout/approve')
    def approve(tid:str,data:models.ScoutApprove,session=Depends(current_session)):return scout().approve(session['uid'],tid,data.ids)
