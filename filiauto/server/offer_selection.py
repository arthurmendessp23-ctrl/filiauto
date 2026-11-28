"""Deterministic selection shared by the automatic scout and the admin lab."""
from collections import Counter
from datetime import timedelta
import math
import re
from statistics import median

from .repository import key
from .scout_niches import NICHES, classify, normalize


VERSION = 'native-v1'
WEIGHTS = {'price': 30, 'niche': 15, 'quality': 15, 'commission': 10, 'diversity': 25, 'confidence': 5}
FAMILIES = {
    'panela de pressão': r'panelas? (?:eletrica )?(?:de |a )?pressao',
    'frigideira': r'frigideiras?|panquequeiras?',
    'panela': r'panelas?|cacarolas?',
    'chaleira': r'chaleiras?',
    'escorredor': r'escorredor(?:es)?',
    'organização': r'organizador(?:es)?|estantes? organizador(?:a|as)?',
    'armazenamento': r'potes? hermeticos?|potes? de vidro|mantimentos',
    'talheres': r'talheres?|faqueiros?',
    'limpeza': r'detergente|mop|esponjas?|desengordurante|limpeza domestica',
    'utensílios': r'utensilios|espatulas?|conchas?|pegadores?',
}
STOP = set('a o de da do das dos em com para por e x kit modelo novo original promocao oferta un unidades'.split())
MODEL = re.compile(r'(?=\w*\d)(?=\w*[a-z])[a-z0-9]{4,25}\b')


def fingerprint(item):
    evidence = item.get('nicheEvidence') or {}
    title = normalize(item.get('name') or '')
    kind = normalize(str(evidence.get('type') or ''))
    text = f'{kind} {title}'
    ignored = STOP | set('litros litro antiaderente eletrico eletrica grande pequeno melhor premium'.split())
    words = frozenset(w for w in text.split() if len(w) >= 3 and w.isalpha() and w not in ignored)
    family = next((label for label, pattern in FAMILIES.items() if re.search(r'\b(?:'+pattern+r')\b', text)), None)
    if not family and not kind:
        product = next((match.group() for rule in NICHES
                        if (match := re.search(r'\b(?:'+rule.products+r')\b',title))), None)
        if product:
            family = product[:-1] if product in {'blusas','vestidos','camisetas','calcados','sapatos','coleiras','comedouros'} else product
    exact = item.get('equivalence_key')
    return {
        'listing': item.get('product_key') or board_listing(item),
        'family': family or kind or ' '.join(w for w in title.split() if w in words)[:80] or 'indeterminada',
        'category': normalize(str(evidence.get('categoryLabel') or evidence.get('category') or '')),
        'subcategory': normalize(str(evidence.get('subcategory') or '')),
        'exact': exact, 'words': words,
        'models': frozenset(MODEL.findall(title)),
    }


def board_listing(item):
    match = re.search(r'/product/(\d+)/(\d+)(?:[/?#]|$)', str(item.get('resolved_url') or item.get('product_url') or ''))
    return ':'.join(match.groups()) if match else None


def comparable_key(node):
    """Accept explicit identity only when the integration also provides a variant identity."""
    gtin = str(node.get('gtin') or '')
    variant = node.get('variantId')
    if re.fullmatch(r'\d{8}|\d{12,14}', gtin) and variant and node.get('sameTradeUnit') is True:
        return 'gtin:'+gtin
    return None


def diversity(own, context):
    penalty = 0
    reasons = set()
    for index, other in enumerate(reversed(context)):
        decay = max(.12, 1 - index * .14)
        common = own['words'] & other['words']
        union = own['words'] | other['words']
        similar = len(common) >= 2 and len(common) / len(union) >= .65
        if own['listing'] and own['listing'] == other['listing']:
            value, reason = 90, 'mesmo anúncio'
        elif own['exact'] and own['exact'] == other['exact'] or own['models'] & other['models'] and similar:
            value, reason = 62, 'produto equivalente ou muito semelhante'
        elif own['family'] != 'indeterminada' and own['family'] == other['family'] or similar:
            value, reason = 42, 'família semelhante'
        elif own['subcategory'] and own['subcategory'] == other['subcategory']:
            value, reason = 24, 'mesma subcategoria'
        elif own['category'] and own['category'] == other['category']:
            value, reason = 10, 'mesma categoria'
        else:
            continue
        penalty += value * decay
        reasons.add(reason)
    return max(0, round(100 - penalty)), sorted(reasons)


def observation(item, at, *, fixture=False):
    listing = item.get('product_key') or board_listing(item)
    price = item.get('price_cents')
    if not listing or not isinstance(price, int) or price <= 0:
        return None
    scope = item.get('price_scope') or ('range_min' if item.get('maximum_price_cents') else 'unknown')
    variant = item.get('variant_key')
    return {'listing':listing, 'variant':str(variant)[:80] if variant else None, 'scope':scope,
            'signature':key(normalize(item.get('name',''))+'|'+str(item.get('maximum_price_cents') or '')),
            'price':price, 'at':at, 'source':'fixture' if fixture else 'shopee_detail',
            'advertised_discount':item.get('discount_percent'), 'available':True,
            'equivalence':item.get('equivalence_key')}


