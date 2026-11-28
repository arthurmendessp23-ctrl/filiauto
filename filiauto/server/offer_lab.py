"""Admin MFA sandbox for inspecting the selection engine. Never imports delivery."""
from datetime import timedelta
from io import BytesIO
import json
import re
import time
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, Depends
from fastapi.responses import Response
from google.cloud import firestore
import httpx
from pydantic import Field, model_validator

from . import shopee
from .models import Command
from .offer_prices import histories, record
from .offer_media import MEDIA_WAIT, PhotoUnavailable, download
from .offer_selection import VERSION, WEIGHTS, evaluate, fingerprint, select, summarize
from .repository import AccessDenied, key, now
from .scout import candidate
from .scout_niches import classify, guidance, known, terms
from .selection_ai import Advice, AdvisorConfig, PROVIDERS, Provider, availability, estimate, hints, payload


LABELS = ('Escorredor de louças','Frigideira panquequeira','Panela de pressão antiaderente',
          'Panela de pressão 4,5 litros','Panela de pressão 7 litros','Chaleira elétrica',
          'Chaleira elétrica inox','Frigideira elétrica','Estante organizadora')
SCENARIOS = {'cozinha':LABELS, 'tecnologia':('Teclado mecânico', 'Mouse sem fio', 'Fone de ouvido'),
             'moda':('Blusa de algodão','Vestido de viscose','Tênis casual'),
             'beleza':('Protetor solar','Shampoo cabelo','Batom'), 'pets':('Comedouro para cachorro','Coleira pet','Areia sanitária')}


class ProviderInput(Command):
    config: AdvisorConfig
    secret: str = Field('',max_length=1024)


