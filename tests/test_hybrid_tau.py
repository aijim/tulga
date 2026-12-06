import unittest
from tau2.runner import build_environment
from tau2.data_model.message import UserMessage,ToolMessage
from tulga.adapters.tau2.hybrid_agent import HybridTauAgent
from tests.test_hybrid_agent import FakeClient
class HybridTests(unittest.TestCase):
 def test_delegated_skill_archives_local_and_exports_count(self):
  env=build_environment('retail');c=FakeClient([{'kind':'skill','name':'retrieve_and_count','tool':'get_product_details','arguments':{'product_id':'p'},'path':['variants']},{'kind':'respond','text':'Two variants.'}]);agent=HybridTauAgent(env.get_tools(),env.get_policy(),c);state=agent.get_init_state();out,state=agent.generate_next_message(UserMessage(role='user',content='How many?'),state);call=out.tool_calls[0];out,state=agent.generate_next_message(ToolMessage(role='tool',id=call.id,content='{"variants":{"a":{},"b":{}}}',requestor='assistant',error=False),state)
  self.assertEqual(out.content,'Two variants.');self.assertEqual([b.value for b in state.runtime.store.find_bindings() if b.id.endswith(':count')],[2]);self.assertEqual(agent.skill_calls[-1]['status'],'completed');self.assertTrue(any(f.status=='completed' and f.archived_history for f in state.runtime.frames.values()))
