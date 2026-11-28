"""Tenant-owned default and group-specific promotional copy."""
import re

from fastapi import Depends
from google.cloud import firestore
from pydantic import Field

from .models import Command
from .repository import AccessDenied, now
from .operations import identifier, promotional_message
from . import message_styles

DEFAULT_BODY = '🔥 *{chamada}*\n🛍️ *{nome}*\n\nDe ~{preco_original}~\nPor *{preco}*\n\n🛒 *COMPRE AQUI*\n{link}\n\n⚠️ Preço e disponibilidade podem mudar a qualquer momento.'
PREVIOUS_DEFAULT_BODY = DEFAULT_BODY + '\nLink de afiliado.'
SAMPLE = {'name':'Fone de ouvido','price_cents':3990,'description':'Fone sem fio com estojo',
          'url':'https://s.shopee.com.br/exemplo','source':'shopee',
          'conditions':{'confirmed':True,'previous_price_cents':8990,'coupon_code':''}}


class DraftTemplate(Command):
    body: str | None = Field(default=None,max_length=2000)
    revision: int = Field(default=0,ge=0)


class DraftStyle(Command):
    style: message_styles.Style | None
    revision: int = Field(ge=0)


def validate_body(body):
    from .templates import VARIABLES
    tokens=re.findall(r'\{([^{}]*)\}',body)
    remainder=re.sub(r'\{[^{}]*\}','',body)
    if set(tokens)-VARIABLES or '{' in remainder or '}' in remainder:
        raise ValueError('Use somente as variáveis do editor.')
    if 'link' not in tokens:
        raise ValueError('Inclua a variável {link} no modelo de mensagem.')


def current_body(body):
    return DEFAULT_BODY if body==PREVIOUS_DEFAULT_BODY else body


