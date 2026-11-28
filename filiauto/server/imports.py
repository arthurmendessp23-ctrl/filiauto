"""Private CSV staging, durable bounded processing and conservative reconciliation."""
import base64
from datetime import timedelta
import hashlib
import json
import os
import secrets
from google.cloud import firestore
from . import csv_data,models
from .operations import identifier
from .repository import AccessDenied,now,key


class Imports:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db
    def tenant(self,uid,tid,write=False,tx=None):
        self.p.require(uid,tid,'imports',write=write,owner=True,tx=tx)
        self.p.require(uid,tid,'offers',write=write,tx=tx)
        return self.db.collection('tenants').document(tid)
    def ref(self,uid,tid,iid,write=False,tx=None):return self.tenant(uid,tid,write,tx).collection('imports').document(identifier(iid))
    def get(self,uid,tid,iid,tx=None):
        data=self.ref(uid,tid,iid,tx=tx).get(transaction=tx).to_dict()
        if not data:raise AccessDenied
        return {'id':iid,**data}
    def source(self,uid,tid,iid):
        self.get(uid,tid,iid)
        media=self.db.collection('tenants').document(tid).collection('media').document(iid).get().to_dict()
        if not media or media.get('state')!='active' or media.get('kind')!='csv_source':raise AccessDenied
        content=(self.op.files/tid/(identifier(iid)+'.csv.enc')).read_text('ascii')
        return base64.b64decode(self.p.vault.decrypt(tid+':csv:'+iid,content),validate=True)
    def upload(self,uid,tid,kind,content):
        tenant=self.tenant(uid,tid,True)
        if kind not in {'products','conversions'}:raise AccessDenied
        limits=self.p.features(tid)['limits'];parsed=csv_data.decode(content,limits.get('import_rows',5000))
        iid=hashlib.sha256((kind+':').encode()+content).hexdigest()[:32]
        ref=tenant.collection('imports').document(iid)
        if ref.get().exists:return self.get(uid,tid,iid)
        # Encrypt raw source, including unmapped data; never return it or log it.
        cipher=self.p.vault.encrypt(tid+':csv:'+iid,base64.b64encode(content).decode()).encode('ascii')
        folder=self.op.files/tid;folder.mkdir(parents=True,exist_ok=True)
        temporary=iid+'.tmp-'+secrets.token_hex(8)
        self.op.storage.reserve(uid,tid,iid,len(cipher),'csv_source',temporary,suffix='.csv.enc')
        try:
            (folder/temporary).write_bytes(cipher);os.replace(folder/temporary,folder/(iid+'.csv.enc'))
            value={'kind':kind,'state':'preview','actor':uid,'createdAt':now(),'updatedAt':now(),
                'headers':parsed['headers'],'encoding':parsed['encoding'],'delimiter':parsed['delimiter'],'total':len(parsed['rows']),
                'processed':0,'imported':0,'duplicates':0,'errors':0,'mapping':csv_data.mapping_for(parsed['headers'],kind),'locale':'pt-BR','sourceId':iid}
            @firestore.transactional
            def activate(tx):
                self.tenant(uid,tid,True,tx)
                media=tenant.collection('media').document(iid)
                metadata=media.get(transaction=tx).to_dict()
                count=tenant.collection('imports').count().get(transaction=tx)[0][0].value
                if count>=self.p.features(tid,tx)['limits'].get('imports',100):raise ValueError('Limite de arquivos importados atingido.')
                if not metadata or metadata['state']!='reserved':raise ValueError('Arquivo indisponível.')
                tx.create(ref,value);tx.update(media,{'state':'active'})
                tx.create(media.collection('references').document('csv-'+iid),{'tenantId':tid,'kind':'csv_import','importId':iid})
                tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'csv.uploaded.'+kind,'resource':iid,'at':now()})
            activate(self.db.transaction())
        except Exception:
            self.op.storage.remove(uid,tid,iid,failed_write=True)
            raise
        return {'id':iid,**value}
    def preview(self,uid,tid,iid,data):
        value=self.get(uid,tid,iid);self.tenant(uid,tid,True)
        parsed=csv_data.decode(self.source(uid,tid,iid),self.p.features(tid)['limits'].get('import_rows',5000))
        csv_data.validate_mapping(parsed['headers'],data.mapping,value['kind'])
        items=[]
        for row in parsed['rows'][:10]:
            try:items.append({'line':row['line'],'data':csv_data.canonical(row['values'],data.mapping,value['kind'],data.locale)})
            except ValueError as error:items.append({'line':row['line'],'error':str(error)})
        return {'items':items,'sample':True,'total':value['total'],'notice':'Prévia das dez primeiras linhas. As demais são validadas durante o processamento; CSV não comprova consulta por API.'}
    def start(self,uid,tid,iid,data):
        ref=self.ref(uid,tid,iid,True);tenant=self.tenant(uid,tid)
        self.preview(uid,tid,iid,data)
        @firestore.transactional
        def start(tx):
            self.tenant(uid,tid,True,tx);value=self.get(uid,tid,iid,tx)
            if value['state']!='preview':return value
            if value['kind']=='conversions' and data.as_of is None:raise ValueError('Informe a data de atualização do relatório de origem.')
            if data.as_of and data.as_of>now()+timedelta(minutes=5):raise ValueError('A atualização do relatório não pode estar no futuro.')
            changes={'mapping':data.mapping,'locale':data.locale,'asOf':data.as_of,'state':'pending','updatedAt':now(),'fence':secrets.token_hex(16)}
            tx.update(ref,changes)
            tx.create(self.db.collection('csvJobs').document(iid+'-'+tid),{'tenantId':tid,'actor':uid,'importId':iid,'state':'pending','dueAt':now()})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'csv.started','resource':iid,'at':now()})
            return {**value,**changes}
        return start(self.db.transaction())
    def cancel(self,uid,tid,iid):
        ref=self.ref(uid,tid,iid,True)
        @firestore.transactional
        def cancel(tx):
            self.tenant(uid,tid,True,tx);value=self.get(uid,tid,iid,tx)
            if value['state'] in {'completed','cancelled','blocked'}:return
            tx.update(ref,{'state':'cancelled','fence':secrets.token_hex(16),'updatedAt':now()})
            tx.set(self.db.collection('csvJobs').document(iid+'-'+tid),{'state':'cancelled'},merge=True)
        cancel(self.db.transaction());return self.get(uid,tid,iid)
    def page(self,uid,tid,before=''):
        col=self.tenant(uid,tid).collection('imports');query=col.order_by('createdAt',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=col.document(identifier(before)).get()
            if not cursor.exists:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}
    def rows(self,uid,tid,iid,before=0):
        self.get(uid,tid,iid)
        query=self.ref(uid,tid,iid).collection('rows').where(filter=firestore.FieldFilter('line','>',before)).order_by('line').limit(51)
        rows=[r.to_dict() for r in query.stream()]
        return {'items':rows[:50],'next_line':rows[49]['line'] if len(rows)>50 else None}
    def export_history(self,uid,tid):
        rows=list(self.tenant(uid,tid).collection('imports').order_by('createdAt',direction='DESCENDING').limit(10001).stream())
        if len(rows)>10000:raise ValueError('O histórico excede 10.000 arquivos. Exporte por páginas na API de histórico.')
        columns=['id','kind','state','createdAt','asOf','total','processed','imported','duplicates','errors']
        values=[]
        for row in rows:
            data={'id':row.id,**row.to_dict()}
            values.append({k:(data[k].isoformat() if hasattr(data.get(k),'isoformat') else data.get(k)) for k in columns})
        self.tenant(uid,tid)
        return csv_data.export_rows(columns,values)
    def tick(self,tenant_id=None,actor=None):
        if tenant_id or actor:
            if not tenant_id or not actor:raise AccessDenied
            self.tenant(actor,tenant_id,True)
        query=self.db.collection('csvJobs').where(filter=firestore.FieldFilter('state','==','pending')).where(filter=firestore.FieldFilter('dueAt','<=',now())).order_by('dueAt')
        if tenant_id:query=query.where(filter=firestore.FieldFilter('tenantId','==',tenant_id)).where(filter=firestore.FieldFilter('actor','==',actor))
        for job in query.limit(1).stream():
            work=job.to_dict();tid=work['tenantId'];uid=work['actor'];iid=work['importId'];ref=self.db.collection('tenants').document(tid).collection('imports').document(iid)
            try:
                self.p.actor_active(uid);self.tenant(uid,tid,True)
                fence=secrets.token_hex(16)
                @firestore.transactional
                def claim(tx):
                    self.tenant(uid,tid,True,tx);value=ref.get(transaction=tx).to_dict()
                    if not value or value['state']!='pending' or value.get('leaseUntil',now())>now():return None
                    tx.update(ref,{'leaseUntil':now()+timedelta(minutes=2),'fence':fence})
                    tx.update(job.reference,{'dueAt':now()+timedelta(minutes=2)})
                    return value
                value=claim(self.db.transaction())
                if not value:continue
                parsed=csv_data.decode(self.source(uid,tid,iid),50000)
                for row in parsed['rows'][value['processed']:value['processed']+20]:
                    self.p.actor_active(uid)
                    try:record=csv_data.canonical(row['values'],value['mapping'],value['kind'],value['locale']);error=''
                    except ValueError as issue:record=None;error=str(issue)
                    self.commit_row(uid,tid,iid,fence,row['line'],record,error)
                @firestore.transactional
                def finish(tx):
                    self.tenant(uid,tid,True,tx);current=ref.get(transaction=tx).to_dict()
                    if current['state']!='pending' or current['fence']!=fence:return
                    done=current['processed']>=current['total'];state='completed' if done else 'pending'
                    tx.update(ref,{'state':state,'leaseUntil':now(),'updatedAt':now()})
                    tx.update(job.reference,{'state':state,'dueAt':now()})
                    if done:tx.create(ref.parent.parent.collection('audit').document(),{'actor':uid,'action':'csv.completed','resource':iid,'at':firestore.SERVER_TIMESTAMP})
                finish(self.db.transaction())
            except (ValueError,AccessDenied,OSError):
                # No payloads, raw rows or credentials in job errors/logs.
                @firestore.transactional
                def block(tx):
                    current=ref.get(transaction=tx).to_dict()
                    if not current or current['state']!='pending':return
                    tx.update(ref,{'state':'blocked','updatedAt':now(),'error':'Importação bloqueada. Confira permissões, plano e arquivo de origem.'})
                    tx.update(job.reference,{'state':'blocked'})
                block(self.db.transaction())
            return True
        return False
    def commit_row(self,uid,tid,iid,fence,line,record,error):
        tenant=self.db.collection('tenants').document(tid);ref=tenant.collection('imports').document(iid);rowref=ref.collection('rows').document(str(line))
        input_record=record;input_error=error
        @firestore.transactional
        def save(tx):
            record=dict(input_record) if input_record else None;error=input_error
            self.tenant(uid,tid,True,tx);value=self.get(uid,tid,iid,tx)
            if value['state']!='pending' or value['fence']!=fence:raise AccessDenied
            if rowref.get(transaction=tx).exists:return
            state='error' if error else 'imported';rid=None;target=None;event=None;old=None
            if record:
                identity=[record.get('shop_id',''),record.get('item_id','')] if value['kind']=='products' and record.get('shop_id') and record.get('item_id') else [record.get('url','')]
                if value['kind']=='conversions':identity=[record['order_id'],record['item_id'],record.get('line_id','')]
                rid=key(json.dumps(identity,ensure_ascii=False))[:32]
                target=tenant.collection('importProducts' if value['kind']=='products' else 'conversions').document(rid)
                old=target.get(transaction=tx).to_dict()
                serial=json.dumps(record,sort_keys=True,default=lambda d:d.isoformat(),ensure_ascii=False)
                fingerprint=key(serial)
                seen=ref.collection('keys').document(rid).get(transaction=tx).to_dict()
                if seen:
                    state='duplicate' if seen['fingerprint']==fingerprint else 'error'
                    if state=='error':error='Identificador repetido com valores diferentes. Informe line_id distinto ou corrija a origem.'
                elif old and old.get('fingerprint')==fingerprint:state='duplicate'
                elif old and value['kind']=='conversions' and old.get('asOf',now())>=value['asOf']:
                    state='error';error='Atualização de origem não é posterior ao registro reconciliado.'
                destination_id='';ambiguous=False
                if value['kind']=='conversions' and record.get('sub_id'):
                    matches=list(tenant.collection('destinations').where(filter=firestore.FieldFilter('sub_id','==',record['sub_id'])).limit(2).stream(transaction=tx))
                    if len(matches)==1:destination_id=matches[0].id
                    ambiguous=len(matches)>1
                if state=='imported':
                    record={**record,'source':'csv','fingerprint':fingerprint,'importId':iid,'line':line,'updatedAt':now(),'asOf':value.get('asOf'),
                        'destination_id':destination_id,'attribution_ambiguous':ambiguous,'revision':(old or {}).get('revision',0)+1}
                    event=self.db.collection('resultEvents').document()
            # All reads above; target, history, result outbox and row accounting commit together.
            if record and not seen:tx.create(ref.collection('keys').document(rid),{'fingerprint':fingerprint})
            if state=='imported':
                tx.set(target,record)
                tx.create(target.collection('versions').document(),{'snapshot':record,'at':now(),'actor':uid})
                tx.create(event,{'tenantId':tid,'recordId':rid,'kind':value['kind'],'createdAt':now()})
            tx.create(rowref,{'line':line,'state':state,'recordId':rid,'error':error})
            counter={'imported':'imported','duplicate':'duplicates','error':'errors'}[state]
            tx.update(ref,{'processed':value['processed']+1,counter:value[counter]+1,'updatedAt':now()})
        save(self.db.transaction())
    def draft(self,uid,tid,rid):
        tenant=self.tenant(uid,tid,True);ref=tenant.collection('importProducts').document(identifier(rid));value=ref.get().to_dict()
        if not value:raise AccessDenied
        brand=tenant.collection('settings').document('brand').get().to_dict() or {}
        def guard(tx):
            self.tenant(uid,tid,True,tx)
            current=ref.get(transaction=tx).to_dict()
            if not current or current['revision']!=value['revision']:raise ValueError('O produto importado mudou. Abra a versão atual.')
        # CSV metrics are not API verification; draft stays manual without a snapshot seal.
        return self.op.save_draft(uid,tid,models.Draft(name=value['name'],price_cents=value['price_cents'],url=value['url'],niche=value.get('niche',''),
            import_key='csv-product:'+rid,**{k:v for k,v in brand.items() if k in {'brand','color','secondary_color','logo_asset'}}),guard=guard)


