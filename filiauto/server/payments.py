"""Local PSP adapter: no HTTP transport, real payment instruments or card data."""
from typing import Protocol
import secrets
from google.cloud import firestore
from .operations import identifier
from .repository import now,AccessDenied

class PaymentProvider(Protocol):
    def get(self,payment_id,tx=None):...
    def transition(self,payment_id,status,refund_cents=0):...

class Simulator:
    methods=('pix','card','boleto')
    name='simulation'
    def __init__(self,platform):
        self.p=platform;self.db=platform.db
        if platform.profile.name not in {'development','staging'}:raise RuntimeError('Simulador indisponível neste ambiente.')
    def get(self,payment_id,tx=None):
        value=self.db.collection('paymentSimulator').document(identifier(payment_id)).get(transaction=tx).to_dict()
        if not value:raise AccessDenied
        return value
    def transition(self,payment_id,status,refund_cents=0):
        ref=self.db.collection('paymentSimulator').document(identifier(payment_id));event_id=secrets.token_hex(16)
        @firestore.transactional
        def change(tx):
            value=self.get(payment_id,tx)
            if status in {'paid','failed','cancelled'}:
                if value['status']==status:return value['version']
                if value['status']!='pending':raise ValueError('A tentativa já foi encerrada pelo provedor simulado.')
                changes={'status':status,'version':value['version']+1}
                if status=='paid':changes['paidAt']=now()
            else:
                if value['status'] not in {'paid','partially_refunded','refunded'} or not value['refunded_cents']<=refund_cents<=value['amount_cents']:raise ValueError('Confira o total acumulado de reembolso.')
                if value['refunded_cents']==refund_cents:return value['version']
                changes={'status':'refunded' if refund_cents==value['amount_cents'] else 'partially_refunded','refunded_cents':refund_cents,'version':value['version']+1}
            tx.update(ref,{**changes,'updatedAt':now()})
            # A durable event is produced by the adapter, never by trusting browser amounts.
            tx.create(self.db.collection('paymentEvents').document(event_id),{'paymentId':payment_id,'state':'pending','createdAt':now(),'provider':'simulation'})
            return changes['version']
        return change(self.db.transaction())
