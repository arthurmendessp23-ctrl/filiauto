"""Private local WhatsApp lifecycle and explicitly authorized dispatch."""
from datetime import timedelta
import json
import base64
import hashlib
import queue
import re
import secrets
import subprocess
import threading
import time
from google.api_core.exceptions import GoogleAPICallError
from google.cloud import firestore
from fastapi import Depends
from pydantic import Field
from .models import Command
from .local_delivery import DispatchRejected,PhotoDispatchRejected,GROUP_PERMISSION_PROBE_VERSION,POSTING_HOLDS
from .offer_media import PhotoUnavailable, required as photo_required, stored_photo
from .operational_logs import job_event,record
from .repository import AccessDenied,key as document_key,now
from .operations import identifier

REJECTIONS = {
    'disconnected': 'O WhatsApp estava desconectado antes do envio.',
    'lookup_failed': 'O WhatsApp falhou ao consultar o grupo antes de publicar.',
    'no_group': 'O WhatsApp não encontrou o grupo ao preparar o envio.',
    'not_group': 'O WhatsApp retornou um destino que não é um grupo.',
    'different_group': 'O destino retornado pelo WhatsApp diverge do grupo autorizado.',
    **POSTING_HOLDS,
    'invalid_message': 'A mensagem foi recusada antes do envio. Confira o texto da oferta.',
    'invalid_media': 'A fotografia foi recusada antes do envio. Revise a imagem da oferta.',
    'invalid_request': 'A solicitação de envio foi recusada pelo serviço local.',
}
PAIRING_TTL = timedelta(minutes=3)
PAIRING_FIELDS = ('pairingEncrypted','pairingUntil','pairingStartedAt')
RECOVERY_DELAYS = (5, 20)

def observed_status(connection):
    status=connection.get('status','disconnected')
    observed=connection.get('observedAt')
    if status in {'connected','connecting','syncing','qr','reconnecting'} and (
            not observed or now()-observed>=timedelta(seconds=40)):
        return 'waiting_worker'
    return status

def connection_runtime(platform,tid,cid,connection):
    if not connection.get('runtimeEncrypted'):return {}
    return json.loads(platform.vault.decrypt(tid+':wweb:'+cid,connection['runtimeEncrypted']))


class Connect(Command):
    unofficial_accepted: bool = False
    connection_id: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$')
    expected_revision: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$')
    phone_number: str | None = Field(default=None,max_length=35)

class Change(Command):
    action: str = Field(pattern=r'^(disconnect|logout|refresh|reconnect)$')
    expected_revision: str = Field(pattern=r'^[a-f0-9]{32}$')


