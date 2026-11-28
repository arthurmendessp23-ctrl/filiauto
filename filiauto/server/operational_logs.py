"""Bounded operational events. Callers supply IDs and structured facts, never raw errors."""
from datetime import datetime, timedelta
import json
import re
import time

from fastapi import Depends, Query
from google.api_core.exceptions import GoogleAPICallError
from google.cloud import firestore
from pydantic import Field

from .config import data_directory
from .local_delivery import recent_posting_hold
from .models import Command
from .operations import identifier
from .repository import AccessDenied, now


EVENTS = {
    'scout_started': ('info', 'garimpo', 'Pesquisa automática iniciada.'),
    'scout_response': ('info', 'garimpo', 'Página do catálogo processada.'),
    'scout_finished': ('success', 'garimpo', 'Rodada de pesquisa concluída.'),
    'scout_wait': ('warning', 'garimpo', 'Pesquisa adiada ou sem ofertas novas.'),
    'scout_ai': ('info', 'garimpo', 'Análise opcional de ofertas registrada. A seleção usa os critérios do motor nativo.'),
    'candidate_review': ('info', 'preparação', 'Confirmando os dados de um produto.'),
    'candidate_prepared': ('success', 'preparação', 'Oferta preparada com dados comerciais e fotografia validados.'),
    'candidate_rejected': ('warning', 'preparação', 'O produto não passou na preparação.'),
    'candidate_enqueue_failed': ('error', 'preparação', 'A oferta preparada não pôde entrar na fila.'),
    'offer_photo_found': ('info', 'preparação', 'Fonte de imagem encontrada para o anúncio.'),
    'offer_photo_url_valid': ('info', 'preparação', 'URL da imagem validada.'),
    'offer_photo_download': ('info', 'preparação', 'Download da imagem iniciado.'),
    'offer_photo_ready': ('success', 'preparação', 'Fotografia validada e compatível com o transporte.'),
    'offer_photo_failure': ('warning', 'preparação', 'Imagem indisponível — publicação adiada.'),
    'offer_media_unconfirmed': ('warning', 'whatsapp', 'O WhatsApp não confirmou a publicação com mídia.'),
    'message_ai': ('info', 'ia', 'Origem do texto da oferta registrada.'),
    'ai_requested': ('info', 'ia', 'Análise solicitada ao modelo configurado.'),
    'queued': ('success', 'preparação', 'Oferta inserida na fila.'),
    'expedited': ('info', 'agendamento', 'Solicitação de envio antecipado registrada.'),
    'timing': ('warning', 'agendamento', 'Publicação adiada pelas regras de horário ou intervalo.'),
    'waiting_connection': ('warning', 'whatsapp', 'O vínculo do grupo não está disponível para publicar.'),
    'group_ready': ('success', 'whatsapp', 'Grupo autorizado localizado pelo aparelho.'),
    'group_read_only': ('warning', 'whatsapp', 'A conta vinculada não pode publicar neste grupo pelo WhatsApp Web.'),
    'group_permission_unverified': ('warning', 'whatsapp', 'A permissão de publicação da conta vinculada ainda não foi confirmada.'),
    'connection_state': ('info', 'whatsapp', 'O estado da conexão WhatsApp mudou.'),
    'price_check': ('info', 'preparação', 'Confirmando os dados comerciais antes da publicação.'),
    'reserved': ('info', 'publicação', 'Worker reservou a oferta e validou as permissões.'),
    'dispatch_requested': ('info', 'whatsapp', 'Worker solicitou a publicação à conexão de WhatsApp.'),
    'simulated': ('success', 'publicação', 'Publicação simulada registrada no histórico.'),
    'sent': ('success', 'whatsapp', 'Envio aceito pelo aparelho e registrado no histórico.'),
    'rejected': ('error', 'whatsapp', 'Publicação recusada antes de enviar.'),
    'uncertain': ('warning', 'publicação', 'Resultado incerto. A oferta não será repetida automaticamente.'),
    'recovered': ('warning', 'publicação', 'Reserva vencida recuperada com resultado incerto.'),
    'access_denied': ('error', 'publicação', 'A operação perdeu autorização para processar a tarefa.'),
    'database_error': ('error', 'banco', 'Falha de armazenamento durante o processamento.'),
}
IDS = {'operation', 'group', 'automation', 'offer', 'job', 'correlation', 'connection'}
NUMBERS = {'found', 'matched', 'eligible', 'prepared', 'queued', 'duplicates', 'rejected', 'errors', 'interval', 'price_min',
           'diversity_score', 'price_samples', 'price_change_percent',
           'price_max', 'commission_min', 'discount_min', 'page', 'provider_code', 'queue_delay_seconds',
           'input_tokens','output_tokens','elapsed_ms','calls','cache_hits'}
