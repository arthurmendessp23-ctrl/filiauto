"""Sanitized v1 fixture migration. Never reads a legacy database or local file path."""
from datetime import datetime,timezone
import json,re,secrets
from typing import Literal
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from pydantic import Field,AwareDatetime
from google.cloud import firestore
from . import models
from .operations import identifier
from .repository import AccessDenied,now,key
from .private_bot import phone
from .templates import VARIABLES
from .search_index import normalized

class Row(models.Command):
    kind: Literal['offers','destinations','niches','brand','whitelist','art_templates','message_templates','scout_profiles','automations','history','commissions','preferences']
    source_id: str = Field(min_length=1,max_length=80,pattern=r'^[a-zA-Z0-9_-]+$')
    data: dict = Field(max_length=45)

class Bundle(models.Command):
    schema_version: Literal[1]
    fixture: Literal[True]
    source: str = Field(min_length=3,max_length=80)
    exported_at: AwareDatetime
    rows: list[Row] = Field(min_length=1,max_length=500)

class Start(models.Command):
    confirm_fixture: Literal[True]

class History(models.Command):
    action: str = Field(min_length=1,max_length=120)
    at: AwareDatetime
    note: str = Field(default='',max_length=300)

class Commission(models.Command):
    order_id: str = Field(min_length=1,max_length=120)
    item_id: str = Field(min_length=1,max_length=120)
    line_id: str = Field(default='',max_length=120)
    name: str = Field(default='',max_length=120)
    purchased_at: AwareDatetime
    sales_cents: int | None = Field(default=None,ge=0,le=10000000000)
    commission_cents: int | None = Field(default=None,ge=0,le=10000000000)
    order_status: Literal['pending','completed','cancelled','refunded','unpaid']
    commission_status: Literal['estimated','pending','confirmed','cancelled','refunded','unknown'] = 'unknown'
    niche: str = Field(default='',max_length=60)
    sub_id: str = Field(default='',max_length=50)

class Preferences(models.Command):
    theme: Literal['light','dark','system'] = 'system'
    timezone: str = Field(default='America/Sao_Paulo',max_length=80)

MODELS={'offers':models.Draft,'destinations':models.Destination,'niches':models.Niche,'brand':models.Brand,
    'whitelist':models.WhitelistContact,'art_templates':models.ArtTemplate,'message_templates':models.MessageTemplate,
    'scout_profiles':models.ScoutProfile,'automations':models.Automation,'history':History,'commissions':Commission,'preferences':Preferences}
COLLECTIONS={'offers':'offers','destinations':'destinations','niches':'niches','brand':'settings','whitelist':'privateWhitelist',
    'art_templates':'artTemplates','message_templates':'messageTemplates','scout_profiles':'scoutProfiles','automations':'automations',
    'history':'migrationHistory','commissions':'conversions','preferences':'settings'}
FEATURES={'offers':'offers','destinations':'destinations','niches':'destinations','brand':'arts','whitelist':'private_bot','art_templates':'templates','message_templates':'templates','scout_profiles':'scout','automations':'automations','history':'offers','commissions':'reports','preferences':'offers'}

def no_secrets(value):
    if isinstance(value,dict):
        for field,item in value.items():
            if re.search(r'(password|senha|secret|credential|token|api.?key|cookie|session|connection|conexao)',str(field),re.I):raise ValueError('Remova credenciais e conexões da exportação; serão cadastradas novamente.')
            no_secrets(item)
    elif isinstance(value,list):
        for item in value:no_secrets(item)
    elif isinstance(value,str) and re.search(r'(Bearer\s+\S+|sk-[A-Za-z0-9_-]{15,}|AIza[\w-]{20,}|oobCode=|(?:senha|password|secret|token)\s*[:=]\s*\S+)',value,re.I):raise ValueError('A exportação contém um padrão de credencial ou link de acesso.')

def digest(value):return key(json.dumps(value,sort_keys=True,default=lambda d:d.astimezone(timezone.utc).isoformat(),ensure_ascii=False))

