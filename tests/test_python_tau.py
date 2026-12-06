import json,unittest
from tau2.runner import build_environment
from tau2.data_model.message import UserMessage,ToolMessage
from tulga.agent.model_client import ModelResponse
from tulga.adapters.tau2.python_agent import PythonTauAgent,ExactInterpreter,cents,mask_identifiers
class ScriptClient:
 def __init__(self,code):self.code=list(code);self.prompts=[]
 def complete(self,p):self.prompts.append(json.loads(p));return ModelResponse(self.code.pop(0))
class PythonTauTests(unittest.TestCase):
 def test_runtime_reference_and_delegation(self):
  env=build_environment('retail');c=ScriptClient(['customer = find_user_id_by_email(email="person@example.com")','order = get_order_details(order_id=customer.order_id)']);a=PythonTauAgent(env.get_tools(),env.get_policy(),c);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Hello'),s);call=out.tool_calls[0];out,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content='{"order_id":"#SECRET","name":"Shirt"}',requestor='assistant',error=False),s)
  self.assertEqual(out.tool_calls[0].arguments,{'order_id':'#SECRET'});self.assertIn('<opaque identifier>',c.prompts[-1]['python_bindings']);self.assertNotIn('#SECRET',c.prompts[-1]['python_bindings']);self.assertEqual(a.program_log[-1]['binding_variables_used'],['customer']);self.assertEqual(s.runtime.frames['tau'].status,'waiting')
 def test_reject_multiple_actions_before_side_effect(self):
  env=build_environment('retail');a=PythonTauAgent(env.get_tools(),env.get_policy(),ScriptClient(['find_user_id_by_email(email="a@b.c")\nfind_user_id_by_email(email="a@b.c")']));s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Hi'),s);self.assertFalse(out.tool_calls);self.assertEqual(a.program_log[-1]['status'],'rejected')
 def test_integer_currency_and_mask(self):
  x=ExactInterpreter({'a':2.35,'b':1.10},{'cents':cents});x.evaluate('amount = cents(a) - cents(b)');self.assertEqual(x.env['amount'],125)
  with self.assertRaises(ValueError):ExactInterpreter({'a':2.35,'b':1.10},{'cents':cents}).evaluate('amount = a - b')
  self.assertEqual(mask_identifiers({'item_id':'123','price':3.5}),{'item_id':'<opaque identifier>','price':3.5})
