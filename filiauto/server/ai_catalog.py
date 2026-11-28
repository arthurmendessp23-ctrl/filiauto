"""Documented estimates and sanitized metadata from authenticated model catalogues."""
from datetime import date, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

VERIFIED = date(2026, 11, 27)
MAX_AGE = timedelta(days=30)
CATALOG_TTL = timedelta(hours=6)
GROQ_MODELS = 'https://console.groq.com/docs/models'
GROQ_LIMITS = 'https://console.groq.com/docs/rate-limits'
GROQ_SCHEMA = 'https://console.groq.com/docs/structured-outputs'
ROUTER_MODELS = 'https://openrouter.ai/docs/api/api-reference/models/list-models-filtered-by-user-provider-preferences-privacy-settings-and-guardrails'
ROUTER_LIMITS = 'https://openrouter.ai/collections/free-models/'
GROQ_RATES = {'requests_day':1000,'requests_minute':30,'tokens_minute':8000,'tokens_day':200000}
DOCUMENTED = {
    ('groq','openai/gpt-oss-20b'): (.075,.30,131072,65536,GROQ_MODELS),
    ('groq','openai/gpt-oss-120b'): (.15,.60,131072,65536,GROQ_MODELS),
    ('groq','qwen/qwen3.8-27b'): (.80,4.00,131072,16384,GROQ_MODELS),
    ('gemini','gemini-3.5-flash-lite'): (.30,2.50,None,None,'https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite'),
    ('openai','gpt-4.1-mini'): (.40,1.60,1047576,32768,'https://developers.openai.com/api/docs/models/gpt-4.1-mini'),
}


def numeric(value, *, upper=1_000_000_000):
    if isinstance(value,bool):return None
    try:number=float(value)
    except (ValueError,TypeError,OverflowError):return None
    return number if isfinite(number) and 0<=number<=upper else None


def catalog_metadata(provider, model, row):
    params=row.get('supported_parameters')
    capabilities=row.get('capabilities')
    structured=None
    if isinstance(params,list):
        structured='structured_outputs' in params
    if isinstance(capabilities,dict) and isinstance(capabilities.get('structured_outputs'),dict):
        structured=capabilities['structured_outputs'].get('supported') is True
    context=numeric(row.get('context_length') or row.get('context_window') or row.get('inputTokenLimit') or row.get('max_input_tokens'))
    output=numeric(row.get('max_completion_tokens') or row.get('outputTokenLimit') or row.get('max_tokens'))
    prices=row.get('pricing')
    details={'context':context,'output':output,'structured':structured,'retired':row.get('lifecycle') in {'retired','deprecated'} or row.get('active') is False}
    if provider=='xai':
        standard=[numeric(row.get(field+'_text_token_price'),upper=10_000_000) for field in ('prompt','completion')]
        long_context=[numeric(row.get(field+'_text_token_price_long_context'),upper=10_000_000) for field in ('prompt','completion')]
        if all(value is not None and value>0 for value in standard):
            conservative=[max(value,long or 0)/10000 for value,long in zip(standard,long_context)]
            details.update(input_price=conservative[0],output_price=conservative[1],
                source='https://docs.x.ai/developers/rest-api-reference/inference/models')
    if provider=='openrouter' and isinstance(prices,dict):
        # Routes with extra request/reasoning fees lack a reliable total ceiling here.
        extras=('request','internal_reasoning','web_search','image','input_audio','output_audio')
        if all(numeric(prices.get(field,0))==0 for field in extras):
            per_token=[numeric(prices.get(field),upper=.001) for field in ('prompt','completion')]
            if all(price is not None for price in per_token):
                return {'context':context,'output':output,'structured':structured,'retired':row.get('lifecycle')=='retired',
                        'input_price':per_token[0]*1e6,'output_price':per_token[1]*1e6,'source':ROUTER_MODELS}
    return {k:v for k,v in details.items() if v is not None}


def facts(provider, model, metadata, instant):
    result=dict(metadata)
    if -1<= (instant.date()-VERIFIED).days<=MAX_AGE.days:
        row=DOCUMENTED.get((provider,model))
        if row:
            input_price,output_price,context,output,source=row
            result.update(input_price=input_price,output_price=output_price,source=source,verified=VERIFIED.isoformat())
            result.setdefault('context',context)
            result.setdefault('output',output)
            if provider in {'groq','openai','gemini'}:result['structured']=True
            if provider=='gemini':
                result['capability_source']='https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite'
            if provider=='groq':
                result.update(rates=GROQ_RATES.copy(),rate_source=GROQ_LIMITS,capability_source=GROQ_SCHEMA)
        if provider=='openrouter' and model.endswith(':free'):
            result.update(rates={'requests_day':50,'requests_minute':20},rate_source=ROUTER_LIMITS,
                          renewal='Dia e minuto do provedor; horário exato não confirmado.')
        if provider=='xai' and model=='grok-4.7':
            result.update(structured=True,capability_source='https://docs.x.ai/developers/model-capabilities/text/structured-outputs')
    return result


def operation_groups(destinations, access, instant):
    from .group_operation import has_automation, mode
    from .ai_center import publication_capacity
    groups=[]
    for group in destinations:
        automatic=has_automation(group)
        active=access and automatic and mode(group)=='automated'
        zone=group.get('timezone') or 'America/Sao_Paulo'
        today=instant.astimezone(ZoneInfo(zone)).date()
        groups.append({'name':group['name'],'active':active,'automatic':automatic,'timezone':zone,
                       'interval':group.get('interval_minutes'),
                       'slots_today':publication_capacity(group,today) if active else 0,
                       'slots_30':sum(publication_capacity(group,today+timedelta(days=i)) for i in range(30)) if active else 0})
    return groups


def scenarios(rows, enabled):
    """Use completed UTC days. Preserve unknowns when a task has no observations."""
    needed=set(enabled)
    valid=[row for row in rows if row.get('task') in needed]
    days={row['at'].date() for row in valid}
    if not days or not needed:return None
    if needed-{row['task'] for row in valid}:return None
    daily=[sum(row.get('calls',0) for row in valid if row['at'].date()==day) for day in days]
    calls=sum(daily)
    measured=sum(row.get('measured',0) for row in valid)
    return {
        'days':len(days),'economy':min(daily),'expected':round(calls/len(days),2),'peak':max(daily),
        'next_30_days':round(calls/len(days)*30),
        'tokens_daily':round(sum(row.get('input',0)+row.get('output',0) for row in valid)/len(days)) if calls and measured==calls else None,
        'input_daily':round(sum(row.get('input',0) for row in valid)/len(days)) if calls and measured==calls else None,
        'output_daily':round(sum(row.get('output',0) for row in valid)/len(days)) if calls and measured==calls else None,
        'cached':sum(row.get('cached',0) for row in valid),'items':sum(row.get('items',0) for row in valid)
    }
