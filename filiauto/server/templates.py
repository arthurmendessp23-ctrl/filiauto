"""Tenant-owned, versioned art/message templates and explicit offer application."""
from decimal import Decimal
import re
import secrets
from google.cloud import firestore
from . import models
from .operations import identifier
from .repository import AccessDenied,now,key
from .presentation import normalized


VARIABLES={'nome','descricao','preco','preco_original','preco_anterior','desconto','cupom','link','marca','chamada','nicho'}


def reais(cents):return f'R$ {Decimal(cents)/100:,.2f}'.replace(',','_').replace('.',',').replace('_','.')


def render_message(body,offer):
    from .message_preferences import current_body
    conditions=offer.get('conditions') or {}
    prior=conditions.get('previous_price_cents') if conditions.get('confirmed') else None
    coupon=conditions.get('coupon_code','') if conditions.get('confirmed') else ''
    discount=offer.get('discount_percent') if offer.get('source')=='shopee' else None
    if prior and prior>offer['price_cents']:
        discount=(Decimal(prior-offer['price_cents'])*100/Decimal(prior)).quantize(Decimal('0.01'))
    price=reais(offer['price_cents'])
    if (offer.get('maximum_price_cents') or 0)>offer['price_cents']:price='a partir de '+price
    previous=reais(prior) if prior and prior>offer['price_cents'] else ''
    values={'nome':offer['name'],'descricao':offer.get('description'),'preco':price,
        'preco_anterior':previous,'preco_original':previous,'desconto':str(discount).replace('.',',')+'%' if discount and discount>0 else '',
        'cupom':coupon,'link':offer.get('url',''),'marca':offer.get('brand',''),
        'chamada':offer.get('headline') or 'Olha esse achado da Shopee!','nicho':offer.get('niche','')}
    result=[]
    for line in current_body(body).splitlines():
        variables=re.findall(r'\{([a-z_]+)\}',line)
        # Omit the whole optional line: never leave a false "De ... por ..." label.
        if any(not values.get(v) for v in variables):continue
        result.append(re.sub(r'\{([a-z_]+)\}',lambda m:values.get(m[1],''),line))
    text=re.sub(r'\n{3,}','\n\n','\n'.join(result)).strip()
    if values['preco'] not in text:text+='\n\n'+values['preco']
    if values['link'] and values['link'] not in text:text+='\n\n'+values['link']
    if len(text)>3000:raise ValueError('O modelo expandido excede 3.000 caracteres. Encurte o texto sem remover o link de afiliado.')
    return text.strip()


