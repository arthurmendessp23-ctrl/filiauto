"""Durable admission control for Shopee GraphQL calls from backend and worker."""
from contextlib import contextmanager
from datetime import timedelta
import secrets

from google.cloud import firestore

from .repository import now
from .shopee import RequestWait

WINDOW = timedelta(seconds=10)
BURST = 12
CONCURRENT = 2
LEASE = timedelta(seconds=45)


def capacity(state,instant):
    leases={key:value for key,value in state.get('leases',{}).items() if value>instant}
    starts=[at for at in state.get('starts',[]) if at>instant-WINDOW]
    return leases,starts


def availability(tenant,instant):
    if not tenant.collection('connections').document('shopee').get().exists:
        return {'status':'not_configured','slots':0}
    state=tenant.collection('usage').document('shopee-traffic').get().to_dict() or {}
    retry=state.get('retryAt')
    if retry and retry>instant:return {'status':'shopee_rate','retry_at':retry,'slots':0}
    leases,starts=capacity(state,instant)
    slots=max(0,min(CONCURRENT-len(leases),BURST-len(starts)))
    return {'status':'available' if slots else 'shopee_busy','slots':slots}


@contextmanager
def request_slot(platform, uid, tid, encrypted, *, reserve=None):
    tenant=platform.db.collection('tenants').document(tid)
    ref=tenant.collection('usage').document('shopee-traffic')
    token=secrets.token_hex(12)
    platform.actor_active(uid)

    @firestore.transactional
    def claim(tx):
        platform.require(uid,tid,'integrations',write=True,tx=tx)
        connection=tenant.collection('connections').document('shopee').get(transaction=tx).to_dict() or {}
        if connection.get('encrypted')!=encrypted:raise ValueError('A integração mudou. Refaça a pesquisa.')
        state=ref.get(transaction=tx).to_dict() or {}
        instant=now()
        if state.get('retryAt',instant)>instant:
            raise RequestWait('shopee_rate',state['retryAt'],state.get('evidence'))
        leases,starts=capacity(state,instant)
        if len(leases)>=CONCURRENT or len(starts)>=BURST:
            raise RequestWait('shopee_busy',max(instant+timedelta(seconds=2),starts[0]+WINDOW if len(starts)>=BURST else instant))
        if reserve:reserve(tx)
        tx.set(ref,{**state,'leases':{**leases,token:instant+LEASE},'starts':starts+[instant]})

    claim(platform.db.transaction())
    limited=None
    try:
        yield
    except RequestWait as error:
        if error.code=='shopee_rate':limited=error
        raise
    finally:
        @firestore.transactional
        def release(tx):
            state=ref.get(transaction=tx).to_dict() or {}
            changes={f'leases.{token}':firestore.DELETE_FIELD}
            if limited and limited.retry_at>state.get('retryAt',now()):
                changes.update(retryAt=limited.retry_at,evidence=limited.evidence)
            if state:tx.update(ref,changes)
        release(platform.db.transaction())
