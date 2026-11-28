"""Disposable demo namespace. No memberships, credentials, payments or transport.

The browser receives an opaque, HttpOnly session cookie. State and PNGs never
enter tenant reports, media, queues or billing. Uses the real text and PNG engines.
"""
from datetime import timedelta
from pathlib import Path
import secrets
import re
from fastapi import Depends,Request,Response
from fastapi.responses import FileResponse
from google.cloud import firestore
from pydantic import Field
from . import art,models
from .config import data_directory
from .operations import promotional_message
from .repository import AccessDenied,key,now
from .short_links import validate

PRODUCTS=[{'id':'phone','name':'Celular demonstrativo','price_cents':129900},
    {'id':'appliance','name':'Eletrodoméstico demonstrativo','price_cents':32990},
    {'id':'sneaker','name':'Calçado demonstrativo','price_cents':15990},
    {'id':'beauty','name':'Cosmético demonstrativo','price_cents':4990},
    {'id':'headphones','name':'Fone demonstrativo','price_cents':7990}]
COOKIE='filiauto_demo'

class Action(models.Command):
    action: str=Field(pattern=r'^(process|discover|queue|release|automation|checkout|art|edit|retry)$')
    urls:list[str]=Field(default_factory=list,max_length=50)
    id:str=Field(default='',max_length=32)
    group:str=Field(default='kitchen',pattern=r'^(kitchen|tech)$')
    count:int|None=Field(default=1,ge=1,le=50)
    enabled:bool=False
    message:str=Field(default='',max_length=3000)
    format:str=Field(default='story',pattern=r'^(story|square|portrait)$')
    request_key:str=Field(pattern=r'^[a-f0-9]{32}$')

