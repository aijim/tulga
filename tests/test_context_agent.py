import json,unittest
from tulga.adapters.tau2.context_agent import ContextClient
from tests.test_hybrid_agent import FakeClient
class ContextTests(unittest.TestCase):
 def test_preserves_raw_if_no_binding_and_redacts_only_duplicate(self):
  c=ContextClient(FakeClient([{'kind':'respond','text':'ok'}]));p={'policy':'rule','native_actions':[{'name':'x'}],'runtime_context':{'constraints':['rule','other'],'available_actions':[{'name':'x'}],'bindings':[{'id':'id1:result','value':{'exact':'A'}}]},'visible_history':[{'role':'user','content':'confirm'},{'role':'tool','id':'id1','content':'{"exact":"A"}'},{'role':'tool','id':'id2','content':'error','error':True}]};c.complete(json.dumps(p));v=c.last_prompt
  self.assertEqual(v['runtime_context']['constraints'],['other']);self.assertEqual(v['runtime_context']['bindings'][0]['value'],{'exact':'A'});self.assertEqual(v['visible_history'][0]['content'],'confirm');self.assertEqual(v['visible_history'][2]['content'],'error');self.assertIn('id1:result',v['visible_history'][1]['content'])