FLAGS = {'photo', 'affiliate_link', 'message_ready', 'simulated', 'permitted', 'connected'}
DATES = {'due_at', 'confirmed_at', 'lease_until', 'next_search', 'server_time'}
REASONS = {'no_group', 'lookup_failed', 'not_group', 'read_only', 'permission_unverified', 'different_group', 'disconnected', 'invalid_message',
           'invalid_media', 'invalid_request', 'window_closed', 'not_confirmed', 'mode_paused', 'shopee_rate',
           'shopee_busy', 'plan_quota', 'run_quota', 'empty', 'provider', 'catalogue_error', 'error',
           'candidate_invalid', 'product_not_returned', 'lookup_provider', 'lookup_redirect', 'lookup_credentials',
           'searching', 'refilling', 'stocked', 'day_limit', 'publication_timing', 'unavailable', 'unknown',
           'connected', 'reconnecting', 'auth_failure', 'timeout', 'capacity', 'connecting', 'syncing', 'qr','pairing',
           'ai_completed', 'ai_reserve', 'ai_fallback', 'ai_native','ai_cache','ai_no_candidates','transport_unavailable','inventory_unavailable','channel_unavailable',
           'photo_missing','photo_url_invalid','photo_expired','photo_temporary','photo_rate','photo_invalid',
           'photo_incompatible','photo_upload_failed','photo_storage_full','photo_recovery_exhausted','media_send_unconfirmed',
           'product_quality','product_repetition','product_niche','queue_rejected','product_unconfirmed'}


def record(db, code, *, tx=None, **data):
    level, service, text = EVENTS[code]
    event = {'code': code, 'level': level, 'service': service, 'message': text, 'at': now()}
    details = {}
    for key, value in data.items():
        if key in IDS and isinstance(value, str) and re.fullmatch(r'[0-9a-f]{32,64}', value):
            event[key] = value
        elif ((key in FLAGS and isinstance(value, bool)) or
              (key in NUMBERS and type(value) in (int, float) and -1e9 <= value <= 1e9) or
              (key in DATES and isinstance(value, datetime) and value.utcoffset() is not None) or
              (key == 'reason' and isinstance(value, str) and value in REASONS) or
              (key=='provider' and value in ('groq','openai','gemini','anthropic','mistral','deepseek','openrouter','ollama','xai','compatible')) or
              (key=='model' and isinstance(value,str) and re.fullmatch(r'[a-zA-Z0-9_./:-]{1,100}',value)
               and not value.startswith(('sk-','gsk_','AIza','ghp_','eyJ'))) or
              (key=='task' and value in ('copy','selection')) or
              (key=='outcome' and value in ('accepted','cache','not_requested','budget_or_policy','http','invalid_output','rate','timeout','unavailable','stale')) or
              (key == 'timezone' and isinstance(value, str) and re.fullmatch(r'[A-Za-z_+0-9/-]{1,64}',value)) or
              (key in {'start','end'} and isinstance(value, str) and re.fullmatch(r'\d\d:\d\d',value)) or
              (key=='niche' and isinstance(value,str) and value in {'cozinha','tecnologia','beleza','moda','pets','variedades','personalizado'})):
            details[key] = value
    if not event.get('operation'):return
    event['details'] = details
    ref = db.collection('operationalEvents').document()
    if tx is not None:
        tx.create(ref, event)
    else:
        try:ref.create(event,timeout=3)
        except GoogleAPICallError:print('Falha registrando diagnóstico operacional.', flush=True)


