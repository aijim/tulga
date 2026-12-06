import ast,json,unittest
from tulga.runtime.python_interface.context_renderer import render_runtime_context
from tulga.adapters.tau2.python_context_agent import RenderClient
from tests.test_hybrid_agent import FakeClient
class RendererTests(unittest.TestCase):
 def test_values_identity_and_descriptions(self):
  c={'goal':'get order','constraints':['confirm'],'active_task':{'id':'t','status':'active'},'bindings':[{'id':'b:1','name':'Order record','type':'dict','meaning':'Customer order','value':{'order_id':'#W1','status':'delivered'}},{'id':'b:2','name':'Order record','type':'str','meaning':'','value':'exact'}],'active_history':[{'event':'x'}],'beliefs':{},'available_actions':[],'purpose':'decide'}
  rendered=render_runtime_context(c);self.assertIn('# Customer order',rendered);self.assertIn("'#W1'",rendered);self.assertIn("'b:1'",rendered);self.assertIn('order_record_2',rendered);ast.parse(rendered)
 def test_no_execution_or_decision_changes(self):
  inner=FakeClient([{'kind':'respond','text':'ok'}]);client=RenderClient(inner);data={'instruction':'same','policy':'same','runtime_context':{'goal':'g','bindings':[]},'native_actions':[],'visible_history':[]};response=client.complete(json.dumps(data));self.assertEqual(json.loads(response.text)['kind'],'respond');self.assertEqual(client.last_prompt['instruction'],'same');self.assertEqual(client.last_prompt['policy'],'same');self.assertIsInstance(client.last_prompt['runtime_context'],str)
