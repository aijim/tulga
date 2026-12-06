import json,unittest
from tau2.runner import build_environment
from tulga.adapters.tau2.reference_reactive import ReferenceTauAgent
from tau2.data_model.message import UserMessage,ToolMessage
from tests.test_hybrid_agent import FakeClient
class ReferenceTests(unittest.TestCase):
 def test_user_turn_retains_previous_tool_binding(self):
  env=build_environment('retail');model=FakeClient([{'kind':'tool','name':'find_user_id_by_email','arguments':{'arguments_json':'{"email":"a@example.com"}'}},{'kind':'respond','text':'Which order?'},{'kind':'tool','name':'get_order_details','arguments':{'arguments_json':'{}'}}]);a=ReferenceTauAgent(env.get_tools(),env.get_policy(),model);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Find my order'),s);call=out.tool_calls[0]
  bid='tau_turn_1:tool_result_'+call.id
  out,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content='{"order_id":"#W1234567"}',requestor='assistant',error=False),s);self.assertEqual(out.content,'Which order?')
  model.replies[0]['arguments']['arguments_json']=json.dumps({'order_id':{'$ref':{'binding':bid,'path':['order_id']}}})
  out,s=a.generate_next_message(UserMessage(role='user',content='Use the order you found'),s)
  self.assertEqual(out.tool_calls[0].arguments,{'order_id':'#W1234567'});self.assertEqual(s.active_task,'tau_turn_1');self.assertEqual(len(s.agent._controller.runtime.frames),1)
 def test_external_delegation_hydrates_exact_and_rejects_unauthorized(self):
  env=build_environment('retail');model=FakeClient([{'kind':'tool','name':'find_user_id_by_email','arguments':{'arguments_json':'{"email":"a@example.com"}'}},{'kind':'tool','name':'get_order_details','arguments':{'arguments_json':'{}'}}]);a=ReferenceTauAgent(env.get_tools(),env.get_policy(),model);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Get data'),s);call=out.tool_calls[0]
  bid='tau_turn_1:tool_result_'+call.id
  model.replies[0]['arguments']['arguments_json']=json.dumps({'order_id':{'$ref':{'binding':bid,'path':['order_id']}}})
  out,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content='{"order_id":"#W1234567"}',requestor='assistant',error=False),s)
  self.assertEqual(out.tool_calls[0].arguments,{'order_id':'#W1234567'});event=s.backend.delegate.reference_events[-1];self.assertEqual(event['reference_count'],1);self.assertTrue(event['hydration_exact'])
  r=s.agent._controller.runtime;r.create_task('other',task_id='other');r.create_binding('other',{'id':'secret','name':'secret','data_type':'str'});r.resolve_binding('other','secret','hidden',{'source':'test'});s.backend.delegate.activate_frame('tau_turn_1')
  with self.assertRaises(PermissionError):s.backend.delegate.validate('get_order_details',{'arguments_json':json.dumps({'order_id':{'$ref':{'binding':'secret','path':[]}}})})

 def test_scoped_reference_survives_snapshot_restoration(self):
  import tempfile
  from pathlib import Path
  from tulga.runtime.unified import TaskRuntime
  from tulga.adapters.tau2.reference_reactive import ReferenceTauBackend
  with tempfile.TemporaryDirectory() as tmp:
   r=TaskRuntime();r.enable_artifacts(Path(tmp)/'artifacts',threshold=1);r.create_task('root',task_id='root');r.create_binding('root',{'id':'order','name':'order','data_type':'dict'});r.resolve_binding('root','order',{'id':'#W1234567'},{'source':'test'})
   path=Path(tmp)/'snapshot.json';r.save(path);restored=TaskRuntime.load(path);backend=ReferenceTauBackend(build_environment('retail').get_tools(),'reference_contract');backend.attach_runtime(restored);backend.activate_frame('root')
   args={'arguments_json':json.dumps({'order_id':{'$ref':{'binding':'order','path':['id']}}})};backend.execute('get_order_details',args,'test');self.assertEqual(backend.queue[-1]['arguments']['order_id'],'#W1234567');self.assertTrue(backend.reference_events[-1]['hydration_exact'])
