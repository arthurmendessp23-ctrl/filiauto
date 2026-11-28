"""Read-only official Meta diagnostics. No pairing emulation or send endpoint."""
import json
import re
import secrets
import httpx
from google.cloud import firestore
from .repository import AccessDenied, now

GRAPH = 'https://graph.facebook.com/v27.0'


def query(phone_id, token, *, groups=False, after=''):
    if not re.fullmatch(r'\d{1,40}',phone_id):raise ValueError('Informe o ID do número no painel Meta.')
    params={'limit':25} if groups else {'fields':'id,display_phone_number,verified_name'}
    if after:
        if len(after)>2000:raise ValueError('Página inválida.')
        params['after']=after
    try:
        with httpx.Client(timeout=15,trust_env=False,follow_redirects=False) as client:
            response=client.get(GRAPH+'/'+phone_id+('/groups' if groups else ''),params=params,headers={'Authorization':'Bearer '+token})
        if len(response.content)>500000:raise ValueError('Resposta Meta acima do limite seguro.')
        payload=response.json()
        if response.status_code>=400 or payload.get('error'):
            raise ValueError('A Meta não autorizou esta consulta. Confira o token, o ID do número e as permissões. Grupos oficiais exigem conta OBA elegível.')
        if groups:
            rows=payload.get('data',{}).get('groups',[])
            if not isinstance(rows,list) or len(rows)>25:raise ValueError('Lista de grupos fora do formato esperado.')
            return {'items':[{'id':str(r['id'])[:200],'name':str(r.get('subject','Grupo'))[:128], 'simulated':False,'real_group':True} for r in rows],
                'next_cursor':payload.get('paging',{}).get('cursors',{}).get('after') if payload.get('paging',{}).get('next') else None}
        if str(payload.get('id'))!=phone_id:raise ValueError('A Meta não confirmou o número solicitado.')
        return {'number':str(payload.get('display_phone_number',''))[:40],'verified_name':str(payload.get('verified_name',''))[:120]}
    except (httpx.HTTPError,KeyError,TypeError,AttributeError,json.JSONDecodeError):
        raise ValueError('Não foi possível consultar a Meta. Tente novamente; nenhum envio foi realizado.') from None


class Cloud:
    def __init__(self,op):
        from .private_bot import PrivateBot
        self.bot=PrivateBot(op);self.p=op.platform;self.db=op.db

    def test(self,uid,tid,cid,*,groups=False,after=''):
        self.p.actor_active(uid)
        tenant=self.bot.tenant(uid,tid,True,True,feature='integrations')
        conn=self.bot.connection(uid,tid,cid)
        if conn['provider']!='whatsapp_cloud' or conn['status']=='disconnected':raise ValueError('Configure uma conexão Cloud API de teste e reconecte antes de consultar.')
        usage=tenant.collection('usage').document('cloud-tests-'+now().strftime('%Y-%m-%d'))
        @firestore.transactional
        def reserve(tx):
            self.bot.tenant(uid,tid,True,True,tx,feature='integrations')
            current=self.bot.connection(uid,tid,cid,tx)
            used=usage.get(transaction=tx).to_dict() or {}
            if current['revision']!=conn['revision']:raise ValueError('A conexão mudou. Atualize antes de testar.')
            if used.get('count',0)>=20:raise ValueError('Limite de vinte consultas Meta por dia atingido.')
            tx.set(usage,{'count':used.get('count',0)+1})
        reserve(self.db.transaction())
        credentials=json.loads(self.p.vault.decrypt(tid+':channel:'+cid,conn['encrypted']))
        result=query(credentials['phone_number_id'],credentials['access_token'],groups=groups,after=after)
        self.p.actor_active(uid)
        @firestore.transactional
        def finish(tx):
            self.bot.tenant(uid,tid,True,True,tx,feature='integrations')
            current=self.bot.connection(uid,tid,cid,tx)
            if current['revision']!=conn['revision'] or current['status']=='disconnected':raise ValueError('A conexão mudou durante a consulta.')
            # Never call it connected: webhook and transport are deliberately not activated.
            if not groups:tx.update(tenant.collection('channelConnections').document(cid),{'status':'api_verified','verifiedAt':now(),'number':result['number'],'revision':secrets.token_hex(16)})
        finish(self.db.transaction())
        return {**result,'real_delivery':False,'sending_enabled':False,'scope':'official_groups' if groups else 'phone_read'}


def install(app,current_session):
    from fastapi import Depends
    from pydantic import Field
    from .models import Command
    class Test(Command):
        authorized_test: bool
        groups: bool=False
        after: str=Field(default='',max_length=2000)
    @app.post('/api/v1/workspaces/{tid}/channels/{cid}/test')
    def test(tid:str,cid:str,data:Test,session=Depends(current_session)):
        if not data.authorized_test:raise ValueError('Autorize a consulta Meta, sem envio de mensagens.')
        return Cloud(app.state.operations).test(session['uid'],tid,cid,groups=data.groups,after=data.after)
