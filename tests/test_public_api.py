import tempfile
import unittest
from pathlib import Path
from tulga import TulgaAgent
from tests.test_hybrid_agent import FakeClient
from tests.test_workplace_skill_collection import Backend, contacts, plan
from tests.test_autonomous_workplace_skills import WorkplaceBackend, initial


class EmptyBackend:
 def list_capabilities(self):return []
 def validate(self,name,args):raise ValueError('unavailable')


class PublicAPITests(unittest.TestCase):
 def test_configured_factory_output_and_restore(self):
  def workflow(inputs):
   return {'steps':[{'id':'sum','skill':'calculate','goal':'Sum values','inputs':{'values':inputs['values'],'unit':'minor_currency'},'output':'total'}]}
  with tempfile.TemporaryDirectory() as tmp:
   agent=TulgaAgent(FakeClient([]),EmptyBackend(),artifact_root=Path(tmp)/'artifacts')
   task=agent.execute('Calculate total',workflow,inputs={'values':[100,25]},task_id='task')
   agent.advance();self.assertEqual(agent.inspect(task)['status'],'completed')
   self.assertEqual(agent.outputs(task)[0]['value'],125)
   self.assertTrue(agent.evidence(task)['events'])
   path=Path(tmp)/'snapshot';agent.save(path)
   restored=TulgaAgent.resume(path,FakeClient([]),EmptyBackend())
   self.assertEqual(restored.outputs(task)[0]['value'],125)
 def test_retrieve_intermediate_results(self):
  workflow={'steps':[{'id':'first','skill':'calculate','goal':'first','inputs':{'values':[1,2]},'output':'subtotal'},
                     {'id':'second','skill':'calculate','goal':'second','inputs':{'values':[4]},'output':'final','depends_on':['first']}]}
  agent=TulgaAgent(FakeClient([]),EmptyBackend());task=agent.execute('Calculate',workflow,task_id='t');agent.advance()
  self.assertEqual(len(agent.outputs(task)),1)
  self.assertEqual({b['name']:b['value'] for b in agent.outputs(task,include_intermediate=True)},{'subtotal':3,'final':4})
 def test_autonomous_and_explicit_mode(self):
  agent=TulgaAgent(FakeClient([initial()]),WorkplaceBackend())
  self.assertEqual(agent.submit('Discover contacts',execution_mode='autonomous',task_id='a',budget=2),'a')
  self.assertEqual(agent._controller.skill_runner.state['selection']['a'],'model_generated')
  with self.assertRaises(ValueError):agent.submit('x',execution_mode='automatic')
 def test_reactive_uses_existing_hybrid_controller(self):
  agent=TulgaAgent(FakeClient([{'kind':'respond','text':'done'}]),WorkplaceBackend())
  task=agent.submit('Answer',execution_mode='reactive',task_id='reactive',budget=4)
  agent.advance();self.assertEqual(agent.inspect(task)['status'],'completed')
  self.assertEqual(list(agent._controller.runtime.frames),['reactive'])
 def test_autonomous_input_binding_used_by_registered_table_action(self):
  import json
  from tulga.adapters.workplace.browser_backend import CombinedBackend
  from tulga.adapters.workplace.table_processing import TableProcessingBackend
  spec={'operation':'group_aggregate','missing':'reject','group_by':['employee'],'aggregates':[{'column':'days','function':'sum','as':'days'}]}
  plan={'steps':[{'id':'aggregate','skill':'native_action','goal':'group records','inputs':{'name':'process_table','arguments':{'binding':'t:attendance','right_binding':'','spec_json':json.dumps(spec)}},'output':'totals'}]}
  data={'schema':{'employee':'string','days':'integer'},'rows':[{'employee':'A','days':2},{'employee':'A','days':3}]}
  with tempfile.TemporaryDirectory() as tmp:
   agent=TulgaAgent(FakeClient([plan]),CombinedBackend(TableProcessingBackend()),artifact_root=tmp,artifact_threshold=1)
   task=agent.submit('Group data',execution_mode='autonomous',task_id='t',inputs={'attendance':data});agent.advance()
   self.assertEqual(agent.inspect(task)['status'],'completed')
   result=next(o['provenance'][0] for o in agent._controller.runtime.agent_state['__information__']['objects'].values() if o.get('provenance') and o['provenance'][0].get('action')=='process_table')
   self.assertEqual(agent._controller.runtime.store.artifact_store.get(result['output_ref'])['rows'],[{'employee':'A','days':5}])
   self.assertEqual(agent.artifact(task,result['output_ref'])['rows'],[{'employee':'A','days':5}])
   with self.assertRaises(PermissionError):agent.artifact(task,'sha256:'+'0'*64)
 def test_cancel_waiting_and_late_reply(self):
  backend=Backend();agent=TulgaAgent(FakeClient([]),backend,timeout_seconds=None)
  task=agent.execute('Collect',plan(),contacts=contacts(),task_id='task',budget=4)
  agent.advance();state=agent.inspect(task);self.assertEqual(len(state['pending']),4)
  eid=state['pending'][0]['id'];agent.cancel(task);self.assertEqual(agent.inspect(task)['status'],'cancelled')
  self.assertFalse(agent.observe(eid,{'status':'completed','value':{'msg':'late'}}))
  agent._controller.app.manager.fire_due('2099-01-02T00:00:00+00:00')
  self.assertFalse(any(e.startswith('timer:') for e in agent._controller.app.manager.state['inbox']))
 def test_public_views_are_task_scoped_and_redacted(self):
  agent=TulgaAgent(FakeClient([]),EmptyBackend())
  task=agent.execute('Compute',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1]},'output':'result'}]},task_id='t')
  agent._controller.runtime._event(task,'test',{'headers':{'authorization':'secret'}})
  agent.advance();self.assertEqual(agent.evidence(task)['events'][1]['data']['headers'],'[REDACTED]')