class Demo:
    def __init__(self,p):
        if p.profile.name not in {'development','staging'}:raise AccessDenied
        self.p=p;self.db=p.db;self.col=self.db.collection('demoSessions')
        self.files=data_directory()/'demo';self.files.mkdir(exist_ok=True)

    def session(self,token):
        if not re.fullmatch(r'[\w-]{43}',token or '',re.ASCII):raise AccessDenied
        ref=self.col.document(key(token));value=ref.get().to_dict()
        if not value or value['expiresAt']<=now():raise AccessDenied
        return ref,value

    def start(self):
        token=secrets.token_urlsafe(32)
        self.col.document(key(token)).create({'products':[],'queue':[],'history':[],'requests':{},'arts':{},
            'automatic':False,'automaticGroup':'kitchen','plan':'Gratuito','expiresAt':now()+timedelta(hours=8),'createdAt':now()})
        return token

    def public(self,token):
        _,state=self.session(token)
        result={k:state[k] for k in ('products','queue','history','automatic','automaticGroup','plan')}
        result['arts']={aid:{k:item[k] for k in ('state','format','product')} for aid,item in state['arts'].items()}
        return {'simulation':True,'real_delivery':False,**result}

    def command(self,token,data):
        ref,_=self.session(token)
        fingerprint=key(data.model_dump_json(exclude={'request_key'}))
        @firestore.transactional
        def save(tx):
            value=ref.get(transaction=tx).to_dict()
            if not value or value['expiresAt']<=now():raise AccessDenied
            requests=value['requests']
            if data.request_key in requests:
                if requests[data.request_key]!=fingerprint:raise ValueError('Solicitação já utilizada.')
                return
            if len(requests)>=200:raise ValueError('Limite da demonstração atingido. Inicie outra sessão após expirar.')
            items=value['products'];queue=value['queue']
            selected=next((r for r in items if r['id']==data.id),None)
            if data.action in {'process','discover'}:
                urls=data.urls if data.action=='process' else ['https://shopee.com.br/product/999/'+str(i+1) for i in range(5)]
                if not urls:raise ValueError('Cole pelo menos um link.')
                if any(len(url)>2000 for url in urls):raise ValueError('Um dos links ultrapassa 2000 caracteres. Nenhum link foi processado.')
                if len(items)+len(urls)>50:raise ValueError('A demonstração aceita até 50 produtos. Nenhum link deste lote foi descartado ou processado.')
                for index,url in enumerate(urls):
                    try:validate(url);state='pending'
                    except ValueError:state='needs_input'
                    items.append({'id':key(data.request_key+':'+str(index))[:32],'url':url,'state':state,**({'fixture':PRODUCTS[index]['id']} if data.action=='discover' else {})})
            elif data.action=='queue':
                if not selected or selected['state']!='ready':raise ValueError('Escolha uma oferta pronta.')
                if not any(j['offerId']==selected['id'] and j['group']==data.group for j in queue+value['history']):
                    queue.append({'id':secrets.token_hex(16),'offerId':selected['id'],'group':data.group,'message':selected['message'],'name':selected['name'],'state':'review'})
            elif data.action=='release':
                eligible=[j for j in queue if j['group']==data.group and j['state']=='review']
                for row in eligible[:data.count or 50]:row['state']='pending'
            elif data.action=='automation':
                value['automatic']=data.enabled;value['automaticGroup']=data.group
            elif data.action=='checkout':value['plan']='Filiauto Pro · checkout simulado'
            elif data.action=='edit':
                if not selected or selected['state']!='ready':raise ValueError('Escolha uma oferta pronta.')
                if selected['url'] not in data.message:raise ValueError('Preserve o link da oferta na mensagem.')
                selected['message']=data.message
            elif data.action=='retry':
                if not selected or selected['state']!='needs_input':raise ValueError('Escolha um link pendente.')
                validate(selected['url']);selected['state']='pending'
            elif data.action=='art':
                if not selected or selected['state']!='ready':raise ValueError('Escolha uma oferta pronta.')
                if len(value['arts'])>=5:raise ValueError('A demonstração permite cinco PNGs por sessão.')
                aid=key(data.request_key)[:32]
                value['arts'][aid]={'state':'pending','product':dict(selected),'format':data.format,'fence':secrets.token_hex(16)}
            requests[data.request_key]=fingerprint
            value['dueAt']=now();tx.set(ref,value)
        save(self.db.transaction());return self.public(token)

    def tick(self,*,session_id=None):
        if session_id:
            row=self.col.document(session_id).get()
            rows=[row] if row.exists else []
        else:
            rows=list(self.col.where(filter=firestore.FieldFilter('dueAt','<=',now())).order_by('dueAt').limit(20).stream())
        if not rows:return
        # Retire the old idle wakeups without letting them starve active demonstrations.
        def has_work(value):
            return bool(value.get('automatic') or any(row['state']=='pending' for row in value['products']+value['queue'])
                        or any(row['state'] in {'pending','running'} for row in value['arts'].values()))
        @firestore.transactional
        def retire(tx,ref):
            value=ref.get(transaction=tx).to_dict()
            if value and (value['expiresAt']<=now() or not has_work(value)):
                tx.update(ref,{'dueAt':firestore.DELETE_FIELD})
        selected=None
        for row in rows:
            snapshot=row.to_dict()
            if snapshot['expiresAt']<=now() or not has_work(snapshot):
                retire(self.db.transaction(),row.reference)
            elif selected is None:selected=row
        if selected is None:return
        ref=selected.reference;fence=secrets.token_hex(16)
        @firestore.transactional
        def process(tx):
            value=ref.get(transaction=tx).to_dict()
            if not value or value['expiresAt']<=now():
                if value:tx.update(ref,{'dueAt':firestore.DELETE_FIELD})
                return None
            if 'dueAt' not in value or value['dueAt']>now():return None
            pending=[row for row in value['products'] if row['state']=='pending'][:10]
            for product in pending:
                fixture=next((p for p in PRODUCTS if p['id']==product.get('fixture')),PRODUCTS[int(key(product['url'])[:4],16)%len(PRODUCTS)])
                product.update({**fixture,'id':product['id'],'fixture':fixture['id'],'state':'ready','brand':'Demonstração Filiauto','color':'#7c3aed'})
                product['message']=promotional_message(product)
            if value['automatic']:
                if not pending and len(value['products'])<5:
                    number=len(value['products'])+1
                    value['products'].append({'id':secrets.token_hex(16),'url':'https://shopee.com.br/product/999/'+str(number),'state':'pending','fixture':PRODUCTS[number-1]['id']})
                for product in value['products']:
                    if product['state']=='ready' and not any(j['offerId']==product['id'] and j['group']==value['automaticGroup'] for j in value['queue']+value['history']):
                        value['queue'].append({'id':secrets.token_hex(16),'offerId':product['id'],'group':value['automaticGroup'],'message':product['message'],'name':product['name'],'state':'pending'});break
            job=next((j for j in value['queue'] if j['state']=='pending'),None)
            if job:
                value['queue'].remove(job);value['history'].append({**job,'state':'simulated','real_delivery':False,'at':now()})
            task=None
            for aid,item in value['arts'].items():
                if item['state']=='pending' or item['state']=='running' and item['leaseUntil']<=now():
                    item.update({'state':'running','fence':fence,'leaseUntil':now()+timedelta(minutes=2)})
                    task=(aid,dict(item));break
            if has_work(value):value['dueAt']=now()+timedelta(seconds=2 if pending or job or task else 30)
            else:value.pop('dueAt',None)
            tx.set(ref,value);return task
        task=process(self.db.transaction())
        if not task:return
        aid,item=task;target=self.files/(ref.id+'-'+aid+'-'+fence+'.png')
        try:
            photo=art.product_image((Path(__file__).resolve().parents[1]/'tests'/'fixtures'/(item['product']['fixture']+'.jpg')).read_bytes())
            target.write_bytes(art.render(item['product'],photo,item['format']))
            @firestore.transactional
            def complete(tx):
                value=ref.get(transaction=tx).to_dict() or {}
                current=value.get('arts',{}).get(aid,{})
                if current.get('fence')!=fence or value.get('expiresAt',now())<=now():return False
                current.update({'state':'completed','file':target.name});tx.update(ref,{'arts':value['arts']});return True
            if not complete(self.db.transaction()):target.unlink(missing_ok=True)
        except (ValueError,OSError):
            target.unlink(missing_ok=True)
            @firestore.transactional
            def fail(tx):
                value=ref.get(transaction=tx).to_dict() or {}
                current=value.get('arts',{}).get(aid,{})
                if current.get('fence')==fence:current['state']='failed';tx.update(ref,{'arts':value['arts']})
            fail(self.db.transaction())

    def file(self,token,aid):
        ref,value=self.session(token)
        item=value['arts'].get(aid,{})
        filename=item.get('file','')
        if item.get('state')!='completed' or not re.fullmatch(ref.id+r'-[a-f0-9]{32}-[a-f0-9]{32}\.png',filename):raise AccessDenied
        return self.files/filename

    def cleanup(self):
        for row in self.col.where(filter=firestore.FieldFilter('expiresAt','<=',now())).limit(10).stream():
            # Generated filenames only, within the separate disposable demo directory.
            for path in self.files.glob(row.id+'-*.png'):
                if re.fullmatch(r'[a-f0-9]{64}-[a-f0-9]{32}-[a-f0-9]{32}\.png',path.name):path.unlink(missing_ok=True)
            row.reference.delete()


def install(app):
    def service():return Demo(app.state.repository)
    def session(request:Request):return request.cookies.get(COOKIE)
    @app.post('/api/v1/demo/start')
    def start(request:Request,response:Response):
        app.state.repository.limit_auth(request.client.host,'demo.start')
        token=session(request)
        try:value=service().public(token)
        except AccessDenied:
            token=service().start();value=service().public(token)
            response.set_cookie(COOKIE,token,max_age=8*3600,httponly=True,samesite='strict',secure=request.url.scheme=='https',path='/api/v1/demo')
        return value
    @app.get('/api/v1/demo/state')
    def state(token=Depends(session)):return service().public(token)
    @app.post('/api/v1/demo/action')
    def action(data:Action,token=Depends(session)):return service().command(token,data)
    @app.get('/api/v1/demo/arts/{aid}')
    def image(aid:str,token=Depends(session)):return FileResponse(service().file(token,aid),media_type='image/png',filename='filiauto-demo.png')