class Templates:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db
    def tenant(self,uid,tid,kind,write=False,tx=None):
        if kind not in {'arts','messages'}:raise AccessDenied
        self.p.require(uid,tid,'templates',write=write,tx=tx)
        if kind=='messages' and write:self.p.require(uid,tid,'custom_messages',write=True,tx=tx)
        self.p.require(uid,tid,'arts' if kind=='arts' else 'offers',write=write,tx=tx)
        return self.db.collection('tenants').document(tid)
    def collection(self,uid,tid,kind,write=False,tx=None):return self.tenant(uid,tid,kind,write,tx).collection('artTemplates' if kind=='arts' else 'messageTemplates')
    def get(self,uid,tid,kind,rid,tx=None,allow_archived=False):
        data=self.collection(uid,tid,kind,tx=tx).document(identifier(rid)).get(transaction=tx).to_dict()
        if not data:raise AccessDenied
        if data.get('archived') and not allow_archived:raise ValueError('Este modelo foi arquivado. Escolha um modelo disponível.')
        return data
    def page(self,uid,tid,kind,before='',archived=False):
        col=self.collection(uid,tid,kind);query=col.where(filter=firestore.FieldFilter('archived','==',archived)).order_by('name').order_by('__name__')
        if before:
            cursor=col.document(identifier(before)).get()
            if not cursor.exists or cursor.to_dict().get('archived')!=archived:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}
    def save(self,uid,tid,kind,data,rid=None,expected_version=None):
        col=self.collection(uid,tid,kind,True);tenant=self.db.collection('tenants').document(tid)
        ref=col.document(identifier(rid) if rid else secrets.token_hex(16))
        if kind=='messages':
            from .message_preferences import validate_body
            validate_body(data.body)
            # Literal numbers remain explicitly customer-authored copy, never AI claims.
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,kind,True,tx)
            previous=ref.get(transaction=tx).to_dict()
            count=col.count().get(transaction=tx)[0][0].value
            if previous and expected_version is not None and previous['version']!=expected_version:raise ValueError('O modelo mudou. Reabra a versão atual antes de salvar.')
            if not previous and count>=self.p.features(tid,tx)['limits'].get('templates',100):raise ValueError('Limite de modelos atingido.')
            if kind=='arts' and data.identity and data.identity.logo_asset:
                meta=tenant.collection('media').document(identifier(data.identity.logo_asset)).get(transaction=tx).to_dict()
                if not meta or meta.get('state','active')!='active':raise ValueError('Logomarca indisponível.')
            version=(previous or {}).get('version',0)+1
            value={**data.model_dump(),'version':version,'updatedAt':now(),'actor':uid}
            tx.set(ref,value)
            tx.create(ref.collection('versions').document(str(version)),{'snapshot':value,'tenantId':tid,'actor':uid,'at':now()})
            if kind=='arts' and data.identity and data.identity.logo_asset:
                tx.set(tenant.collection('media').document(data.identity.logo_asset).collection('references').document('template-'+ref.id),{'tenantId':tid,'kind':'template_versions','templateId':ref.id})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'template.saved.'+kind,'resource':ref.id,'at':now()})
            return {'id':ref.id,**value}
        return save(self.db.transaction())
    def history(self,uid,tid,kind,rid,before=0):
        self.get(uid,tid,kind,rid,allow_archived=True)
        col=self.collection(uid,tid,kind).document(rid).collection('versions')
        query=col.order_by('snapshot.version',direction='DESCENDING')
        if before:query=query.where(filter=firestore.FieldFilter('snapshot.version','<',before))
        rows=list(query.limit(21).stream())
        return {'items':[{'version':r.to_dict()['snapshot']['version'],**r.to_dict()} for r in rows[:20]],
            'next_version':rows[19].to_dict()['snapshot']['version'] if len(rows)>20 else None}
    def restore(self,uid,tid,kind,rid,version):
        current=self.get(uid,tid,kind,rid,allow_archived=True)
        value=self.collection(uid,tid,kind,True).document(rid).collection('versions').document(str(version)).get().to_dict()
        if not value:raise AccessDenied
        model=models.ArtTemplate if kind=='arts' else models.MessageTemplate
        fields={k:v for k,v in value['snapshot'].items() if k in model.model_fields}
        return self.save(uid,tid,kind,model(**fields),rid,current['version'])
    def niche_defaults(self,uid,tid,niche,tx=None):
        tenant=self.db.collection('tenants').document(tid)
        link=tenant.collection('nicheNames').document(key(normalized(niche))).get(transaction=tx).to_dict() or {}
        if not link:return {}
        value=tenant.collection('niches').document(link['id']).get(transaction=tx).to_dict() or {}
        return value if value.get('active') else {}
    def presentation(self,uid,tid,offer,destination,tx=None,*,group='',message_name=None,styled_copy=None):
        snapshot={**offer};defaults=self.niche_defaults(uid,tid,offer.get('niche',''),tx)
        aid=destination.get('art_template_id') or (defaults.get('art_template_id') if not offer.get('art_template_id') else None)
        mid=destination.get('message_template_id') or (defaults.get('message_template_id') if not offer.get('message_template_id') else None)
        if aid:
            template=self.get(uid,tid,'arts',aid,tx)
            snapshot.update({'art_config':template['config'],'art_template_id':aid,'art_template_version':template['version']})
            if template.get('identity'):snapshot.update(template['identity'])
            if template.get('headline'):snapshot['headline']=template['headline']
        elif destination.get('art_template','vitrine_moderna')!='vitrine_moderna':snapshot['art_config']=models.ArtConfig(family=destination['art_template']).model_dump()
        if destination.get('brand'):snapshot.update(destination['brand'])
        body=destination['message_template']
        if not self.p.features(tid,tx)['features'].get('custom_messages',True):body=models.Destination(name='Padrão').message_template;mid=None
        if mid:
            template=self.get(uid,tid,'messages',mid,tx)
            body=template['body'];snapshot['message_template_id']=mid;snapshot['message_template_version']=template['version']
        # Destination's basic variables are a subset of the full message library.
        standard = models.Destination(name='Padrão').message_template
        from .message_preferences import MessagePreferences
        snapshot['message'], display_name, ai_applied=MessagePreferences(self.p).format(tid,snapshot,tx,group=group,
            legacy_body=body if mid or body!=standard else None,message_name=message_name,styled_copy=styled_copy)
        if display_name!=snapshot['name']:snapshot['messageProductName']=display_name
        if ai_applied:snapshot['aiCopyApplied']=True
        return snapshot
    def apply(self,uid,tid,oid,aid=None,mid=None,use_niche=False):
        offer=self.op.draft(uid,tid,oid,write=True)
        if use_niche:
            defaults=self.niche_defaults(uid,tid,offer.get('niche',''))
            aid=aid or defaults.get('art_template_id');mid=mid or defaults.get('message_template_id')
        if not aid and not mid:raise ValueError('Escolha um modelo ou configure padrões para o nicho.')
        data={k:v for k,v in offer.items() if k in models.Draft.model_fields};revisions={}
        if aid:
            template=self.get(uid,tid,'arts',aid);revisions['arts']=(aid,template['version'])
            data.update({'art_config':template['config'],'art_template_id':aid})
            if template.get('identity'):data.update(template['identity'])
            if template.get('headline'):data['headline']=template['headline']
        if mid:
            self.p.require(uid,tid,'custom_messages',write=True)
            template=self.get(uid,tid,'messages',mid);revisions['messages']=(mid,template['version'])
            data.update({'message':render_message(template['body'],data),'message_template_id':mid})
        def guard(tx):
            if mid:self.p.require(uid,tid,'custom_messages',write=True,tx=tx)
            for kind,(rid,version) in revisions.items():
                if self.get(uid,tid,kind,rid,tx)['version']!=version:raise ValueError('O modelo mudou. Aplique novamente a versão atual.')
        return self.op.save_draft(uid,tid,models.Draft(**data),oid,expected_revision=offer['updatedAt'],guard=guard)


