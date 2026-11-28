"""Resumable setup based on real private records, without external validation claims."""
from typing import Literal
from google.cloud import firestore
from .models import Command
from .repository import AccessDenied,now

class Skip(Command):
    step: Literal['ai','whatsapp','automations','shopee','destinations']
    skipped: bool

class Onboarding:
    def __init__(self,op):self.op=op;self.p=op.platform;self.db=self.p.db
    def tenant(self,uid,tid):
        scope=self.p.tenant_context(uid,tid)
        if scope.role!='owner':raise AccessDenied
        return self.db.collection('tenants').document(tid),scope
    def progress(self,uid,tid):
        tenant,scope=self.tenant(uid,tid);policy=self.p.features(tid)
        if not policy['features'].get('onboarding'):return {'steps':[],'complete':0,'total':3,'available':False,'notice':'A configuração depende dos benefícios disponíveis. Confira Minha assinatura.'}
        state=tenant.collection('settings').document('onboarding').get().to_dict() or {};skipped=state.get('skipped',[])
        def exists(collection,field=None,value=None):
            query=tenant.collection(collection)
            if field:query=query.where(filter=firestore.FieldFilter(field,'==',value))
            return bool(query.limit(1).get())
        shopee=tenant.collection('connections').document('shopee').get().to_dict()
        ai=tenant.collection('settings').document('ai').get().to_dict() or {}
        simulation=exists('channelConnections','provider','simulation')
        brand=tenant.collection('settings').document('brand').get().exists
        values=[('operation','Dê um nome à operação','security',scope.display_name!='Minha operação',False,'Sua operação já existe e tem acesso independente.'),
            ('brand','Sua identidade visual','brand',brand,False,'Defina cores e logomarca para suas próximas ofertas.'),
            ('niches','Escolha seus nichos','destinations',exists('niches','active',True),False,'Organize temas e regras dos produtos que você divulga.'),
            ('shopee','Configure a Shopee','integrations',bool(shopee),False,'Credencial salva não comprova acesso à API. Use somente chave de teste autorizada.'),
            ('ai','IA é opcional','integrations',bool(ai.get('enabled')),True,'É possível trabalhar sem IA. Ativação requer chave de teste, consentimento e limites.'),
            ('whatsapp','Revise os canais disponíveis','integrations',simulation,True,'Somente simulador local nesta versão. Cloud/grupos reais aguardam validação oficial; não há envio real.'),
            ('destinations','Cadastre um destino','destinations',exists('destinations'),False,'Configure fuso, horários, limites e compatibilidade. Cadastro não habilita um canal bloqueado.'),
            ('offer','Sua primeira oferta','composer',exists('offers'),False,'Cole um link ou preencha os dados; confira texto e preço e salve seu rascunho.'),
            ('art','Sua primeira arte','offers',exists('media','kind','art'),False,'Abra uma oferta com foto e gere uma arte pelo compositor, quando você quiser.'),
            ('automations','Rotinas elegíveis','automations',exists('automations'),True,'Rotinas importadas ficam desativadas. Ativação exige consentimento e destino simulado elegível.')]
        values=[v for sid in ('whatsapp','shopee','destinations') for v in values if v[0]==sid]
        steps=[{'id':sid,'title':{'whatsapp':'WhatsApp','shopee':'Shopee','destinations':'Primeiro grupo'}[sid],'module':module,'optional':True,'state':'configured' if done else 'skipped' if sid in skipped else 'pending','description':description} for sid,title,module,done,optional,description in values]
        return {'steps':steps,'complete':sum(s['state']!='pending' for s in steps),'total':len(steps),'available':True,'updatedAt':state.get('updatedAt'),'notice':'Progresso de configuração, não homologação de integrações ou piloto comercial.'}
    def skip(self,uid,tid,data):
        tenant,_=self.tenant(uid,tid);self.p.require(uid,tid,'onboarding',write=True,owner=True)
        ref=tenant.collection('settings').document('onboarding')
        @firestore.transactional
        def save(tx):
            self.p.require(uid,tid,'onboarding',write=True,owner=True,tx=tx)
            old=ref.get(transaction=tx).to_dict() or {};values=set(old.get('skipped',[]))
            if data.skipped:values.add(data.step)
            else:values.discard(data.step)
            tx.set(ref,{'skipped':sorted(values),'updatedAt':now()})
        save(self.db.transaction());return self.progress(uid,tid)

def install(app,current_session):
    from fastapi import Depends
    def service():return Onboarding(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/onboarding')
    def progress(tid:str,session=Depends(current_session)):return service().progress(session['uid'],tid)
    @app.post('/api/v1/workspaces/{tid}/onboarding/skip')
    def skip(tid:str,data:Skip,session=Depends(current_session)):return service().skip(session['uid'],tid,data)
