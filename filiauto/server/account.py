"""Self-service profile, independent of operational/financial tenant access."""
from typing import Annotated
from fastapi import Depends
from google.cloud import firestore
from pydantic import Field, StringConstraints
from .models import Command
from .repository import AccessDenied


class ProfileInput(Command):
    display_name: Annotated[str,StringConstraints(strip_whitespace=True,min_length=2,max_length=80)]
    expected_revision: int = Field(ge=0)


def install(app,current_session):
    def public(value,session):
        return {'display_name':value.get('displayName',''),'email':session['email'],
                'created_at':value.get('createdAt'),'revision':value.get('profileRevision',0)}

    @app.get('/api/v1/account/profile')
    def profile(session=Depends(current_session)):
        value=app.state.repository.db.collection('users').document(session['uid']).get().to_dict()
        if value is None:raise AccessDenied
        return public(value,session)

    @app.patch('/api/v1/account/profile')
    def save_profile(data:ProfileInput,session=Depends(current_session)):
        db=app.state.repository.db
        ref=db.collection('users').document(session['uid'])
        @firestore.transactional
        def save(tx):
            value=ref.get(transaction=tx).to_dict()
            if value is None:raise AccessDenied
            if value.get('profileRevision',0)!=data.expected_revision:raise ValueError('Seu perfil mudou. Recarregue antes de salvar novamente.')
            changes={'displayName':data.display_name,'profileRevision':data.expected_revision+1,'profileUpdatedAt':firestore.SERVER_TIMESTAMP}
            tx.update(ref,changes)
            return public({**value,**changes},session)
        return save(db.transaction())
