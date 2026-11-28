"""Private live Studio rendering, durable export and workspace palettes."""
import json
import secrets
from threading import BoundedSemaphore
from typing import Literal

from fastapi import Depends
from fastapi.responses import Response
from google.cloud import firestore
from pydantic import Field, field_validator, model_validator

from . import art, models, studio_art
from .operations import identifier
from .repository import key, now


PREVIEW_SLOTS = BoundedSemaphore(2)


class Artwork(models.ArtRequest):
    name: str = Field(default='', max_length=180)
    description: str = Field(default='', max_length=140)
    headline: str = Field(default='', max_length=70)
    price_cents: int = Field(default=0, ge=0, le=100000000)
    previous_price_cents: int | None = Field(default=None, ge=1, le=100000000)
    url: str = Field(default='', max_length=2000)
    brand: str = Field(default='', max_length=45)
    photo_asset: str | None = None
    logo_asset: str | None = None
    config: models.ArtConfig

    @field_validator('url')
    @classmethod
    def valid_url(cls,value):
        return studio_art.affiliate_url(value)

    @model_validator(mode='after')
    def valid_details(self):
        if not self.config.studio:
            raise ValueError('Escolha um modelo do Estúdio.')
        if self.previous_price_cents is not None and not 0 < self.price_cents < self.previous_price_cents:
            raise ValueError('O preço anterior deve ser maior que o preço atual.')
        return self

    def product(self):
        return {'name':self.name.strip(),'description':self.description,'headline':self.headline,'brand':self.brand.strip(),
                'price_cents':self.price_cents,'url':self.url,
                'photo_asset':self.photo_asset,'logo_asset':self.logo_asset,'art_config':self.config.model_dump(),
                'conditions':{'confirmed':bool(self.previous_price_cents),'previous_price_cents':self.previous_price_cents}}


class PaletteChange(models.Command):
    action: Literal['save','remove','default']
    revision: int = Field(ge=0)
    id: str | None = None
    name: str = Field(default='', max_length=45)
    colors: models.StudioColors | None = None


def palette_state(ref,tx=None):
    state=ref.get(transaction=tx).to_dict() or {}
    return {'items':state.get('items',[]),'default':state.get('default'),'revision':state.get('revision',0)}


def install(app,current_session):
    def operations():return app.state.operations

    @app.post('/api/v1/workspaces/{tid}/studio/preview')
    def preview(tid:str,data:Artwork,session=Depends(current_session)):
        uid=session['uid']
        op=operations()
        op.platform.require(uid,tid,'arts')
        if not PREVIEW_SLOTS.acquire(blocking=False):
            return Response(status_code=429,headers={'Retry-After':'1','Cache-Control':'private, no-store'})
        try:
            def load(asset):
                return art.product_image(op.file(uid,tid,asset).read_bytes(),stored=True) if asset else None
            product=data.product()
            product['_logo']=load(data.logo_asset)
            png=art.render(product,load(data.photo_asset),data.format,data.remove_background)
            op.platform.require(uid,tid,'arts')
        finally:
            PREVIEW_SLOTS.release()
        warning=studio_art.url_warning(data.url,data.config.studio.link_mode)
        return Response(png,media_type='image/png',headers={'Cache-Control':'private, no-store',
                        'X-Studio-Link-Warning':warning})

    @app.post('/api/v1/workspaces/{tid}/studio/export')
    def export(tid:str,data:Artwork,session=Depends(current_session)):
        uid=session['uid']
        op=operations()
        op.platform.require(uid,tid,'arts',write=True)
        if len(data.name.strip())<2 or not data.price_cents or not data.photo_asset or not data.url:
            raise ValueError('Preencha nome, preço atual, fotografia e link de afiliado para baixar.')
        product=data.product()
        fingerprint=key(json.dumps(product,sort_keys=True,ensure_ascii=False))
        product['brand']=product['brand'] or 'Minha vitrine'
        product['art_config']['studio']['show_brand']=bool(data.brand.strip()) and data.config.studio.show_brand
        draft=op.save_draft(uid,tid,models.Draft.model_validate({**product,'import_key':'studio-v2:'+fingerprint}))
        return {'id':op.queue_art(uid,tid,draft['id'],models.ArtRequest(format=data.format,remove_background=data.remove_background))}

    @app.get('/api/v1/workspaces/{tid}/studio/palettes')
    def list_palettes(tid:str,session=Depends(current_session)):
        ref=operations().collection(session['uid'],tid,'settings','arts').document('studioPalettes')
        return palette_state(ref)

    @app.post('/api/v1/workspaces/{tid}/studio/palettes')
    def change_palette(tid:str,data:PaletteChange,session=Depends(current_session)):
        op=operations()
        uid=session['uid']
        ref=op.collection(uid,tid,'settings','arts',write=True).document('studioPalettes')
        supplied=identifier(data.id) if data.id else None
        new_id=secrets.token_hex(16)

        @firestore.transactional
        def change(tx):
            op.platform.require(uid,tid,'arts',write=True,tx=tx)
            state=palette_state(ref,tx)
            if state['revision']!=data.revision:
                raise ValueError('As paletas mudaram. Atualize a página e tente novamente.')
            palettes={item['id']:item for item in state['items']}
            if supplied and supplied not in palettes:
                raise ValueError('A paleta selecionada está indisponível.')
            if data.action=='save':
                if not data.name.strip() or not data.colors:
                    raise ValueError('Informe o nome e as cores da paleta.')
                if not supplied and len(palettes)>=30:
                    raise ValueError('A operação já tem 30 paletas.')
                palette_id=supplied or new_id
                palettes[palette_id]={'id':palette_id,'name':data.name.strip(),'colors':data.colors.model_dump()}
            elif not supplied:
                raise ValueError('Escolha uma paleta.')
            elif data.action=='remove':
                del palettes[supplied]
                if state['default']==supplied:
                    state['default']=None
            else:
                state['default']=supplied
            state.update(items=list(palettes.values()),revision=data.revision+1)
            tx.set(ref,{**state,'updatedAt':now()})
            return state
        return change(op.db.transaction())
