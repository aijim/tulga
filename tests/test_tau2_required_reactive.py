import json,unittest
from tau2.runner import build_environment
from tulga.adapters.tau2.required_reactive import RequiredTauAgent
from tau2.data_model.message import UserMessage,ToolMessage
from tests.test_hybrid_agent import FakeClient
class RequiredReferenceTests(unittest.TestCase):
 def test_requirement_rejects_known_literal_and_allows_scoped_reference(self):
  env=build_environment('retail');m=FakeClient([{'kind':'tool','name':'find_user_id_by_email','arguments':{'arguments_json':'{"email":"a@example.com"}'}},{'kind':'tool','name':'get_order_details','arguments':{'arguments_json':'{}'}}]);a=RequiredTauAgent(env.get_tools(),env.get_policy(),m);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Find'),s);call=out.tool_calls[0];bid='tau_turn_1:tool_result_'+call.id
  m.replies[0]['arguments']['arguments_json']=json.dumps({'order_id':{'$ref':{'binding':bid,'path':['order_id']}}})
  out,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content='{"order_id":"#W1234567"}',requestor='assistant',error=False),s);self.assertEqual(out.tool_calls[0].arguments['order_id'],'#W1234567')
  with self.assertRaises(ValueError):s.backend.delegate.validate('get_order_details',{'arguments_json':'{"order_id":"#W1234567"}'})
