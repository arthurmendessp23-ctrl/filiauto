"""Sandbox commercial commands. Prices always come from saved plans."""
from typing import Literal
from pydantic import Field,AwareDatetime,model_validator
from .models import Command,Text

class Checkout(Command):
    plan_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    interval: Literal['monthly','annual']
    plan_version: int = Field(ge=1)
    method: Literal['pix','card','boleto'] = 'pix'
    timing: Literal['now','next_period'] = 'now'
    coupon: str = Field(default='',max_length=32,pattern=r'^[A-Za-z0-9_-]*$')
    request_key: str = Field(pattern=r'^[a-f0-9]{32}$')

class Coupon(Command):
    code: str = Field(min_length=3,max_length=32,pattern=r'^[A-Za-z0-9_-]+$')
    percent_bps: int = Field(default=0,ge=0,le=10000)
    discount_cents: int = Field(default=0,ge=0,le=100000000)
    max_redemptions: int = Field(ge=1,le=100000)
    expires_at: AwareDatetime
    plan_ids: list[str] = Field(default_factory=list,max_length=30)
    active: bool = True
    @model_validator(mode='after')
    def discount(self):
        if bool(self.percent_bps)==bool(self.discount_cents):raise ValueError('Configure percentual OU desconto em centavos.')
        return self

class SimulatePayment(Command):
    status: Literal['paid','failed','cancelled']

class Refund(Command):
    total_refunded_cents: int = Field(ge=1,le=100000000)
    reason: str = Field(min_length=3,max_length=200)

class SubscriptionAction(Command):
    action: Literal['cancel_at_end','resume']
    expected_revision: int = Field(ge=1)

class BillingPolicy(Command):
    grace_days: int = Field(default=0,ge=0,le=30)
    checkout_minutes: int = Field(default=30,ge=5,le=120)

class PaymentWebhook(Command):
    payment_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    event_id: str = Field(pattern=r'^[a-f0-9]{32}$')

class SubscriptionOverride(Command):
    status: Literal['active','suspended','expired']
    until: AwareDatetime
    reason: str = Field(min_length=3,max_length=200)