class CatalogueInput(Command):
    app_id: str = Field(min_length=1,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
    secret: str = Field(min_length=1,max_length=500)


class ModelChoice(Command):
    provider: Provider
    model: str = Field('',max_length=100,pattern=r'^[a-zA-Z0-9_./:-]*$')


class RunInput(Command):
    niche: str = Field('Casa e Cozinha',min_length=1,max_length=70)
    keyword: str = Field('',max_length=80)
    minimum_cents: int = Field(0,ge=0,le=100000000)
    maximum_cents: int = Field(100000000,ge=1,le=100000000)
    minimum_rate: float = Field(0,ge=0,le=100)
    maximum_candidates: int = Field(12,ge=1,le=40)
    tokens_total: int = Field(24000,ge=1000,le=96000)
    mode: Literal['econômico','inteligente','aprofundado'] = 'econômico'
    source: Literal['fixture','shopee'] = 'fixture'
    models: list[ModelChoice] = Field(default_factory=list,max_length=4)
    authorize_paid: bool = False
    authorize_catalogue: bool = False

    @model_validator(mode='after')
    def validate_range(self):
        if not known(self.niche) or self.minimum_cents>self.maximum_cents:
            raise ValueError('Confira o nicho e a faixa de preço.')
        if len({(m.provider,m.model) for m in self.models})!=len(self.models):
            raise ValueError('Selecione modelos distintos.')
        return self


class WeightsInput(Command):
    weights: dict[str,int]


def scenario(niche):
    from .scout_niches import policy
    rule=policy(niche)
    names=SCENARIOS.get(rule.aliases[0]) if rule else tuple(name for values in SCENARIOS.values() for name in values[:2])
    return [{'name':name,'product_key':f'0:{i+1}','price_cents':5000,'price_scope':'single',
             'affiliate_link_provided':True,'source':'fixture'} for i,name in enumerate(names or LABELS)]


class Lab:
    def __init__(self, platform, uid):
        self.p=platform
        self.uid=uid
        self.db=platform.db
        self.root=platform.control.document('offerLab').collection('owners').document(key(uid))

    def provider(self, choice):
        ref=self.root.collection('providers').document(choice.provider)
        saved=ref.get().to_dict() or {}
        if not saved:raise ValueError('Configure o provedor no Laboratório antes de usá-lo.')
        config=AdvisorConfig(**saved['config'])
        return ref,saved,config.model_copy(update={'model':choice.model or config.model})

    def stop(self, ref):
        @firestore.transactional
        def stop_run(tx):
            row=ref.get(transaction=tx).to_dict() or {}
            if row.get('status')=='running':
                tx.update(ref,{'status':'cancelado','ended':now()})
        stop_run(self.db.transaction())

    def start(self, config, background):
        if config.source=='shopee' and not config.authorize_catalogue:
            raise ValueError('Autorize a consulta real à Shopee para esta execução.')
        if any(choice.provider!='ollama' for choice in config.models) and not config.authorize_paid:
            raise ValueError('Autorize o custo potencial desta execução após consultar a estimativa.')
        providers=[]
        for choice in config.models:
            ref,saved,settings=self.provider(choice)
            if not settings.model:raise ValueError('Informe um modelo para análise.')
            providers.append((ref,saved,settings.model_copy(update={'mode':config.mode})))
        ref=self.root.collection('runs').document(uuid4().hex)
        @firestore.transactional
        def create(tx):
            prior=self.root.get(transaction=tx).to_dict() or {}
            if prior.get('active'):
                previous=self.root.collection('runs').document(prior['active']).get(transaction=tx)
                state=previous.to_dict() or {}
                if state.get('status')=='running':
                    if state.get('started',now())>now()-timedelta(minutes=6):raise ValueError('Já existe uma análise em andamento.')
                    tx.update(previous.reference,{'status':'falha','ended':now(),'failure':'Execução interrompida.'})
            tx.set(self.root,{'active':ref.id},merge=True)
            tx.create(ref,{'status':'running','started':now(),'filters':config.model_dump(exclude={'authorize_paid','authorize_catalogue'}),
                           'events':[],'metrics':{},'version':VERSION})
        create(self.db.transaction())
        background.add_task(self.execute,ref,config,providers)
        return {'id':ref.id}

    def live_catalogue(self, config, active, log):
        if self.p.profile.name!='development':raise ValueError('Consulta real disponível apenas em desenvolvimento.')
        saved=self.root.collection('providers').document('shopee').get().to_dict() or {}
        if not saved.get('encrypted'):raise ValueError('Cadastre uma credencial Shopee independente para o Laboratório.')
        credentials=json.loads(self.p.vault.decrypt(self.uid+':lab:shopee',saved['encrypted']))
        cooldown=self.root.collection('usage').document('shopee')
        if (cooldown.get().to_dict() or {}).get('until',now())>now():raise ValueError('A Shopee ainda está em espera.')
        pool={}
        requests=0
        found=0
        last_request=0
        keywords=[config.keyword] if config.keyword else terms(config.niche,[])
        def request(call,*args):
            nonlocal requests,last_request
            time.sleep(max(0,1-(time.monotonic()-last_request)))
            if not active():raise ValueError('Análise cancelada.')
            requests+=1
            last_request=time.monotonic()
            try:return call(*args,credentials)
            except shopee.RequestWait as error:
                cooldown.set({'until':error.retry_at})
                raise ValueError('A Shopee limitou as consultas. A espera foi registrada.') from None
        for keyword in keywords[:3]:
            if not active():return [],requests,found,len(pool)
            response=request(shopee.search,keyword,1)
            found+=len(response['nodes'])
            log('catálogo',len(response['nodes']))
            for item in map(candidate,response['nodes']):
                if item:pool.setdefault(item['product_key'],item)
        selected=list(pool.values())[:min(config.maximum_candidates,12)]
        final=[]
        for item in selected:
            if not active():break
            if classify(config.niche,item)!='compatible':
                final.append(item)
                continue
            try:fresh=request(shopee.lookup,item['product_url'])
            except shopee.ProductNotReturned:continue
            fresh.update(product_key=item['product_key'],verifiedAt=now(),affiliate_link_provided=item['affiliate_link_provided'])
            fresh['image_urls']=list(dict.fromkeys([*(fresh.get('image_urls') or []),*(item.get('image_urls') or [])]))
            @firestore.transactional
            def save(tx):
                record(self.root.collection('prices'),fresh,fresh['verifiedAt'],tx)
            save(self.db.transaction())
            final.append(fresh)
            log('preço confirmado',len(final))
        return final,requests,found,len(pool)

    def execute(self, ref, config, providers):
        instant=time.monotonic()
        def active():
            return (ref.get().to_dict() or {}).get('status')=='running'
        def log(stage,count=0,*,product=None,reason=None):
            if active():ref.update({'events':firestore.ArrayUnion([{'at':now(),'stage':stage,'count':count,
                                                                  **({'product':product} if product else {}),
                                                                  **({'reason':reason} if reason else {})}])})
        def finish(status,**fields):
            @firestore.transactional
            def save(tx):
                if (ref.get(transaction=tx).to_dict() or {}).get('status')=='running':
                    tx.update(ref,{'status':status,'ended':now(),'elapsed_ms':round((time.monotonic()-instant)*1000),**fields})
            save(self.db.transaction())
        try:
            log('pesquisa iniciada')
            calls=0
            if config.source=='fixture':
                candidates=scenario(config.niche)
                if config.keyword:candidates=[item for item in candidates if config.keyword.casefold() in item['name'].casefold()]
                found=unique_count=len(candidates)
            else:candidates,calls,found,unique_count=self.live_catalogue(config,active,log)
            if not active():return
            log('produtos encontrados',found)
            unique={item['product_key']:item for item in candidates}
            items=[(identifier,item) for identifier,item in unique.items()
                   if config.minimum_cents<=item['price_cents']<=config.maximum_cents
                   and (not config.minimum_rate or (item.get('rate_percent') or 0)>=config.minimum_rate)][:config.maximum_candidates]
            for _,item in items:item.setdefault('verifiedAt',now() if config.source=='fixture' else None)
            compatible=sum(classify(config.niche,item)=='compatible' for _,item in items)
            log('compatíveis com o nicho',compatible)
            history=histories(self.db,self.root.collection('prices'),items,now()) if config.source=='shopee' else {}
            weights=(self.p.control.document('offerSelection').get().to_dict() or {}).get('weights') or WEIGHTS
            have_history=sum(bool(history.get(identifier,[]) and evaluate(item,config.niche,[],history[identifier],now(),weights)['price']['samples'])
                             for identifier,item in items)
            log('histórico comparável',have_history)
            stamp=now()
            from PIL import Image
            from .operations import promotional_message
            photos={}
            events={'found':'Imagem encontrada','url_valid':'URL de imagem validada','download':'Download da imagem iniciado',
                    'ready':'Imagem validada e pronta para transporte','failure':'Falha ao preparar a imagem'}
            for identifier,item in items:
                if not active():return
                if classify(config.niche,item)!='compatible':continue
                try:
                    raw=download([item.get('image_url'),*(item.get('image_urls') or [])],
                                 lambda stage,reason:log(events[stage],product=identifier,reason=reason))
                    with Image.open(BytesIO(raw)) as picture:
                        picture.thumbnail((320,320),Image.Resampling.LANCZOS)
                        preview=BytesIO()
                        picture.save(preview,'PNG')
                    ref.collection('photos').document(key(identifier)).set({'png':preview.getvalue()})
                    photos[identifier]=True
                except PhotoUnavailable as error:
                    log('Produto sem mídia válida',product=identifier,reason=error.code)
            selectable=items if config.source=='fixture' else [(identifier,item) for identifier,item in items
                                                                if photos.get(identifier) and item.get('verifiedAt')]
            chosen,results=select(selectable,config.niche,[],history,stamp,8,weights)
            for identifier,item in items:
                if identifier not in results:
                    value=evaluate(item,config.niche,[],history.get(identifier,()),stamp,weights)
                    if value['status']=='elegível':value['status']='imagem_indisponível'
                    results[identifier]=value
            log('seleção nativa concluída',len(chosen))
            baselines={identifier:evaluate(item,config.niche,[],history.get(identifier,()),stamp,weights) for identifier,item in items}
            advisor_input=[(identifier,payload(item,baselines[identifier])) for identifier,item in items]
            comparisons=[]
            remaining_tokens=config.tokens_total
            for provider_ref,saved,settings in providers:
                if not active():return
                secret=self.p.vault.decrypt(self.uid+':lab:'+settings.provider,saved['encrypted']) if saved.get('encrypted') else ''
                decisions,stats=Advice(self.db,provider_ref,settings,secret,saved['revision']).run(
                    advisor_input,authorized=config.authorize_paid and self.p.profile.name=='development',run_budget=remaining_tokens,
                    progress=log,active=active,niche_guide=guidance(config.niche))
                remaining_tokens-=stats.get('reserved_tokens',0)
                compared,_=select(selectable,config.niche,[],history,stamp,8,weights,hints(decisions))
                truth={identifier:assessment['status']=='elegível' for identifier,assessment in baselines.items()}
                agreement=[(value['decision']=='aprovar')==truth[identifier] for identifier,value in decisions.items() if value['decision']!='incerto']
                comparisons.append({'model':settings.model,'provider':settings.provider,'stats':stats,'selected':compared,
                    'approved':sum(x['decision']=='aprovar' for x in decisions.values()),
                    'rejected':sum(x['decision']=='rejeitar' for x in decisions.values()),
                    'agreement':round(sum(agreement)/len(agreement)*100) if agreement else None,'decisions':decisions})
                log('análise de modelo concluída',len(decisions))
            for model in comparisons:
                consistency=[decision['decision']==other['decisions'][identifier]['decision']
                             for other in comparisons if other is not model for identifier,decision in model['decisions'].items()
                             if identifier in other['decisions']]
                supported=[{'relevante':baselines[identifier]['status']=='elegível',
                            'repetitivo':bool(results[identifier]['reasons']),
                            'preço_sem_evidência':baselines[identifier]['price']['status']=='insuficiente',
                            'dados_insuficientes':baselines[identifier]['status']=='inconclusivo',
                            'fora_do_nicho':baselines[identifier]['status']=='incompatível'}[decision['reason']]
                           for identifier,decision in model['decisions'].items()]
                model['consistency']=round(sum(consistency)/len(consistency)*100) if consistency else None
                model['supported_reasons']=round(sum(supported)/len(supported)*100) if supported else None
            products=[]
            for identifier,item in items:
                value=results[identifier]
                photo=bool(photos.get(identifier))
                preview=promotional_message({**item,'url':item.get('url') or ''})
                products.append({'id':identifier,'name':item['name'],'photo':photo,'message_preview':preview,
                                 'media_status':'Mídia pronta para transporte' if photo else MEDIA_WAIT,
                                 'price_cents':item['price_cents'],'commission_cents':item.get('commission_cents'),
                                 'rating':item.get('rating'),'rating_count':item.get('rating_count'),'sales':item.get('sales'),
                                 'advertised_discount':item.get('discount_percent'),**value})
            summary=summarize(results)
            log('análise concluída',len(chosen))
            finish('concluído',products=products,selected=chosen,comparisons=comparisons,weights=weights,
                   metrics={'encontrados':found,'únicos':unique_count,'compatíveis':compatible,
                   'com histórico':have_history,'quedas confirmadas':sum((v['price']['change_percent'] or 0)>0 for v in results.values()),
                   'repetitivos':summary.get('repetição',0),'rejeitados por qualidade':summary.get('qualidade',0),
                   'analisados por modelos':len({identifier for row in comparisons for identifier in row['decisions']}),
                   'selecionados':len(chosen),'mídia validada':len(photos),'chamadas':calls+sum(row['stats']['calls'] for row in comparisons)})
        except (ValueError, KeyError, TypeError, httpx.HTTPError):
            log('análise interrompida')
            finish('falha',failure='A fonte ou a configuração não permitiu concluir a análise.')


def save_provider(p, uid, ref, scope, config, secret):
    if config.provider=='none' and scope=='lab':raise ValueError('Motor nativo não requer credencial.')
    if config.provider!='none' and (not config.model or (scope=='lab' and config.allow_paid)):
        raise ValueError('Informe o modelo. O Laboratório exige autorização a cada análise.')
    @firestore.transactional
    def update(tx):
        current=ref.get(transaction=tx).to_dict() or {}
        if scope=='tenant' and 'uses' in current:
            raise ValueError('Use a aba Inteligência artificial para alterar a configuração.')
        encrypted=current.get('encrypted') if current.get('config',{}).get('provider')==config.provider else None
        if secret and config.provider not in {'none','ollama'}:
            encrypted=p.vault.encrypt(uid,secret.strip())
        tx.set(ref,{'config':config.model_dump(),'encrypted':encrypted,'revision':uuid4().hex})
    update(p.db.transaction())


def install(app, current_session):
    def platform():return app.state.repository
    base='/api/v1/platform/offer-lab'
    def lab(session=Depends(current_session)):
        platform().require_admin(session)
        return Lab(platform(),session['uid'])
    def run_ref(service,run_id):
        if not re.fullmatch(r'[a-f0-9]{32}',run_id):raise AccessDenied
        return service.root.collection('runs').document(run_id)

    @app.get(base)
    def dashboard(service=Depends(lab)):
        runs=service.root.collection('runs').order_by('started',direction='DESCENDING').limit(20).stream()
        providers={row.id:row.to_dict().get('config',{}) for row in service.root.collection('providers').stream() if row.id in PROVIDERS}
        weights=(platform().control.document('offerSelection').get().to_dict() or {}).get('weights') or WEIGHTS
        return {'providers':providers,'weights':weights,'runs':[{'id':row.id,**{k:row.get(k) for k in ('started','status','filters','metrics','version')}} for row in runs]}
    @app.put(base+'/weights')
    def weights(data:WeightsInput,service=Depends(lab)):
        if set(data.weights)!=set(WEIGHTS) or sum(data.weights.values())!=100 or any(v<0 for v in data.weights.values()) or data.weights['niche']<10:
            raise ValueError('Use os seis pesos, total de 100, com pelo menos 10 para relevância no nicho.')
        platform().control.document('offerSelection').set({'weights':data.weights})
        return {'saved':True}
    @app.put(base+'/provider')
    def provider(data:ProviderInput,service=Depends(lab)):
        save_provider(platform(),service.uid+':lab:'+data.config.provider,service.root.collection('providers').document(data.config.provider),'lab',data.config,data.secret)
        return {'saved':True}
    @app.put(base+'/shopee')
    def shopee_settings(data:CatalogueInput,service=Depends(lab)):
        encrypted=platform().vault.encrypt(service.uid+':lab:shopee',json.dumps(data.model_dump()))
        service.root.collection('providers').document('shopee').set({'encrypted':encrypted})
        return {'saved':True}
    @app.post(base+'/test')
    def test_model(choice:ModelChoice,service=Depends(lab)):
        platform().limit_auth(service.uid,'ai.connection')
        _,saved,config=service.provider(choice)
        secret=platform().vault.decrypt(service.uid+':lab:'+config.provider,saved['encrypted']) if saved.get('encrypted') else ''
        try:confirmed=availability(config.provider,config.model,secret)
        except (httpx.HTTPError, ValueError, TypeError, KeyError):confirmed=False
        return {'accessible':confirmed,'structured_verified':False}
    @app.post(base+'/estimate')
    def estimate_run(data:RunInput,service=Depends(lab)):
        result=[]
        for choice in data.models:
            _,_,config=service.provider(choice)
            config=config.model_copy(update={'mode':data.mode})
            from .selection_ai import MODES
            cap=min(data.maximum_candidates,MODES[data.mode])
            result.append({'provider':config.provider,'model':config.model,'estimate_usd':estimate(config,cap),
                           'estimated_input_tokens':600+cap*720,'estimated_output_tokens':700,'potentially_paid':config.provider!='ollama'})
        return result
    @app.post(base+'/runs')
    def start(data:RunInput, background:BackgroundTasks, service=Depends(lab)):
        platform().limit_auth(service.uid,'ai.connection')
        return service.start(data,background)
    @app.get(base+'/runs/{run_id}')
    def details(run_id:str,service=Depends(lab)):
        data=run_ref(service,run_id).get().to_dict()
        if not data:raise AccessDenied
        if data['status']=='running' and data['started']<now()-timedelta(minutes=6):
            data.update(status='falha',failure='Execução interrompida.')
        return {'id':run_id,**data,'products':[{**item,'photo':bool(item['photo'])} for item in data.get('products',[])]}
    @app.get(base+'/runs/{run_id}/products/{product_id}/photo')
    def photo(run_id:str,product_id:str,service=Depends(lab)):
        ref=run_ref(service,run_id)
        data=ref.get().to_dict() or {}
        if not any(item['id']==product_id and item['photo'] for item in data.get('products',[])):raise AccessDenied
        image=ref.collection('photos').document(key(product_id)).get().to_dict() or {}
        if not image.get('png'):raise AccessDenied
        return Response(image['png'],media_type='image/png')
    @app.post(base+'/runs/{run_id}/stop')
    def stop(run_id:str,service=Depends(lab)):
        service.stop(run_ref(service,run_id))
        return {'stopped':True}

    @app.get('/api/v1/workspaces/{tid}/offer-advisor')
    def tenant_get(tid:str,session=Depends(current_session)):
        platform().require(session['uid'],tid,'integrations',owner=True)
        saved=platform().db.collection('tenants').document(tid).collection('settings').document('offerAdvisor').get().to_dict() or {}
        return {'config':AdvisorConfig(**saved.get('config',{})),'configured':bool(saved.get('encrypted'))}
    @app.put('/api/v1/workspaces/{tid}/offer-advisor')
    def tenant_save(tid:str,data:ProviderInput,session=Depends(current_session)):
        platform().require(session['uid'],tid,'integrations',write=True,owner=True)
        platform().require(session['uid'],tid,'ai',write=True)
        ref=platform().db.collection('tenants').document(tid).collection('settings').document('offerAdvisor')
        save_provider(platform(),tid+':offerAdvisor',ref,'tenant',data.config,data.secret)
        return {'saved':True}
    @app.post('/api/v1/workspaces/{tid}/offer-advisor/test')
    def tenant_test(tid:str,session=Depends(current_session)):
        platform().require(session['uid'],tid,'integrations',owner=True)
        platform().require(session['uid'],tid,'ai')
        platform().limit_auth(session['uid'],'ai.connection')
        ref=platform().db.collection('tenants').document(tid).collection('settings').document('offerAdvisor')
        saved=ref.get().to_dict() or {}
        config=AdvisorConfig(**saved.get('config',{}))
        if config.provider=='none':return {'accessible':False}
        secret=platform().vault.decrypt(tid+':offerAdvisor',saved['encrypted']) if saved.get('encrypted') else ''
        try:confirmed=availability(config.provider,config.model,secret)
        except (httpx.HTTPError, ValueError, TypeError, KeyError):confirmed=False
        return {'accessible':confirmed,'structured_verified':False}
