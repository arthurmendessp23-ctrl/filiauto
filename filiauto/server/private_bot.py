"""Private link/menu workflow on a signed, explicitly simulated adapter.

Cloud credentials may be configured for future contract testing, but no remote
connection, webhook subscription or real send is attempted. Unauthorized senders
receive no reply, including when the same webhook is replayed.
"""
from datetime import timedelta
import hashlib
import hmac
import json
import re
import secrets
from google.cloud import firestore
from . import models
from .operations import identifier,promotional_message
from .repository import now,key,AccessDenied


def phone(value):
    result=re.sub(r'[ ()\-.]','',value)
    if not result.startswith('+') and result.startswith('55'):result='+'+result
    if not re.fullmatch(r'\+[1-9][0-9]{7,14}',result):raise ValueError('Informe o número com código do país, por exemplo +55 DDD número.')
    return result


MENU='Envie um link de afiliado e escolha: 1 — Criar oferta. 2 — Criar arte. Você também pode escolher antes de enviar o link.'


class PrivateBot:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db
    def settings(self,uid,tid,tx=None):
        tenant=self.tenant(uid,tid,owner=True,tx=tx)
        return self.read_settings(tenant,tx)
    def read_settings(self,tenant,tx=None):
        value=tenant.collection('settings').document('privateBot').get(transaction=tx).to_dict() or {}
        return {**models.PrivateBotSettings().model_dump(exclude={'expected_revision'}),**value,'revision':value.get('revision',0)}
    def save_settings(self,uid,tid,data):
        tenant=self.tenant(uid,tid,True,True)
        from .templates import Templates
        templates=Templates(self.op)
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,True,tx)
            current=self.read_settings(tenant,tx)
            if current['revision']!=data.expected_revision:raise ValueError('As preferências mudaram. Atualize antes de salvar novamente.')
            for kind,rid in [('arts',data.art_template_id),('messages',data.message_template_id)]:
                if kind=='messages' and rid!=current.get('message_template_id') and rid:
                    self.p.require(uid,tid,'custom_messages',owner=True,write=True,tx=tx)
                if rid:templates.get(uid,tid,kind,rid,tx)
            value={**data.model_dump(exclude={'expected_revision'}),'revision':current['revision']+1}
            tx.set(tenant.collection('settings').document('privateBot'),value)
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'private.settings.saved','resource':'privateBot','at':firestore.SERVER_TIMESTAMP})
            return value
        return save(self.db.transaction())
    def tenant(self,uid,tid,write=False,owner=False,tx=None,feature='private_bot'):
        self.p.require(uid,tid,feature,write=write,owner=owner,tx=tx)
        return self.db.collection('tenants').document(tid)
    def connection(self,uid,tid,cid,tx=None):
        value=self.tenant(uid,tid,tx=tx,feature='integrations').collection('channelConnections').document(identifier(cid)).get(transaction=tx).to_dict()
        if not value:raise AccessDenied
        return value
    def public(self,cid,value):
        if value['provider']=='whatsapp_web':
            from .web_whatsapp import WebWhatsApp
            return WebWhatsApp(self.op).view(value['tenantId'],cid,value)
        return {'id':cid,**{k:value.get(k) for k in ('name','provider','status','updatedAt','revision','number','verifiedAt')},
                'capabilities':{'simulated_private':value['provider']=='simulation' and value['status']=='connected_simulation',
                'real_private':False,'conventional_groups':False},
                'diagnostic':'Simulador local: eventos assinados e respostas registradas, sem envio.' if value['provider']=='simulation' else
                ('Número conferido na API Meta. Recebimento e envio ainda não ativados.' if value['status']=='api_verified' else 'Configure o acesso Cloud API e teste a consulta do número. Envio desativado.')}
    def connections(self,uid,tid):
        return [self.public(s.id,s.to_dict()) for s in self.tenant(uid,tid,owner=True,feature='integrations').collection('channelConnections').order_by('name').limit(20).stream()]
    def save_connection(self,uid,tid,data,cid=None):
        if data.provider=='whatsapp_web':raise ValueError('Use Conectar WhatsApp para iniciar a vinculação por QR.')
        tenant=self.tenant(uid,tid,True,True,feature='integrations')
        if data.provider=='whatsapp_cloud' and (not data.test_credentials or not data.access_token or not data.app_secret or not data.phone_number_id):
            raise ValueError('A configuração Cloud exige credenciais de teste autorizadas e identificação do número. Nenhuma conexão real será feita.')
        editing=cid is not None
        cid=identifier(cid) if editing else secrets.token_hex(16)
        cipher=self.p.vault.encrypt(tid+':channel:'+cid,json.dumps({'signing_secret':secrets.token_urlsafe(48),
            'access_token':data.access_token,'app_secret':data.app_secret,'phone_number_id':data.phone_number_id}))
        @firestore.transactional
        def create(tx):
            self.tenant(uid,tid,True,True,tx,feature='integrations')
            previous=tenant.collection('channelConnections').document(cid).get(transaction=tx).to_dict()
            if previous and previous['provider']=='whatsapp_web':raise ValueError('Gerencie esta conexão em WhatsApp Web. A API oficial usa uma conexão independente.')
            if editing and (not previous or previous['revision']!=data.expected_revision):raise ValueError('A conexão mudou. Atualize a página antes de substituir as credenciais.')
            if not editing and data.expected_revision:raise ValueError('Escolha a conexão que deseja atualizar.')
            count=tenant.collection('channelConnections').count().get(transaction=tx)[0][0].value
            if not editing and count>=min(20,self.p.features(tid,tx)['limits'].get('channel_connections',5)):raise ValueError('Limite de conexões atingido. Atualize uma conexão existente ou confira seu plano.')
            value={'name':data.name,'provider':data.provider,'status':'connected_simulation' if data.provider=='simulation' else 'awaiting_validation',
                'encrypted':cipher,'actor':uid,'updatedAt':now(),'revision':secrets.token_hex(16)}
            tx.set(tenant.collection('channelConnections').document(cid),value)
            tx.set(self.db.collection('channelRoutes').document(cid),{'tenantId':tid,'actor':uid})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'channel.configured.sandbox','resource':cid,'at':now()})
            return value
        return self.public(cid,create(self.db.transaction()))
    def connect(self,uid,tid,cid,enabled):
        tenant=self.tenant(uid,tid,True,True,feature='integrations')
        existing=self.connection(uid,tid,cid)
        if existing['provider']=='whatsapp_web':
            from .web_whatsapp import WebWhatsApp,Change
            if enabled:raise ValueError('Use Reconectar na integração WhatsApp.')
            return WebWhatsApp(self.op).change(uid,tid,cid,Change(action='disconnect',expected_revision=existing['revision']))
        @firestore.transactional
        def update(tx):
            self.tenant(uid,tid,True,True,tx,feature='integrations')
            value=self.connection(uid,tid,cid,tx)
            status=('connected_simulation' if value['provider']=='simulation' else 'awaiting_validation') if enabled else 'disconnected'
            tx.update(tenant.collection('channelConnections').document(cid),{'status':status,'revision':secrets.token_hex(16),'updatedAt':now()})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'channel.reconnected.sandbox' if enabled else 'channel.disconnected','resource':cid,'at':firestore.SERVER_TIMESTAMP})
        update(self.db.transaction());return self.public(cid,self.connection(uid,tid,cid))
    def whitelist(self,uid,tid):
        tenant=self.tenant(uid,tid,owner=True)
        values=[]
        for row in tenant.collection('privateWhitelist').where(filter=firestore.FieldFilter('active','==',True)).order_by('name').limit(100).stream():
            value=row.to_dict()
            values.append({'id':row.id,'name':value['name'],'phone':self.p.vault.decrypt(tid+':phone:'+row.id,value['encrypted_phone']),
                'arts':value['arts'],'messages':value['messages']})
        return values
    def contact(self,uid,tid,data):
        tenant=self.tenant(uid,tid,True,True);normalized=phone(data.phone);pid=key(normalized)[:32]
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,True,True,tx)
            previous=tenant.collection('privateWhitelist').document(pid).get(transaction=tx).to_dict()
            count=tenant.collection('privateWhitelist').where(filter=firestore.FieldFilter('active','==',True)).count().get(transaction=tx)[0][0].value
            if (not previous or not previous.get('active')) and count>=min(100,self.p.features(tid,tx)['limits'].get('private_contacts',100)):raise ValueError('Limite de remetentes autorizados atingido.')
            tx.set(tenant.collection('privateWhitelist').document(pid),{'name':data.name,'encrypted_phone':self.p.vault.encrypt(tid+':phone:'+pid,normalized),
                'arts':data.arts,'messages':data.messages,'active':True,'revision':secrets.token_hex(16),'updatedAt':now()})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'private.whitelist.saved','resource':pid,'at':now()})
        save(self.db.transaction());return {'id':pid}
    def remove_contact(self,uid,tid,pid):
        tenant=self.tenant(uid,tid,True,True)
        @firestore.transactional
        def remove(tx):
            self.tenant(uid,tid,True,True,tx)
            ref=tenant.collection('privateWhitelist').document(identifier(pid))
            if not ref.get(transaction=tx).exists:raise AccessDenied
            tx.update(ref,{'active':False,'revision':secrets.token_hex(16),'updatedAt':now()})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'private.whitelist.removed','resource':pid,'at':now()})
        remove(self.db.transaction())
    def authorized(self,uid,tid,cid,pid,tx=None):
        tenant=self.tenant(uid,tid,True,tx=tx)
        conn=self.connection(uid,tid,cid,tx)
        contact=tenant.collection('privateWhitelist').document(pid).get(transaction=tx).to_dict() or {}
        if not self.read_settings(tenant,tx)['enabled']:raise AccessDenied
        if conn['provider']!='simulation' or conn['status']!='connected_simulation' or not contact.get('active'):raise AccessDenied
        return conn,contact
    def receive(self,cid,body,signature):
        # Route binds tenant and actor before parsing. No client-provided tenant is accepted.
        route=self.db.collection('channelRoutes').document(identifier(cid)).get().to_dict()
        if not route:raise AccessDenied
        uid,tid=route['actor'],route['tenantId']
        conn=self.connection(uid,tid,cid)
        if conn['provider']!='simulation' or conn['status']!='connected_simulation':raise AccessDenied
        credentials=json.loads(self.p.vault.decrypt(tid+':channel:'+cid,conn['encrypted']))
        expected='sha256='+hmac.new(credentials['signing_secret'].encode(),body,hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,signature or ''):raise AccessDenied
        self.p.actor_active(uid)
        try:data=models.SimulatedInbound.model_validate_json(body);normalized=phone(data.sender)
        except ValueError:raise ValueError('Evento de teste inválido.')
        pid=key(normalized)[:32]
        tenant=self.tenant(uid,tid,True)
        event=tenant.collection('privateInbound').document(key(cid+':'+data.event_id)[:32])
        conversation=tenant.collection('privateConversations').document(key(cid+':'+pid)[:32])
        @firestore.transactional
        def consume(tx):
            try:current,contact=self.authorized(uid,tid,cid,pid,tx)
            except AccessDenied:return # No reply or conversation for unauthorized numbers.
            if current['revision']!=conn['revision']:raise AccessDenied
            preferences=self.read_settings(tenant,tx)
            seen=event.get(transaction=tx).exists
            existing_job=self.db.collection('privateJobs').document(event.id).get(transaction=tx).exists
            state=conversation.get(transaction=tx).to_dict() or {}
            usage=tenant.collection('usage').document('private-'+now().strftime('%Y-%m-%d'))
            daily=usage.get(transaction=tx).to_dict() or {}
            if seen or existing_job:return
            if state.get('expiresAt',now())<=now() or state.get('contactRevision')!=contact['revision']:state={}
            if daily.get('events',0)>=self.p.features(tid,tx)['limits'].get('private_events_day',1000):return
            replies=state.get('replies',[])[-9:]
            text=data.text.strip();mode=state.get('mode');link=state.get('link')
            busy=state.get('busyJob')
            if busy:
                task=self.db.collection('privateJobs').document(busy).get(transaction=tx).to_dict() or {}
                busy=busy if task.get('state') in {'pending','running','waiting_art'} else None
            if text in {'1','2'}:mode='message' if text=='1' else 'art'
            elif text.startswith('https://'):
                try:
                    from .short_links import validate
                    validate(text);link=text
                except ValueError:link=None
            if mode=='art' and not contact['arts']:mode=None
            if mode=='message' and not contact['messages']:mode=None
            reply=None;job=None
            if busy:reply='Seu pedido anterior está em processamento. Aguarde antes de iniciar outro.'
            elif mode and link:
                if daily.get('requests',0)>=self.p.features(tid,tx)['limits'].get('private_requests_day',100):reply='O limite de solicitações do dia foi atingido. Tente novamente depois.'
                else:
                    jid=event.id
                    job={'tenantId':tid,'actor':uid,'connectionId':cid,'connectionRevision':current['revision'],'contactId':pid,
                        'contactRevision':contact['revision'],'conversationId':conversation.id,'link':link,'mode':mode,
                        'state':'pending','createdAt':now(),'expiresAt':now()+timedelta(minutes=20),'attempts':0,
                        'fence':secrets.token_hex(16),'simulated':True,'real_delivery':False,
                        'preferences':{k:preferences[k] for k in ('art_template_id','message_template_id','format')}}
                    busy=jid;mode=None;link=None;reply='Pedido recebido no simulador. Nenhuma mensagem será enviada de verdade.'
            elif mode:reply='Envie o link da Shopee para '+('gerar sua arte.' if mode=='art' else 'gerar sua mensagem.')
            else:reply=(preferences['greeting']+'\n\n' if preferences['greeting'] else '')+MENU
            if reply:replies.append({'at':now(),'text':reply,'simulated':True})
            tx.create(event,{'connectionId':cid,'contactId':pid,'at':now(),'expiresAt':now()+timedelta(days=2)})
            if job:
                tx.create(self.db.collection('privateJobs').document(event.id),job)
            tx.set(usage,{'requests':daily.get('requests',0)+int(job is not None),'events':daily.get('events',0)+1})
            tx.set(conversation,{'connectionId':cid,'contactId':pid,'mode':mode,'link':link,'busyJob':busy,
                'contactRevision':contact['revision'],'replies':replies[-10:],'updatedAt':now(),'expiresAt':now()+timedelta(minutes=20)})
        consume(self.db.transaction())
        return {'status':'accepted','simulated':True,'real_delivery':False}
    def simulate(self,uid,tid,cid,data):
        self.tenant(uid,tid,True,True)
        conn=self.connection(uid,tid,cid)
        if conn['provider']!='simulation':raise ValueError('Use uma conexão Simulador local. Nenhuma mensagem Cloud real será enviada.')
        credentials=json.loads(self.p.vault.decrypt(tid+':channel:'+cid,conn['encrypted']))
        body=data.model_dump_json().encode()
        signature='sha256='+hmac.new(credentials['signing_secret'].encode(),body,hashlib.sha256).hexdigest()
        return self.receive(cid,body,signature)
    def job(self,uid,tid,jid,tx=None):
        self.tenant(uid,tid,tx=tx)
        job=self.db.collection('privateJobs').document(identifier(jid)).get(transaction=tx).to_dict()
        if not job or job['tenantId']!=tid:raise AccessDenied
        return job
    def guard(self,job,tx=None):
        current,contact=self.authorized(job['actor'],job['tenantId'],job['connectionId'],job['contactId'],tx)
        if current['revision']!=job['connectionRevision'] or contact['revision']!=job['contactRevision'] or job['expiresAt']<=now():raise AccessDenied
        if not contact['arts' if job['mode']=='art' else 'messages']:raise AccessDenied
    def tick(self,tid=None,uid=None):
        if tid:self.tenant(uid,tid,owner=True)
        def scoped(query):
            if tid:return query.where(filter=firestore.FieldFilter('tenantId','==',tid)).where(filter=firestore.FieldFilter('actor','==',uid))
            return query
        rows=[]
        for state in ('pending','waiting_art'):
            rows=scoped(self.db.collection('privateJobs').where(filter=firestore.FieldFilter('state','==',state))).order_by('createdAt').limit(1).get()
            if rows:break
        if not rows:
            rows=scoped(self.db.collection('privateJobs').where(filter=firestore.FieldFilter('state','==','running')).where(filter=firestore.FieldFilter('leaseUntil','<=',now()))).limit(1).get()
        if not rows:return False
        ref=rows[0].reference;fence=secrets.token_hex(16)
        @firestore.transactional
        def claim(tx):
            data=ref.get(transaction=tx).to_dict() or {}
            if data.get('state') not in {'pending','waiting_art','running'} or (data['state']=='running' and data.get('leaseUntil',now())>now()):return None
            self.guard(data,tx)
            if data.get('attempts',0)>=3 and not data.get('artJobId'):raise ValueError('Tentativas esgotadas.')
            tx.update(ref,{'state':'running','fence':fence,'leaseUntil':now()+timedelta(minutes=3),'attempts':data.get('attempts',0)+int(data['state']!='waiting_art')})
            return data
        job=None
        try:
            self.p.actor_active(rows[0].to_dict()['actor'])
            job=claim(self.db.transaction())
            if not job:return False
            uid,tid=job['actor'],job['tenantId']
            template_versions={}
            def still_valid(tx):
                current=ref.get(transaction=tx).to_dict() or {}
                self.guard(job,tx)
                if current.get('fence')!=fence or current.get('state')!='running':raise AccessDenied
                from .templates import Templates
                for kind,(rid,version) in template_versions.items():
                    if Templates(self.op).get(uid,tid,kind,rid,tx)['version']!=version:raise ValueError('O modelo mudou durante o atendimento. Inicie outro pedido.')
            oid=job.get('offerId')
            if not oid:
                fresh=self.op.lookup(uid,tid,job['link'])
                fields={k:v for k,v in fresh.items() if k in models.Draft.model_fields}
                fields['message']=''
                brand=self.db.collection('tenants').document(tid).collection('settings').document('brand').get().to_dict() or {}
                fields.update({k:v for k,v in brand.items() if k in models.Brand.model_fields})
                from .templates import Templates,render_message
                templates=Templates(self.op)
                preferences=job.get('preferences',{})
                for kind,rid in [('arts',preferences.get('art_template_id')),('messages',preferences.get('message_template_id'))]:
                    if not rid or (kind=='arts' and job['mode']!='art'):continue
                    if kind=='messages' and not self.p.features(tid)['features'].get('custom_messages',False):continue
                    template=templates.get(uid,tid,kind,rid)
                    template_versions[kind]=(rid,template['version'])
                    if kind=='arts':
                        fields.update({'art_config':template['config'],'art_template_id':rid})
                        if template.get('identity'):fields.update(template['identity'])
                        if template.get('headline'):fields['headline']=template['headline']
                    else:fields.update({'message_template_id':rid,'message':render_message(template['body'],fields)})
                fields['import_key']='private:'+ref.id
                offer=self.op.save_draft(uid,tid,models.Draft(**fields),guard=still_valid)
                oid=offer['id']
            else:offer=self.op.draft(uid,tid,oid)
            media=None;art_job_id=job.get('artJobId')
            if job['mode']=='art':
                if not art_job_id:art_job_id=self.op.queue_art(uid,tid,oid,models.ArtRequest(format=job.get('preferences',{}).get('format','story')),guard=still_valid)
                art_job=self.db.collection('jobs').document(identifier(art_job_id)).get().to_dict() or {}
                if art_job.get('tenantId')!=tid or art_job.get('actor')!=uid:raise AccessDenied
                if art_job.get('state') in {'failed','cancelled'}:raise ValueError('Não foi possível gerar a arte.')
                if art_job.get('state')!='completed':
                    @firestore.transactional
                    def wait(tx):
                        still_valid(tx)
                        tx.update(ref,{'state':'waiting_art','offerId':oid,'artJobId':art_job_id})
                    wait(self.db.transaction());return True
                media=art_job['mediaId']
            self.p.actor_active(uid)
            @firestore.transactional
            def finish(tx):
                still_valid(tx)
                tenant=self.db.collection('tenants').document(tid)
                conversation=tenant.collection('privateConversations').document(job['conversationId'])
                state=conversation.get(transaction=tx).to_dict() or {}
                if state.get('busyJob')!=ref.id:raise AccessDenied
                current_offer=tenant.collection('offers').document(oid).get(transaction=tx).to_dict() or {}
                if current_offer.get('updatedAt')!=offer.get('updatedAt') or current_offer.get('commercial',{}).get('review_required'):raise ValueError('Oferta alterada durante o atendimento.')
                if media:
                    metadata=tenant.collection('media').document(media).get(transaction=tx).to_dict() or {}
                    if metadata.get('state')!='active':raise ValueError('Arte indisponível.')
                text=('Sua arte está pronta no simulador.\n\n'+offer.get('url','')).strip() if media else offer.get('message') or promotional_message(offer)
                replies=(state.get('replies',[])+[{'at':now(),'text':text,'mediaId':media,'offerId':oid,'simulated':True}])[-10:]
                tx.update(conversation,{'replies':replies,'busyJob':None,'updatedAt':now()})
                tx.update(ref,{'state':'completed','completedAt':now(),'offerId':oid,'artJobId':art_job_id,'mediaId':media,'real_delivery':False})
                if media:tx.set(tenant.collection('media').document(media).collection('references').document('private-'+ref.id),{'tenantId':tid,'kind':'private_request','jobId':ref.id})
            finish(self.db.transaction())
        except (ValueError,AccessDenied,OSError):
            can_reply=True
            try:self.p.actor_active(rows[0].to_dict()['actor'])
            except AccessDenied:can_reply=False
            @firestore.transactional
            def fail(tx):
                current=ref.get(transaction=tx).to_dict() or {}
                if current.get('state') not in {'pending','waiting_art','running'}:return
                if job and current.get('fence')!=fence:return
                conversation=None;state={}
                try:
                    connection,contact=self.authorized(current['actor'],current['tenantId'],current['connectionId'],current['contactId'],tx)
                    if can_reply and connection['revision']==current['connectionRevision'] and contact['revision']==current['contactRevision']:
                        conversation=self.db.collection('tenants').document(current['tenantId']).collection('privateConversations').document(current['conversationId'])
                        state=conversation.get(transaction=tx).to_dict() or {}
                except AccessDenied:pass
                tx.update(ref,{'state':'failed','error':'Solicitação expirada, acesso revogado ou consulta/arte indisponível. Nenhum envio real.'})
                if conversation and state.get('busyJob')==ref.id:
                    replies=(state.get('replies',[])+[{'at':now(),'text':'Não foi possível concluir. Confira o link e a integração e tente novamente. Nenhum envio real.','simulated':True}])[-10:]
                    tx.update(conversation,{'busyJob':None,'replies':replies,'updatedAt':now()})
            fail(self.db.transaction())
        return True
    def conversations(self,uid,tid,cid,before=''):
        tenant=self.tenant(uid,tid,owner=True);self.connection(uid,tid,cid)
        query=tenant.collection('privateConversations').where(filter=firestore.FieldFilter('connectionId','==',cid)).order_by('updatedAt',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=tenant.collection('privateConversations').document(identifier(before)).get()
            if not cursor.exists or cursor.to_dict()['connectionId']!=cid:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}
    def history(self,uid,tid,before='',cid=''):
        self.tenant(uid,tid,owner=True)
        query=self.db.collection('privateJobs').where(filter=firestore.FieldFilter('tenantId','==',tid))
        if cid:self.connection(uid,tid,cid);query=query.where(filter=firestore.FieldFilter('connectionId','==',cid))
        query=query.order_by('createdAt',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=self.db.collection('privateJobs').document(identifier(before)).get()
            if not cursor.exists or cursor.to_dict()['tenantId']!=tid or (cid and cursor.to_dict()['connectionId']!=cid):raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}