def install(app,current_session):
    from fastapi import Depends,Query,Request,HTTPException
    from fastapi.responses import Response
    def service():return Imports(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/imports/history.csv')
    def export_history(tid:str,session=Depends(current_session)):
        return Response(service().export_history(session['uid'],tid),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="filiauto-importacoes.csv"','Cache-Control':'no-store'})
    @app.post('/api/v1/workspaces/{tid}/imports/upload')
    async def upload(tid:str,request:Request,kind:str=Query(pattern='^(products|conversions)$'),session=Depends(current_session)):
        service().tenant(session['uid'],tid,True)
        chunks=[];total=0
        async for chunk in request.stream():
            total+=len(chunk)
            if total>5*1024*1024:raise HTTPException(413,'O CSV excede 5 MiB.')
            chunks.append(chunk)
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(service().upload,session['uid'],tid,kind,b''.join(chunks))
    @app.get('/api/v1/workspaces/{tid}/imports')
    def page(tid:str,before:str='',session=Depends(current_session)):return service().page(session['uid'],tid,before)
    @app.get('/api/v1/workspaces/{tid}/imports/{iid}')
    def get(tid:str,iid:str,session=Depends(current_session)):return service().get(session['uid'],tid,iid)
    @app.get('/api/v1/workspaces/{tid}/imports/{iid}/rows')
    def rows(tid:str,iid:str,before:int=Query(0,ge=0),session=Depends(current_session)):return service().rows(session['uid'],tid,iid,before)
    @app.post('/api/v1/workspaces/{tid}/imports/{iid}/preview')
    def preview(tid:str,iid:str,data:models.CSVMapping,session=Depends(current_session)):return service().preview(session['uid'],tid,iid,data)
    @app.post('/api/v1/workspaces/{tid}/imports/{iid}/start')
    def start(tid:str,iid:str,data:models.CSVMapping,session=Depends(current_session)):return service().start(session['uid'],tid,iid,data)
    @app.post('/api/v1/workspaces/{tid}/imports/{iid}/cancel')
    def cancel(tid:str,iid:str,session=Depends(current_session)):return service().cancel(session['uid'],tid,iid)
    @app.post('/api/v1/workspaces/{tid}/import-products/{rid}/draft')
    def draft(tid:str,rid:str,session=Depends(current_session)):return service().draft(session['uid'],tid,rid)
