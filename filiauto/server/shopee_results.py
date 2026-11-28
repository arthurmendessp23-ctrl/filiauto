"""Read-only results from the workspace's own Shopee Affiliate account."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import time

import httpx
from google.cloud import firestore

from .repository import now
from .shopee import API

QUERY = """query Conversions($start: Int64!, $end: Int64!, $cursor: String) {
  conversionReport(purchaseTimeStart: $start, purchaseTimeEnd: $end, limit: 100, scrollId: $cursor) {
    nodes { purchaseTime orders { orderId orderStatus items {
      itemId itemName itemTotalCommission displayItemStatus
    } } }
    pageInfo { hasNextPage scrollId }
  }
}"""


def cents(value):
    try:
        amount = Decimal(str(value))
        if amount.is_finite() and abs(amount) <= 100_000_000:
            return int((amount * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        pass
    return None


def fetch(credentials, start, end):
    seen = set()
    orders = set()
    products = defaultdict(set)
    names = {}
    daily = defaultdict(list)
    statuses = defaultdict(list)
    cursor = ''
    deadline = time.monotonic() + 25
    partial = True
    with httpx.Client(trust_env=False, follow_redirects=False) as client:
        for _ in range(12):
            remaining = deadline - time.monotonic()
            if remaining <= 0:break
            variables = {'start': str(int(start.timestamp())), 'end': str(int(end.timestamp())), 'cursor': cursor}
            body = json.dumps({'query': QUERY, 'variables': variables}, separators=(',', ':')).encode()
            stamp = str(int(time.time()))
            app_id = credentials['app_id']
            signature = hashlib.sha256(app_id.encode() + stamp.encode() + body + credentials['secret'].encode()).hexdigest()
            with client.stream('POST', API, content=body, timeout=min(8, remaining), headers={
                'Content-Type': 'application/json',
                'Authorization': f'SHA256 Credential={app_id}, Timestamp={stamp}, Signature={signature}',
            }) as response:
                response.raise_for_status()
                raw = bytearray()
                for chunk in response.iter_bytes(64 * 1024):
                    raw.extend(chunk)
                    if len(raw) > 2_000_000 or time.monotonic() > deadline:
                        raise ValueError('Resposta do relatório excedeu o limite.')
            payload = json.loads(raw)
            if payload.get('errors'):
                raise ValueError('A Shopee não disponibilizou o relatório para esta credencial.')
            report = payload['data']['conversionReport']
            for node in report['nodes'] or []:
                purchased = datetime.fromtimestamp(int(node['purchaseTime']), timezone.utc)
                if not start <= purchased < end:continue
                day = purchased.date().isoformat()
                for order in node.get('orders') or []:
                    order_id = order.get('orderId')
                    status = str(order.get('orderStatus', '')).upper()
                    if not order_id or order_id in seen:continue
                    seen.add(order_id)
                    if status not in {'COMPLETED', 'PENDING'}:continue
                    for item in order.get('items') or []:
                        if str(item.get('displayItemStatus', '')).upper() in {'UNPAID', 'CANCELLED', 'REFUNDED'}:continue
                        orders.add(order_id)
                        item_id = item.get('itemId')
                        if item_id is not None:
                            products[item_id].add(order_id)
                            names[item_id] = str(item.get('itemName') or item_id)[:180]
                        if (amount := cents(item.get('itemTotalCommission'))) is not None:
                            daily[day].append(amount)
                            statuses[status].append(amount)
            page = report['pageInfo']
            partial = page['hasNextPage'] is True
            if not partial:break
            next_cursor = page.get('scrollId')
            if not isinstance(next_cursor, str) or not next_cursor or next_cursor == cursor or len(next_cursor) > 4096:break
            cursor = next_cursor
    return {
        'coverage': 'shopee_partial' if partial else 'shopee',
        'totals': {'orders': len(orders), 'commission_cents': sum(map(sum, statuses.values())) if statuses else None},
        'breakdowns': {
            'commission_status': [{'label': label, 'commission_cents': sum(statuses[status]), 'orders': 0}
                                  for status, label in [('PENDING', 'pending'), ('COMPLETED', 'estimated')] if statuses[status]],
            'name': [{'label': f'{names[item]} · item {item}', 'orders': len(products[item]), 'commission_cents': None}
                     for item in sorted(products, key=lambda item: len(products[item]), reverse=True)[:20]],
        },
        'daily_utc': [{'day': day, 'commission_cents': sum(values)} for day, values in sorted(daily.items())],
    }


def report(op, uid, tid, start, end):
    from .results import Results
    results = Results(op)
    results.authorize(uid, tid)
    op.platform.require(uid, tid, 'integrations', owner=True)
    if start.utcoffset() is None or end.utcoffset() is None or not timedelta(0) < end - start <= timedelta(days=31) or start >= now():
        raise ValueError('Escolha um período válido de até 30 dias.')
    ref = op.db.collection('tenants').document(tid).collection('connections').document('shopee')
    integration = ref.get().to_dict() or {}
    encrypted = integration.get('encrypted')
    if not encrypted:
        raise ValueError('Conecte sua conta Shopee em Integrações para consultar os resultados.')
    op.platform.limit_auth(uid, 'shopee-results')
    credentials = json.loads(op.platform.vault.decrypt(tid + ':shopee', encrypted))
    try:
        result = fetch(credentials, start, min(end, now()))
    except (httpx.HTTPError, KeyError, TypeError, ValueError, OverflowError, OSError):
        raise ValueError('A consulta de vendas da Shopee falhou. Confira a conexão e o acesso ao relatório na sua conta de afiliado.') from None
    results.authorize(uid, tid)
    op.platform.require(uid, tid, 'integrations', owner=True)
    if (ref.get().to_dict() or {}).get('encrypted') != encrypted:
        raise ValueError('A conexão Shopee mudou durante a consulta. Tente novamente.')
    sent = op.db.collection('distributionJobs')
    for field, operator, value in [('tenantId', '==', tid), ('state', '==', 'sent'), ('completedAt', '>=', start), ('completedAt', '<', end)]:
        sent = sent.where(filter=firestore.FieldFilter(field, operator, value))
    result['operational'] = {'real_publications': sent.count().get()[0][0].value}
    return result
