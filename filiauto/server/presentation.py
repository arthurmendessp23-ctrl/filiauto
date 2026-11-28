"""Tenant-scoped visual identity and bounded browser library responses."""
from datetime import datetime
import unicodedata
from fastapi import Depends, Query, HTTPException
from .models import Brand, BulkOffers, AISettings, AIRequest, ReviewOffer, CleanupFiles, CompositionPreferences, ArtConfig
from .repository import now


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(c))


def install(app, current_session):
    def operations():
        return app.state.operations

    @app.post('/api/v1/workspaces/{tid}/integrations/shopee/test')
    def test_shopee(tid:str,data:dict,session=Depends(current_session)):
        if data.get('authorized_test') is not True or set(data)-{'authorized_test','url'}:raise ValueError('Autorize explicitamente uma consulta com credencial de teste própria.')
        url=data.get('url','')
        if not isinstance(url,str) or len(url)>2000:raise ValueError('Informe um link Shopee válido.')
        from google.cloud import firestore
        from . import shopee
        import json
        p=app.state.repository;uid=session['uid'];p.require(uid,tid,'integrations',owner=True,write=True)
        tenant=p.db.collection('tenants').document(tid);ref=tenant.collection('connections').document('shopee')
        connection=ref.get().to_dict()
        if not connection:raise ValueError('Salve sua credencial Shopee de teste antes de testar.')
        credentials=json.loads(p.vault.decrypt(tid+':shopee',connection['encrypted']))
        if url:
            samples=[operations().lookup(uid,tid,url)]
        else:
            from .scout import candidate
            from .shopee_gate import request_slot
            with request_slot(p,uid,tid,connection['encrypted']):
                feed=shopee.search('',1,credentials)
            samples=[item for node in feed['nodes'] if (item:=candidate(node)) is not None][:3]
        p.actor_active(uid)
        @firestore.transactional
        def finish(tx):
            p.require(uid,tid,'integrations',owner=True,write=True,tx=tx)
            current=ref.get(transaction=tx).to_dict() or {}
            if current.get('encrypted')!=connection['encrypted']:raise ValueError('A credencial mudou durante o teste.')
            tx.update(ref,{'status':'verified','verifiedAt':firestore.SERVER_TIMESTAMP})
        finish(p.db.transaction());return {'status':'verified','scope':'product_query' if url else 'catalog_query','samples':samples,'real_delivery':False}

    @app.get('/api/v1/workspaces/{tid}/brand/composition')
    def composition(tid:str,session=Depends(current_session)):
        p=app.state.repository;p.require(session['uid'],tid,'arts')
        saved=p.db.collection('tenants').document(tid).collection('settings').document('composition').get().to_dict() or {}
        return {'config':ArtConfig(**saved.get('config',{})).model_dump(),'revision':saved.get('revision',0)}

    @app.put('/api/v1/workspaces/{tid}/brand/composition')
    def save_composition(tid:str,data:CompositionPreferences,session=Depends(current_session)):
        from google.cloud import firestore
        p=app.state.repository;uid=session['uid'];p.require(uid,tid,'arts',owner=True,write=True)
        tenant=p.db.collection('tenants').document(tid);ref=tenant.collection('settings').document('composition')
        @firestore.transactional
        def save(tx):
            p.require(uid,tid,'arts',owner=True,write=True,tx=tx)
            previous=ref.get(transaction=tx).to_dict() or {}
            if previous.get('revision',0)!=data.expected_revision:raise ValueError('A composição padrão mudou. Recarregue antes de salvar.')
            value={'config':data.config.model_dump(),'revision':data.expected_revision+1}
            tx.set(ref,value)
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'composition.saved','resource':'composition','at':firestore.SERVER_TIMESTAMP})
            return value
        return save(p.db.transaction())

    @app.get('/api/v1/workspaces/{tid}/brand')
    def brand(tid: str, session=Depends(current_session)):
        p = app.state.repository
        p.require(session['uid'], tid, 'arts')
        return p.db.collection('tenants').document(tid).collection('settings').document('brand').get().to_dict() or {
            'brand': p.tenant_context(session['uid'], tid).display_name, 'color': '#164b3b',
            'secondary_color': '#d8ef9a', 'logo_asset': None}

    @app.put('/api/v1/workspaces/{tid}/brand')
    def save_brand(tid: str, data: Brand, session=Depends(current_session)):
        p = app.state.repository
        p.require(session['uid'], tid, 'arts', owner=True)
        if data.logo_asset:
            operations().file(session['uid'], tid, data.logo_asset)
        from google.cloud import firestore
        @firestore.transactional
        def save(tx):
            p.require(session['uid'],tid,'arts',owner=True,tx=tx)
            if data.logo_asset:
                meta=p.db.collection('tenants').document(tid).collection('media').document(data.logo_asset).get(transaction=tx).to_dict()
                if not meta or meta.get('state','active')!='active':raise ValueError('A logomarca não está disponível.')
            tx.set(p.db.collection('tenants').document(tid).collection('settings').document('brand'),data.model_dump())
        save(p.db.transaction())
        operations().history(session['uid'], tid, 'brand.saved', 'brand')
        return data.model_dump()

    @app.get('/api/v1/workspaces/{tid}/library')
    def library(tid: str, session=Depends(current_session), search: str = Query('', max_length=180),
                source: str = Query('', pattern='^(|manual|shopee)$'), niche: str = Query('', max_length=60),
                status: str = Query('draft', pattern='^(|draft|archived|review)$'), favorite: bool = False,
                minimum: int = Query(0, ge=0), maximum: int = Query(100000000, ge=0),
                since: str = Query('', pattern='^(|[0-9]{4}-[0-9]{2}-[0-9]{2})$'),
                order: str = Query('recent', pattern='^(recent|oldest|price_asc|price_desc|name)$'),
                page: int = Query(1, ge=1, le=10000), size: int = Query(12, ge=1, le=48)):
        op = operations()
        col = op.collection(session['uid'],tid,'offers')
        if not op.search.ensure(tid):
            raise HTTPException(503,'Preparando o índice da biblioteca. As ofertas estão preservadas. Tente novamente em instantes.',headers={'Retry-After':'2'})
        from google.cloud.firestore import FieldFilter
        pending = op.db.collection('searchEvents').where(filter=FieldFilter('tenantId','==',tid)).limit(1).get()
        if pending:
            raise HTTPException(503,'Atualizando a biblioteca com as últimas alterações. Aguarde um instante.',headers={'Retry-After':'2'})
        op.search.ensure_favorites(tid,session['uid'])
        result = op.search.query(tid,session['uid'],search,source,niche,status,favorite,minimum,maximum,since,order,page,size)
        ids = result.pop('ids')
        # The projection chooses IDs only. Read canonical documents after authorization.
        records = {row.id:row.to_dict() for row in op.db.get_all([col.document(v['id']) for v in ids])} if ids else {}
        return {**result,'items':[{'id':v['id'],**records[v['id']],'favorite':bool(v['favorite'])} for v in ids if records.get(v['id'])]}

    @app.post('/api/v1/workspaces/{tid}/offers/bulk')
    def bulk(tid: str, data: BulkOffers, session=Depends(current_session)):
        return operations().bulk(session['uid'],tid,data)

    def history_page(col,before,size):
        query = col.order_by('at',direction='DESCENDING').order_by('__name__',direction='DESCENDING')
        if before:
            import re
            if not re.fullmatch('[a-zA-Z0-9]{20,32}',before): raise HTTPException(422,'Cursor inválido.')
            cursor = col.document(before).get()
            if not cursor.exists: raise HTTPException(404,'Histórico indisponível.')
            query = query.start_after(cursor)
        rows = list(query.limit(size+1).stream())
        return {'items':[{'id':row.id,**row.to_dict()} for row in rows[:size]],
                'next_cursor':rows[size-1].id if len(rows)>size else None}

    @app.get('/api/v1/workspaces/{tid}/history-page')
    def audit_page(tid:str,before:str='',size:int=Query(20,ge=1,le=50),session=Depends(current_session)):
        col = operations().collection(session['uid'],tid,'audit')
        return history_page(col,before,size)

    @app.get('/api/v1/workspaces/{tid}/offers/{oid}/versions')
    def versions(tid:str,oid:str,before:str='',size:int=Query(20,ge=1,le=50),session=Depends(current_session)):
        op = operations()
        op.draft(session['uid'],tid,oid)
        return history_page(op.db.collection('tenants').document(tid).collection('offers').document(oid).collection('versions'),before,size)

    @app.get('/api/v1/workspaces/{tid}/ai/settings')
    def ai_settings(tid:str,session=Depends(current_session)):
        from .ai import AI,MODELS
        p=app.state.repository
        p.require(session['uid'],tid,'integrations',owner=True)
        settings=AI(p).settings(tid)
        tenant=p.db.collection('tenants').document(tid)
        usage=tenant.collection('usage').document('ai-'+now().strftime('%Y-%m-%d')).get().to_dict() or {}
        return {'settings':settings.model_dump(),'models':MODELS,'usage':usage,
                'configured':tenant.collection('connections').document(settings.provider).get().exists}

    @app.put('/api/v1/workspaces/{tid}/ai/settings')
    def save_ai(tid:str,data:AISettings,session=Depends(current_session)):
        from .ai import AI
        AI(app.state.repository).save(session['uid'],tid,data)
        return {'status':'saved'}

    @app.post('/api/v1/workspaces/{tid}/ai/test')
    def test_ai(tid:str,session=Depends(current_session)):
        from .ai import AI
        return AI(app.state.repository).test(session['uid'],tid)

    @app.post('/api/v1/workspaces/{tid}/ai/generate')
    def generate_ai(tid:str,data:AIRequest,session=Depends(current_session)):
        from .ai import AI
        return AI(app.state.repository).generate(session['uid'],tid,data)

    @app.get('/api/v1/workspaces/{tid}/offers/{oid}')
    def offer(tid:str,oid:str,session=Depends(current_session)):
        return {'id':oid,**operations().draft(session['uid'],tid,oid)}

    @app.post('/api/v1/workspaces/{tid}/offers/{oid}/revalidate')
    def revalidate(tid:str,oid:str,session=Depends(current_session)):
        return operations().revalidate(session['uid'],tid,oid)

    @app.post('/api/v1/workspaces/{tid}/offers/{oid}/review')
    def review(tid:str,oid:str,data:ReviewOffer,session=Depends(current_session)):
        return operations().review(session['uid'],tid,oid,data.accept)

    @app.get('/api/v1/workspaces/{tid}/storage')
    def storage(tid:str,before:str='',session=Depends(current_session)):
        return operations().storage.inventory(session['uid'],tid,before)

    @app.post('/api/v1/workspaces/{tid}/storage/cleanup')
    def cleanup(tid:str,data:CleanupFiles,session=Depends(current_session)):
        op=operations()
        col=op.collection(session['uid'],tid,'media',owner=True,write=True)
        from .operations import identifier
        from .repository import AccessDenied
        ids=list(dict.fromkeys(data.ids))
        if any(not col.document(identifier(mid)).get().exists for mid in ids):raise AccessDenied
        results=[]
        for mid in ids:
            try:results.append({'id':mid,'removed':op.storage.remove(session['uid'],tid,mid)})
            except ValueError as error:results.append({'id':mid,'removed':False,'error':str(error)})
        return {'results':results}
