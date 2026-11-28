"""Destination rules: content, schedule and transport capability remain distinct."""
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
import re
import secrets
from google.cloud import firestore
from . import models
from .operations import identifier
from .repository import now,AccessDenied
from .presentation import normalized
from .publication_schedule import after_interval,local_time,open_window
from .scout import explain


def capability(channel):
    if channel=='simulation':return {'automatic':True,'simulated':True,'reason':'Somente execução simulada local. Não há envio real.'}
    if channel=='manual':return {'automatic':False,'simulated':False,'reason':'Preparação e compartilhamento humano; não é envio automático.'}
    if channel=='whatsapp_group':return {'automatic':False,'simulated':False,'reason':'Envio local por WhatsApp Web depende de conexão e consentimento por grupo. Não é integração oficial homologada.'}
    return {'automatic':False,'simulated':False,'reason':'Canal privado oficial pendente de conexão, elegibilidade e autorização específica para envios reais.'}


def workflow_settings(destination,workflow):
    config=destination.get('groupConfig') or {}
    if workflow!='manual' or config.get('offer_mode')!='separate':return destination
    manual={**destination,'niche_ids':[],'minimum_cents':0,'maximum_cents':100000000,
            'minimum_rate_percent':0,'minimum_discount_percent':0,'minimum_commission_cents':0,
            'interval_minutes':config.get('manual_interval_minutes') or 30}
    if config.get('manual_start') and config.get('manual_end'):
        manual['windows']=[{'start':config['manual_start'],'end':config['manual_end'],'weekdays':list(range(7))}]
    return manual


def publication_capacity(rules, count):
    # Managed groups no longer use legacy customer-configured publication caps.
    return bool(rules.get('groupConfig')) or count() < rules['daily_limit']


def message(template,offer):
    amount=f"R$ {offer['price_cents']/100:,.2f}".replace(',','_').replace('.',',').replace('_','.')
    values={'nome':offer['name'],'preco':amount,'link':offer.get('url',''),'nicho':offer.get('niche','')}
    return re.sub(r'\{(nome|preco|link|nicho)\}',lambda m:values[m[1]],template)


def evaluate(destination,offer,niches,usage=None,at=None):
    at=at or now();usage=usage or {}
    rules=models.Destination(**{k:destination[k] for k in models.Destination.model_fields if k in destination})
    passed,failed=explain(offer,rules)
    if destination['status']!='active':failed.append('Destino '+('arquivado' if destination['status']=='archived' else 'pausado'))
    if offer.get('status','draft')!='draft':failed.append('Oferta arquivada')
    if offer.get('commercial',{}).get('review_required'):failed.append('A oferta exige revisão comercial')
    if destination.get('source','any')!='any' and offer.get('source')!=destination['source']:failed.append('Origem não atende ao filtro do destino')
    if rules.require_verified_metrics and any(getattr(rules,k)>0 for k in ('minimum_commission_cents','minimum_rate_percent','minimum_rating','minimum_sales','minimum_discount_percent')) and offer.get('source')!='shopee':
        failed.append('Filtros comerciais exigem dados confirmados pela consulta Shopee')
    if destination.get('niche_ids') and (offer.get('niche') or not destination.get('groupConfig')):
        matches=[n for n in niches if n.get('active') and normalized(n['name'])==normalized(offer.get('niche',''))]
        if matches:passed.append('Nicho associado ao destino')
        else:failed.append('Nicho não associado ou inativo; classifique a oferta antes de continuar')
    title=normalized(offer['name'])
    for term in rules.required_words:
        if normalized(term) not in title:failed.append('Palavra obrigatória ausente: '+term)
    for term in rules.excluded_words:
        if normalized(term) in title:failed.append('Palavra bloqueada: '+term)
    local=local_time(at,rules.timezone);timing=[]
    if not open_window(destination.get('windows',[]),local):timing.append('Fora do horário de funcionamento no fuso '+rules.timezone)
    if not publication_capacity(destination,lambda:usage.get('count',0)):timing.append('Limite diário do destino atingido')
    if after_interval(at,usage.get('lastAt'),rules.interval_minutes)>at:timing.append('Intervalo entre publicações ainda não cumprido')
    channel=capability(rules.channel)
    return {'rules_accepted':not failed,'ready':not failed and not timing and channel['automatic'],
        'accepted_reasons':passed,'rejected_reasons':failed,'timing_reasons':timing,'capability':channel,
        'local_time':local.isoformat(),'date_key':local.date().isoformat(),'message_preview':message(rules.message_template,offer),
        'sub_id':rules.sub_id,'sub_id_applied':False,
        'notice':'SubID armazenado; não foi aplicado ao link. Identidade/modelos são preferências de composição, sem alterar o produto.'}