def job_event(db, code, job, tx=None, **details):
    record(db,code,tx=tx,operation=job.get('tenantId'),group=job.get('destinationId'),
           automation=job.get('automationId'),offer=job.get('offerId'),job=job.get('id'),
           correlation=job.get('correlation') or job.get('id'),**details)


def retention(platform):
    data=platform.control.document('operationalLogs').get().to_dict() or {}
    return data.get('days',7)


def cleanup(platform):
    rows=platform.db.collection('operationalEvents').where(filter=firestore.FieldFilter('at','<',
        now()-timedelta(days=retention(platform)))).order_by('at').limit(200).get()
    if rows:
        batch=platform.db.batch()
        for row in rows:batch.delete(row.reference)
        batch.commit()


def worker_status(name, active, phase):
    path=data_directory() / ('operational-'+name+'.json')
    tmp=path.with_suffix('.tmp')
    try:
        tmp.write_text(json.dumps({'active':active,'phase':phase,'at':time.time()}),encoding='utf-8')
        tmp.replace(path)
    except OSError:pass


def worker_health(name):
    try:
        marker=json.loads((data_directory()/('operational-'+name+'.json')).read_text(encoding='utf-8'))
        age=max(0,round(time.time()-marker['at']))
        heartbeat=datetime.fromtimestamp(marker['at'],now().tzinfo)
    except (OSError,ValueError,TypeError,KeyError):return {'status':'unavailable','heartbeat':None}
    status='unavailable' if age>=90 else marker['phase'] if marker['phase'] in {'stalled','storage_error'} else 'busy' if marker['active'] else 'idle'
    return {'status':status,'heartbeat':heartbeat}


def page(platform,operation,group,automation,level,hours,search,before,after):
    db=platform.db
    query=db.collection('operationalEvents')
    filters={key:value for key,value in {'operation':operation,'group':group,'automation':automation,'level':level}.items() if value}
    # Use one equality plus the ordered time index. Other filters use the bounded
    # scanned page, avoiding a composite index for every optional combination.
    for key in ('group','automation','operation','level'):
        if key in filters:
            query=query.where(filter=firestore.FieldFilter(key,'==',filters[key]))
            break
    query=query.where(filter=firestore.FieldFilter('at','>=',now()-timedelta(hours=min(hours,retention(platform)*24)))).order_by('at',direction='DESCENDING').order_by('__name__',direction='DESCENDING')
    effective_cursor=before or after
    if effective_cursor:
        if not re.fullmatch(r'[A-Za-z0-9]{20}',effective_cursor):raise AccessDenied
        cursor=db.collection('operationalEvents').document(effective_cursor).get()
        if not cursor.exists:
            if before:return {'items':[],'next_cursor':None,'watermark':None}
            return page(platform,operation,group,automation,level,hours,search,'','')
        row=cursor.to_dict()
        if (operation and row['operation']!=operation) or (group and row.get('group')!=group):raise AccessDenied
        query=query.start_after(cursor) if before else query.end_before(cursor)
    rows=query.limit(81).get()
    items=[]
    for row in rows[:80]:
        item={'id':row.id,**row.to_dict()}
        if any(item.get(key)!=value for key,value in filters.items()):continue
        if search and search.casefold() not in json.dumps(item,default=str,ensure_ascii=False).casefold():continue
        items.append(item)
    return {'items':items,'next_cursor':rows[79].id if len(rows)>80 else None,'watermark':rows[0].id if rows else None}


