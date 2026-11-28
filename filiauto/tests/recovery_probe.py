"""A scoped sandbox fixture for the documented backup/restart acceptance rehearsal."""
import argparse
from pathlib import Path
import re
from uuid import uuid4
from server.config import load_profile, data_directory
from server.identity import Identity
from server.platform import Platform
from server.repository import key
from server.operations import Operations
from server.models import Draft
from io import BytesIO
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'mutate', 'verify', 'remove'])
    parser.add_argument('marker')
    args = parser.parse_args()
    if not re.fullmatch(r'recovery-[a-f0-9]{32}', args.marker):
        parser.error('Identificador de ensaio inválido.')
    platform = Platform(load_profile())
    identity = Identity(load_profile())
    ref = platform.db.collection('recoveryAcceptance').document(args.marker)
    path = data_directory() / (args.marker + '.bin')
    purpose, value = args.marker, 'fixture-only-no-live-secret'
    operations=Operations(platform)
    if args.action == 'prepare':
        account = identity.call('signUp', {'email': uuid4().hex + '@example.test',
            'password': 'Senha temporaria de restauracao', 'returnSecureToken': True})
        platform.provision(account)
        uid,tid=account['localId'],key(account['localId'])
        image=BytesIO();Image.new('RGB',(32,48),'navy').save(image,'PNG')
        media=operations.upload(uid,tid,image.getvalue())
        offer=operations.save_draft(uid,tid,Draft(name='Produto do ensaio de recuperação',price_cents=11100,photo_asset=media))
        operations.favorite(uid,tid,offer['id'],True)
        ref.create({'uid':uid,'tenantId':tid,'offerId':offer['id'],'mediaId':media,
                    'storageBytes':operations.storage.inventory(uid,tid)['bytes'],
                    'state': 'before', 'cipher': platform.vault.encrypt(purpose, value)})
        path.write_bytes(b'original fixture bytes')
    elif args.action == 'mutate':
        record=ref.get().to_dict()
        if record.get('offerId'):
            operations.save_draft(record['uid'],record['tenantId'],Draft(name='Produto do ensaio de recuperação',price_cents=22200,photo_asset=record['mediaId'],manual_reviewed=True),record['offerId'])
            operations.file(record['uid'],record['tenantId'],record['mediaId']).write_bytes(b'changed synthetic image')
        ref.update({'state': 'after'})
        path.write_bytes(b'changed fixture bytes')
    elif args.action == 'verify':
        record = ref.get().to_dict()
        assert record and record['state'] == 'before', 'Firestore não recuperado'
        if record.get('tenantId'):
            assert platform.tenant_context(record['uid'], record['tenantId']).role == 'owner', 'Operação não recuperada'
        assert identity.account(record['uid'])['localId'] == record['uid'], 'Identidade não recuperada'
        assert platform.vault.decrypt(purpose, record['cipher']) == value, 'Chave/cifra não recuperada'
        assert path.read_bytes() == b'original fixture bytes', 'Arquivo não recuperado'
        if record.get('offerId'):
            tid,uid=record['tenantId'],record['uid']
            assert operations.draft(uid,tid,record['offerId'])['price_cents']==11100,'Oferta não recuperada'
            with operations.search.connect() as sql:
                assert sql.execute('SELECT price FROM offers WHERE tenant=? AND id=?',(tid,record['offerId'])).fetchone()[0]==11100,'Índice não recuperado'
            assert operations.search.query(tid,uid,favorite=True)['total']==1,'Favorito não recuperado'
            assert operations.storage.inventory(uid,tid)['bytes']==record['storageBytes'],'Cota não recuperada'
            with Image.open(operations.file(uid,tid,record['mediaId'])) as image:assert image.size==(32,48),'Imagem não recuperada'
    else:
        record = ref.get().to_dict()
        if record:
            identity.client.post('/accounts:delete', params={'key': 'emulator'},
                headers={'Authorization': 'Bearer owner'}, json={'localId': record['uid']}).raise_for_status()
        ref.delete()
        path.unlink(missing_ok=True)
    identity.client.close()
    platform.db.close()
    print('Ensaio ' + args.action + ': OK (Firestore, identidade, arquivo, cifra; índice/cota quando presentes).')


if __name__ == '__main__':
    main()