class Destinations:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db
    def tenant(self,uid,tid,write=False,tx=None):
        self.p.require(uid,tid,'destinations',write=write,tx=tx)
        return self.db.collection('tenants').document(tid)
    def get(self,uid,tid,did,tx=None):
        data=self.tenant(uid,tid,tx=tx).collection('destinations').document(identifier(did)).get(transaction=tx).to_dict()
        if not data:raise AccessDenied
        return data
    def page(self,uid,tid,collection='destinations',before='',status=''):
        col=self.tenant(uid,tid).collection(collection)
        query=col
        if status and collection=='destinations':query=query.where(filter=firestore.FieldFilter('status','==',status))
        query=query.order_by('name').order_by('__name__')
        if before:
            cursor=col.document(identifier(before)).get()
            if not cursor.exists or (status and cursor.to_dict().get('status')!=status):raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict(),**({'capability':capability(r.to_dict()['channel'])} if collection=='destinations' else {})} for r in rows[:20]],
                'next_cursor':rows[19].id if len(rows)>20 else None}
    def niche(self,uid,tid,data,nid=None):
        tenant=self.tenant(uid,tid,True)
        ref=tenant.collection('niches').document(identifier(nid) if nid else secrets.token_hex(16))
        unique=tenant.collection('nicheNames').document(__import__('hashlib').sha256(normalized(data.name).encode()).hexdigest())
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,tx)
            old=ref.get(transaction=tx).to_dict()
            collision=unique.get(transaction=tx).to_dict()
            count=tenant.collection('niches').count().get(transaction=tx)[0][0].value
            if collision and collision['id']!=ref.id:raise ValueError('Já existe um nicho com esse nome.')
            if not old and count>=100:raise ValueError('Limite técnico de 100 nichos atingido.')
            from .templates import Templates
            for field,kind in (('art_template_id','arts'),('message_template_id','messages')):
                if getattr(data,field):Templates(self.op).get(uid,tid,kind,getattr(data,field),tx)
            if old and normalized(old['name'])!=normalized(data.name):
                oldkey=__import__('hashlib').sha256(normalized(old['name']).encode()).hexdigest()
                tx.delete(tenant.collection('nicheNames').document(oldkey))
            value={**data.model_dump(),'updatedAt':now()}
            tx.set(unique,{'id':ref.id});tx.set(ref,value)
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'niche.saved','resource':ref.id,'at':now()})
            return {'id':ref.id,**value}
        return save(self.db.transaction())
    def save(self,uid,tid,data,did=None):
        tenant=self.tenant(uid,tid,True)
        ref=tenant.collection('destinations').document(identifier(did) if did else secrets.token_hex(16))
        try:ZoneInfo(data.timezone)
        except ZoneInfoNotFoundError:raise ValueError('Escolha um fuso horário IANA válido.')
        if data.minimum_cents>data.maximum_cents:raise ValueError('Preço mínimo maior que o máximo.')
        if any(w.start==w.end or any(d not in range(7) for d in w.weekdays) for w in data.windows):raise ValueError('Revise os dias e horários. Para funcionar o dia inteiro, não configure janelas.')
        from .message_preferences import validate_body
        validate_body(data.message_template)
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,tx)
            old=ref.get(transaction=tx).to_dict()
            count=tenant.collection('destinations').count().get(transaction=tx)[0][0].value
            if not self.p.features(tid,tx)['features'].get('custom_messages',True):
                standard=models.Destination(name='Padrão').message_template
                if data.message_template!=standard or data.message_template_id:raise ValueError('A personalização de mensagens por grupo exige acesso Pro.')
            if not old and count>=self.p.features(tid,tx)['limits'].get('destinations',100):raise ValueError('Limite de destinos atingido.')
            for nid in set(data.niche_ids):
                if not tenant.collection('niches').document(identifier(nid)).get(transaction=tx).exists:raise AccessDenied
            if data.scout_profile_id and not tenant.collection('scoutProfiles').document(identifier(data.scout_profile_id)).get(transaction=tx).exists:raise AccessDenied
            from .templates import Templates
            for field,kind in (('art_template_id','arts'),('message_template_id','messages')):
                if getattr(data,field):Templates(self.op).get(uid,tid,kind,getattr(data,field),tx)
            if data.brand and data.brand.logo_asset:
                media=tenant.collection('media').document(identifier(data.brand.logo_asset)).get(transaction=tx).to_dict()
                if not media or media.get('state','active')!='active':raise ValueError('Logomarca indisponível para este destino.')
            value={**data.model_dump(),'updatedAt':now(),'revision':secrets.token_hex(16),'actor':uid}
            if data.brand and data.brand.logo_asset:
                tx.set(tenant.collection('media').document(data.brand.logo_asset).collection('references').document('destination-'+ref.id),
                       {'tenantId':tid,'kind':'destination_versions','destinationId':ref.id})
            tx.set(ref,value)
            tx.create(ref.collection('versions').document(),{'snapshot':value,'tenantId':tid,'at':now(),'actor':uid})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'destination.saved','resource':ref.id,'at':now()})
            return {'id':ref.id,**value,'capability':capability(data.channel)}
        return save(self.db.transaction())
    def check(self,uid,tid,did,oid,at=None,tx=None,workflow=None):
        tenant=self.tenant(uid,tid,tx=tx)
        destination=self.get(uid,tid,did,tx)
        self.p.require(uid,tid,'offers',tx=tx)
        offer=tenant.collection('offers').document(identifier(oid)).get(transaction=tx).to_dict()
        if not offer:raise AccessDenied
        destination=workflow_settings(destination,workflow)
        niches=[]
        for nid in destination.get('niche_ids',[]):
            n=tenant.collection('niches').document(nid).get(transaction=tx).to_dict()
            if n:niches.append(n)
        date=local_time(at or now(),destination['timezone']).date().isoformat()
        group=tenant.collection('destinations').document(did)
        usage=group.collection('usage').document(date).get(transaction=tx).to_dict() or {}
        lane=group.collection('settings').document('dispatch').get(transaction=tx).to_dict() or {}
        if lane.get('confirmedAt'):usage['lastAt']=lane['confirmedAt']
        result=evaluate(destination,offer,niches,usage,at)
        from .templates import Templates
        result['message_preview']=Templates(self.op).presentation(uid,tid,offer,destination,tx,group=did)['message']
        return result


