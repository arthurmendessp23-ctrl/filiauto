"""Definitive product policy: new sandbox catalogue, preserved old snapshots."""
from google.cloud import firestore
from .repository import key,now
from .models import Plan


def policy(p,tx=None):return p.control.document('productPolicy').get(transaction=tx).to_dict() or {}


def free_plan(p,tenant,subscription,tx=None):
    if not tenant.get('freeEligible') or (subscription or {}).get('status')=='suspended':return {}
    pid=policy(p,tx).get('free_plan_id')
    value=p.db.collection('plans').document(pid).get(transaction=tx).to_dict() if pid else None
    return {'id':pid,**value} if value and value.get('active') and value.get('access_type')=='free' else {}


def seed(p):
    if p.profile.name not in {'development','staging'}:raise RuntimeError('Catálogo somente sandbox.')
    scope='' if p.control.id=='platform' else p.control.id+':'
    ids=[key(scope+'filiauto-definitive-v1:'+kind)[:32] for kind in ('free','pro')]
    marker=p.control.document('productPolicy');commercial=p.control.document('commercial')
    @firestore.transactional
    def create(tx):
        previous=marker.get(transaction=tx).to_dict()
        if previous:return previous
        settings=commercial.get(transaction=tx).to_dict() or {}
        old_ids=list(dict.fromkeys(settings.get('published_plan_ids',[])))
        old_refs=[p.db.collection('plans').document(pid) for pid in old_ids if pid not in ids]
        old_values=[r.get(transaction=tx).to_dict() for r in old_refs]
        refs=[p.db.collection('plans').document(pid) for pid in ids]
        existing=[r.get(transaction=tx).exists for r in refs]
        for index,ref in enumerate(refs):
            if existing[index]:continue
            free=index==0
            features={'team':False,'notifications':False,'migration':False,'calendar':False,'support':True,
                'automations':not free,'scout_automatic':not free,'custom_messages':not free,'reports_advanced':not free,'private_bot':False}
            # Only one group/connection is a commercial rule. Other quotas are
            # explicitly demo values until the owner chooses final limits.
            limits={'members':1,'destinations':1 if free else 10,'channel_connections':1 if free else 3,
                'drafts':100 if free else 2000,'arts_per_month':20 if free else 500,'arts_per_day':1000}
            value=Plan(name='Gratuito' if free else 'Filiauto Pro',access_type='free' if free else 'paid',
                monthly_cents=0 if free else 2990,annual_cents=None,trial_days=0 if free else 3,
                features=features,limits=limits,benefits=(['1 grupo','1 conexão WhatsApp','Ofertas e mensagens manuais','Garimpo manual com credencial autorizada','Artes e resultados básicos'] if free else
                    ['Múltiplos grupos e conexões · cotas demonstrativas','Garimpo automático','Automação por canal elegível · somente simulação neste ambiente','Mensagens personalizadas','Mais artes e resultados']),
                description='Gratuito permanente. Cotas não definidas comercialmente são demonstrativas.' if free else 'R$ 29,90/mês provisórios. 3 dias de teste; anual a definir. Cotas demonstrativas.').model_dump()
            value.update({'version':1,'seed':'definitive-v1','createdAt':now(),'updatedAt':now()})
            tx.create(ref,value);tx.create(ref.collection('versions').document('1'),value)
        for ref,value in zip(old_refs,old_values):
            if value:tx.update(ref,{'active':False,'archivedForNewAt':now()})
        tx.set(commercial,{**settings,'published_plan_ids':ids,'recommended_plan_id':ids[1]})
        result={'version':1,'free_plan_id':ids[0],'pro_plan_id':ids[1],'archived_plan_ids':old_ids,'createdAt':now()}
        tx.create(marker,result)
        return result
    result=create(p.db.transaction())
    from .commercial import invalidate_catalogue
    invalidate_catalogue();return result
