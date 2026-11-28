"""Rebuildable results projection; aggregates are scoped, bounded and source-labelled."""
from datetime import datetime,timedelta,timezone
import json
from google.cloud import firestore
from fastapi import HTTPException
from . import csv_data
from .operations import identifier
from .repository import AccessDenied,now


class Results:
    def __init__(self,op):
        self.op=op;self.p=op.platform;self.db=self.p.db;self.index=op.search
        with self.index.connect() as sql:
            sql.executescript('''CREATE TABLE IF NOT EXISTS result_records(
                tenant TEXT NOT NULL,kind TEXT NOT NULL,id TEXT NOT NULL,name TEXT NOT NULL,
                purchased REAL,destination TEXT,niche TEXT,order_status TEXT,commission_status TEXT,
                order_id TEXT,sales INTEGER,commission INTEGER,price INTEGER,rate REAL,data TEXT NOT NULL,
                PRIMARY KEY(tenant,kind,id));
                CREATE INDEX IF NOT EXISTS result_scope ON result_records(tenant,kind,purchased,id);
                CREATE INDEX IF NOT EXISTS result_destination ON result_records(tenant,kind,destination,purchased);
                CREATE INDEX IF NOT EXISTS result_product ON result_records(tenant,kind,name,id);
                CREATE TABLE IF NOT EXISTS result_migration(tenant TEXT,kind TEXT,cursor TEXT,ready INTEGER,
                PRIMARY KEY(tenant,kind));''')
    def authorize(self,uid,tid,products=False):
        self.p.require(uid,tid,'imports' if products else 'reports',owner=True)
        self.p.require(uid,tid,'offers')
    def apply(self,tid,kind,rid):
        # Hold local writer lock before canonical read; older outbox events cannot revert new data.
        with self.index.connect() as sql:
            sql.execute('BEGIN IMMEDIATE')
            data=self.db.collection('tenants').document(tid).collection('importProducts' if kind=='products' else 'conversions').document(rid).get().to_dict()
            if not data:sql.execute('DELETE FROM result_records WHERE tenant=? AND kind=? AND id=?',(tid,kind,rid));return
            purchased=data.get('purchased_at')
            sql.execute('''INSERT INTO result_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(tenant,kind,id) DO UPDATE SET name=excluded.name,purchased=excluded.purchased,
                destination=excluded.destination,niche=excluded.niche,order_status=excluded.order_status,
                commission_status=excluded.commission_status,order_id=excluded.order_id,sales=excluded.sales,
                commission=excluded.commission,price=excluded.price,rate=excluded.rate,data=excluded.data''',
                (tid,kind,rid,csv_data.normalized(data.get('name','')),purchased.timestamp() if purchased else None,
                data.get('destination_id',''),data.get('niche',''),data.get('order_status',''),data.get('commission_status',''),
                data.get('order_id',''),data.get('sales_cents'),data.get('commission_cents'),data.get('price_cents'),data.get('rate_percent'),
                json.dumps(data,default=lambda d:d.isoformat(),ensure_ascii=False)))
    def migrate(self,tid,kind):
        with self.index.connect() as sql:state=sql.execute('SELECT * FROM result_migration WHERE tenant=? AND kind=?',(tid,kind)).fetchone()
        if state and state['ready']:return True
        col=self.db.collection('tenants').document(tid).collection('importProducts' if kind=='products' else 'conversions')
        query=col.order_by('__name__').limit(100)
        if state and state['cursor']:query=query.start_after({'__name__':col.document(state['cursor'])})
        rows=list(query.stream())
        for row in rows:self.apply(tid,kind,row.id)
        with self.index.connect() as sql:
            sql.execute('INSERT INTO result_migration VALUES(?,?,?,?) ON CONFLICT(tenant,kind) DO UPDATE SET cursor=excluded.cursor,ready=excluded.ready',
                (tid,kind,rows[-1].id if rows else (state['cursor'] if state else ''),int(len(rows)<100)))
        return len(rows)<100
    def work(self):
        for row in self.db.collection('resultEvents').order_by('createdAt').limit(30).stream():
            event=row.to_dict();self.apply(event['tenantId'],event['kind'],event['recordId']);row.reference.delete()
        for row in self.db.collection('resultMigrations').limit(1).stream():
            data=row.to_dict()
            if self.migrate(data['tenantId'],data['kind']):row.reference.delete()
    def ready(self,tid,kind):
        with self.index.connect() as sql:state=sql.execute('SELECT ready FROM result_migration WHERE tenant=? AND kind=?',(tid,kind)).fetchone()
        if not state or not state['ready']:
            self.db.collection('resultMigrations').document(tid+'-'+kind).set({'tenantId':tid,'kind':kind})
            raise HTTPException(503,'Preparando o índice de resultados. Tente novamente em instantes.')
        pending=list(self.db.collection('resultEvents').where(filter=firestore.FieldFilter('tenantId','==',tid)).where(filter=firestore.FieldFilter('kind','==',kind)).limit(1).stream())
        if pending:raise HTTPException(503,'Atualizando resultados importados. Tente novamente em instantes.')
    def filters(self,tid,kind,start=None,end=None,product='',destination='',niche='',status='',q=''):
        conditions=['tenant=?','kind=?'];args=[tid,kind]
        if start or end:
            if not start or not end or start.tzinfo is None or end.tzinfo is None or not timedelta(0)<end-start<=timedelta(days=366):raise ValueError('Escolha um período com fuso de até 366 dias; fim exclusivo.')
            conditions+=['purchased>=?','purchased<?'];args += [start.timestamp(),end.timestamp()]
        for field,value in [("json_extract(data,'$.item_id')",product),('destination',destination),('niche',niche),('commission_status',status)]:
            if value:conditions.append(field+'=?');args.append(value)
        if q:conditions.append('instr(name,?)>0');args.append(csv_data.normalized(q))
        return ' AND '.join(conditions),args
    def records(self,uid,tid,kind,page=1,order='recent',**filters):
        if kind not in {'products','conversions'}:raise AccessDenied
        self.authorize(uid,tid,kind=='products');self.ready(tid,kind)
        where,args=self.filters(tid,kind,**filters)
        ordering={'recent':'id DESC','name':'name ASC','price':'price ASC','commission':'commission DESC' if kind=='conversions' else 'rate DESC'}[order]
        with self.index.connect() as sql:
            total=sql.execute('SELECT count(*) FROM result_records WHERE '+where,args).fetchone()[0]
            ids=[r[0] for r in sql.execute('SELECT id FROM result_records WHERE '+where+' ORDER BY '+ordering+',id LIMIT 20 OFFSET ?',[*args,(page-1)*20])]
        # Return only canonical private records for the authorized page.
        col=self.db.collection('tenants').document(tid).collection('importProducts' if kind=='products' else 'conversions')
        docs={r.id:r.to_dict() for r in self.db.get_all([col.document(i) for i in ids]) if r.exists} if ids else {}
        self.authorize(uid,tid,kind=='products')
        return {'items':[{'id':i,**docs[i]} for i in ids if i in docs],'total':total,'page':page,'pages':max(1,(total+19)//20)}
    def report(self,uid,tid,start,end,**filters):
        self.authorize(uid,tid);self.ready(tid,'conversions')
        advanced=self.p.features(tid)['features'].get('reports_advanced',True)
        if not advanced and any(filters.get(k) for k in ('destination','niche','product')):raise ValueError('Filtros detalhados por grupo, nicho e produto exigem Pro.')
        where,args=self.filters(tid,'conversions',start,end,**filters)
        def aggregate(sql,where,args):
            value=dict(sql.execute('''SELECT count(*) AS items,count(DISTINCT order_id) AS orders,
                sum(sales) AS sales_cents,sum(commission) AS commission_cents,
                sum(CASE WHEN sales IS NULL THEN 1 ELSE 0 END) AS sales_unknown,
                sum(CASE WHEN commission IS NULL THEN 1 ELSE 0 END) AS commission_unknown
                FROM result_records WHERE '''+where,args).fetchone())
            if value['items']==0:value.update(sales_cents=0,commission_cents=0,sales_unknown=0,commission_unknown=0)
            return value
        with self.index.connect() as sql:
            coverage=sql.execute("SELECT count(*) FROM result_records WHERE tenant=? AND kind='conversions'",(tid,)).fetchone()[0]
            fixture_coverage=sql.execute("SELECT count(*) FROM result_records WHERE tenant=? AND kind='conversions' AND json_extract(data,'$.source')='migration_fixture'",(tid,)).fetchone()[0]
            totals=aggregate(sql,where,args)
            previous_where,previous_args=self.filters(tid,'conversions',start-(end-start),start,**filters)
            previous=aggregate(sql,previous_where,previous_args)
            breakdowns={}
            for field in ('commission_status','order_status','destination','niche','name'):
                expression=field if field!='name' else "coalesce(json_extract(data,'$.name'),'')||' · item '||coalesce(json_extract(data,'$.item_id'),'')"
                breakdowns[field]=[dict(r) for r in sql.execute('SELECT '+expression+' AS label,count(*) AS items,count(DISTINCT order_id) AS orders,sum(sales) AS sales_cents,sum(commission) AS commission_cents FROM result_records WHERE '+where+' GROUP BY label ORDER BY '+('orders' if field=='name' else 'commission_cents')+' DESC,label LIMIT 20',args)]
            daily=[dict(r) for r in sql.execute("SELECT date(purchased,'unixepoch') AS day,count(*) AS items,sum(commission) AS commission_cents FROM result_records WHERE "+where+' GROUP BY day ORDER BY day',args)]
        # CSV coverage is never a proof of all sales, even for a period with no matching rows.
        if not coverage:totals={k:None for k in totals};previous={k:None for k in previous}
        if not advanced:
            breakdowns={k:(v[:5] if k=='name' else v) for k,v in breakdowns.items() if k in {'name','commission_status'}}
            previous={k:None for k in previous}
        tenant=self.db.collection('tenants').document(tid)
        imported=tenant.collection('imports').where(filter=firestore.FieldFilter('kind','==','conversions')).count().get()[0][0].value
        offers=tenant.collection('offers')
        prepared=offers.where(filter=firestore.FieldFilter('createdAt','>=',start)).where(filter=firestore.FieldFilter('createdAt','<',end))
        if filters.get('niche'):prepared=prepared.where(filter=firestore.FieldFilter('niche','==',filters['niche']))
        # An offer has no delivery destination of its own. Do not apply unrelated financial filters.
        prepared_count=prepared.count().get()[0][0].value if not filters.get('destination') and not filters.get('status') and not filters.get('product') else None
        historical_unknown=offers.count().get()[0][0].value-offers.where(filter=firestore.FieldFilter('createdAt','>',datetime(2000,1,1,tzinfo=timezone.utc))).count().get()[0][0].value
        jobs=self.db.collection('distributionJobs').where(filter=firestore.FieldFilter('tenantId','==',tid)).where(filter=firestore.FieldFilter('calendarAt','>=',start)).where(filter=firestore.FieldFilter('calendarAt','<',end))
        if filters.get('destination'):jobs=jobs.where(filter=firestore.FieldFilter('destinationId','==',filters['destination']))
        if filters.get('niche'):jobs=jobs.where(filter=firestore.FieldFilter('snapshot.niche','==',filters['niche']))
        simulated=jobs.where(filter=firestore.FieldFilter('state','==','simulated')).count().get()[0][0].value
        failed=jobs.where(filter=firestore.FieldFilter('state','==','failed')).count().get()[0][0].value
        sent=self.db.collection('distributionJobs').where(filter=firestore.FieldFilter('tenantId','==',tid)).where(filter=firestore.FieldFilter('state','==','sent')).where(filter=firestore.FieldFilter('completedAt','>=',start)).where(filter=firestore.FieldFilter('completedAt','<',end))
        if filters.get('destination'):sent=sent.where(filter=firestore.FieldFilter('destinationId','==',filters['destination']))
        if filters.get('niche'):sent=sent.where(filter=firestore.FieldFilter('snapshot.niche','==',filters['niche']))
        sent_count=sent.count().get()[0][0].value
        self.authorize(uid,tid)
        return {'coverage':('partial_imported_test' if fixture_coverage else 'partial_csv') if coverage else ('awaiting_valid_rows' if imported else 'unavailable'),
            'totals':totals,'previous_period':previous,'breakdowns':breakdowns,'daily_utc':daily,
            'operational':{'prepared_offers':prepared_count,'offers_creation_unknown':historical_unknown,'simulated':simulated,'failed':failed,'real_publications':sent_count,'confirmed_deliveries':None},
            'api_reconciliation':{'available':False,'reason':'Contrato e conta de teste Shopee para conversões ainda não validados.'},
            'notice':'Somente registros importados. Comissão confirmada exige situação financeira explícita; pedido concluído não é confirmação. SubID é atribuído por igualdade ao cadastro deste cliente; cadastro não comprova aplicação no link. Datas dos gráficos em UTC. Valores ausentes permanecem desconhecidos.'}
    def export(self,uid,tid,kind,**filters):
        self.authorize(uid,tid,kind=='products');self.ready(tid,kind)
        where,args=self.filters(tid,kind,**filters)
        with self.index.connect() as sql:
            count=sql.execute('SELECT count(*) FROM result_records WHERE '+where,args).fetchone()[0]
            if count>10000:raise ValueError('A exportação excede 10.000 itens. Reduza o período ou os filtros.')
            rows=[json.loads(r[0]) for r in sql.execute('SELECT data FROM result_records WHERE '+where+' ORDER BY id LIMIT 10000',args)]
        self.authorize(uid,tid,kind=='products')
        # Fixed public mapping excludes source columns and customer PII/credentials.
        columns=['item_id','name','price_cents','sales','rate_percent','estimated_commission_cents','product_url','affiliate_url','niche'] if kind=='products' else ['order_id','item_id','line_id','name','purchased_at','sales_cents','commission_cents','order_status','commission_status','sub_id','destination_id','niche','asOf']
        return csv_data.export_rows(columns,rows)


def install(app,current_session):
    from fastapi import Depends,Query
    from fastapi.responses import Response
    def service():return Results(app.state.operations)
    @app.get('/api/v1/workspaces/{tid}/results/{kind}/records')
    def records(tid:str,kind:str,page:int=Query(1,ge=1,le=100000),order:str=Query('recent',pattern='^(recent|name|price|commission)$'),
        q:str=Query('',max_length=120),destination:str=Query('',max_length=32),niche:str=Query('',max_length=60),status:str=Query('',max_length=20),
        start:datetime|None=None,end:datetime|None=None,session=Depends(current_session)):
        return service().records(session['uid'],tid,kind,page,order,start=start,end=end,q=q,destination=destination,niche=niche,status=status)
    @app.get('/api/v1/workspaces/{tid}/results/report')
    def report(tid:str,start:datetime,end:datetime,product:str=Query('',max_length=32),destination:str=Query('',max_length=32),niche:str=Query('',max_length=60),status:str=Query('',max_length=20),session=Depends(current_session)):
        return service().report(session['uid'],tid,start,end,product=product,destination=destination,niche=niche,status=status)
    @app.get('/api/v1/workspaces/{tid}/results/shopee')
    def shopee_report(tid:str,start:datetime,end:datetime,session=Depends(current_session)):
        from .shopee_results import report
        return report(app.state.operations,session['uid'],tid,start,end)
    @app.get('/api/v1/workspaces/{tid}/results/{kind}/export')
    def export(tid:str,kind:str,start:datetime|None=None,end:datetime|None=None,q:str=Query('',max_length=120),product:str=Query('',max_length=120),destination:str=Query('',max_length=32),niche:str=Query('',max_length=60),status:str=Query('',max_length=20),session=Depends(current_session)):
        if kind not in {'products','conversions'}:raise AccessDenied
        return Response(service().export(session['uid'],tid,kind,start=start,end=end,q=q,product=product,destination=destination,niche=niche,status=status),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="filiauto-'+kind+'.csv"','Cache-Control':'no-store'})