def diagnostics(platform,operation='',group=''):
    db=platform.db
    result={'backend':'ready','database':'responding','scout':worker_health('scout'),'dispatch':worker_health('dispatch')}
    try:
        pending=db.collection('distributionJobs').where(filter=firestore.FieldFilter('state','==','pending'))
        if operation:pending=pending.where(filter=firestore.FieldFilter('tenantId','==',operation))
        if group:pending=pending.where(filter=firestore.FieldFilter('destinationId','==',group))
        result['pending']=pending.count().get()[0][0].value
        result['overdue']=pending.where(filter=firestore.FieldFilter('dueAt','<',now()-timedelta(seconds=30))).count().get()[0][0].value
        if operation:
            tenant=db.collection('tenants').document(operation)
            shopee=tenant.collection('connections').document('shopee').get().to_dict() or {}
            result['shopee']='verified' if shopee.get('status')=='verified' else 'configured' if shopee else 'not_configured'
            if group:
                destination_ref=tenant.collection('destinations').document(group)
                destination=destination_ref.get().to_dict() or {}
                config=destination.get('groupConfig') or {}
                cid=config.get('connection_id')
                connection=tenant.collection('channelConnections').document(cid).get().to_dict() or {} if cid else {}
                from .web_whatsapp import connection_runtime,observed_status
                result['whatsapp']='simulation' if destination.get('channel')=='simulation' else observed_status(connection)
                if result['whatsapp']=='connected':
                    if not config.get('local_sending') or not config.get('consent'):
                        result['whatsapp']='not_authorized'
                        return result
                    runtime=connection_runtime(platform,operation,cid,connection)
                    if not any(row['id']==config.get('external_id')==destination.get('address') for row in runtime.get('groups',[])):
                        result['whatsapp']='inventory_unavailable' if runtime.get('inventory_error') else 'no_group'
                        return result
                    probe=destination_ref.collection('settings').document('whatsappProbe').get().to_dict() or {}
                    hold=recent_posting_hold(probe,connection.get('revision'))
                    if hold:result['whatsapp']=hold
    except GoogleAPICallError:result['database']='unavailable'
    return result


class LogRetention(Command):
    days:int=Field(ge=1,le=30)


def install(app,current_session):
    @app.get('/api/v1/workspaces/{tid}/operational-logs')
    def tenant_logs(tid:str,group:str='',automation:str='',level:str='',hours:int=Query(24,ge=1,le=720),
                    search:str=Query('',max_length=120),before:str='',after:str='',session=Depends(current_session)):
        platform=app.state.repository
        platform.require(session['uid'],tid)
        return page(platform,tid,group,automation,level,hours,search,before,after)

    @app.get('/api/v1/workspaces/{tid}/operational-diagnostics')
    def tenant_health(tid:str,group:str='',session=Depends(current_session)):
        platform=app.state.repository
        platform.require(session['uid'],tid)
        if group:identifier(group)
        return diagnostics(platform,tid,group)

    @app.get('/api/v1/platform/operational-logs')
    def admin_logs(operation:str='',group:str='',automation:str='',level:str='',hours:int=Query(24,ge=1,le=720),
                   search:str=Query('',max_length=120),before:str='',after:str='',session=Depends(current_session)):
        platform=app.state.repository
        platform.require_admin(session)
        return page(platform,operation,group,automation,level,hours,search,before,after)

    @app.get('/api/v1/platform/operational-diagnostics')
    def admin_health(session=Depends(current_session)):
        platform=app.state.repository
        platform.require_admin(session)
        return {**diagnostics(platform),'retention_days':retention(platform)}

    @app.put('/api/v1/platform/operational-retention')
    def admin_retention(data:LogRetention,session=Depends(current_session)):
        platform=app.state.repository
        platform.require_admin(session)
        platform.control.document('operationalLogs').set({'days':data.days})
        return {'days':data.days}
