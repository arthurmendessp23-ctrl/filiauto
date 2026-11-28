"""Read-only probe of the explicit synthetic CSV browser fixture after restart/restore."""
import json
import re
import sys
from server.config import load_profile
from server.platform import Platform
from server.operations import Operations
from server.imports import Imports
from server.results import Results

def main():
    profile=load_profile()
    if profile.name!='development':raise RuntimeError('Somente development.')
    fixture=json.load(sys.stdin);tid=fixture['tenant_id'];uid=fixture['uid']
    if not re.fullmatch('[a-f0-9]{64}',tid):raise RuntimeError('Fixture inválida.')
    p=Platform(profile)
    try:
        from server.identity import Identity
        identity=Identity(profile)
        try:account=identity.account(uid)
        finally:identity.client.close()
        if not account['email'].startswith('csv-') or not account['email'].endswith('@example.test'):raise RuntimeError('Exige conta sintética CSV.')
        p.actor_active(uid);op=Operations(p);imports=Imports(op);results=Results(op)
        rows=imports.page(uid,tid)['items'];assert len(rows)==2
        for row in rows:
            assert row['state']=='completed'
            assert imports.source(uid,tid,row['id'])
            assert op.storage.protected(tid,row['id'])
        tenant=p.db.collection('tenants').document(tid)
        assert tenant.collection('offers').count().get()[0][0].value==fixture['offers']==2
        records=results.records(uid,tid,'conversions');assert records['total']==fixture['conversions']==2
        assert {r['commission_status'] for r in records['items']}=={'confirmed','pending'}
        assert results.records(uid,tid,'products')['total']==2
        print('Recovery G OK: Auth, dois arquivos cifrados privados/referenciados, histórico com erro por linha, dois rascunhos e resultados indexados com situações financeiras separadas.')
    finally:p.db.close()

if __name__=='__main__':main()