class Migration:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db
    def tenant(self,uid,tid,tx=None):
        self.p.require(uid,tid,'migration',owner=True,write=True,tx=tx)
        return self.db.collection('tenants').document(tid)
    def get(self,uid,tid,mid,tx=None):
        value=self.tenant(uid,tid,tx).collection('migrations').document(identifier(mid)).get(transaction=tx).to_dict()
        if not value:raise AccessDenied
        return {'id':mid,**{k:v for k,v in value.items() if k!='encrypted'}}
    def validate(self,bundle):
        no_secrets(bundle.model_dump(mode='json'));seen=set();validated=[];warnings=[]
        ids={(r.kind,r.source_id):key(r.kind+':'+r.source_id)[:32] for r in bundle.rows}
        for row in bundle.rows:
            slot=(row.kind,row.source_id)
            if slot in seen:raise ValueError('Há identificadores de origem repetidos no mesmo tipo.')
            seen.add(slot);data=dict(row.data)
            def remap(kind,value):
                if (kind,value) not in ids:raise ValueError('Referência ausente no pacote; use identificadores de origem, não IDs de outro cliente.')
                return ids[(kind,value)]
            for field,kind in [('niche_ids','niches'),('destination_ids','destinations')]:
                if field in data:data[field]=[remap(kind,v) for v in data[field]]
            for field,kind in [('destination_id','destinations'),('scout_profile_id','scout_profiles'),('art_template_id','art_templates'),('message_template_id','message_templates')]:
                if data.get(field):data[field]=remap(kind,data[field])
            if row.kind=='offers':
                if any(data.get(k) for k in ('verification_id','import_key','photo_asset','logo_asset')):raise ValueError('Fotos/logos precisam ser cadastrados no destino; snapshots/API não são portáveis.')
                data['manual_reviewed']=False
                data['source']='manual'
            if row.kind=='destinations':data['status']='paused'
            if row.kind=='scout_profiles':data['automatic']=False
            if row.kind=='automations':data.update({'enabled':False,'consent':False})
            try:value=MODELS[row.kind](**data).model_dump()
            except ValueError:raise ValueError('Registro incompatível com o esquema '+row.kind+'. Revise campos/tamanhos antes de importar.') from None
            if row.kind in {'destinations','preferences'}:
                try:ZoneInfo(value['timezone'])
                except (ValueError,ZoneInfoNotFoundError):raise ValueError('Fuso inválido na exportação.') from None
            if row.kind in {'destinations','scout_profiles'} and value['minimum_cents']>value['maximum_cents']:raise ValueError('Faixa de preço inválida na exportação.')
            if row.kind=='destinations':
                if any(w['start']==w['end'] or any(d not in range(7) for d in w['weekdays']) for w in value['windows']):raise ValueError('Janela de publicação inválida.')
            if row.kind in {'message_templates','destinations'}:
                allowed=VARIABLES if row.kind=='message_templates' else ('nome','preco','link','marca')
                remainder=re.sub(r'\{(?:'+'|'.join(allowed)+r')\}','',value['body'] if row.kind=='message_templates' else value['message_template'])
                if '{' in remainder or '}' in remainder:raise ValueError('Variável de mensagem não suportada.')
            if row.kind=='whitelist':value['phone']=phone(value['phone'])
            no_secrets(value)
            if any(value.get(k) for k in ('logo_asset','photo_asset')) or (value.get('identity') or {}).get('logo_asset') or (value.get('brand') if isinstance(value.get('brand'),dict) else {}).get('logo_asset'):raise ValueError('Mídias não são copiadas por caminho/ID legado; envie-as novamente com sua conta.')
            validated.append({'kind':row.kind,'source_id':row.source_id,'target':ids[slot],'data':value})
        order={kind:i for i,kind in enumerate(['art_templates','message_templates','niches','scout_profiles','destinations','offers','brand','whitelist','automations','history','commissions','preferences'])}
        validated.sort(key=lambda r:order[r['kind']])
        warnings=['Somente fixture saneada v1; nenhum banco/arquivo/conexão do legado será lido.',
            'Ofertas viram rascunhos manuais sem selo de API; mídias e credenciais são cadastradas novamente.',
            'Destinos ficam pausados; coleta e automações desativadas e sem consentimento herdado.',
            'Histórico importado não confirma envio, entrega ou comissão por API. Reversão recusa registros editados/referenciados posteriormente.']
        return validated,warnings
    def preview(self,uid,tid,bundle):
        tenant=self.tenant(uid,tid);rows,warnings=self.validate(bundle)
        if len(rows)>min(500,self.p.features(tid)['limits'].get('migration_items',500)):raise ValueError('O pacote excede o limite de registros desta operação.')
        if len(json.dumps(rows,default=lambda d:d.isoformat(),ensure_ascii=False).encode())>600000:raise ValueError('O pacote validado excede 600 KB. Divida a exportação em pacotes menores com suas referências.')
        # Target IDs include tenant + package digest; no collision with another import/tenant.
        mid=digest(bundle.model_dump())[:32]
        target_map={r['target']:key('migration:'+bundle.source+':'+r['kind']+':'+r['source_id'])[:32] for r in rows}
        for row in rows:
            data=row['data'];kind=row['kind'];existing=[]
            if kind=='niches':
                unique=tenant.collection('nicheNames').document(key(normalized(data['name']))).get().to_dict()
                if unique:target_map[row['target']]=unique['id']
                else:target_map[row['target']]=key('migration:niche:'+normalized(data['name']))[:32]
            elif kind=='offers':
                if data.get('url'):existing=list(tenant.collection('offers').where(filter=firestore.FieldFilter('url','==',data['url'])).limit(1).stream())
                target_map[row['target']]=existing[0].id if existing else key('migration:offer:'+(data.get('url') or digest(data)))[:32]
            elif kind=='destinations':
                field='address' if data.get('address') else 'name'
                existing=list(tenant.collection('destinations').where(filter=firestore.FieldFilter(field,'==',data[field])).where(filter=firestore.FieldFilter('channel','==',data['channel'])).limit(1).stream())
                target_map[row['target']]=existing[0].id if existing else key('migration:destination:'+data['channel']+':'+data[field])[:32]
        for row in rows:
            row['target']=target_map[row['target']]
            for field in ('niche_ids','destination_ids'):
                if field in row['data']:row['data'][field]=[target_map[v] for v in row['data'][field]]
            for field in ('destination_id','scout_profile_id','art_template_id','message_template_id'):
                if row['data'].get(field):row['data'][field]=target_map[row['data'][field]]
        ref=tenant.collection('migrations').document(mid)
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,tx);old=ref.get(transaction=tx).to_dict()
            brand=tenant.collection('settings').document('brand').get(transaction=tx).to_dict()
            prefs=tenant.collection('settings').document('preferences').get(transaction=tx).to_dict()
            if old:return
            logo=brand.get('logo_asset') if brand and any(r['kind']=='brand' for r in rows) else None
            media=tenant.collection('media').document(identifier(logo)) if logo else None
            if media:
                metadata=media.get(transaction=tx).to_dict()
                if not metadata or metadata.get('state','active')!='active':raise ValueError('A logomarca anterior precisa estar disponível antes da migração.')
            tx.create(ref,{'state':'preview','actor':uid,'source':bundle.source,'exportedAt':bundle.exported_at,'total':len(rows),'processed':0,'imported':0,'duplicates':0,'errors':0,'rollback_conflicts':0,'createdAt':now(),
                'encrypted':self.p.vault.encrypt(tid+':migration:'+mid,json.dumps(rows,default=lambda d:d.isoformat(),ensure_ascii=False)),
                'before_brand':brand,'before_preferences':prefs,'brand_hash':digest(brand),'preferences_hash':digest(prefs)})
            if media:tx.set(media.collection('references').document('migration-before-'+mid),{'kind':'migration_before_brand','tenantId':tid,'migrationId':mid})
        save(self.db.transaction())
        return {**self.get(uid,tid,mid),'warnings':warnings,'summary':{kind:sum(r['kind']==kind for r in rows) for kind in COLLECTIONS}}
    def start(self,uid,tid,mid):
        ref=self.tenant(uid,tid).collection('migrations').document(identifier(mid))
        @firestore.transactional
        def start(tx):
            self.tenant(uid,tid,tx);value=ref.get(transaction=tx).to_dict()
            if not value:raise AccessDenied
            if value['state']!='preview':return
            tx.update(ref,{'state':'pending','actor':uid,'fence':secrets.token_hex(16)})
            tx.set(self.db.collection('migrationJobs').document(mid+'-'+tid),{'tenantId':tid,'actor':uid,'migrationId':mid,'state':'pending','dueAt':now()})
        start(self.db.transaction());return self.get(uid,tid,mid)
    def commit(self,uid,tid,mid,fence,index,row):
        tenant=self.tenant(uid,tid);mref=tenant.collection('migrations').document(mid);receipt=mref.collection('rows').document(str(index))
        kind=row['kind'];value=dict(row['data']);rid=row['target'];col=COLLECTIONS[kind]
        self.p.require(uid,tid,FEATURES[kind],write=True)
        # Rehydrate validated date fields from the encrypted JSON, never infer missing money/status.
        if kind in {'history','commissions'}:value=MODELS[kind](**value).model_dump()
        if kind=='whitelist':rid=key(value['phone'])[:32]
        if kind=='commissions':rid=key(json.dumps([value['order_id'],value['item_id'],value.get('line_id','')],ensure_ascii=False))[:32]
        if kind in {'brand','preferences'}:rid=kind
        ref=tenant.collection(col).document(rid)
        input_value=value
        @firestore.transactional
        def save(tx):
            value=dict(input_value)
            self.tenant(uid,tid,tx);self.p.require(uid,tid,FEATURES[kind],write=True,tx=tx)
            run=mref.get(transaction=tx).to_dict()
            if run['state']!='pending' or run['fence']!=fence:raise AccessDenied
            if receipt.get(transaction=tx).exists:return
            old=ref.get(transaction=tx).to_dict();duplicate=False
            if kind in {'brand','preferences'}:
                if digest(old)!=run[kind+'_hash']:raise ValueError('A configuração mudou desde a prévia; nada será sobrescrito.')
                duplicate=digest(old)==digest(value)
            elif old:duplicate=True
            unique=tenant.collection('nicheNames').document(key(normalized(value['name']))) if kind=='niches' else None
            collision=unique.get(transaction=tx).to_dict() if unique else None
            destinations=[]
            if kind=='commissions' and value.get('sub_id'):
                destinations=list(tenant.collection('destinations').where(filter=firestore.FieldFilter('sub_id','==',value['sub_id'])).limit(2).stream(transaction=tx))
            if collision and collision.get('id')!=rid:raise ValueError('Nicho já existente com o mesmo nome; revise a associação na prévia.')
            limit_name={'offers':'drafts','destinations':'destinations','niches':'destinations','scout_profiles':'scout_profiles','automations':'automations','whitelist':'private_contacts','art_templates':'templates','message_templates':'templates'}.get(kind)
            if limit_name and not duplicate:
                count=tenant.collection(col).count().get(transaction=tx)[0][0].value
                if count>=self.p.features(tid,tx)['limits'].get(limit_name,100 if kind!='offers' else 1000):raise ValueError('Limite de registros atingido durante a migração.')
            if kind=='offers':
                for key_to_remove in ('verification_id','import_key'):value.pop(key_to_remove,None)
                value.update({'source':'manual','status':'draft','createdAt':now(),'updatedAt':now()})
                if not value.get('message'):
                    from .operations import promotional_message
                    value['message']=promotional_message(value)
            if kind in {'destinations','scout_profiles','automations'}:value.update({'revision':secrets.token_hex(16),'actor':uid,'updatedAt':now()})
            if kind in {'art_templates','message_templates'}:value.update({'version':1,'actor':uid,'updatedAt':now()})
            if kind=='whitelist':
                number=value.pop('phone');value.update({'encrypted_phone':self.p.vault.encrypt(tid+':phone:'+rid,number),'active':True,'revision':secrets.token_hex(16),'updatedAt':now()})
            if kind=='commissions':value.update({'source':'migration_fixture','asOf':run['exportedAt'],'revision':1,'importId':mid,'updatedAt':now(),'destination_id':destinations[0].id if len(destinations)==1 else '','fingerprint':digest(value),'attribution_ambiguous':len(destinations)>1})
            # Ownership marker kept outside validated brand/preferences payloads.
            saved=value
            if not duplicate:
                tx.set(ref,saved)
                if unique:tx.set(unique,{'id':rid})
                if kind in {'offers','destinations','art_templates','message_templates'}:tx.create(ref.collection('versions').document(),{'snapshot':saved,'tenantId':tid,'actor':uid,'at':now()})
                if kind=='offers':tx.create(self.db.collection('searchEvents').document(),self.op.search.event(tid,rid))
                if kind=='commissions':tx.create(self.db.collection('resultEvents').document(),{'tenantId':tid,'kind':'conversions','recordId':rid,'createdAt':now()})
            tx.create(receipt,{'index':index,'kind':kind,'target':rid,'collection':col,'state':'duplicate' if duplicate else 'imported','hash':digest(saved) if not duplicate else None})
            field='duplicates' if duplicate else 'imported'
            tx.update(mref,{'processed':index+1,field:run[field]+1})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'migration.'+kind,'resource':mid,'at':firestore.SERVER_TIMESTAMP})
        save(self.db.transaction())
    def tick(self,tid=None,uid=None):
        query=self.db.collection('migrationJobs').where(filter=firestore.FieldFilter('state','==','pending')).where(filter=firestore.FieldFilter('dueAt','<=',now())).order_by('dueAt')
        if tid:
            self.tenant(uid,tid);query=query.where(filter=firestore.FieldFilter('tenantId','==',tid)).where(filter=firestore.FieldFilter('actor','==',uid))
        for job in query.limit(1).stream():
            data=job.to_dict();tid=data['tenantId'];uid=data['actor'];mid=data['migrationId'];ref=self.db.collection('tenants').document(tid).collection('migrations').document(mid)
            token=None
            try:
                self.p.actor_active(uid);self.tenant(uid,tid)
                token=secrets.token_hex(16)
                # Root dueAt is the lease; competing workers recheck it transactionally.
                @firestore.transactional
                def claim(tx):
                    current=job.reference.get(transaction=tx).to_dict()
                    if current['state']!='pending' or current['dueAt']>now():return False
                    snapshot=ref.get(transaction=tx).to_dict()
                    if snapshot['state']!='pending':return False
                    self.tenant(uid,tid,tx)
                    from datetime import timedelta
                    tx.update(job.reference,{'dueAt':now()+timedelta(minutes=2)})
                    tx.update(ref,{'fence':token})
                    return {**snapshot,'fence':token}
                run=claim(self.db.transaction())
                if not run:continue
                rows=json.loads(self.p.vault.decrypt(tid+':migration:'+mid,run['encrypted']))
                for index in range(run['processed'],min(len(rows),run['processed']+10)):
                    self.p.actor_active(uid);self.commit(uid,tid,mid,run['fence'],index,rows[index])
                @firestore.transactional
                def finish(tx):
                    self.tenant(uid,tid,tx);current=ref.get(transaction=tx).to_dict()
                    if current['state']!='pending' or current['fence']!=run['fence']:return
                    state='completed' if current['processed']==current['total'] else 'pending'
                    tx.update(ref,{'state':state,'updatedAt':now()});tx.update(job.reference,{'state':state,'dueAt':now()})
                finish(self.db.transaction())
            except (ValueError,AccessDenied):
                # Source payload never appears in diagnostics. Successful earlier rows remain reversible.
                @firestore.transactional
                def block(tx):
                    current=ref.get(transaction=tx).to_dict() or {}
                    if current.get('state')!='pending' or (token is not None and current.get('fence')!=token):return
                    tx.update(ref,{'state':'blocked','error':'Migração bloqueada: confira permissões, limites, referências e conflitos de edição.'})
                    tx.update(job.reference,{'state':'blocked'})
                block(self.db.transaction())
            return True
        return False
    def rollback(self,uid,tid,mid):
        tenant=self.tenant(uid,tid);ref=tenant.collection('migrations').document(identifier(mid));run=self.get(uid,tid,mid)
        if run['state']=='pending':raise ValueError('Aguarde o lote terminar antes de reverter.')
        if run['state']=='preview':raise ValueError('A prévia não alterou seus dados.')
        conflicts=[];reverted=0
        rows=list(ref.collection('rows').order_by('index',direction='DESCENDING').limit(500).stream())
        for receipt in rows:
            row=receipt.to_dict()
            if row['state']!='imported':continue
            target=tenant.collection(row['collection']).document(row['target'])
            @firestore.transactional
            def revert(tx):
                self.tenant(uid,tid,tx);current=target.get(transaction=tx).to_dict();state=receipt.reference.get(transaction=tx).to_dict()
                if state['state']!='imported':return False
                if not current or digest(current)!=row['hash']:return None
                # Preserve edited/referenced records; never delete offers/history from an active operation.
                if row['kind']=='niches':
                    used=list(tenant.collection('destinations').where(filter=firestore.FieldFilter('niche_ids','array_contains',target.id)).where(filter=firestore.FieldFilter('status','in',['active','paused'])).limit(1).stream(transaction=tx))
                    if used:return None
                for collection,field,extra in self.references(row['kind']):
                    query=tenant.collection(collection).where(filter=firestore.FieldFilter(field,'==',target.id))
                    if extra:query=query.where(filter=firestore.FieldFilter(*extra))
                    if list(query.limit(1).stream(transaction=tx)):return None
                if row['kind']=='offers':
                    # Scope every root job query to tenant + actor, including operators.
                    members=list(tenant.collection('members').limit(101).stream(transaction=tx))
                    if len(members)>100:return None
                    for member in members:
                        for collection,field in [('distributionJobs','offerId'),('jobs','draftId')]:
                            query=self.db.collection(collection).where(filter=firestore.FieldFilter('tenantId','==',tid)).where(filter=firestore.FieldFilter('actor','==',member.id)).where(filter=firestore.FieldFilter(field,'==',target.id))
                            if list(query.limit(1).stream(transaction=tx)):return None
                if row['kind']=='destinations':
                    used=tenant.collection('automations').where(filter=firestore.FieldFilter('destination_ids','array_contains',target.id))
                    if list(used.limit(1).stream(transaction=tx)):return None
                if row['kind'] in {'brand','preferences'}:
                    before=run['before_'+row['kind']]
                    if before is None:tx.delete(target)
                    else:tx.set(target,before)
                elif row['kind']=='offers':
                    tx.update(target,{'status':'archived','updatedAt':now()});tx.create(self.db.collection('searchEvents').document(),self.op.search.event(tid,target.id))
                elif row['kind']=='destinations':tx.update(target,{'status':'archived','revision':secrets.token_hex(16)})
                elif row['kind'] in {'niches','whitelist'}:tx.update(target,{'active':False})
                elif row['kind'] in {'art_templates','message_templates'}:tx.update(target,{'archived':True})
                elif row['kind'] in {'scout_profiles','automations'}:tx.delete(target)
                elif row['kind']=='commissions':
                    tx.delete(target);tx.create(self.db.collection('resultEvents').document(),{'tenantId':tid,'kind':'conversions','recordId':target.id,'createdAt':now()})
                else:tx.update(target,{'reverted':True})
                tx.update(receipt.reference,{'state':'reverted'});return True
            result=revert(self.db.transaction())
            if result is None:conflicts.append({'kind':row['kind'],'target':row['target']})
            elif result:reverted+=1
        ref.update({'state':'rollback_conflicts' if conflicts else 'reverted','rollback_conflicts':len(conflicts),'updatedAt':now()})
        return {'reverted':reverted,'conflicts':conflicts,'notice':'Registros com edição ou referência posterior não são apagados. Ofertas revertidas permanecem arquivadas com histórico.'}
    def references(self,kind):
        if kind in {'art_templates','message_templates'}:
            field='art_template_id' if kind=='art_templates' else 'message_template_id'
            return [('offers',field,('status','==','draft')),('destinations',field,('status','in',['active','paused'])),('niches',field,('active','==',True))]
        if kind=='scout_profiles':return [('destinations','scout_profile_id',('status','in',['active','paused'])),('automations','scout_profile_id',None)]
        if kind=='offers':return [('calendarReminders','offerId',None)]
        return []
    def page(self,uid,tid):
        rows=self.tenant(uid,tid).collection('migrations').order_by('createdAt',direction='DESCENDING').limit(20).get()
        return {'items':[self.get(uid,tid,r.id) for r in rows],'notice':'Últimas 20 migrações de teste. Origem e histórico permanecem privados.'}

def install(app,current_session):
    from fastapi import Depends
    def service():return Migration(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/migration')
    def page(tid:str,session=Depends(current_session)):return service().page(session['uid'],tid)
    @app.post('/api/v1/workspaces/{tid}/migration/preview')
    def preview(tid:str,data:Bundle,session=Depends(current_session)):return service().preview(session['uid'],tid,data)
    @app.get('/api/v1/workspaces/{tid}/migration/{mid}')
    def get(tid:str,mid:str,session=Depends(current_session)):return service().get(session['uid'],tid,mid)
    @app.post('/api/v1/workspaces/{tid}/migration/{mid}/start')
    def start(tid:str,mid:str,data:Start,session=Depends(current_session)):return service().start(session['uid'],tid,mid)
    @app.post('/api/v1/workspaces/{tid}/migration/{mid}/rollback')
    def rollback(tid:str,mid:str,session=Depends(current_session)):return service().rollback(session['uid'],tid,mid)
