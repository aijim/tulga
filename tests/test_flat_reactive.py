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
 def test_semantic_assessment_requests_bounded_continuation(self):
  client=FakeClient([{'kind':'respond','text':'done'},{'status':'incomplete','reason':'Need evidence'},{'kind':'tool','name':'echo','arguments':{'value':'evidence'}},{'kind':'respond','text':'done'},{'status':'satisfied','reason':'Evidence is present'}]);agent=TulgaAgent(client,Echo());task=agent.submit('Need evidence',task_id='verify',budget=5,semantic_verification=True);agent.advance()
  self.assertEqual(agent.inspect(task)['status'],'completed');self.assertEqual(agent.inspect(task)['model_calls'],5);self.assertEqual([x['purpose'] for x in agent._controller.runtime.agent_state['__flat_reactive__'][task]['traces']].count('semantic_completion'),2)
 def test_unverifiable_assessment_never_completes(self):
  client=FakeClient([{'kind':'respond','text':'done'},{'status':'unverifiable','reason':'No receipt'}]);agent=TulgaAgent(client,Echo());task=agent.submit('Need receipt',budget=2,semantic_verification=True);agent.advance();self.assertEqual(agent.inspect(task)['status'],'blocked')
 def test_semantic_assessment_respects_step_limit_and_restores(self):
  client=FakeClient([{'kind':'respond','text':'done'},{'status':'satisfied','reason':'ok'}]);agent=TulgaAgent(client,Echo());task=agent.submit('Check',task_id='check',budget=2,semantic_verification=True);agent.advance(max_steps=1);self.assertEqual(agent.inspect(task)['model_calls'],1)
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'snapshot';agent.save(path);agent=TulgaAgent.resume(path,client,Echo());agent.advance(max_steps=1);self.assertEqual(agent.inspect(task)['status'],'completed');self.assertEqual(agent.inspect(task)['model_calls'],2)
 def test_conversation_retains_bindings_history_and_restores(self):
  client=FakeClient([{'kind':'tool','name':'echo','arguments':{'value':'original'}},{'kind':'respond','text':'What next?'}]);backend=Echo()
  agent=TulgaAgent(client,backend);task=agent.submit('Keep the original',task_id='conversation',budget=5,conversational=True);agent.advance()
  self.assertEqual(agent.inspect(task)['status'],'active');self.assertTrue(agent._controller.runtime.agent_state['__flat_reactive__'][task]['awaiting_user'])
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'snapshot';agent.save(path);client=FakeClient([{'kind':'respond','text':'original retained'}]);agent=TulgaAgent.resume(path,client,Echo())
   agent.continue_task(task,'Continue with the same value');agent.advance()
   self.assertEqual(len(agent._controller.runtime.frames),1);self.assertIn('original',json.dumps(client.prompts[0]));self.assertIn('Continue with the same value',json.dumps(client.prompts[0]))
   self.assertEqual(agent._controller.runtime.retrieve_binding(task,'conversation:action_1').value['value'],'original')
   with self.assertRaises(ValueError):agent.continue_task('unknown','message')
 def test_completion_contract_blocks_until_evidence_exists(self):
  client=FakeClient([{'kind':'respond','text':'done'},{'kind':'tool','name':'echo','arguments':{'value':'ok'}},{'kind':'respond','text':'done'}]);agent=TulgaAgent(client,Echo())
  contract={'checks':[{'kind':'resolved','binding':'t:action_2'}]};task=agent.submit('Do the work',task_id='t',budget=4,completion_contract=contract);agent.advance()
  self.assertEqual(agent.inspect(task)['status'],'completed');self.assertIn('reactive_error',[e['kind'] for e in agent._controller.runtime.events]);self.assertEqual(agent.inspect(task)['model_calls'],3)
 def test_full_history_and_manageable_values_are_visible(self):
  decisions=[{'kind':'tool','name':'echo','arguments':{'value':str(i)}} for i in range(14)]+[{'kind':'respond','text':'done'}];client=FakeClient(decisions);agent=TulgaAgent(client,Echo());task=agent.submit('Remember',budget=16);agent.advance()
  self.assertEqual(len(client.prompts[-1]['history']),14);self.assertEqual(client.prompts[-1]['history'][0]['result']['value']['value'],'0')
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
  from tulga.adapters.workplace.browser_backend import CombinedBackend
  from tulga.adapters.workplace.table_processing import TableProcessingBackend
  spec={'operation':'group_aggregate','missing':'reject','group_by':['employee'],'aggregates':[{'column':'cost','function':'sum','as':'cost'}]}
  plan={'kind':'tool','name':'process_table','arguments':{'binding':'t:table','right_binding':'','spec_json':json.dumps(spec)}}
  table={'schema':{'employee':'string','cost':'decimal'},'rows':[{'employee':'A','cost':'0.10'},{'employee':'A','cost':'0.20'}]}
  with tempfile.TemporaryDirectory() as tmp:
   agent=TulgaAgent(FakeClient([plan,{'kind':'respond','text':'done'}]),CombinedBackend(TableProcessingBackend()),artifact_root=tmp,artifact_threshold=1)
   task=agent.submit('group',execution_mode='reactive',task_id='t',inputs={'table':table});agent.advance()
   action=next(o['provenance'][0] for o in agent._controller.runtime.agent_state['__information__']['objects'].values() if o.get('provenance') and o['provenance'][0].get('action')=='process_table')
   self.assertEqual(agent.artifact(task,action['output_ref'])['rows'],[{'employee':'A','cost':'0.30'}])
   self.assertEqual(action['input_bindings'],['t:table'])