def install(app,current_session):
    from fastapi import Depends,Query
    def service():return Templates(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/templates/{kind}')
    def page(tid:str,kind:str,before:str='',archived:bool=False,session=Depends(current_session)):return service().page(session['uid'],tid,kind,before,archived)
    @app.post('/api/v1/workspaces/{tid}/templates/arts')
    def create_art(tid:str,data:models.ArtTemplate,session=Depends(current_session)):return service().save(session['uid'],tid,'arts',data)
    @app.post('/api/v1/workspaces/{tid}/templates/arts/preview')
    def preview(tid:str,data:models.TemplatePreview,session=Depends(current_session)):
        uid=session['uid'];s=service();s.tenant(uid,tid,'arts',True)
        presentation={'art_config':data.template.config.model_dump()}
        if data.template.identity:presentation.update(data.template.identity.model_dump())
        if data.template.headline:presentation['headline']=data.template.headline
        def guard(tx):s.tenant(uid,tid,'arts',True,tx)
        jid=s.op.queue_art(uid,tid,identifier(data.offer_id),models.ArtRequest(format=data.format,remove_background=data.remove_background),presentation=presentation,guard=guard)
        return {'id':jid}
    @app.post('/api/v1/workspaces/{tid}/templates/messages')
    def create_message(tid:str,data:models.MessageTemplate,session=Depends(current_session)):return service().save(session['uid'],tid,'messages',data)
    @app.post('/api/v1/workspaces/{tid}/templates/messages/preview')
    def preview_message(tid:str,data:models.MessageTemplatePreview,session=Depends(current_session)):
        s=service();s.tenant(session['uid'],tid,'messages')
        if set(re.findall(r'\{([^{}]*)\}',data.template.body))-VARIABLES:raise ValueError('Revise as variáveis do modelo.')
        return {'message':render_message(data.template.body,s.op.draft(session['uid'],tid,data.offer_id))}
    @app.put('/api/v1/workspaces/{tid}/templates/arts/{rid}')
    def save_art(tid:str,rid:str,data:models.ArtTemplate,version:int|None=Query(None,ge=1),session=Depends(current_session)):return service().save(session['uid'],tid,'arts',data,rid,version)
    @app.put('/api/v1/workspaces/{tid}/templates/messages/{rid}')
    def save_message(tid:str,rid:str,data:models.MessageTemplate,version:int|None=Query(None,ge=1),session=Depends(current_session)):return service().save(session['uid'],tid,'messages',data,rid,version)
    @app.get('/api/v1/workspaces/{tid}/templates/{kind}/{rid}/history')
    def history(tid:str,kind:str,rid:str,before:int=Query(0,ge=0),session=Depends(current_session)):return service().history(session['uid'],tid,kind,rid,before)
    @app.post('/api/v1/workspaces/{tid}/templates/{kind}/{rid}/restore/{version}')
    def restore(tid:str,kind:str,rid:str,version:int,session=Depends(current_session)):
        if version<1:raise AccessDenied
        return service().restore(session['uid'],tid,kind,rid,version)
    @app.post('/api/v1/workspaces/{tid}/offers/{oid}/templates')
    def apply(tid:str,oid:str,data:models.ApplyOfferTemplates,session=Depends(current_session)):
        return service().apply(session['uid'],tid,oid,data.art_template_id,data.message_template_id,data.use_niche_defaults)