class WebWhatsApp:
    def __init__(self,op):
        self.op=op;self.p=op.platform;self.db=self.p.db
        if self.p.profile.name!='development':raise ValueError('WhatsApp Web está disponível somente no desenvolvimento local.')

    def tenant(self,uid,tid,tx=None):
        self.p.require(uid,tid,'integrations',owner=True,write=True,tx=tx)
        return self.db.collection('tenants').document(tid)

    def ref(self,uid,tid,cid,tx=None):
        return self.tenant(uid,tid,tx).collection('channelConnections').document(identifier(cid))

    def runtime(self,tid,cid,connection):
        return connection_runtime(self.p,tid,cid,connection)

    def view(self,tid,cid,connection,*,include_qr=False):
        value=self.runtime(tid,cid,connection)
        fresh=connection.get('observedAt',now()-timedelta(days=1))>now()-timedelta(seconds=40)
        status=observed_status(connection)
        code_visible=bool(status=='pairing' and value.get('pairing_code') and value.get('pairing_until','')>now().isoformat())
        if status=='pairing' and not code_visible:status='pairing_expired'
        result={'id':cid,'name':connection['name'],'provider':'whatsapp_web','status':status,'revision':connection['revision'],
            'number':value.get('number') if fresh else None,'sending_requires_group_consent':True,'official':False,
            'capabilities':{'real_private':False,'conventional_groups':fresh and status=='connected','simulated_private':False},
            'diagnostic':'Conexão local por WhatsApp Web. Biblioteca não oficial; envios exigem autorização por grupo.'}
        if include_qr:
            visible=bool(value.get('qr') and status=='qr' and value.get('qr_until','')>now().isoformat())
            groups=[{'id':group['id'],'name':group['name']} for group in value.get('groups',[])]
            result.update({'qr':visible,'qr_revision':hashlib.sha256(value['qr'].encode()).hexdigest()[:16] if visible else '',
                'link_method':connection.get('linkMethod','qr'),'pairing_code_available':code_visible,
                'groups':groups if fresh and status=='connected' else [],'truncated':value.get('truncated',False),'inventory_error':value.get('inventory_error',False)})
        return result

    def connect(self,uid,tid,data):
        if not data.unofficial_accepted:raise ValueError('Confirme o uso local da biblioteca não oficial, sem envios.')
        phone=None
        if data.phone_number is not None:
            formatted=re.sub(r'[ ().-]','',data.phone_number)
            if not re.fullmatch(r'\+[1-9][0-9]{7,14}',formatted):
                raise ValueError('Informe o número com +, DDI e DDD. Exemplo: +55 (11) 99999-9999.')
            phone=formatted[1:]
        self.p.actor_active(uid);tenant=self.tenant(uid,tid)
        cid=data.connection_id or secrets.token_hex(16)
        ref=tenant.collection('channelConnections').document(cid)
        control=self.db.collection('webSessions').document(tid+':'+cid)
        throttle=tenant.collection('settings').document('webPairingThrottle')
        revision=secrets.token_hex(16)
        @firestore.transactional
        def save(tx):
            self.tenant(uid,tid,tx)
            previous=ref.get(transaction=tx).to_dict()
            if data.connection_id and (not previous or previous['revision']!=data.expected_revision):raise ValueError('A conexão mudou. Atualize antes de reconectar.')
            if previous and previous['provider'] not in {'simulation','whatsapp_web'}:raise ValueError('A Cloud API é independente. Crie outra conexão ou atualize seu limite.')
            if previous and previous['provider']=='whatsapp_web' and self.view(tid,cid,previous)['status']=='connected':
                raise ValueError('Este número já está conectado.')
            count=tenant.collection('channelConnections').count().get(transaction=tx)[0][0].value
            if not previous and count>=min(20,self.p.features(tid,tx)['limits'].get('channel_connections',5)):raise ValueError('Limite de números do plano atingido. Reutilize uma conexão do simulador ou confira seu plano.')
            stamp=now()
            pairing={}
            if phone:
                state=throttle.get(transaction=tx).to_dict() or {}
                if state.get('nextAt',stamp)>stamp:raise ValueError('Aguarde 30 segundos antes de pedir outro código.')
                pairing={'pairingEncrypted':self.p.vault.encrypt(tid+':pairing:'+cid+':'+revision,phone),
                         'pairingUntil':stamp+PAIRING_TTL}
                tx.set(throttle,{'nextAt':stamp+timedelta(seconds=30)})
            tx.set(ref,{'tenantId':tid,'name':'WhatsApp','provider':'whatsapp_web','status':'connecting','actor':uid,'revision':revision,
                'localConsentAt':stamp,'updatedAt':stamp,'runtimeEncrypted':None,'observedAt':stamp,'linkMethod':'phone' if phone else 'qr'})
            tx.set(control,{'tenantId':tid,'connectionId':cid,'actor':uid,'revision':revision,'previousRevision':(previous or {}).get('revision'),'desired':'connected','active':True,'refresh':0,**pairing})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'whatsapp.web.connect_requested','resource':cid,'at':firestore.SERVER_TIMESTAMP})
        save(self.db.transaction())
        return self.view(tid,cid,ref.get().to_dict(),include_qr=True)

    def state(self,uid,tid,cid):
        ref=self.ref(uid,tid,cid);connection=ref.get().to_dict()
        if not connection or connection['provider']!='whatsapp_web':raise AccessDenied
        return self.view(tid,cid,connection,include_qr=True)

    def pairing_code(self,uid,tid,cid):
        connection=self.ref(uid,tid,cid).get().to_dict() or {}
        if connection.get('provider')!='whatsapp_web' or not self.view(tid,cid,connection,include_qr=True)['pairing_code_available']:
            raise AccessDenied
        runtime=self.runtime(tid,cid,connection)
        return {'code':runtime['pairing_code'],'expires_at':runtime['pairing_until']}

    def change(self,uid,tid,cid,data):
        ref=self.ref(uid,tid,cid);control=self.db.collection('webSessions').document(tid+':'+cid)
        @firestore.transactional
        def save(tx):
            tenant=self.tenant(uid,tid,tx)
            connection=ref.get(transaction=tx).to_dict()
            current=control.get(transaction=tx).to_dict() or {}
            if not connection or connection['provider']!='whatsapp_web':raise AccessDenied
            if connection['revision']!=data.expected_revision:raise ValueError('A conexão mudou. Atualize a lista.')
            if data.action=='refresh':
                if connection['status']!='connected':raise ValueError('Conecte o WhatsApp antes de atualizar os grupos.')
                tx.update(control,{'refresh':current.get('refresh',0)+1,'active':True});return
            revision=secrets.token_hex(16)
            if data.action=='reconnect':
                if observed_status(connection)=='connected':return
                if not connection.get('localConsentAt') or connection['status']=='disconnecting':
                    raise ValueError('Aguarde a desconexão ou solicite uma nova vinculação.')
                stamp=now()
                tx.update(ref,{'status':'reconnecting','revision':revision,'runtimeEncrypted':None,'observedAt':stamp,'updatedAt':stamp})
                tx.set(control,{'tenantId':tid,'connectionId':cid,'actor':uid,'revision':revision,
                    'previousRevision':connection['revision'],'desired':'connected','active':True,'refresh':0,'restoreOnly':True})
                tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'whatsapp.web.reconnect_requested',
                    'resource':cid,'at':firestore.SERVER_TIMESTAMP})
                return
            tx.update(ref,{'status':'disconnecting','revision':revision,'runtimeEncrypted':None,'updatedAt':now()})
            tx.set(control,{'tenantId':tid,'connectionId':cid,'actor':uid,'revision':revision,'previousRevision':connection['revision'],'desired':data.action,'active':True,'refresh':0})
        save(self.db.transaction());return self.state(uid,tid,cid)

    def event(self,event):
        session_key=event.get('key','');revision=event.get('revision','')
        if not re.fullmatch(r'[a-f0-9]{64}:[a-f0-9]{32}',session_key) or not re.fullmatch(r'[a-f0-9]{32}',revision):return
        tid,cid=session_key.split(':');control=self.db.collection('webSessions').document(session_key)
        value=control.get().to_dict() or {}
        if value.get('revision')!=revision:return
        uid=value['actor'];self.p.actor_active(uid)
        ref=self.ref(uid,tid,cid)
        status=event.get('state')
        if status not in {'qr','pairing','connecting','syncing','connected','reconnecting','disconnected','error','auth_failure','timeout','capacity','link_required'}:return
        number=event.get('number')
        if not isinstance(number,str) or not re.fullmatch(r'\+\d{5,20}',number):number=None
        groups=[{'id':r['id'],'name':str(r.get('name','Grupo'))[:128]} for r in event.get('groups',[])[:500]
            if isinstance(r,dict) and re.fullmatch(r'[0-9-]{5,80}@g\.us',r.get('id',''))]
        from .group_photos import photo_url
        group_photos={}
        sources=event.get('photos')
        if status=='connected' and isinstance(sources,dict):
            for group in groups:
                url=sources.get(group['id'])
                try:photo_url(url)
                except ValueError:continue
                group_photos[group['id']]=url
                if len(group_photos)>=120:break
        qr=event.get('qr') if status=='qr' else None
        if qr and (not isinstance(qr,str) or len(qr)>250000 or not re.fullmatch(r'data:image/png;base64,[A-Za-z0-9+/=]+',qr)):return
        code=event.get('pairing_code') if status=='pairing' else None
        until=value.get('pairingUntil')
        if status=='pairing' and (not isinstance(code,str) or not re.fullmatch(r'[A-Z0-9]{8}',code) or not until or until<=now()):return
        runtime={'number':number,'groups':groups,'photos':group_photos,'truncated':bool(event.get('truncated')),'inventory_error':bool(event.get('inventory_error')),'qr':qr,'qr_until':(now()+timedelta(seconds=45)).isoformat() if qr else '',
                 'pairing_code':code,'pairing_until':until.isoformat() if code else ''}
        encrypted=self.p.vault.encrypt(tid+':wweb:'+cid,json.dumps(runtime))
        @firestore.transactional
        def update(tx):
            self.tenant(uid,tid,tx)
            current=control.get(transaction=tx).to_dict() or {};connection=ref.get(transaction=tx).to_dict() or {}
            if current.get('revision')!=revision or connection.get('revision')!=revision or connection.get('provider')!='whatsapp_web':return
            terminal=status in {'disconnected','error','auth_failure','timeout','capacity','link_required'}
            if current.get('desired')!='connected' and not terminal:return
            if status=='pairing' and (current.get('pairingUntil',now())<=now() or connection.get('status') in {'syncing','connected'}):return
            if status=='connected' and current.get('pairingEncrypted'):
                expected=self.p.vault.decrypt(tid+':pairing:'+cid+':'+revision,current['pairingEncrypted'])
                if number!='+'+expected:return
            stamp=now()
            attempts=current.get('recoveryAttempts',0)
            retry=(status in {'disconnected','error','timeout'} and current.get('desired')=='connected'
                   and (connection.get('linkedAt') or current.get('restoreOnly'))
                   and not current.get('retryAt') and attempts<len(RECOVERY_DELAYS))
            actual='reconnecting' if retry else status
            changes={'status':actual,'runtimeEncrypted':encrypted,'observedAt':stamp,'updatedAt':stamp}
            if status=='connected' and not connection.get('linkedAt'):changes['linkedAt']=stamp
            tx.update(ref,changes)
            state={k:firestore.DELETE_FIELD for k in PAIRING_FIELDS if k in current} if status=='connected' or terminal else {}
            if retry:state.update(retryAt=stamp+timedelta(seconds=RECOVERY_DELAYS[attempts]),recoveryAttempts=attempts+1,restoreOnly=True)
            elif terminal:state.update(active=False,desired='disconnected')
            if status=='connected' and 'recoveryAttempts' in current:state['recoveryAttempts']=firestore.DELETE_FIELD
            if state:tx.update(control,state)
            if connection.get('status')!=actual:record(self.db,'connection_state',tx=tx,operation=tid,connection=cid,reason=actual)
        update(self.db.transaction())


