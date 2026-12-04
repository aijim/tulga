import json
import tempfile
import unittest
from pathlib import Path
from tulga import TulgaAgent
from tests.test_hybrid_agent import FakeClient
from tests.test_workplace_skill_collection import Backend

class Echo:
 def __init__(self):self.calls=[]
 def list_capabilities(self):return [{'name':'echo','description':'Return a value','inputs':{'value':'str'},'execution_type':'pure_computation'}]
 def validate(self,name,args):
  if name!='echo' or set(args)!={'value'}:raise ValueError('invalid request')
  return args
 def execute(self,name,args,eid):self.calls.append(args);return {'status':'completed','value':args['value']}

class FlatReactiveTests(unittest.TestCase):
 def test_flat_action_evidence_and_completion(self):
  client=FakeClient([{'kind':'tool','name':'echo','arguments':{'value':'hello'}},{'kind':'respond','text':'hello'}]);backend=Echo();agent=TulgaAgent(client,backend)
  root=agent.submit('Echo hello',execution_mode='reactive',task_id='flat');agent.advance()
  self.assertEqual(agent.inspect(root)['status'],'completed');self.assertEqual(agent.inspect(root)['model_calls'],2);self.assertEqual(list(agent._controller.runtime.frames),['flat'])
  self.assertEqual(agent.outputs(root)[0]['value'],'hello');self.assertEqual(backend.calls,[{'value':'hello'}]);self.assertTrue(agent.evidence(root)['receipts'])
  self.assertEqual(len(client.prompts),2);self.assertIn('deterministic',client.prompts[0]['instruction'])
 def test_pending_reply_and_restoration(self):
  client=FakeClient([{'kind':'tool','name':'request_reply','arguments':{'room_id':'r','sender':'s','headers':'{}','text':'question'}}]);backend=Backend();agent=TulgaAgent(client,backend,timeout_seconds=None)
  root=agent.submit('Ask a question',execution_mode='reactive',task_id='r');agent.advance();pending=agent.inspect(root)['pending'];self.assertEqual(len(pending),1);self.assertEqual(agent.inspect(root)['status'],'waiting')
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'snapshot';agent.save(path);client=FakeClient([{'kind':'respond','text':'received'}]);agent=TulgaAgent.resume(path,client,Backend());self.assertTrue(agent.observe(pending[0]['id'],{'status':'completed','value':{'msg':'reply'}}));agent.advance()
   self.assertEqual(agent.inspect(root)['status'],'completed');self.assertEqual(agent.outputs(root)[0]['value'],'received');self.assertEqual(len(agent._controller.runtime.frames),1)
   self.assertIn('reply',json.dumps(client.prompts[0]))
 def test_invalid_action_bounded_and_no_retry_of_failed_side_effect(self):
  class Fail(Echo):
   def list_capabilities(self):return [{'name':'echo','description':'Mutate','inputs':{'value':'str'},'execution_type':'external_mutation'}]
   def execute(self,name,args,eid):self.calls.append(args);raise RuntimeError('uncertain outcome')
  proposal={'kind':'tool','name':'echo','arguments':{'value':'x'}};backend=Fail();agent=TulgaAgent(FakeClient([proposal,proposal]),backend)
  task=agent.submit('work',execution_mode='reactive',budget=2);agent.advance();self.assertEqual(agent.inspect(task)['status'],'blocked');self.assertEqual(len(backend.calls),1)
 def test_unauthorized_capability_is_never_executed(self):
  agent=TulgaAgent(FakeClient([{'kind':'tool','name':'hidden','arguments':{}}]),Echo());task=agent.submit('try',execution_mode='reactive',budget=1);agent.advance();self.assertEqual(agent.inspect(task)['status'],'blocked')
 def test_flat_table_action_uses_scoped_artifact_and_exact_decimal(self):
  from adapters.workplace.browser_backend import CombinedBackend
  from adapters.workplace.table_processing import TableProcessingBackend
  spec={'operation':'group_aggregate','missing':'reject','group_by':['employee'],'aggregates':[{'column':'cost','function':'sum','as':'cost'}]}
  plan={'kind':'tool','name':'process_table','arguments':{'binding':'t:table','right_binding':'','spec_json':json.dumps(spec)}}
  table={'schema':{'employee':'string','cost':'decimal'},'rows':[{'employee':'A','cost':'0.10'},{'employee':'A','cost':'0.20'}]}
  with tempfile.TemporaryDirectory() as tmp:
   agent=TulgaAgent(FakeClient([plan,{'kind':'respond','text':'done'}]),CombinedBackend(TableProcessingBackend()),artifact_root=tmp,artifact_threshold=1)
   task=agent.submit('group',execution_mode='reactive',task_id='t',inputs={'table':table});agent.advance()
   action=agent._controller.runtime.agent_state['__table_processing__'][0]
   self.assertEqual(agent.artifact(task,action['output_ref'])['rows'],[{'employee':'A','cost':'0.30'}])
   self.assertEqual(action['input_bindings'],['t:table'])