class MessagePreferences:
    def __init__(self,platform):
        self.p=platform
        self.db=platform.db

    def ref(self,tid,group):
        return self.db.collection('tenants').document(tid).collection('messagePreferences').document(identifier(group) if group else 'default')

    def enabled(self,tid,tx=None):
        return self.p.features(tid,tx)['features'].get('custom_messages',False)

    def require_scope(self,uid,tid,group,tx=None,write=False):
        self.p.require(uid,tid,'offers',owner=True,tx=tx,write=write)
        if group:
            tenant=self.db.collection('tenants').document(tid)
            self.p.require(uid,tid,'destinations',owner=True,tx=tx,write=write)
            group_data=tenant.collection('destinations').document(identifier(group)).get(transaction=tx).to_dict()
            if not group_data or group_data.get('status')=='archived':raise AccessDenied
            return group_data

    def style_state(self,uid,tid,group,tx=None,write=False):
        self.require_scope(uid,tid,group,tx,write)
        record=self.ref(tid,group).get(transaction=tx).to_dict() or {}
        return {'style':record.get('style'),'revision':record.get('styleRevision',0)}

    def save_style(self,uid,tid,group,data):
        @firestore.transactional
        def update(tx):
            state=self.style_state(uid,tid,group,tx,write=True)
            if state['revision']!=data.revision:raise ValueError('O estilo mudou em outra sessão. Reabra antes de salvar.')
            tx.set(self.ref(tid,group),{'style':data.style,'styleRevision':data.revision+1,
                                      'styleUpdatedAt':now()},merge=True)
            return {'style':data.style,'revision':data.revision+1}
        return update(self.db.transaction())

    def state(self,uid,tid,group='',tx=None):
        group_data=self.require_scope(uid,tid,group,tx)
        enabled=self.enabled(tid,tx)
        record=(self.ref(tid,group).get(transaction=tx).to_dict() or {}) if enabled else {}
        inherited=(self.ref(tid,'').get(transaction=tx).to_dict() or {}).get('body') if enabled and group else None
        if enabled and group and 'revision' not in record and group_data.get('message_template'):
            from .models import Destination
            previous=group_data['message_template']
            if previous!=Destination(name='Padrão').message_template:
                record={'body':previous}
        return {'enabled':enabled,'body':current_body(record.get('body')),'revision':record.get('revision',0),
                'default':DEFAULT_BODY,'inherited':current_body(inherited)}

    def save(self,uid,tid,group,data):
        self.p.require(uid,tid,'custom_messages',owner=True,write=True)
        body=current_body(data.body.strip()) if data.body else None
        if body is not None:validate_body(body)
        @firestore.transactional
        def update(tx):
            self.p.require(uid,tid,'custom_messages',owner=True,write=True,tx=tx)
            state=self.state(uid,tid,group,tx)
            if state['revision']!=data.revision:raise ValueError('O modelo mudou em outra sessão. Reabra antes de salvar.')
            tx.set(self.ref(tid,group),{'body':body,'revision':data.revision+1,'updatedAt':now(),'actor':uid},merge=True)
            return {**state,'body':body,'revision':data.revision+1}
        return update(self.db.transaction())

    def resolve(self,tid,tx=None,*,group='',legacy_body=None):
        override=(self.ref(tid,group).get(transaction=tx).to_dict() or {}) if group else {}
        default=self.ref(tid,'').get(transaction=tx).to_dict() or {}
        custom=self.enabled(tid,tx)
        group_body=override.get('body') or (legacy_body if 'revision' not in override else None)
        if custom and group_body:return group_body,None
        if override.get('style') in message_styles.STYLES:return None,override['style']
        style=default.get('style')
        if style in message_styles.STYLES:return None,style
        return default.get('body') if custom else None,None

    def format(self,tid,offer,tx=None,*,group='',legacy_body=None,message_name=None,styled_copy=None):
        from .templates import render_message
        body,style=self.resolve(tid,tx,group=group,legacy_body=legacy_body)
        if style:
            copy=styled_copy[1] if styled_copy and styled_copy[0]==style else None
            message,name=message_styles.render(style,offer,copy)
            return message,name,bool(copy)
        named={**offer,'name':message_name} if message_name else offer
        if body:
            try:
                message=render_message(body,named)
                return message,named['name'],bool(message_name and message_name in message)
            except ValueError:pass  # Oversized legacy models must not stall offer creation.
        return promotional_message(named),named['name'],bool(message_name)

    def render(self,tid,offer,tx=None,*,group='',legacy_body=None):
        return self.format(tid,offer,tx,group=group,legacy_body=legacy_body)[0]


def install(app,current_session):
    def service():return MessagePreferences(app.state.repository)
    @app.get('/api/v1/workspaces/{tid}/message-styles')
    def styles(tid:str,group:str='',session=Depends(current_session)):
        state=service().style_state(session['uid'],tid,group)
        return {**state,'recommended':message_styles.RECOMMENDED,'options':message_styles.catalogue()}
    @app.put('/api/v1/workspaces/{tid}/message-styles')
    def save_style(tid:str,data:DraftStyle,group:str='',session=Depends(current_session)):
        return service().save_style(session['uid'],tid,group,data)
    @app.get('/api/v1/workspaces/{tid}/message-preference')
    def get(tid:str,group:str='',session=Depends(current_session)):
        return service().state(session['uid'],tid,group)
    @app.put('/api/v1/workspaces/{tid}/message-preference')
    def save(tid:str,data:DraftTemplate,group:str='',session=Depends(current_session)):
        return service().save(session['uid'],tid,group,data)
    @app.post('/api/v1/workspaces/{tid}/message-preference/preview')
    def preview(tid:str,data:DraftTemplate,session=Depends(current_session)):
        from .templates import render_message
        app.state.repository.require(session['uid'],tid,'custom_messages',owner=True)
        if data.body is None:return {'message':promotional_message(SAMPLE)}
        validate_body(data.body)
        return {'message':render_message(data.body,SAMPLE)}