class WebRunner:
    """One worker-owned Node child, scoped commands, bounded event queue and leader lease."""
    def __init__(self,op):
        self.service=WebWhatsApp(op);self.p=op.platform;self.db=self.p.db
        self.process=None;self.events=queue.Queue(maxsize=64);self.sent={};self.owner=secrets.token_hex(16)
        self.requests=queue.Queue(maxsize=8);self.receipts={}
        self.next_probes={}

    def check_groups(self,tid,cid,revision):
        key=tid+':'+cid
        if self.next_probes.get(key,0)>time.monotonic():return
        rows=self.db.collection('tenants').document(tid).collection('destinations').where(
            filter=firestore.FieldFilter('groupConfig.connection_id','==',cid)).where(
            filter=firestore.FieldFilter('status','==','active')).limit(10).stream()
        groups=[d['address'] for d in (row.to_dict() for row in rows) if
                d['channel']=='whatsapp_group' and d['groupConfig'].get('local_sending') and d['groupConfig'].get('consent')]
        if not groups:return
        self.next_probes[key]=time.monotonic()+60
        self.process.stdin.write(json.dumps({'key':key,'revision':revision,'action':'check_groups','groups':groups})+'\n')
        self.process.stdin.flush()

    def group_probe(self,event):
        key=event.get('key','')
        if not re.fullmatch(r'[a-f0-9]{64}:[a-f0-9]{32}',key):return
        result=event.get('result')
        if result not in {'ready',*REJECTIONS}:return
        tid,cid=key.split(':')
        control=self.db.collection('webSessions').document(key)
        tenant=self.db.collection('tenants').document(tid)
        binding=tenant.collection('groupBindings').document(
            document_key(cid+':'+str(event.get('recipient','')))[:32])
        @firestore.transactional
        def update(tx):
            session=control.get(transaction=tx).to_dict() or {}
            if not session.get('active') or session.get('revision')!=event.get('revision'):return
            bound=binding.get(transaction=tx).to_dict() or {}
            if not bound.get('destinationId'):return
            group=tenant.collection('destinations').document(bound['destinationId'])
            dest=group.get(transaction=tx).to_dict() or {}
            config=dest.get('groupConfig') or {}
            if (dest.get('status')!='active' or config.get('connection_id')!=cid or dest.get('address')!=event.get('recipient')
                    or not config.get('local_sending') or not config.get('consent')):return
            probe=group.collection('settings').document('whatsappProbe')
            previous=probe.get(transaction=tx).to_dict() or {}
            tx.set(probe,{'status':result,'at':now(),'revision':event['revision'],'version':GROUP_PERMISSION_PROBE_VERSION})
            if result!=previous.get('status') or previous.get('version')!=GROUP_PERMISSION_PROBE_VERSION:
                code={'ready':'group_ready','read_only':'group_read_only','permission_unverified':'group_permission_unverified'}.get(result,'waiting_connection')
                record(self.db,code,tx=tx,
                       operation=tid,group=group.id,reason=result)
        update(self.db.transaction())

    def run(self,stopped):
        delay=1
        try:
            while not stopped.is_set():
                try:
                    self.tick()
                    delay=1
                except (OSError,ValueError,GoogleAPICallError) as error:
                    print(f'WhatsApp: transporte em espera ({type(error).__name__}).',flush=True)
                    self.stop_process()
                    delay=min(60,max(5,delay*2))
                stopped.wait(delay)
        finally:
            try:self.close()
            except GoogleAPICallError:self.stop_process()

    def dispatch(self,job):
        done=threading.Event();box={}
        try:self.requests.put_nowait((job,done,box))
        except queue.Full:raise ValueError('Fila local ocupada.') from None
        if not done.wait(45):
            box['expired']=True
            raise ValueError('Resultado incerto; confira o grupo antes de qualquer nova tentativa.')
        if box.get('preflight'):raise box['preflight']
        if box.get('rejected'):
            code=box['rejected']
            if photo_required(job) and code=='invalid_media':
                raise PhotoDispatchRejected('photo_incompatible')
            raise DispatchRejected(REJECTIONS[code],code)
        if box.get('error'):raise ValueError('Envio não confirmado. Sem repetição automática.')
        return box['receipt']

    def dispatch_pending(self):
        try:job,done,box=self.requests.get_nowait()
        except queue.Empty:return
        if box.get('expired'):return
        try:
            if not self.process or self.process.poll() is not None:
                raise DispatchRejected('Aguardando o transporte WhatsApp ficar pronto.','transport_unavailable')
            from .local_delivery import prepare
            required=photo_required(job)
            photo=job.get('snapshot',{}).get('photo_asset')
            if required:
                try:raw=stored_photo(self.service.op,job['actor'],job['tenantId'],photo)
                except PhotoUnavailable as error:raise PhotoDispatchRejected(error.code) from None
            command=prepare(self.service.op,job)
            if command['require_media']!=required:raise PhotoDispatchRejected('photo_missing')
            media = photo if required else job.get('mediaId') or (photo if job.get('request',{}).get('send_photo') else None)
            if media and not required:
                path=self.service.op.file(job['actor'],job['tenantId'],media)
                raw=path.read_bytes()
                if len(raw)>5_000_000:raise ValueError('Arte excede limite de envio.')
            if media:
                command['media']=base64.b64encode(raw).decode()
            if not self.process or self.process.poll() is not None:raise ValueError('Conexão indisponível.')
            self.receipts[command['request_id']]=(done,box,command['key'],command['revision'],job)
            self.process.stdin.write(json.dumps(command)+'\n');self.process.stdin.flush()
            job_event(self.db,'dispatch_requested',job,photo=bool(media),connected=True)
        except DispatchRejected as error:
            box['preflight']=error
            done.set()
        except (ValueError,AccessDenied,OSError,GoogleAPICallError):box['error']=True;done.set()

    def start(self):
        if self.process and self.process.poll() is None:return
        self.sent={}
        self.process=subprocess.Popen(['node','/app/whatsapp/gateway.cjs'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1)
        def read(process):
            while True:
                line=process.stdout.readline(750001)
                if not line:break
                if len(line)>750000:continue
                try:self.events.put_nowait(json.loads(line))
                except (ValueError,queue.Full):pass
        threading.Thread(target=read,args=(self.process,),daemon=True).start()

    def send(self,key,revision,action,previous_revision=None,*,phone_number=None,restore=False):
        self.start()
        command={'key':key,'revision':revision,'previous_revision':previous_revision,'action':action}
        if phone_number:command['phone_number']=phone_number
        if restore:command['restore']=True
        self.process.stdin.write(json.dumps(command)+'\n');self.process.stdin.flush()

    def mark_restoring(self,row,value,connection_ref):
        @firestore.transactional
        def update(tx):
            control=row.reference.get(transaction=tx).to_dict() or {}
            connection=connection_ref.get(transaction=tx).to_dict() or {}
            if (not control.get('active') or control.get('desired')!='connected'
                    or control.get('revision')!=value['revision'] or connection.get('revision')!=value['revision']
                    or control.get('retryAt')!=value.get('retryAt')):
                return False
            stamp=now()
            tx.update(connection_ref,{'status':'reconnecting','runtimeEncrypted':None,'observedAt':stamp,'updatedAt':stamp})
            tx.update(row.reference,{'restoreOnly':True,'retryAt':firestore.DELETE_FIELD})
            return True
        return update(self.db.transaction())

    def pairing_phone(self, row, revision):
        @firestore.transactional
        def claim(tx):
            current=row.reference.get(transaction=tx).to_dict() or {}
            if (current.get('revision')!=revision or not current.get('active') or current.get('desired')!='connected'
                    or current.get('pairingStartedAt') or current.get('pairingUntil',now())<=now()):
                return None
            tid,cid=row.id.split(':',1)
            encrypted=current.get('pairingEncrypted')
            if not encrypted:return None
            phone=self.p.vault.decrypt(tid+':pairing:'+cid+':'+revision,encrypted)
            if not re.fullmatch(r'[1-9][0-9]{7,14}',phone):return None
            tx.update(row.reference,{'pairingStartedAt':now()})
            return phone
        return claim(self.db.transaction())

    def tick(self):
        for request,pending in list(self.receipts.items()):
            if pending[1].get('expired'):self.receipts.pop(request,None)
        rows=list(self.db.collection('webSessions').where(filter=firestore.FieldFilter('active','==',True)).limit(25).stream())
        if not rows:
            if self.process is not None:self.close()
            return
        lease=self.p.control.document('whatsappRuntime')
        @firestore.transactional
        def acquire(tx):
            current=lease.get(transaction=tx).to_dict() or {}
            if current.get('owner')!=self.owner and current.get('until',now())>now():return False
            tx.set(lease,{'owner':self.owner,'until':now()+timedelta(seconds=30)});return True
        if not acquire(self.db.transaction()):
            self.stop_process();return
        for _ in range(64):
            try:event=self.events.get_nowait()
            except queue.Empty:break
            if not isinstance(event, dict):continue
            if event.get('group_probe'):
                self.group_probe(event)
                continue
            if event.get('request_id'):
                pending=self.receipts.pop(event['request_id'],None)
                if pending:
                    done,box,session_key,revision,job=pending
                    if event.get('key')!=session_key or event.get('revision')!=revision:box['error']=True
                    elif event.get('state')=='rejected' and event.get('reason') in REJECTIONS:
                        box['rejected']=event['reason']
                    elif event.get('state')=='sent':
                        box['receipt']={'id':event['request_id'],'state':'sent','real_delivery':False,'transport_accepted':True}
                    else:
                        box['error']=True
                        if event.get('reason')=='media_send_unconfirmed':
                            job_event(self.db,'offer_media_unconfirmed',job,reason='media_send_unconfirmed')
                    done.set()
                continue
            try:self.service.event(event)
            except (AccessDenied,ValueError):pass
        for row in rows:
            value=row.to_dict();uid,tid,cid=value['actor'],value['tenantId'],value['connectionId'];session_key=tid+':'+cid
            if row.id!=session_key or not re.fullmatch(r'[a-f0-9]{64}:[a-f0-9]{32}',session_key):continue
            try:
                self.p.actor_active(uid)
                connection_ref=self.service.ref(uid,tid,cid)
                connection=connection_ref.get().to_dict() or {}
                if connection.get('revision')!=value['revision'] or connection.get('provider')!='whatsapp_web':raise AccessDenied
            except AccessDenied:
                if session_key in self.sent:self.send(session_key,value['revision'],'disconnect',value['revision'])
                @firestore.transactional
                def disable(tx):
                    current=row.reference.get(transaction=tx).to_dict() or {}
                    if current.get('revision')==value['revision']:tx.update(row.reference,{'active':False})
                disable(self.db.transaction());self.sent.pop(session_key,None);continue
            signature=(value['revision'],value['desired'],value.get('refresh',0))
            retry_at=value.get('retryAt')
            if retry_at and retry_at>now():continue
            if retry_at:self.sent.pop(session_key,None)
            if self.process and self.process.poll() is not None:self.sent={}
            previous=self.sent.get(session_key)
            if previous==signature:
                if value['desired']=='connected' and connection.get('status')=='connected':
                    self.check_groups(tid,cid,value['revision'])
                continue
            action=value['desired']
            if action=='connected':action='refresh' if previous and previous[:2]==signature[:2] else 'connect'
            restore=(action=='connect' and not value.get('pairingEncrypted')
                     and (value.get('restoreOnly') or connection.get('linkedAt') or connection['status']=='connected'))
            if restore and not self.mark_restoring(row,value,connection_ref):continue
            phone=None
            if action=='connect' and value.get('pairingEncrypted'):
                phone=self.pairing_phone(row,value['revision'])
                if not phone:
                    self.service.event({'key':session_key,'revision':value['revision'],'state':'timeout'})
                    continue
            self.send(session_key,value['revision'],action,value.get('previousRevision'),phone_number=phone,restore=bool(restore))
            self.sent[session_key]=signature
        self.dispatch_pending()

    def stop_process(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=5)
        self.sent={}
        self.next_probes.clear()
        for done,box,*_ in self.receipts.values():box['error']=True;done.set()
        self.receipts.clear()
        self.process=None
        while not self.events.empty():
            try:self.events.get_nowait()
            except queue.Empty:break

    def close(self):
        self.stop_process()
        lease=self.p.control.document('whatsappRuntime')
        @firestore.transactional
        def release(tx):
            current=lease.get(transaction=tx).to_dict() or {}
            if current.get('owner')==self.owner:tx.delete(lease)
        release(self.db.transaction())


def install(app,current_session):
    def service():return WebWhatsApp(app.state.operations)
    @app.post('/api/v1/workspaces/{tid}/whatsapp-web/connect')
    def connect(tid:str,data:Connect,session=Depends(current_session)):
        app.state.repository.limit_auth(session['uid'],'whatsapp-web.connect')
        return service().connect(session['uid'],tid,data)
    @app.get('/api/v1/workspaces/{tid}/whatsapp-web/{cid}')
    def state(tid:str,cid:str,session=Depends(current_session)):return service().state(session['uid'],tid,cid)
    @app.get('/api/v1/workspaces/{tid}/whatsapp-web/{cid}/qr')
    def qr(tid:str,cid:str,session=Depends(current_session)):
        from fastapi import Response
        s=service();connection=s.ref(session['uid'],tid,cid).get().to_dict() or {}
        if connection.get('provider')!='whatsapp_web' or not s.view(tid,cid,connection,include_qr=True)['qr']:raise AccessDenied
        return Response(base64.b64decode(s.runtime(tid,cid,connection)['qr'].split(',',1)[1],validate=True),media_type='image/png')
    @app.get('/api/v1/workspaces/{tid}/whatsapp-web/{cid}/pairing-code')
    def pairing_code(tid:str,cid:str,session=Depends(current_session)):
        return service().pairing_code(session['uid'],tid,cid)
    @app.post('/api/v1/workspaces/{tid}/whatsapp-web/{cid}')
    def change(tid:str,cid:str,data:Change,session=Depends(current_session)):
        if data.action=='reconnect':app.state.repository.limit_auth(session['uid'],'whatsapp-web.connect')
        return service().change(session['uid'],tid,cid,data)
