"""Private lifecycle contracts; synthetic events never prove real account pairing."""
import base64
from io import BytesIO
from datetime import timedelta
import unittest
from unittest.mock import patch
from PIL import Image
from google.cloud import firestore
from tests import test_platform as h
from server.web_whatsapp import WebWhatsApp,WebRunner,Connect,Change
from server.groups import Groups,GroupInput
from server.repository import AccessDenied,now


class WebWhatsAppTest(unittest.TestCase):
    setUpClass=classmethod(h.PlatformTest.setUpClass.__func__)
    setUp=h.PlatformTest.setUp
    account=h.PlatformTest.account;login=h.PlatformTest.login;call=h.PlatformTest.call;image=h.PlatformTest.image
    def tearDown(self):
        for row in self.repo.db.collection('webSessions').where(filter=firestore.FieldFilter('tenantId','==',self.ta)).stream():row.reference.update({'active':False})
        h.PlatformTest.tearDown(self)
    def service(self):return WebWhatsApp(self.operations)
    def connect(self):return self.service().connect(self.a['localId'],self.ta,Connect(unofficial_accepted=True))
    def event(self,connection,**event):self.service().event({'key':self.ta+':'+connection['id'],'revision':connection['revision'],**event})
    def test_consent_role_csrf_quota_and_cross_tenant(self):
        root='/workspaces/'+self.ta+'/whatsapp-web/connect'
        self.assertEqual(self.call(root,{}).status_code,400)
        self.assertEqual(self.client.post('/api/v1'+root,json={'unofficial_accepted':True}).status_code,403)
        self.repo.db.collection('tenants').document(self.ta).update({'limits':{'channel_connections':1}})
        conn=self.connect()
        with self.assertRaises(ValueError):self.connect()
        with self.assertRaises(AccessDenied):self.service().state(self.b['localId'],self.tb,conn['id'])
        self.repo.db.collection('tenants').document(self.ta).collection('members').document(self.a['localId']).update({'role':'operator'})
        with self.assertRaises(AccessDenied):self.service().state(self.a['localId'],self.ta,conn['id'])

    def test_qr_is_private_encrypted_expiring_png_not_json_secret(self):
        conn=self.connect();buffer=BytesIO();Image.new('RGB',(4,4),'white').save(buffer,format='PNG')
        png=buffer.getvalue();encoded='data:image/png;base64,'+base64.b64encode(png).decode()
        self.event(conn,state='qr',qr=encoded)
        response=self.call('/workspaces/'+self.ta+'/whatsapp-web/'+conn['id'],method='GET')
        self.assertEqual(response.status_code,200);self.assertIs(response.json()['qr'],True)
        self.assertNotIn(encoded,response.text)
        ref=self.service().ref(self.a['localId'],self.ta,conn['id']);stored=ref.get().to_dict()
        self.assertNotIn(encoded,str(stored))
        image=self.call('/workspaces/'+self.ta+'/whatsapp-web/'+conn['id']+'/qr',method='GET')
        self.assertEqual(image.content,png);self.assertEqual(image.headers['cache-control'],'no-store')
        ref.update({'observedAt':now()-timedelta(seconds=60)})
        self.assertFalse(self.service().state(self.a['localId'],self.ta,conn['id'])['qr'])
        self.assertEqual(self.call('/workspaces/'+self.ta+'/whatsapp-web/'+conn['id']+'/qr',method='GET').status_code,404)

    def test_phone_code_is_private_expires_and_binds_only_requested_number(self):
        uid=self.a['localId']
        request='/workspaces/'+self.ta+'/whatsapp-web/connect'
        self.assertEqual(self.call(request,{'unofficial_accepted':True,'phone_number':'11912345678'}).status_code,400)
        response=self.call(request,{'unofficial_accepted':True,'phone_number':'+55 (11) 91234-5678'})
        self.assertEqual(response.status_code,200,response.text)
        conn=response.json()
        cid=conn['id']
        path='/workspaces/'+self.ta+'/whatsapp-web/'+cid
        self.assertEqual(conn['link_method'],'phone')
        self.assertNotIn('91234',response.text)
        self.assertEqual(self.call(request,{'unofficial_accepted':True,'phone_number':'+55 (11) 91234-5678'}).status_code,400)
        control=self.repo.db.collection('webSessions').document(self.ta+':'+cid)
        self.assertNotIn('5511912345678',str(control.get().to_dict()))
        runner=WebRunner(self.operations)
        self.assertEqual(runner.pairing_phone(control.get(),conn['revision']),'5511912345678')
        self.assertIsNone(runner.pairing_phone(control.get(),conn['revision']))
        self.assertEqual(self.call(path+'/pairing-code',method='GET').status_code,404)
        self.event(conn,state='pairing',pairing_code='A1B2C3D4')
        ref=self.service().ref(uid,self.ta,cid)
        self.assertNotIn('A1B2C3D4',str(ref.get().to_dict()))
        self.assertTrue(self.call(path,method='GET').json()['pairing_code_available'])
        self.assertNotIn('A1B2C3D4',self.call(path,method='GET').text)
        code=self.call(path+'/pairing-code',method='GET')
        self.assertEqual(code.json()['code'],'A1B2C3D4')
        self.assertEqual(code.headers['cache-control'],'no-store')
        self.login(self.b)
        self.assertEqual(self.call(path+'/pairing-code',method='GET').status_code,404)
        self.login(self.a)
        self.event(conn,state='connected',number='+5511912345677')
        self.assertEqual(self.call(path,method='GET').json()['status'],'pairing')
        self.event(conn,state='connected',number='+5511912345678')
        self.assertEqual(self.call(path,method='GET').json()['status'],'connected')
        self.assertNotIn('pairingEncrypted',control.get().to_dict())
        self.assertEqual(self.call(path+'/pairing-code',method='GET').status_code,404)
        self.event(conn,state='pairing',pairing_code='A1B2C3D4')
        self.assertEqual(self.call(path,method='GET').json()['status'],'connected')

    def test_pairing_timeout_never_discloses_code_or_replays_request(self):
        uid=self.a['localId']
        service=self.service()
        conn=service.connect(uid,self.ta,Connect(unofficial_accepted=True,phone_number='+5511912345678'))
        self.event(conn,state='pairing',pairing_code='A1B2C3D4')
        future=now()+timedelta(minutes=4)
        control=self.repo.db.collection('webSessions').document(self.ta+':'+conn['id'])
        with patch('server.web_whatsapp.now',return_value=future):
            self.assertEqual(service.state(uid,self.ta,conn['id'])['status'],'pairing_expired')
            with self.assertRaises(AccessDenied):service.pairing_code(uid,self.ta,conn['id'])
            self.assertIsNone(WebRunner(self.operations).pairing_phone(control.get(),conn['revision']))
            self.event(conn,state='timeout')
        self.assertNotIn('pairingEncrypted',control.get().to_dict())

    def test_real_group_binding_is_inventory_scoped_and_never_simulation(self):
        conn=self.connect();self.event(conn,state='connected',number='+5500000000000',groups=[{'id':'123456789@g.us','name':'Grupo de contrato'}])
        groups=Groups(self.operations)
        eligible=groups.eligible(self.a['localId'],self.ta,conn['id'])
        self.assertFalse(eligible[0]['simulated'])
        data=GroupInput(connection_id=conn['id'],external_id=eligible[0]['id'],name='Meu grupo',niche='Casa')
        saved=groups.save(self.a['localId'],self.ta,data)
        record=self.repo.db.collection('tenants').document(self.ta).collection('destinations').document(saved['id']).get().to_dict()
        self.assertEqual(record['channel'],'whatsapp_group');self.assertEqual(record['address'],'123456789@g.us')
        self.assertFalse(saved['simulated'])
        with self.assertRaises(ValueError):groups.save(self.a['localId'],self.ta,data.model_copy(update={'external_id':'999999999@g.us'}))
        with self.assertRaises(ValueError):groups.save(self.a['localId'],self.ta,data.model_copy(update={'enabled':True,'consent':True,'expected_revision':saved['revision']}),saved['id'])

    def test_group_avatar_is_private_and_tracks_synced_name(self):
        conn=self.connect()
        group_id='123456789@g.us'
        url='https://pps.whatsapp.net/picture?fixture=1'
        self.event(conn,state='connected',groups=[{'id':group_id,'name':'Nome sincronizado'}],photos={group_id:url})
        saved=Groups(self.operations).save(self.a['localId'],self.ta,GroupInput(connection_id=conn['id'],external_id=group_id,name='Nome anterior',niche='Casa'))
        root='/workspaces/'+self.ta
        destination=root+'/groups/'+saved['id']
        identity=self.call(destination+'/identity',method='GET')
        self.assertEqual(identity.json()['name'],'Nome sincronizado')
        self.assertTrue(identity.json()['has_photo'])
        self.assertNotIn(url,self.call(root+'/whatsapp-web/'+conn['id'],method='GET').text)
        with patch('server.group_photos.fetch_cdn_image',return_value=self.image()) as fetch:
            thumbnail=self.call(destination+'/avatar',method='GET')
            self.assertEqual(thumbnail.status_code,200)
            self.assertIn('no-store',thumbnail.headers['cache-control'])
            self.assertEqual(thumbnail.headers['content-type'],'image/png')
            fetch.assert_called_once()
            denied=self.call('/workspaces/'+self.tb+'/groups/'+saved['id']+'/avatar',method='GET')
            self.assertEqual(denied.status_code,404)
            self.event(conn,state='connected',groups=[{'id':group_id,'name':'Nome sincronizado'}],photos={group_id:'https://whatsapp.net.example.test/private'})
            self.assertEqual(self.call(destination+'/avatar',method='GET').status_code,404)
            fetch.assert_called_once()

    def test_disconnect_fences_late_events_and_reconnect_keeps_separate_identity(self):
        conn=self.connect();uid=self.a['localId']
        self.event(conn,state='connected',number='+5500000000000',groups=[])
        changed=self.service().change(uid,self.ta,conn['id'],Change(action='disconnect',expected_revision=conn['revision']))
        self.event(conn,state='qr',qr='data:image/png;base64,YQ==')
        self.assertEqual(self.service().state(uid,self.ta,conn['id'])['status'],'disconnecting')
        self.event(changed,state='disconnected')
        self.assertEqual(self.service().state(uid,self.ta,conn['id'])['status'],'disconnected')
        reconnected=self.service().connect(uid,self.ta,Connect(unofficial_accepted=True,connection_id=conn['id'],expected_revision=changed['revision']))
        self.assertEqual(conn['id'],reconnected['id']);self.assertNotEqual(conn['revision'],reconnected['revision'])

    def test_suspension_revocation_and_provider_changes_deny_events(self):
        conn=self.connect();ref=self.service().ref(self.a['localId'],self.ta,conn['id'])
        from server.private_bot import PrivateBot
        from server.models import ChannelConnection
        with self.assertRaises(ValueError):PrivateBot(self.operations).save_connection(self.a['localId'],self.ta,ChannelConnection(name='Não substituir',expected_revision=conn['revision']),conn['id'])
        self.repo.db.collection('tenants').document(self.ta).update({'status':'suspended'})
        with self.assertRaises(AccessDenied):self.event(conn,state='connected',number='+5500000000000',groups=[])
        self.assertEqual(ref.get().to_dict()['status'],'connecting')

    def test_worker_start_recovers_saved_session_and_retries_transient_failure(self):
        uid=self.a['localId']
        conn=self.connect()
        self.event(conn,state='connected',number='+5500000000000')
        ref=self.service().ref(uid,self.ta,conn['id'])
        session_key=self.ta+':'+conn['id']
        control=self.repo.db.collection('webSessions').document(session_key)
        # Compatibility with connected records written before linkedAt existed.
        ref.update({'linkedAt':firestore.DELETE_FIELD})
        runner=WebRunner(self.operations)
        with patch.object(runner,'send') as send:
            runner.tick()
            self.assertEqual(ref.get().to_dict()['status'],'reconnecting')
            send.assert_called_once_with(session_key,conn['revision'],'connect',None,phone_number=None,restore=True)
            self.event(conn,state='error')
            runner.tick()
            self.assertEqual(send.call_count,1)
            due=control.get().to_dict()['retryAt']
            with patch('server.web_whatsapp.now',return_value=due):
                runner.tick()
            self.assertEqual(send.call_count,2)
            self.event(conn,state='connected',number='+5500000000000')
            self.assertEqual(ref.get().to_dict()['status'],'connected')
            self.assertNotIn('recoveryAttempts',control.get().to_dict())
            changed=self.service().change(uid,self.ta,conn['id'],Change(action='disconnect',expected_revision=conn['revision']))
            self.event(changed,state='disconnected')
            runner.tick()
            self.assertEqual(send.call_count,2)

    def test_reconnect_restores_without_phone_and_requires_link_after_revocation(self):
        conn=self.connect()
        self.event(conn,state='connected',number='+5500000000000')
        uid=self.a['localId']
        path='/workspaces/'+self.ta+'/whatsapp-web/'+conn['id']
        self.service().ref(uid,self.ta,conn['id']).update({'observedAt':now()-timedelta(seconds=60)})
        payload={'action':'reconnect','expected_revision':conn['revision']}
        response=self.call(path,payload)
        self.assertEqual(response.status_code,200,response.text)
        change=response.json()
        self.assertEqual(change['status'],'reconnecting')
        self.assertEqual(conn['id'],change['id'])
        self.assertEqual(self.call(path,payload).status_code,400)
        self.event(conn,state='connected',number='+5500000000000')
        self.assertEqual(self.call(path,method='GET').json()['status'],'reconnecting')
        self.event(change,state='link_required')
        self.assertEqual(self.call(path,method='GET').json()['status'],'link_required')
        control=self.repo.db.collection('webSessions').document(self.ta+':'+conn['id']).get().to_dict()
        self.assertFalse(control['active'])
        self.assertNotIn('pairingEncrypted',control)
        self.login(self.b)
        self.assertEqual(self.call(path,{'action':'reconnect','expected_revision':change['revision']}).status_code,404)
