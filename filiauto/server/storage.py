"""Tenant byte reservations and conservative, transactional orphan cleanup."""
from datetime import timedelta,datetime,timezone
import secrets
from google.cloud import firestore
from .config import data_directory
from .repository import now,AccessDenied


class StorageLimitReached(ValueError):
    pass


class Storage:
    def __init__(self,platform):
        self.p=platform
        self.db=platform.db
        self.root=data_directory()/'assets'

    def refs(self,tid):
        tenant=self.db.collection('tenants').document(tid)
        return tenant,tenant.collection('usage').document('storage')

    def ensure(self,uid,tid):
        self.p.require(uid,tid,'offers')
        tenant,usage=self.refs(tid)
        token=secrets.token_hex(16)
        @firestore.transactional
        def lock(tx):
            self.p.require(uid,tid,'offers',tx=tx)
            data=usage.get(transaction=tx).to_dict() or {}
            if data.get('state')=='ready':return False
            if data.get('leaseUntil',now())>now():
                raise ValueError('Preparando o inventário de arquivos. Tente novamente em instantes.')
            tx.set(usage,{'state':'initializing','token':token,'leaseUntil':now()+timedelta(minutes=3)})
            return True
        if not lock(self.db.transaction()):return
        # One-time inventory of this tenant's private directory, never a Firestore scan per request.
        total=0
        folder=self.root/tid
        import re
        groups={}
        for path in folder.iterdir() if folder.exists() else []:
            match=re.fullmatch('([a-f0-9]{32})(?:\\.png|\\.csv.enc|\\.tmp-[a-f0-9]{16})',path.name)
            if match and path.is_file() and not path.is_symlink():groups.setdefault(match[1],[]).append(path)
        for mid,paths in groups.items():
            path=paths[0]
            size=sum(part.stat().st_size for part in paths)
            total+=size
            ref=tenant.collection('media').document(mid)
            old=ref.get().to_dict()
            created=(old or {}).get('createdAt') or datetime.fromtimestamp(path.stat().st_mtime,timezone.utc)
            ref.set({'size_bytes':size,'state':(old or {}).get('state','active' if old else 'quarantined'),
                     'gcAt':created,**({'temporary_name':part.name} if (part:=next((p for p in paths if '.tmp-' in p.name),None)) else {}),
                     **({'createdAt':created,'kind':'recovered_orphan'} if not old else {})},merge=True)
        @firestore.transactional
        def finish(tx):
            data=usage.get(transaction=tx).to_dict() or {}
            if data.get('token')!=token:raise ValueError('O inventário foi reiniciado; tente novamente.')
            tx.set(usage,{'state':'ready','bytes':total,'initializedAt':now()})
        finish(self.db.transaction())

    def reserve(self,uid,tid,mid,size,kind,temporary,*,suffix='.png'):
        if suffix not in {'.png','.csv.enc'}:raise ValueError('Tipo de arquivo indisponível.')
        self.ensure(uid,tid)
        tenant,usage=self.refs(tid)
        media=tenant.collection('media').document(mid)
        @firestore.transactional
        def claim(tx):
            self.p.require(uid,tid,'offers',write=True,tx=tx)
            budget=self.p.features(tid,tx)['limits'].get('storage_mb',250)*1024*1024
            data=usage.get(transaction=tx).to_dict() or {}
            existing=media.get(transaction=tx)
            if existing.exists:
                previous=existing.to_dict()
                retry_csv=(suffix=='.csv.enc' and kind=='csv_source' and previous.get('state')=='deleted' and previous.get('kind')=='csv_source')
                references=list(media.collection('references').limit(1).stream(transaction=tx)) if retry_csv else []
                if not retry_csv or references:raise ValueError('Identificador de arquivo já utilizado.')
            if data.get('state')!='ready':
                raise ValueError('O inventário de arquivos ainda não está disponível.')
            if data.get('bytes',0)+size>budget:
                raise StorageLimitReached('O limite de armazenamento foi atingido. Remova arquivos órfãos antigos ou revise o plano.')
            tx.update(usage,{'bytes':data.get('bytes',0)+size})
            tx.set(media,{'size_bytes':size,'kind':kind,'suffix':suffix,'state':'reserved','createdAt':now(),'gcAt':now(),'createdBy':uid,'temporary_name':temporary})
        claim(self.db.transaction())

    def protected(self,tid,mid,tx=None):
        tenant,_=self.refs(tid)
        def exists(query):return bool(list(query.limit(1).stream(transaction=tx)))
        for field in ('photo_asset','logo_asset'):
            if exists(tenant.collection('offers').where(filter=firestore.FieldFilter(field,'==',mid))):return True
        brand=tenant.collection('settings').document('brand').get(transaction=tx).to_dict() or {}
        if brand.get('logo_asset')==mid:return True
        if exists(tenant.collection('productSnapshots').where(filter=firestore.FieldFilter('photo_asset','==',mid))):return True
        # Conservative global existence check also protects older versions without tenantId.
        # No record or cross-tenant metadata is returned to the client.
        for field in ('photo_asset','logo_asset'):
            if exists(self.db.collection_group('versions').where(filter=firestore.FieldFilter('snapshot.'+field,'==',mid))):return True
        jobs=self.db.collection('jobs').where(filter=firestore.FieldFilter('tenantId','==',tid))
        for field in ('snapshot.photo_asset','snapshot.logo_asset','mediaId'):
            if exists(jobs.where(filter=firestore.FieldFilter(field,'==',mid))):return True
        if exists(tenant.collection('media').document(mid).collection('references')):return True
        return False

    def automatic_photo_references(self,tid,mid,jid,tx):
        """Only retire images proven to come from accepted automatic publications."""
        tenant,_=self.refs(tid)
        media=tenant.collection('media').document(mid)
        jobs=self.db.collection('distributionJobs')
        job=jobs.document(jid).get(transaction=tx).to_dict() or {}
        def accepted(value):
            return (value.get('tenantId')==tid and value.get('workflow')=='automated'
                    and value.get('origin')=='auto_scout' and value.get('state')=='sent'
                    and (value.get('receipt') or {}).get('transport_accepted') is True
                    and (value.get('snapshot') or {}).get('photo_asset')==mid)
        if not accepted(job):return None
        brand=tenant.collection('settings').document('brand').get(transaction=tx).to_dict() or {}
        if brand.get('logo_asset')==mid:return None
        def matching(collection,field):
            return collection.where(filter=firestore.FieldFilter(field,'==',mid)).limit(21).get(transaction=tx)
        if matching(tenant.collection('offers'),'logo_asset'):return None
        versions=self.db.collection_group('versions')
        if matching(versions,'snapshot.logo_asset'):return None
        art_jobs=self.db.collection('jobs').where(filter=firestore.FieldFilter('tenantId','==',tid))
        for field in ('snapshot.photo_asset','snapshot.logo_asset','mediaId'):
            if matching(art_jobs,field):return None
        scoped=jobs.where(filter=firestore.FieldFilter('tenantId','==',tid))
        for field in ('snapshot.logo_asset','mediaId'):
            if matching(scoped,field):return None
        published=matching(scoped,'snapshot.photo_asset')
        if len(published)>20 or not all(accepted(row.to_dict()) for row in published):return None
        offer_ids={row.to_dict().get('offerId') for row in published}
        revisions=matching(versions,'snapshot.photo_asset')
        if len(revisions)>20:return None
        for revision in revisions:
            offer=revision.reference.parent.parent
            value=revision.to_dict()
            if (offer.parent.id!='offers' or offer.parent.parent!=tenant or offer.id not in offer_ids
                    or (value.get('snapshot') or {}).get('origin')!='auto_scout'):return None
        references=media.collection('references').limit(21).get(transaction=tx)
        ids={row.id for row in published}
        if len(references)>20 or any(row.to_dict().get('kind')!='distribution' or
            row.to_dict().get('jobId') not in ids for row in references):return None
        offers=matching(tenant.collection('offers'),'photo_asset')
        if len(offers)>20 or any(row.id not in offer_ids or row.to_dict().get('origin')!='auto_scout' for row in offers):
            return None
        members=tenant.collection('members').limit(21).get(transaction=tx)
        if len(members)>20:return None
        favorite_refs=[member.reference.collection('favorites').document(oid)
                       for member in members for oid in offer_ids if oid]
        if favorite_refs and any(row.exists for row in self.db.get_all(favorite_refs,transaction=tx)):return None
        for offer in offers:
            active=scoped.where(filter=firestore.FieldFilter('offerId','==',offer.id)).where(
                filter=firestore.FieldFilter('state','in',['pending','running','review','unknown']))
            if active.limit(1).get(transaction=tx):return None
        snapshots=matching(tenant.collection('productSnapshots'),'photo_asset')
        if len(snapshots)>20:return None
        return offers,snapshots,published,references,revisions

    def retire_published_photos(self,limit=4):
        rows=self.db.collection_group('media').where(
            filter=firestore.FieldFilter('autoCleanupAt','<=',now())).order_by('autoCleanupAt').limit(limit).get()
        for row in rows:
            data=row.to_dict()
            try:
                result=self.remove(data['autoCleanupActor'],row.reference.parent.parent.id,row.id,
                                   automatic_job=data['autoCleanupJob'])
            except (AccessDenied,ValueError,OSError):
                result=False
            if not result:
                row.reference.update({'autoCleanupAt':now()+timedelta(hours=1)})

    def inventory(self,uid,tid,before='',size=20):
        self.p.require(uid,tid,'offers',owner=True)
        self.ensure(uid,tid)
        tenant,usage=self.refs(tid)
        query=tenant.collection('media').where(filter=firestore.FieldFilter('gcAt','<',now()-timedelta(hours=24))).order_by('gcAt').order_by('__name__').limit(size+1)
        if before:
            from .operations import identifier
            cursor=tenant.collection('media').document(identifier(before)).get()
            if not cursor.exists:raise AccessDenied
            query=query.start_after(cursor)
        rows=list(query.stream())
        items=[]
        for row in rows[:size]:
            data=row.to_dict()
            if data.get('state')=='deleted':continue
            protected=self.protected(tid,row.id)
            items.append({'id':row.id,'bytes':data.get('size_bytes',0),'createdAt':data.get('createdAt'),
                          'kind':data.get('kind'),'eligible':not protected,'reason':'referenciado' if protected else 'sem referência; carência de 24 horas cumprida'})
        return {'bytes':(usage.get().to_dict() or {}).get('bytes',0),'limit_bytes':self.p.features(tid)['limits'].get('storage_mb',250)*1024*1024,
                'items':items,'next_cursor':rows[size-1].id if len(rows)>size else None}

    def remove(self,uid,tid,mid,*,failed_write=False,automatic_job=None):
        from .operations import identifier
        if not failed_write:
            self.p.require(uid,tid,'offers',owner=True,write=True)
            self.ensure(uid,tid)
        mid=identifier(mid)
        tenant,usage=self.refs(tid)
        media=tenant.collection('media').document(mid)
        fence=secrets.token_hex(16)
        @firestore.transactional
        def claim(tx):
            if not failed_write:self.p.require(uid,tid,'offers',owner=True,write=True,tx=tx)
            data=media.get(transaction=tx).to_dict()
            if not data or data.get('state')=='deleted':return False
            if data.get('state')=='deleting':return data.get('deleteFence')
            if failed_write:
                if data.get('state')!='reserved' or data.get('createdBy')!=uid:raise AccessDenied
            elif automatic_job:
                if data.get('kind')!='product' or data.get('state')!='active':return False
                found=self.automatic_photo_references(tid,mid,identifier(automatic_job),tx)
                if found is None:return False
                offers,snapshots,published,references,revisions=found
                for row in (*offers,*snapshots):tx.update(row.reference,{'photo_asset':None})
                for row in published:tx.update(row.reference,{'snapshot.photo_asset':None,'photoRetiredAt':now()})
                for row in revisions:tx.update(row.reference,{'snapshot.photo_asset':None})
                for row in references:tx.delete(row.reference)
            elif data.get('createdAt',now())>now()-timedelta(hours=24) or self.protected(tid,mid,tx):
                raise ValueError('O arquivo é recente ou continua referenciado. Nada foi removido.')
            tx.update(media,{'state':'deleting','deleteFence':fence})
            return fence
        effective=claim(self.db.transaction())
        if not effective:return False
        data=media.get().to_dict() or {}
        suffix=data.get('suffix','.png')
        if suffix not in {'.png','.csv.enc'}:raise ValueError('Tipo de arquivo indisponível.')
        path=self.root/tid/(mid+suffix)
        # Single generated file, no recursive deletion. No user-controlled path component.
        path.unlink(missing_ok=True)
        data=media.get().to_dict() or {}
        temporary=data.get('temporary_name','')
        import re
        if re.fullmatch(mid+r'\.tmp-[a-f0-9]{16}',temporary):
            (self.root/tid/temporary).unlink(missing_ok=True)
        @firestore.transactional
        def finish(tx):
            data=media.get(transaction=tx).to_dict() or {}
            totals=usage.get(transaction=tx).to_dict() or {}
            if data.get('state')!='deleting' or data.get('deleteFence')!=effective:return
            tx.update(media,{'state':'deleted','deletedAt':now(),'gcAt':firestore.DELETE_FIELD,'autoCleanupAt':firestore.DELETE_FIELD,
                             'autoCleanupActor':firestore.DELETE_FIELD,'autoCleanupJob':firestore.DELETE_FIELD})
            tx.update(usage,{'bytes':max(0,totals.get('bytes',0)-data.get('size_bytes',0))})
            tx.create(tenant.collection('audit').document(),{'actor':uid,'action':'media.automatic.retired' if automatic_job else 'media.orphan.removed',
                'resource':mid,'at':now()})
        finish(self.db.transaction())
        return True