def matching_observation(current, previous):
    if not current or current['listing'] != previous.get('listing') or current['scope'] != previous.get('scope'):
        return False
    if current['variant'] or previous.get('variant'):
        return bool(current['variant'] and current['variant'] == previous.get('variant'))
    return current['scope'] in {'single','range_min'} and current['signature'] == previous.get('signature')


def assess_price(item, observations):
    current = observation(item, item.get('verifiedAt') or item.get('lastSeenAt'))
    earlier = [row for row in observations if matching_observation(current,row)
               and row.get('available') and row.get('at') and
               (not current['at'] or row['at'] < current['at'])]
    earlier.sort(key=lambda row:row['at'])
    prices = [row['price'] for row in earlier]
    peers = [row['price'] for row in observations if current and current['equivalence']
             and row.get('equivalence') == current['equivalence'] and row.get('listing') != current['listing']
             and row.get('scope') == current['scope'] == 'single' and row.get('available')]
    reference = prices[-1] if prices else None
    price = item.get('price_cents')
    change = round(100 * (reference-price) / reference, 1) if reference and price else None
    peer_change = round(100 * (median(peers)-price) / median(peers), 1) if peers and price else None
    status = 'insuficiente' if change is None else 'queda' if change > 0 else 'aumento' if change < 0 else 'estável'
    return {'status':status,'samples':len(prices),'previous_cents':reference,'change_percent':change,
            'minimum_observed_cents':min([price,*prices]) if prices and price else None,
            'peer_count':len(peers),'peer_change_percent':peer_change,
            'scope':current['scope'] if current else 'unknown'}


def evaluate(item, niche, context, observations, instant, weights=None, hint=0):
    weights = weights or WEIGHTS
    own = fingerprint(item)
    variety, repeats = diversity(own,context)
    price = assess_price(item,observations)
    match = classify(niche,item)
    freshness = item.get('verifiedAt') or item.get('lastSeenAt')
    rating = item.get('rating')
    sales = item.get('sales')
    reviews = item.get('rating_count')
    rating_strength = min(1,math.log1p(reviews)/4) if reviews is not None else .7
    quality = [50+(rating/5*100-50)*rating_strength] if rating is not None and rating>0 else []
    if sales is not None:quality.append(min(100, math.log1p(sales)*14))
    commissions = [min(100,item[field]*factor) for field,factor in (('rate_percent',5),('commission_cents',.1)) if item.get(field) is not None]
    discount = price['change_percent']
    peer = price['peer_change_percent']
    signals = [x for x in (discount, peer) if x is not None]
    comparable_variant=price['scope']=='single' or bool(item.get('variant_key'))
    exceptional = comparable_variant and max(signals,default=0) >= 20 and (price['samples'] >= 2 or price['peer_count']>=2)
    factors = {'price':max(0,min(100,50+2*max(signals))) if signals else None,
               'niche':100 if match=='compatible' else 0,
               'quality':round(sum(quality)/len(quality)) if quality else None,
               'commission':round(sum(commissions)/len(commissions)) if commissions else None,
               'diversity':variety, 'confidence':100 if freshness and instant-freshness <= timedelta(minutes=15) else 60 if freshness else None}
    # Missing dimensions stay null and contribute neither points nor weight.
    total = sum(weights.get(k,0) for k,v in factors.items() if v is not None)
    score = round(sum(weights.get(k,0)*v for k,v in factors.items() if v is not None)/total) if total else 0
    score = max(0,min(100,score+min(5,max(-5,hint))))
    if match!='compatible':status='incompatível' if match=='incompatible' else 'inconclusivo'
    elif not item.get('price_cents') or not item.get('affiliate_link_provided',True):status='inconclusivo'
    elif rating is not None and 0 < rating < 2.8 or discount is not None and discount <= -20 and not exceptional:
        status='qualidade'
    elif variety < 45 and not exceptional:status='repetição'
    else:status='elegível'
    return {'score':score if status not in {'incompatível','inconclusivo'} else None,'diversity':variety,
            'factors':factors,'price':price,'status':status,'exceptional':exceptional,'reasons':repeats,
            'family':own['family'],'category':own['category'],'subcategory':own['subcategory']}


def order(items, niche, context, history, instant, weights=None, hints=None, tie=None):
    assessed = []
    for identifier,item in items:
        value = evaluate(item,niche,context,history.get(identifier,()),instant,weights,(hints or {}).get(identifier,0))
        assessed.append((identifier,value))
    tie = tie or {}
    return sorted(assessed,key=lambda pair:(pair[1]['status']!='elegível',-(pair[1]['score'] or 0),-tie.get(pair[0],0),pair[0]))


def select(items, niche, context, history, instant, limit, weights=None, hints=None):
    remaining = dict(items)
    results = {}
    chosen = []
    while remaining and len(chosen)<limit:
        ranked = order(remaining.items(),niche,context,history,instant,weights,hints)
        identifier, value = ranked[0]
        if value['status']!='elegível':break
        chosen.append(identifier)
        value['status']='selecionado'
        results[identifier]=value
        context=[*context,fingerprint(remaining.pop(identifier))]
    results.update(order(remaining.items(),niche,context,history,instant,weights,hints))
    return chosen,results


def summarize(results):
    return dict(Counter(value['status'] for value in results.values()))
