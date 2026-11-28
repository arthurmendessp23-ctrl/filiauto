"""Public allowlisted catalogue and sandbox acquisition; no real sales transport."""
from typing import Literal
import time,threading
from pydantic import Field
from google.cloud import firestore
from .models import Command
from .repository import AccessDenied,now

_cache={};_version=0;_lock=threading.Lock()
def invalidate_catalogue():
    global _version
    with _lock:_version+=1;_cache.clear()

class Settings(Command):
    support_whatsapp: str = Field(default='',max_length=15,pattern=r'^[1-9][0-9]{7,14}$|^$')
    platform_name: str = Field(default='Filiauto',min_length=1,max_length=40)
    description: str = Field(default='Encontre produtos da Shopee, prepare ofertas personalizadas e organize a divulgação dos seus links de afiliado em uma única plataforma.',max_length=240)
    recommended_plan_id: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$')
    faq: list[dict[str,str]] = Field(default_factory=list,max_length=15)
    social_links: list[dict[str,str]] = Field(default_factory=list,max_length=6)
    legal_notice: str = Field(default='',max_length=2000)
    registration_open: bool = True
    maintenance: bool = False
    notice: str = Field(default='Ambiente de teste. Pagamentos e envios reais desativados.',max_length=300)
    contact_email: str = Field(default='',max_length=254,pattern=r'^(?:[^\s@]+@[^\s@]+\.[^\s@]+)?$')
    published_plan_ids: list[str] = Field(default_factory=list,max_length=30)

class Commercial:
    def __init__(self,p):self.p=p;self.db=p.db;self.ref=p.control.document('commercial')
    def settings(self,tx=None):return Settings(**(self.ref.get(transaction=tx).to_dict() or {}))
    def public(self):
        cache_key=(self.p.profile.project,self.ref.path)
        with _lock:
            generation=_version;cached=_cache.get(cache_key)
            if cached and cached[0]>time.monotonic():return cached[1]
        settings=self.settings();plans=[]
        for pid in settings.published_plan_ids:
            data=self.db.collection('plans').document(pid).get().to_dict()
            if data and data.get('active'):
                plans.append({'id':pid,**{k:data[k] for k in ('access_type','name','description','monthly_cents','annual_cents','benefits','limits','features','trial_days','version','seed') if k in data}})
        result={**settings.model_dump(exclude={'published_plan_ids'}),'plans':plans,'sandbox':True,'production_locked':True,
            'capabilities':{'real_payments':False,'real_whatsapp':False,'shopee_homologated':False,'conversions_api':False}}
        with _lock:
            if generation==_version:
                if len(_cache)>=64:_cache.pop(next(iter(_cache)))
                _cache[cache_key]=(time.monotonic()+15,result)
        return result
    def selection(self,plan_id,interval):
        settings=self.settings()
        if not settings.registration_open or settings.maintenance:raise ValueError('Novos cadastros estão fechados. Contas existentes continuam podendo entrar.')
        from .product_policy import policy
        product=policy(self.p)
        if not plan_id and product:plan_id=product['free_plan_id'];interval='monthly'
        if not plan_id:return {'plan_id':None,'interval':interval,'version':None}
        if plan_id not in settings.published_plan_ids:raise ValueError('Escolha um plano disponível na página de planos.')
        data=self.db.collection('plans').document(plan_id).get().to_dict()
        if not data or not data.get('active') or data.get('monthly_cents' if interval=='monthly' else 'annual_cents') is None:raise ValueError('O plano ou período não está disponível. Atualize a seleção.')
        return {'plan_id':plan_id,'interval':interval,'version':data['version'],**({'free_fallback':product['free_plan_id']} if product else {})}
    def save(self,session,data):
        self.p.require_admin(session)
        from urllib.parse import urlsplit
        if any(set(q)!={'question','answer'} or not 1<=len(q['question'])<=160 or not 1<=len(q['answer'])<=1000 for q in data.faq):raise ValueError('Revise as perguntas e respostas públicas.')
        for link in data.social_links:
            if set(link)!={'label','url'} or not 1<=len(link['label'])<=40 or len(link['url'])>500:raise ValueError('Revise os links públicos.')
            parsed=urlsplit(link['url'])
            if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.port or parsed.hostname in {'localhost','127.0.0.1','::1'}:raise ValueError('Use links públicos HTTPS sem credenciais.')
        if data.recommended_plan_id and data.recommended_plan_id not in data.published_plan_ids:raise ValueError('Destaque somente um plano publicado.')
        from .operations import identifier
        if len(set(data.published_plan_ids))!=len(data.published_plan_ids):raise ValueError('Selecione cada plano uma vez.')
        @firestore.transactional
        def save(tx):
            for pid in data.published_plan_ids:
                plan=self.db.collection('plans').document(identifier(pid)).get(transaction=tx).to_dict()
                if not plan or not plan.get('active'):raise ValueError('Publique somente planos ativos existentes.')
            tx.set(self.ref,data.model_dump())
            tx.create(self.db.collection('platformAudit').document(),{'actor':session['uid'],'action':'commercial.updated','target':'commercial','at':now()})
        save(self.db.transaction());invalidate_catalogue();return self.public()

def install(app,current_session):
    from fastapi import Depends
    from fastapi.responses import FileResponse
    from pathlib import Path
    @app.get('/api/v1/public/demo/products/{name}/image')
    def demo_image(name:str):
        if name not in {'phone','appliance','sneaker','beauty','headphones'}:raise AccessDenied
        return FileResponse(Path(__file__).resolve().parents[1]/'tests'/'fixtures'/(name+'.jpg'),media_type='image/jpeg')
    def service():return Commercial(app.state.repository)
    @app.get('/api/v1/public/commercial')
    def public():return service().public()
    @app.get('/api/v1/platform/commercial')
    def config(session=Depends(current_session)):
        app.state.repository.require_admin(session);return service().settings().model_dump()
    @app.put('/api/v1/platform/commercial')
    def save(data:Settings,session=Depends(current_session)):return service().save(session,data)
    @app.get('/api/v1/workspaces/{tid}/acquisition')
    def acquisition(tid:str,session=Depends(current_session)):
        scope=app.state.repository.tenant_context(session['uid'],tid)
        if scope.role!='owner':raise AccessDenied
        value=app.state.repository.db.collection('tenants').document(tid).get().to_dict()
        from .billing import effective
        sub=app.state.repository.db.collection('tenants').document(tid).collection('billing').document('subscription').get().to_dict()
        allowed=effective(sub,now())[0] if value.get('billingManaged') else (not value.get('trialEndsAt') or value['trialEndsAt']>now())
        from .product_policy import free_plan
        fallback=free_plan(app.state.repository,value,sub)
        if not allowed and fallback:allowed=True
        override=value.get('billingOverride') or {}
        if override.get('until') and override['until']>now():allowed=override['status']=='active'
        return {'selection':value.get('acquisition'),'financial_access':allowed,'managed':bool(value.get('billingManaged'))}
