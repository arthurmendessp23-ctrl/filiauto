"""Versioned, create-only seeds explicitly authorized for demo sandboxes."""
from google.cloud import firestore
from .repository import key,now
from . import models

PLANS=[('starter','Starter',2990,29900,1,2,300,100),('pro','Pro',5990,59900,3,10,2000,500),('business','Business',9990,99900,5,30,10000,1500)]
BOOTSTRAP_EMAIL='admin@example.test'
def prepare_recipient(platform):
    ref=platform.control.document('bootstrapRecipient')
    @firestore.transactional
    def bind(tx):
        owner=platform.owner_ref.get(transaction=tx);recipient=ref.get(transaction=tx)
        if not owner.exists and not recipient.exists:tx.create(ref,{'emailHash':key(BOOTSTRAP_EMAIL),'preparedAt':now(),'sandbox':True})
    bind(platform.db.transaction())
def seed(platform):
    if platform.profile.name not in {'development','staging'}:raise RuntimeError('Seeds só podem usar sandbox.')
    prepare_recipient(platform)
    db=platform.db;marker=platform.control.document('seed-filiauto2-v1')
    # Test control namespaces must never edit the application's demo catalogue.
    scope='' if platform.control.id=='platform' else platform.control.id+':'
    ids=[key(scope+'filiauto2-sandbox-plan-v1:'+row[0])[:32] for row in PLANS]
    refs=[db.collection('plans').document(pid) for pid in ids]
    commercial=platform.control.document('commercial')
    @firestore.transactional
    def create(tx):
        previous=marker.get(transaction=tx).to_dict()
        if previous:return previous
        existing=[r.get(transaction=tx).exists for r in refs];settings=commercial.get(transaction=tx).to_dict()
        for row,ref,exists in zip(PLANS,refs,existing):
            if exists:continue
            slug,name,monthly,annual,members,destinations,drafts,arts=row
            value=models.Plan(name=name,monthly_cents=monthly,annual_cents=annual,trial_days=7,
                features={'team':True,'automations':slug!='starter'},limits={'members':members,'destinations':destinations,'drafts':drafts,'arts_per_month':arts,'arts_per_day':1000},
                benefits=[f'{drafts:,} ofertas na biblioteca'.replace(',','.'),f'{members} membro(s) por operação',f'{destinations} destinos',f'{arts} solicitações de arte por mês UTC','Garimpo com filtros e cinco famílias de arte','Relatórios de dados importados','Valores e benefícios demonstrativos · sem cobrança real']).model_dump()
            value.update({'version':1,'createdAt':now(),'updatedAt':now(),'seed':'filiauto2-v1','description':'Plano demonstrativo do sandbox. Integrações externas aguardam validação.'})
            tx.create(ref,value);tx.create(ref.collection('versions').document('1'),value)
        # Existing marketing/price choices are never overwritten, including empty catalogues.
        if settings is None:tx.create(commercial,{'published_plan_ids':ids,'recommended_plan_id':ids[1]})
        value={'version':1,'plan_ids':ids,'createdAt':now(),'existing_commercial_preserved':settings is not None}
        tx.create(marker,value);return value
    result=create(db.transaction())
    from .commercial import invalidate_catalogue
    invalidate_catalogue();return result
