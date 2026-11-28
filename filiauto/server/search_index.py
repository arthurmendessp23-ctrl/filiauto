"""Rebuildable, private search projection. Firestore remains authoritative."""
from contextlib import contextmanager
import sqlite3
import unicodedata
from google.cloud import firestore
from .config import data_directory
from .repository import now


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(c))


class SearchIndex:
    def __init__(self, db):
        self.db = db
        self.path = data_directory() / 'search-v1.sqlite3'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as sql:
            sql.executescript('''
                CREATE TABLE IF NOT EXISTS offers(
                    tenant TEXT NOT NULL,id TEXT NOT NULL,name TEXT NOT NULL,price INTEGER NOT NULL,
                    source TEXT NOT NULL,status TEXT NOT NULL,niche TEXT NOT NULL,updated REAL NOT NULL,
                    UNIQUE(tenant,id));
                CREATE INDEX IF NOT EXISTS offer_scope ON offers(tenant,status,updated,id);
                CREATE INDEX IF NOT EXISTS offer_price ON offers(tenant,price,id);
                CREATE INDEX IF NOT EXISTS offer_name ON offers(tenant,name,id);
                CREATE INDEX IF NOT EXISTS offer_niche ON offers(tenant,niche);
                CREATE VIRTUAL TABLE IF NOT EXISTS names USING fts5(name,tokenize='trigram');
                CREATE TABLE IF NOT EXISTS favorites(tenant TEXT,uid TEXT,id TEXT,PRIMARY KEY(tenant,uid,id));
                CREATE TABLE IF NOT EXISTS migrations(tenant TEXT PRIMARY KEY,cursor TEXT,ready INTEGER NOT NULL);
            ''')
            # Upgrade this disposable projection only; canonical offers are untouched.
            sql.execute('BEGIN IMMEDIATE')
            columns={row['name'] for row in sql.execute('PRAGMA table_info(offers)')}
            if 'review' not in columns:
                sql.execute('ALTER TABLE offers ADD COLUMN review INTEGER NOT NULL DEFAULT 0')
                sql.execute("UPDATE migrations SET ready=0,cursor='' WHERE instr(tenant,':')=0")
            sql.execute('CREATE INDEX IF NOT EXISTS offer_review ON offers(tenant,status,review,updated,id)')

    @contextmanager
    def connect(self):
        sql = sqlite3.connect(self.path, timeout=15)
        sql.row_factory = sqlite3.Row
        sql.execute('PRAGMA journal_mode=WAL')
        sql.execute('PRAGMA busy_timeout=15000')
        try:
            with sql:
                yield sql
        finally:
            sql.close()

    def offer(self, tid, oid):
        with self.connect() as sql:
            sql.execute('BEGIN IMMEDIATE')
            data = self.db.collection('tenants').document(tid).collection('offers').document(oid).get().to_dict()
            old = sql.execute('SELECT rowid FROM offers WHERE tenant=? AND id=?',(tid,oid)).fetchone()
            if old:
                sql.execute('DELETE FROM names WHERE rowid=?',(old['rowid'],))
            if not data:
                sql.execute('DELETE FROM offers WHERE tenant=? AND id=?',(tid,oid))
                return
            stamp = data.get('updatedAt') or now()
            values = (tid,oid,normalized(data['name']),data['price_cents'],data.get('source','manual'),
                      data.get('status','draft'),data.get('niche',''),stamp.timestamp(),int(bool(data.get('commercial',{}).get('review_required'))))
            sql.execute('''INSERT INTO offers(tenant,id,name,price,source,status,niche,updated,review) VALUES(?,?,?,?,?,?,?,?,?)
                ON CONFLICT(tenant,id) DO UPDATE SET name=excluded.name,price=excluded.price,source=excluded.source,
                status=excluded.status,niche=excluded.niche,updated=excluded.updated,review=excluded.review''',values)
            rowid = sql.execute('SELECT rowid FROM offers WHERE tenant=? AND id=?',(tid,oid)).fetchone()[0]
            sql.execute('INSERT INTO names(rowid,name) VALUES(?,?)',(rowid,values[2]))

    def favorite(self, tid, uid, oid):
        with self.connect() as sql:
            sql.execute('BEGIN IMMEDIATE')
            exists = self.db.collection('tenants').document(tid).collection('members').document(uid).collection('favorites').document(oid).get().exists
            if exists:
                sql.execute('INSERT OR IGNORE INTO favorites VALUES(?,?,?)',(tid,uid,oid))
            else:
                sql.execute('DELETE FROM favorites WHERE tenant=? AND uid=? AND id=?',(tid,uid,oid))

    def event(self, tid, oid, uid=None):
        return {'tenantId':tid,'offerId':oid,'uid':uid,'state':'pending','createdAt':now()}

    def apply(self, ref, value):
        if value.get('uid'):
            self.favorite(value['tenantId'],value['uid'],value['offerId'])
        else:
            self.offer(value['tenantId'],value['offerId'])
        ref.delete()

    def ensure(self, tid, advance=False):
        with self.connect() as sql:
            state = sql.execute('SELECT * FROM migrations WHERE tenant=?',(tid,)).fetchone()
        if state and (state['ready'] or not advance):
            if not state['ready']:
                self.db.collection('searchMigrations').document(tid).set({'tenantId':tid,'state':'pending'})
            return bool(state['ready'])
        col = self.db.collection('tenants').document(tid).collection('offers')
        query = col.order_by('__name__').limit(100)
        if state and state['cursor']:
            query = query.start_after({'__name__':col.document(state['cursor'])})
        rows = list(query.stream())
        for row in rows:
            self.offer(tid,row.id)
        ready = len(rows)<100
        cursor = rows[-1].id if rows else (state['cursor'] if state else '')
        with self.connect() as sql:
            sql.execute('INSERT INTO migrations VALUES(?,?,?) ON CONFLICT(tenant) DO UPDATE SET cursor=excluded.cursor,ready=excluded.ready',
                        (tid,cursor,int(ready)))
        ref = self.db.collection('searchMigrations').document(tid)
        if ready:
            ref.delete()
        else:
            ref.set({'tenantId':tid,'state':'pending'})
        return ready

    def ensure_favorites(self, tid, uid):
        # Membership collection is paginated once per member, separately from offer queries.
        marker = tid+':'+uid
        with self.connect() as sql:
            state = sql.execute('SELECT ready FROM migrations WHERE tenant=?',(marker,)).fetchone()
        if state:
            return
        col = self.db.collection('tenants').document(tid).collection('members').document(uid).collection('favorites')
        cursor = None
        while True:
            query = col.order_by('__name__').limit(100)
            if cursor: query = query.start_after(cursor)
            rows = list(query.stream())
            with self.connect() as sql:
                sql.executemany('INSERT OR IGNORE INTO favorites VALUES(?,?,?)',[(tid,uid,row.id) for row in rows])
            if len(rows)<100: break
            cursor = rows[-1]
        with self.connect() as sql:
            sql.execute('INSERT OR IGNORE INTO migrations VALUES(?,?,1)',(marker,''))

    def work(self):
        for row in self.db.collection('searchEvents').where(filter=firestore.FieldFilter('state','==','pending')).limit(30).stream():
            self.apply(row.reference,row.to_dict())
        for row in self.db.collection('searchMigrations').limit(1).stream():
            self.ensure(row.id,advance=True)

    def query(self, tid, uid, search='', source='', niche='', status='draft', favorite=False,
              minimum=0, maximum=100000000, since='', order='recent', page=1, size=12):
        conditions, args = ['o.tenant=?','o.price BETWEEN ? AND ?'], [tid,minimum,maximum]
        if search:
            term = normalized(search)
            if len(term)>=3:
                conditions.append('o.rowid IN (SELECT rowid FROM names WHERE names MATCH ?)')
                args.append('"'+term.replace('"','""')+'"')
            else:
                conditions.append('instr(o.name,?)>0'); args.append(term)
        if status=='review':conditions.extend(["o.status='draft'",'o.review=1'])
        for field,value in [('source',source),('niche',niche),('status',status if status!='review' else '')]:
            if value: conditions.append('o.'+field+'=?'); args.append(value)
        if since:
            from datetime import datetime,timezone
            conditions.append('o.updated>=?'); args.append(datetime.strptime(since,'%Y-%m-%d').replace(tzinfo=timezone.utc).timestamp())
        favorite_sql = 'EXISTS(SELECT 1 FROM favorites f WHERE f.tenant=o.tenant AND f.uid=? AND f.id=o.id)'
        if favorite: conditions.append(favorite_sql); args.append(uid)
        ordering = {'recent':'updated DESC','oldest':'updated ASC','price_asc':'price ASC','price_desc':'price DESC','name':'name ASC'}[order]
        where = ' AND '.join(conditions)
        with self.connect() as sql:
            total = sql.execute('SELECT count(*) FROM offers o WHERE '+where,args).fetchone()[0]
            ids = [dict(row) for row in sql.execute('SELECT o.id,'+favorite_sql+' AS favorite FROM offers o WHERE '+where+
                ' ORDER BY o.'+ordering+',o.id LIMIT ? OFFSET ?',[uid,*args,size,(page-1)*size])]
            all_total = sql.execute("SELECT count(*) FROM offers WHERE tenant=? AND status='draft'",(tid,)).fetchone()[0]
            favorite_total = sql.execute("SELECT count(*) FROM offers o WHERE tenant=? AND status='draft' AND "+favorite_sql,(tid,uid)).fetchone()[0]
            niches = [row[0] for row in sql.execute("SELECT DISTINCT niche FROM offers WHERE tenant=? AND niche<>'' ORDER BY niche",(tid,))]
        return {'ids':ids,'total':total,'all_total':all_total,'favorite_total':favorite_total,'page':page,
                'pages':max(1,(total+size-1)//size),'niches':niches}
