"""Incomplete links are pending records, never fake zero-price products."""
from fastapi import Depends
from google.cloud import firestore
from pydantic import Field
from .models import Command
from .repository import key,now
from .operations import identifier

class PendingLink(Command):
    url:str=Field(min_length=10,max_length=2000)

def install(app,current_session):
    @app.post('/api/v1/workspaces/{tid}/pending-links')
    def save(tid:str,data:PendingLink,session=Depends(current_session)):
        from .short_links import validate
        validate(data.url);p=app.state.repository;uid=session['uid'];p.require(uid,tid,'offers',write=True)
        tenant=p.db.collection('tenants').document(tid);ref=tenant.collection('pendingOffers').document(key(uid+':'+data.url)[:32])
        @firestore.transactional
        def create(tx):
            p.require(uid,tid,'offers',write=True,tx=tx)
            previous=ref.get(transaction=tx).to_dict()
            count=tenant.collection('pendingOffers').where(filter=firestore.FieldFilter('state','==','pending')).count().get(transaction=tx)[0][0].value
            if previous:return {'id':ref.id,**previous}
            if count>=p.features(tid,tx)['limits'].get('drafts',1000):raise ValueError('Limite de links pendentes atingido.')
            value={'url':data.url,'actor':uid,'state':'pending','createdAt':now()}
            tx.create(ref,value);return {'id':ref.id,**value}
        return create(p.db.transaction())
    @app.get('/api/v1/workspaces/{tid}/pending-links')
    def page(tid:str,before:str='',session=Depends(current_session)):
        p=app.state.repository;p.require(session['uid'],tid,'offers');col=p.db.collection('tenants').document(tid).collection('pendingOffers')
        query=col.where(filter=firestore.FieldFilter('state','==','pending')).order_by('createdAt',direction='DESCENDING').order_by('__name__')
        if before:
            cursor=col.document(identifier(before)).get()
            if not cursor.exists:raise ValueError('Página indisponível.')
            query=query.start_after(cursor)
        rows=list(query.limit(21).stream())
        return {'items':[{'id':r.id,**r.to_dict()} for r in rows[:20]],'next_cursor':rows[19].id if len(rows)>20 else None}
