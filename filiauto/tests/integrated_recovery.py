"""Explicit synthetic CSV fixture only: capture, controlled mutation and restore proof."""
import hashlib
import json
from pathlib import Path
import re
import secrets
import sys
from google.cloud import firestore
from server import models
from server.config import load_profile
from server.platform import Platform
from server.identity import Identity
from server.operations import Operations,identifier
from server.imports import Imports
from server.results import Results
from server.templates import Templates
from server.support import Support
from server.notifications import Notifications
from server.repository import now

def main():
    mode=sys.argv[1]
    if mode not in {'capture','mutate','verify'}:raise RuntimeError('Operação inválida.')
    profile=load_profile()
    if profile.name!='development':raise RuntimeError('Somente development.')
    fixture=json.load(sys.stdin);tid=fixture['tenant_id'];uid=fixture['uid']
    if not re.fullmatch('[a-f0-9]{64}',tid):raise RuntimeError('Fixture inválida.')
    identity=Identity(profile)
    try:account=identity.account(uid)
    finally:identity.client.close()
    if not account['email'].startswith('csv-') or not account['email'].endswith('@example.test'):raise RuntimeError('Exige a fixture sintética CSV explícita.')
    p=Platform(profile)
    try:
        p.actor_active(uid);op=Operations(p);tenant=p.db.collection('tenants').document(tid)
        imports=Imports(op);results=Results(op);templates=Templates(op);support=Support(op);notifications=Notifications(op)
        if mode=='capture':
            offer=next(tenant.collection('offers').limit(1).stream());old=offer.to_dict()
            mid=op.upload(uid,tid,(Path('/app/tests/fixtures')/'headphones.jpg').read_bytes())
            value={k:v for k,v in old.items() if k in models.Draft.model_fields};value['photo_asset']=mid
            saved=op.save_draft(uid,tid,models.Draft(**value),offer.id)
            template=templates.save(uid,tid,'arts',models.ArtTemplate(name='Recovery integrado · sintético',config=models.ArtConfig(family='premium_minimalista'),identity=models.Brand(brand='Marca da fixture CSV',color='#164d38',secondary_color='#d7eead')))
            jid=op.queue_art(uid,tid,saved['id'],models.ArtRequest())
            for _ in range(5):
                op.process_one(tenant_id=tid,actor=uid)
                art=p.db.collection('jobs').document(jid).get().to_dict()
                if art['state']=='completed':break
            assert art['state']=='completed'
            ticket=support.create(uid,tid,models.SupportTicket(subject='Recovery integrado da fixture',message='Chamado sintético usado somente na prova de recuperação.',request_key=secrets.token_hex(16)))
            notifications.page(uid,tid)
            for _ in range(5):notifications.tick(tid)
            art_notice=notifications.page(uid,tid,kind='art')['items'][0];notifications.read(uid,tid,art_notice['id'])
            files=[art['mediaId']+'.png',imports.page(uid,tid)['items'][0]['sourceId']+'.csv.enc']
            hashes={name:hashlib.sha256((op.files/tid/name).read_bytes()).hexdigest() for name in files}
            conversion=results.records(uid,tid,'conversions')['items'][0]
            fixture.update({'art_id':art['mediaId'],'offer_id':saved['id'],'template_id':template['id'],'ticket_id':ticket['id'],
                'notification_id':art_notice['id'],'conversion_id':conversion['id'],'commission_cents':conversion['commission_cents'],'hashes':hashes})
            print(json.dumps(fixture))
        elif mode=='mutate':
            template=templates.get(uid,tid,'arts',fixture['template_id'])
            fields={k:v for k,v in template.items() if k in models.ArtTemplate.model_fields};fields['config']=models.ArtConfig(family='eletronicos')
            fields['identity']=models.Brand(brand='Mutação sintética',color='#552211',secondary_color='#ffeecc')
            templates.save(uid,tid,'arts',models.ArtTemplate(**fields),fixture['template_id'],template['version'])
            ticket=support.detail(uid,tid,fixture['ticket_id'])['ticket']
            support.reply(uid,tid,fixture['ticket_id'],models.SupportReply(message='Mutação sintética que deve desaparecer após restore.',expected_revision=ticket['revision'],request_key=secrets.token_hex(16)))
            tenant.collection('members').document(uid).collection('notificationReads').document(identifier(fixture['notification_id'])).delete()
            for name in fixture['hashes']:
                if not re.fullmatch(r'[a-f0-9]{32}(?:\.png|\.csv.enc)',name):raise RuntimeError('Arquivo inválido.')
                (op.files/tid/name).write_bytes(b'mutacao controlada da fixture de recovery')
            ref=tenant.collection('conversions').document(identifier(fixture['conversion_id']))
            @firestore.transactional
            def change(tx):
                value=ref.get(transaction=tx).to_dict();p.require(uid,tid,'imports',owner=True,write=True,tx=tx)
                tx.update(ref,{'commission_cents':value['commission_cents']+1})
                tx.create(p.db.collection('resultEvents').document(),{'tenantId':tid,'recordId':ref.id,'kind':'conversions','createdAt':now()})
            change(p.db.transaction());results.work()
            results.apply(tid,'conversions',ref.id)
            with results.index.connect() as sql:
                assert sql.execute("SELECT commission FROM result_records WHERE tenant=? AND kind='conversions' AND id=?",(tid,ref.id)).fetchone()[0]==fixture['commission_cents']+1
            assert templates.get(uid,tid,'arts',fixture['template_id'])['version']==2
            assert support.detail(uid,tid,fixture['ticket_id'])['ticket']['revision']==2
            print('Fixture integrada mutada: modelo, chamado, leitura, PNG/fonte cifrada e comissão/projeção. Nenhum registro fora da fixture foi alterado.')
        else:
            template=templates.get(uid,tid,'arts',fixture['template_id'])
            assert template['version']==1 and template['config']['family']=='premium_minimalista'
            assert template['identity']['brand']=='Marca da fixture CSV' and template['identity']['color']=='#164d38'
            detail=support.detail(uid,tid,fixture['ticket_id']);assert detail['ticket']['revision']==1 and len(detail['messages'])==1
            assert tenant.collection('members').document(uid).collection('notificationReads').document(identifier(fixture['notification_id'])).get().exists
            for name,digest in fixture['hashes'].items():
                if not re.fullmatch(r'[a-f0-9]{32}(?:\.png|\.csv.enc)',name):raise RuntimeError('Arquivo inválido.')
                assert hashlib.sha256((op.files/tid/name).read_bytes()).hexdigest()==digest
            for item in imports.page(uid,tid)['items']:assert imports.source(uid,tid,item['id'])
            conversions=results.records(uid,tid,'conversions')['items']
            assert next(row['commission_cents'] for row in conversions if row['id']==fixture['conversion_id'])==fixture['commission_cents']
            assert op.draft(uid,tid,fixture['offer_id'])['photo_asset']
            print('Restore integrado F/G/H OK: Auth, versão/identidade do modelo, arte PNG, fonte CSV cifrada/chave, chamado/mensagem, leitura individual e comissão/projeção restaurados após mutação.')
    finally:p.db.close()

if __name__=='__main__':main()
