"""Private, tenant-scoped welcome preferences and aggregate-only administration."""
from collections import Counter
from datetime import timedelta
from typing import Literal

from fastapi import Depends, HTTPException
from google.cloud import firestore
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .billing import effective
from .product_policy import free_plan
from .repository import now

Niche = Literal['Casa e cozinha', 'Tecnologia', 'Moda', 'Beleza', 'Pets', 'Decoração', 'Variedades', 'Outros']


class Answers(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    experience: Literal['beginner', 'affiliate', 'groups', 'multiple'] | None = None
    niches: list[Niche] = Field(default_factory=list, max_length=8)
    primary: Niche | None = None
    other: str = Field(default='', max_length=60)
    style: Literal['promotional', 'direct', 'detailed', 'custom'] | None = None
    goal: Literal['automation', 'time', 'offers', 'commissions', 'art'] | None = None

    @model_validator(mode='after')
    def check_niches(self):
        if len(set(self.niches)) != len(self.niches) or self.primary is not None and self.primary not in self.niches:
            raise ValueError('Selecione o nicho principal entre os nichos escolhidos.')
        if 'Outros' not in self.niches:
            self.other = ''
        return self


class Update(BaseModel):
    model_config = ConfigDict(extra='forbid')

    revision: int = Field(ge=0)
    step: int = Field(ge=1, le=5)
    action: Literal['progress', 'complete', 'skip']
    answers: Answers


def view(data, eligible):
    return {
        'version': 1, 'eligible': eligible, 'status': data.get('status', 'new'),
        'step': data.get('step', 1), 'revision': data.get('revision', 0),
        'answers': Answers.model_validate(data.get('answers', {})).model_dump(),
    }


def plan_at_entry(platform, tenant, data, tx):
    if data.get('billingManaged'):
        subscription = tenant.collection('billing').document('subscription').get(transaction=tx).to_dict() or {}
        allowed, plan = effective(subscription, now())
        if not allowed:
            plan = free_plan(platform, data, subscription, tx) or {}
    elif data.get('planId'):
        plan = platform.db.collection('plans').document(data['planId']).get(transaction=tx).to_dict() or {}
    else:
        plan = {}
    return {'free': 'free', 'paid': 'pro'}.get(plan.get('access_type'), 'other')


def aggregate(platform):
    counts = {name: Counter() for name in ('niches', 'experience', 'style', 'goal', 'plan', 'abandonment')}
    started = completed = skipped = 0
    cutoff = now() - timedelta(days=7)
    for row in platform.db.collection('affiliateWelcome').stream():
        data = row.to_dict()
        started += 1
        completed += data['status'] == 'complete'
        skipped += data['status'] == 'skipped'
        answers = Answers.model_validate(data.get('answers', {}))
        counts['niches'].update(answers.niches)
        for field in ('experience', 'style', 'goal'):
            value = getattr(answers, field)
            if value:
                counts[field][value] += 1
        counts['plan'][data['entryPlan']] += 1
        if data['status'] == 'skipped' or (data['status'] == 'in_progress' and data['progressAt'] <= cutoff):
            counts['abandonment'][str(data['furthestStep'])] += 1
    if counts['abandonment'].total() < 5:
        counts['abandonment'].clear()
    return {'started': started, 'completed': completed, 'skipped': skipped,
            **{k: dict(v) for k, v in counts.items()}}


def install(app, current_session):
    @app.get('/api/v1/workspaces/{tid}/welcome')
    def get(tid: str, session=Depends(current_session)):
        platform = app.state.repository
        platform.require(session['uid'], tid, owner=True)
        tenant = platform.db.collection('tenants').document(tid)
        row = platform.db.collection('affiliateWelcome').document(tid).get().to_dict() or {}
        return view(row, bool((tenant.get().to_dict() or {}).get('welcomeEligible')))

    @app.put('/api/v1/workspaces/{tid}/welcome')
    def save(tid: str, data: Update, session=Depends(current_session)):
        platform = app.state.repository
        tenant = platform.db.collection('tenants').document(tid)
        ref = platform.db.collection('affiliateWelcome').document(tid)

        @firestore.transactional
        def store(tx):
            platform.require(session['uid'], tid, owner=True, tx=tx)
            tenant_data = tenant.get(transaction=tx).to_dict()
            old = ref.get(transaction=tx).to_dict() or {}
            if data.revision != old.get('revision', 0):
                raise HTTPException(409, 'As preferências mudaram em outra janela. Recarregue para continuar.')
            at = now()
            status = old.get('status')
            terminal = status in {'complete', 'skipped'}
            row = {**old, 'version': 1, 'revision': data.revision + 1,
                   'step': data.step, 'answers': data.answers.model_dump()}
            if not terminal:
                status = {'progress': 'in_progress', 'complete': 'complete', 'skip': 'skipped'}[data.action]
                row.update(status=status, progressAt=at,
                           furthestStep=max(old.get('furthestStep', 1), data.step))
                if status == 'complete':
                    row['completedAt'] = at
            if not old:
                row.update(startedAt=at, entryPlan=plan_at_entry(platform, tenant, tenant_data, tx))
            tx.set(ref, row)
            return view(row, bool(tenant_data.get('welcomeEligible')))

        return store(platform.db.transaction())

    @app.get('/api/v1/platform/affiliate-profile')
    def profile(session=Depends(current_session)):
        platform = app.state.repository
        platform.require_admin(session)
        return aggregate(platform)