def install(app,current_session):
    from fastapi import Depends,Request,HTTPException
    def service():return PrivateBot(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/private/settings')
    def settings(tid:str,session=Depends(current_session)):return service().settings(session['uid'],tid)
    @app.put('/api/v1/workspaces/{tid}/private/settings')
    def save_settings(tid:str,data:models.PrivateBotSettings,session=Depends(current_session)):return service().save_settings(session['uid'],tid,data)
    @app.get('/api/v1/workspaces/{tid}/channels')
    def connections(tid:str,session=Depends(current_session)):return service().connections(session['uid'],tid)
    @app.post('/api/v1/workspaces/{tid}/channels')
    def create(tid:str,data:models.ChannelConnection,session=Depends(current_session)):return service().save_connection(session['uid'],tid,data)
    @app.put('/api/v1/workspaces/{tid}/channels/{cid}')
    def update(tid:str,cid:str,data:models.ChannelConnection,session=Depends(current_session)):return service().save_connection(session['uid'],tid,data,cid)
    @app.put('/api/v1/workspaces/{tid}/channels/{cid}/state')
    def connect(tid:str,cid:str,data:models.Enabled,session=Depends(current_session)):return service().connect(session['uid'],tid,cid,data.enabled)
    @app.get('/api/v1/workspaces/{tid}/private/whitelist')
    def contacts(tid:str,session=Depends(current_session)):return service().whitelist(session['uid'],tid)
    @app.put('/api/v1/workspaces/{tid}/private/whitelist')
    def contact(tid:str,data:models.WhitelistContact,session=Depends(current_session)):return service().contact(session['uid'],tid,data)
    @app.delete('/api/v1/workspaces/{tid}/private/whitelist/{pid}')
    def remove(tid:str,pid:str,session=Depends(current_session)):
        service().remove_contact(session['uid'],tid,pid);return {'status':'revoked'}
    @app.post('/api/v1/workspaces/{tid}/channels/{cid}/simulate')
    def simulate(tid:str,cid:str,data:models.SimulatedInbound,session=Depends(current_session)):return service().simulate(session['uid'],tid,cid,data)
    @app.get('/api/v1/workspaces/{tid}/channels/{cid}/conversations')
    def conversations(tid:str,cid:str,before:str='',session=Depends(current_session)):return service().conversations(session['uid'],tid,cid,before)
    @app.get('/api/v1/workspaces/{tid}/private/jobs/{jid}')
    def job(tid:str,jid:str,session=Depends(current_session)):
        service().tenant(session['uid'],tid,owner=True);return service().job(session['uid'],tid,jid)
    @app.get('/api/v1/workspaces/{tid}/private/history')
    def history(tid:str,before:str='',connection_id:str='',session=Depends(current_session)):
        return service().history(session['uid'],tid,before,connection_id)
    @app.post('/api/v1/webhooks/simulation/{cid}')
    async def webhook(cid:str,request:Request):
        try:return service().receive(cid,await request.body(),request.headers.get('x-hub-signature-256',''))
        except AccessDenied:raise HTTPException(401,'Evento não autenticado.')