def install(app,current_session):
    from fastapi import Depends,Query
    def service():return Destinations(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/destinations')
    def page(tid:str,before:str='',status:str=Query('',pattern='^(|active|paused|archived)$'),session=Depends(current_session)):
        return service().page(session['uid'],tid,before=before,status=status)
    @app.get('/api/v1/workspaces/{tid}/destinations/{did}')
    def get(tid:str,did:str,session=Depends(current_session)):
        value=service().get(session['uid'],tid,did);return {'id':did,**value,'capability':capability(value['channel'])}
    @app.post('/api/v1/workspaces/{tid}/destinations')
    def create(tid:str,data:models.Destination,session=Depends(current_session)):return service().save(session['uid'],tid,data)
    @app.put('/api/v1/workspaces/{tid}/destinations/{did}')
    def save(tid:str,did:str,data:models.Destination,session=Depends(current_session)):return service().save(session['uid'],tid,data,did)
    @app.post('/api/v1/workspaces/{tid}/destinations/{did}/check')
    def check(tid:str,did:str,data:models.CompatibilityRequest,session=Depends(current_session)):
        return service().check(session['uid'],tid,did,data.offer_id)
    @app.get('/api/v1/workspaces/{tid}/destinations/{did}/history')
    def history(tid:str,did:str,before:str='',session=Depends(current_session)):
        service().get(session['uid'],tid,did)
        col=service().tenant(session['uid'],tid).collection('destinations').document(did).collection('versions')
        query=col.order_by('at',direction='DESCENDING').order_by('__name__')
        if before:
            if not re.fullmatch('[a-zA-Z0-9]{20,32}',before):raise AccessDenied
            cursor=col.document(before).get()
            if not cursor.exists:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}
    @app.get('/api/v1/workspaces/{tid}/niches')
    def niches(tid:str,before:str='',session=Depends(current_session)):return service().page(session['uid'],tid,'niches',before)
    @app.post('/api/v1/workspaces/{tid}/niches')
    def create_niche(tid:str,data:models.Niche,session=Depends(current_session)):return service().niche(session['uid'],tid,data)
    @app.put('/api/v1/workspaces/{tid}/niches/{nid}')
    def edit_niche(tid:str,nid:str,data:models.Niche,session=Depends(current_session)):return service().niche(session['uid'],tid,data,nid)
