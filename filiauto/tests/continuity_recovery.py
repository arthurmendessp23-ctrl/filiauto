"""Capture/restore probe for the clearly synthetic A–D browser fixture only."""
import json
import sys
from google.cloud.firestore import FieldFilter
from server.config import load_profile
from server.platform import Platform
from server.repository import key


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in {'capture','mutate','verify'}:raise RuntimeError('Informe capture, mutate ou verify.')
    profile=load_profile()
    if profile.name!='development':raise RuntimeError('Somente development.')
    fixture=json.load(sys.stdin);tid=fixture['tenant_id']
    import re
    if not re.fullmatch('[a-f0-9]{64}',tid) or not fixture['brand']['brand'].startswith('Vitrine'):raise RuntimeError('Fixture inválida.')
    p=Platform(profile);tenant=p.db.collection('tenants').document(tid)
    try:
        if (tenant.collection('settings').document('brand').get().to_dict() or {}).get('brand')!=fixture['brand']['brand']:raise RuntimeError('Marca da fixture não corresponde.')
        record=tenant.collection('testRecovery').document('continuity-ad')
        def rows(name,fields):
            return [{'id':r.id,**{k:r.to_dict().get(k) for k in fields}} for r in tenant.collection(name).order_by('__name__').limit(100).get()]
        def summary():
            owner=tenant.collection('members').where(filter=FieldFilter('role','==','owner')).limit(1).get()[0].id
            p.actor_active(owner)
            channel_rows=tenant.collection('channelConnections').order_by('__name__').limit(20).get()
            channels=[{'id':r.id,'status':r.to_dict()['status'],'secret_hash':key(p.vault.decrypt(tid+':channel:'+r.id,r.to_dict()['encrypted']))} for r in channel_rows]
            with __import__('server.search_index',fromlist=['SearchIndex']).SearchIndex(p.db).connect() as sql:
                offers=[{'id':r[0],'price':r[1],'status':r[2]} for r in sql.execute('SELECT id,price,status FROM offers WHERE tenant=? ORDER BY id',(tid,)).fetchall()]
            queue=[{'id':r.id,'state':r.to_dict()['state']} for r in p.db.collection('distributionJobs').where(filter=FieldFilter('tenantId','==',tid)).order_by('__name__').limit(100).get()]
            private=[{'id':r.id,'state':r.to_dict()['state']} for r in p.db.collection('privateJobs').where(filter=FieldFilter('tenantId','==',tid)).order_by('__name__').limit(100).get()]
            return {'scout':rows('scoutProfiles',['name','minimum_sales','revision']),
                'destinations':rows('destinations',['name','status','revision']),
                'niches':rows('niches',['name','active']),
                'whitelist':rows('privateWhitelist',['active','revision']),
                'conversations':rows('privateConversations',['connectionId','contactId','busyJob']),
                'automations':rows('automations',['name','enabled','revision']),
                'channels':channels,'queue':queue,'private':private,'index':offers,
                'storage_bytes':(tenant.collection('usage').document('storage').get().to_dict() or {})['bytes']}
        mode=sys.argv[1]
        if mode=='capture':
            value=summary()
            assert all(value[k] for k in ('scout','destinations','niches','whitelist','channels','automations','queue','private'))
            assert len(value['index'])==fixture['expected_offer_count']
            assert all(not a['enabled'] for a in value['automations'])
            record.set({'expected':value,'fixture':True})
            print('Fixture A–D capturada: Auth, cifra, perfis, destinos, bot, automações, fila, índice e bytes.')
        elif mode=='mutate':
            expected=record.get().to_dict()['expected']
            for collection,section,changes in [('scoutProfiles','scout',{'minimum_sales':99999}),('destinations','destinations',{'status':'paused'}),
                ('privateWhitelist','whitelist',{'active':False}),('channelConnections','channels',{'status':'disconnected'}),
                ('automations','automations',{'name':'Rotina de laboratório alterada'})]:
                tenant.collection(collection).document(expected[section][0]['id']).update(changes)
            p.db.collection('distributionJobs').document(expected['queue'][0]['id']).update({'state':'failed'})
            print('Somente registros sintéticos conhecidos da fixture foram alterados para o ensaio de restauração.')
        else:
            assert summary()==record.get().to_dict()['expected'],'Restauração da fixture A–D não corresponde.'
            print('Recuperação A–D OK: Auth, cifra de conexão, whitelist/conversa, perfis, destino/nicho, automação pausada, fila, índice e armazenamento.')
    finally:p.db.close()


if __name__=='__main__':main()
