import json, unittest
from tau2.runner import build_environment
from tau2.data_model.message import UserMessage, ToolMessage
from tulga.adapters.tau2.inspectable_reactive import InspectableTauAgent
from tests.test_hybrid_agent import FakeClient

class InspectionTests(unittest.TestCase):
 def test_full_result_access_and_scope(self):
  env=build_environment('retail')
  client=FakeClient([{'kind':'tool','name':'find_user_id_by_email','arguments':{'arguments_json':'{"email":"a@example.com"}'}}, {'kind':'tool','name':'inspect_binding','arguments':{'binding':'tau_turn_1:tool_result_PLACEHOLDER','operation':'field','options':'{"path":["variants"],"limit":20}'}}, {'kind':'respond','text':'done'}])
  a=InspectableTauAgent(env.get_tools(),env.get_policy(),client);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Find account'),s);call=out.tool_calls[0]
  client.replies[0]['arguments']['binding']='tau_turn_1:tool_result_'+call.id
  result={'variants':['variant_'+str(i) for i in range(12)],'filler':'x'*5000}
  out,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content=json.dumps(result),requestor='assistant',error=False),s)
  self.assertEqual(out.content,'done')
  self.assertEqual(s.agent._controller.runtime.retrieve_binding('tau_turn_1','tau_turn_1:tool_result_'+call.id).value,result)
  self.assertIn('variant_11',json.dumps(s.agent.outputs('tau_turn_1',include_intermediate=True)))
  r=s.agent._controller.runtime;r.create_task('other',task_id='other')
  r.create_binding('other',{'id':'secret','name':'secret','data_type':'json'});r.resolve_binding('other','secret',42,{'source':'test'})
  with self.assertRaises(PermissionError):r.retrieve_binding('tau_turn_1','secret')
