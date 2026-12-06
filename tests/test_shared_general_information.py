import tempfile, unittest
from pathlib import Path
from tulga import TulgaAgent
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient
from tulga.runtime.unified.information import InformationResolver

class SharedGeneralInformation(unittest.TestCase):
 def test_reactive_output_shared_across_independent_tasks_and_restore(self):
  decisions=[{'kind':'tool','name':'echo','arguments':{'value':'hello'}},{'kind':'respond','text':'done'},
             {'kind':'tool','name':'echo','arguments':{'value':{'$ref':{'binding':'second:prior','path':['value']}}}},{'kind':'respond','text':'done'}]
  with tempfile.TemporaryDirectory() as tmp:
   backend=Echo();agent=TulgaAgent(FakeClient(decisions),backend,artifact_root=tmp,artifact_threshold=1)
   first=agent.submit('Produce data',task_id='first');agent.advance()
   source=next(b for b in agent.outputs(first,include_intermediate=True) if b['id']=='first:action_1')
   self.assertEqual(source['storage'],'shared');ref=source['data_ref'];self.assertTrue(ref)
   second=agent.submit('Reuse data',task_id='second');self.assertEqual(agent.bind_information(second,'prior',ref),'second:prior')
   agent.advance();self.assertEqual(agent.inspect(second)['status'],'completed');self.assertEqual(backend.calls,[{'value':'hello'},{'value':'hello'}])
   snap=Path(tmp)/'state';agent.save(snap);restored=TulgaAgent.resume(snap,FakeClient([]),Echo())
   self.assertEqual(restored.outputs(first,include_intermediate=True)[0]['value'],'done')
   self.assertEqual(restored._controller.runtime.retrieve_archived_binding('second','second:prior').data_ref,ref)
 def test_reassignment_preserves_old_object_and_denies_untrusted_reference(self):
  agent=TulgaAgent(FakeClient([]),Echo());r=agent._controller.runtime;r.create_task('one',task_id='one');r.create_task('two',task_id='two')
  r.create_binding('one',{'id':'one:x','name':'x','data_type':'str'});first=r.resolve_binding('one','one:x','old',{'source':'observation'})
  resolver=InformationResolver(r);auth=resolver.workspace_authorization();r.create_binding('two',{'id':'two:x','name':'x','data_type':'str'});resolver.bind_object('two',first.data_ref,'two:x',auth)
  second=r.update_binding('one','one:x','new',{'source':'correction'},expected_version=first.version)
  self.assertNotEqual(first.data_ref,second.data_ref);self.assertEqual(r.retrieve_binding('two','two:x').value,'old');self.assertEqual(resolver.get_data(first.data_ref,auth),'old')
  with self.assertRaises(PermissionError):resolver.get_data(first.data_ref,{**auth,'principal':'other'})
  with self.assertRaises(KeyError):agent.bind_information('two','unknown','data_unknown')
  self.assertFalse(r.store.contains('two:unknown'))
  r.complete_task('one',[]);self.assertEqual(resolver.get_data(first.data_ref,auth),'old')
 def test_equal_observations_are_distinct_and_failed_update_publishes_nothing(self):
  agent=TulgaAgent(FakeClient([]),Echo());r=agent._controller.runtime;r.create_task('one',task_id='one')
  for name in ('a','b'):
   r.create_binding('one',{'id':name,'name':name,'data_type':'dict'});r.resolve_binding('one',name,{'value':1},{'observation_id':name})
  a=r.store._bindings['a'].data_ref;b=r.store._bindings['b'].data_ref;objects=r.agent_state['__information__']['objects']
  self.assertNotEqual(a,b);self.assertEqual(objects[a]['content_hash'],objects[b]['content_hash']);self.assertNotEqual(objects[a]['provenance'],objects[b]['provenance'])
  before=len(objects)
  with self.assertRaises(ValueError):r.update_binding('one','a',{'value':2},{},expected_version=0)
  self.assertEqual(len(objects),before)
 def test_explicit_authorization_is_checked_on_restore(self):
  auth={'environment':'test','tenant':'workspace','account':'acct','principal':'person','permissions':['information.read'],'source':'workspace'}
  with tempfile.TemporaryDirectory() as tmp:
   agent=TulgaAgent(FakeClient([]),Echo(),information_authorization=auth);task=agent.submit('wait',task_id='t')
   snap=Path(tmp)/'state';agent.save(snap)
   with self.assertRaises(PermissionError):TulgaAgent.resume(snap,FakeClient([]),Echo(),information_authorization={**auth,'principal':'other'})
   restored=TulgaAgent.resume(snap,FakeClient([]),Echo(),information_authorization=auth);self.assertEqual(restored.inspect(task)['status'],'active')
 def test_service_authorized_object_requires_host_context(self):
  from tulga.runtime.unified.core import Action
  auth={'environment':'test','tenant':'workspace','account':'acct','principal':'person','permissions':['read'],'source':'directory'}
  agent=TulgaAgent(FakeClient([]),Echo());r=agent._controller.runtime;r.create_task('source',task_id='source')
  r.registry.register(Action('directory',lambda:{'entries':['A']},{},'dict',execution_type='mutable_read'))
  r.create_binding('source',{'id':'directory','name':'directory','data_type':'dict'});r.execute_action('source','directory',{},'directory',idempotency_key='read')
  ref=InformationResolver(r).publish_observed_binding('source','directory',auth)
  task=agent.submit('consume',task_id='consumer')
  with self.assertRaises(PermissionError):agent.bind_information(task,'directory',ref)
  self.assertFalse(r.store.contains('consumer:directory'))
  agent.bind_information(task,'directory',ref,authorization=auth)
  self.assertEqual(r.retrieve_binding(task,'consumer:directory').value,{'entries':['A']})
if __name__=='__main__':unittest.main()
