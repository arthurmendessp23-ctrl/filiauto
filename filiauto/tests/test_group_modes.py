"""Separate collection, prepared-offer publishing and manual commands."""
import unittest
from unittest.mock import patch
from tests.test_definitive import DefinitiveTest as h
from server import models
from server.groups import Groups,GroupInput
from server.private_bot import PrivateBot
from server.automations import Automations
from server.distribution import Distribution
from server.repository import key

class GroupModesTest(unittest.TestCase):
 setUpClass=classmethod(h.setUpClass.__func__)
 setUp=h.setUp;tearDown=h.tearDown
 account=h.account;login=h.login;call=h.call;image=h.image;product=h.product;pro=h.pro
 def fixture(self,**values):
  self.pro();uid=self.a['localId']
  cid=PrivateBot(self.operations).save_connection(uid,self.ta,models.ChannelConnection(name='Conexão de laboratório'))['id']
  data=GroupInput(connection_id=cid,external_id='sandbox-offers',name='Grupo Casa',niche='Casa',consent=True,**values)
  saved=Groups(self.operations).save(uid,self.ta,data)
  return data,saved
 def test_prepared_automation_does_not_start_scout_and_manual_release_does_not_enable_it(self):
  data,group=self.fixture(prepared=True,collect=False,enabled=False)
  uid=self.a['localId'];tenant=self.repo.db.collection('tenants').document(self.ta)
  self.assertFalse(tenant.collection('scoutProfiles').document(key('group-scout:'+group['id'])[:32]).get().to_dict()['automatic'])
  aid=key('group-prepared:'+group['id'])[:32]
  self.assertTrue(tenant.collection('automations').document(aid).get().to_dict()['enabled'])
  self.operations.save_draft(uid,self.ta,models.Draft(name='Oferta manual de casa',price_cents=1990,niche='Casa'))
  with patch('server.scout.Scout.search',side_effect=AssertionError('No collection requested')):
   result=Automations(self.operations).run(uid,self.ta,aid)
  self.assertEqual(result['queued'],1)
  disabled=data.model_copy(update={'prepared':False,'expected_revision':group['revision']})
  Groups(self.operations).save(uid,self.ta,disabled,group['id'])
  Distribution(self.operations).release(uid,self.ta,models.QueueRelease(destination_id=group['id'],request_key='e'*32))
  self.assertFalse(tenant.collection('automations').document(aid).get().to_dict()['enabled'])
 def test_collection_can_run_without_publishing_and_publishing_can_reuse_candidates(self):
  data,group=self.fixture(collect=True,enabled=False)
  uid=self.a['localId'];tenant=self.repo.db.collection('tenants').document(self.ta)
  pid=key('group-scout:'+group['id'])[:32];aid=key('group-automation:'+group['id'])[:32]
  self.assertTrue(tenant.collection('scoutProfiles').document(pid).get().to_dict()['automatic'])
  self.assertFalse(tenant.collection('automations').document(aid).get().to_dict()['enabled'])
  data=data.model_copy(update={'collect':False,'enabled':True,'expected_revision':group['revision']})
  Groups(self.operations).save(uid,self.ta,data,group['id'])
  with patch('server.scout.Scout.search',side_effect=AssertionError('No collection requested')):
   Automations(self.operations).run(uid,self.ta,aid)
  self.assertFalse(tenant.collection('scoutProfiles').document(pid).get().to_dict()['automatic'])
 def test_any_continuous_mode_requires_explicit_consent(self):
  data,group=self.fixture()
  with self.assertRaises(ValueError):Groups(self.operations).save(self.a['localId'],self.ta,data.model_copy(update={'prepared':True,'consent':False,'expected_revision':group['revision']}),group['id'])
 def test_niche_changes_use_catalogue_and_existing_aliases_still_work(self):
  data,group=self.fixture()
  service=Groups(self.operations)
  data=data.model_copy(update={'expected_revision':group['revision']})
  with self.assertRaisesRegex(ValueError,'Selecione um nicho'):
   service.save(self.a['localId'],self.ta,data.model_copy(update={'niche':'Nicho livre'}),group['id'])
  updated=service.save(self.a['localId'],self.ta,data.model_copy(update={'niche':'Decoração'}),group['id'])
  self.assertEqual(updated['groupConfig']['niche'],'Decoração')
