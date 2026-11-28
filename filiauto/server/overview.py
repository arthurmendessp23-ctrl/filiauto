"""Small, authorized operating summary; unknown financial metrics remain null."""
from google.cloud import firestore
from .repository import now
from .group_operation import automation_access, has_automation, mode
from .web_whatsapp import observed_status
def install(app,current_session):
    from fastapi import Depends
    @app.get('/api/v1/workspaces/{tid}/overview')
    def overview(tid:str,session=Depends(current_session)):
        p=app.state.repository;p.require(session['uid'],tid,'offers');t=p.db.collection('tenants').document(tid)
        def count(col,field=None,value=None):
            q=t.collection(col)
            if field:q=q.where(filter=firestore.FieldFilter(field,'==',value))
            return q.count().get()[0][0].value
        q=p.db.collection('distributionJobs').where(filter=firestore.FieldFilter('tenantId','==',tid)).where(filter=firestore.FieldFilter('actor','==',session['uid']))
        connections=[]
        for provider in ('shopee','openai','gemini'):
            saved=t.collection('connections').document(provider).get().to_dict()
            connections.append({'provider':provider,'configured':bool(saved),'status':saved.get('status','saved') if saved else 'not_configured'})
        result={'drafts':count('offers','status','draft'),'active_destinations':count('destinations','status','active'),
            'scheduled_own':q.where(filter=firestore.FieldFilter('state','in',['pending','review'])).where(filter=firestore.FieldFilter('dueAt','>',now())).count().get()[0][0].value,
            'real_publications':None,'sales_cents':None,'commission_cents':None,'connections':connections,'real_delivery':False,'updatedAt':now()}
        result['queued_own']=q.where(filter=firestore.FieldFilter('state','in',['review','pending','running'])).count().get()[0][0].value
        scoped=p.db.collection('distributionJobs').where(filter=firestore.FieldFilter('tenantId','==',tid))
        pending=scoped.where(filter=firestore.FieldFilter('state','in',['review','pending','running']))
        for workflow in ('manual','automated'):
            result[workflow+'_pending']=pending.where(filter=firestore.FieldFilter('workflow','==',workflow)).count().get()[0][0].value
        result['real_publications']=scoped.where(filter=firestore.FieldFilter('state','==','sent')).count().get()[0][0].value
        result['simulated_own']=q.where(filter=firestore.FieldFilter('state','==','simulated')).count().get()[0][0].value
        result['automation_access']=automation_access(p.features(tid)['features'])
        groups=[]
        for row in t.collection('destinations').where(filter=firestore.FieldFilter('status','==','active')).stream():
            group=row.to_dict()
            if has_automation(group):
                groups.append({'id':row.id,'name':group['name'],'active':result['automation_access'] and mode(group)=='automated'})
        result['groups']=sorted(groups,key=lambda row:row['name'].casefold())
        result['enabled_automations']=sum(row['active'] for row in groups)
        result['paused_automations']=len(groups)-result['enabled_automations']
        result['channels']=[{'name':row['name'],'provider':row['provider'],
            'status':observed_status(row) if row['provider']=='whatsapp_web' else row['status']}
            for row in (r.to_dict() for r in t.collection('channelConnections').limit(20).get())]
        result['financial']=None
        if p.tenant_context(session['uid'],tid).role=='owner' and p.features(tid)['features'].get('reports'):
            try:
                from datetime import timedelta
                from .results import Results
                report=Results(app.state.operations).report(session['uid'],tid,now()-timedelta(days=30),now())
                result['financial']={'coverage':report['coverage'],'orders':report['totals']['orders'],'commission_cents':report['totals']['commission_cents']}
            except ValueError:pass
            except Exception as error:
                from fastapi import HTTPException
                if not isinstance(error,HTTPException) or error.status_code!=503:raise
        p.require(session['uid'],tid,'offers');return result
