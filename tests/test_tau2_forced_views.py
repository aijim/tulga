import json,unittest
from tulga.adapters.tau2.forced_views import ForcedViewClient
from tests.test_hybrid_agent import FakeClient
class ForcedViewTests(unittest.TestCase):
 def test_large_result_becomes_explicitly_partial_without_altering_input(self):
  underlying=FakeClient([{'kind':'respond','text':'ok'}]);client=ForcedViewClient(underlying,threshold=50)
  prompt={'instruction':'x','bindings':[{'id':'task:b','name':'Complete tool result; inspect when view is partial','type':'json','view':'full','complete':True,'size_bytes':999,'value':{'text':'x'*500}}]}
  client.complete(json.dumps(prompt))
  view=underlying.prompts[0]['bindings'][0]
  self.assertFalse(view['complete']);self.assertEqual(view['view'],'preview');self.assertIn('inspect_binding',underlying.prompts[0]['instruction']);self.assertTrue(prompt['bindings'][0]['complete'])
