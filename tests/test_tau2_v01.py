import json,unittest
from tau2.runner import build_environment
from tau2.data_model.message import UserMessage,ToolMessage
from tulga.adapters.tau2.v01_reactive import TulgaReactiveTauAgent
from tests.test_hybrid_agent import FakeClient

class TauV01Tests(unittest.TestCase):
 def test_official_tool_delivery_and_binding(self):
  env=build_environment('retail');client=FakeClient([{'kind':'tool','name':'find_user_id_by_email','arguments':{'arguments_json':json.dumps({'email':'a@example.com'})}},{'kind':'respond','text':'done'}]);agent=TulgaReactiveTauAgent(env.get_tools(),env.get_policy(),client);state=agent.get_init_state()
  out,state=agent.generate_next_message(UserMessage(role='user',content='Find the account.'),state);call=out.tool_calls[0]
  self.assertEqual(call.name,'find_user_id_by_email');self.assertEqual(call.arguments,{'email':'a@example.com'});self.assertEqual(state.agent.inspect(state.active_task)['status'],'waiting')
  out,state=agent.generate_next_message(ToolMessage(role='tool',id=call.id,content='"user_1"',requestor='assistant',error=False),state)
  self.assertEqual(out.content,'done');self.assertEqual(state.agent.inspect(state.active_task)['status'],'active');self.assertTrue(state.agent._controller.runtime.agent_state['__flat_reactive__'][state.active_task]['awaiting_user']);self.assertEqual(state.agent.inspect(state.active_task)['model_calls'],2)
  self.assertIn('user_1',json.dumps(state.agent.evidence(state.active_task)));self.assertEqual(len(state.agent._controller.runtime.frames),1)
 def test_validation_rejects_invalid_parameters_before_dispatch(self):
  from tulga.adapters.tau2.v01_reactive import DelegatedTauBackend
  env=build_environment('airline');b=DelegatedTauBackend(env.get_tools());names=[x['name'] for x in b.list_capabilities()];self.assertTrue(names)
  with self.assertRaises(Exception):b.validate(names[0],{'arguments_json':'{"unknown": 1}'})
  self.assertEqual(b.queue,[])
 def test_bounded_invalid_decisions_end_turn_without_stranding_root(self):
  env=build_environment('retail');bad={'kind':'tool','name':'find_user_id_by_email','arguments':{'arguments_json':'{}','intention_binding':'wrong'}}
  client=FakeClient([bad,bad,bad,{'kind':'respond','text':'ready'}]);agent=TulgaReactiveTauAgent(env.get_tools(),env.get_policy(),client);state=agent.get_init_state()
  first,state=agent.generate_next_message(UserMessage(role='user',content='Find someone.'),state)
  self.assertEqual(state.agent.inspect(state.active_task)['status'],'blocked')
  second,state=agent.generate_next_message(UserMessage(role='user',content='Try again.'),state)
  self.assertEqual(second.content,'ready')
  self.assertNotIn('intention_binding',state.agent._controller.runtime.registry.actions['find_user_id_by_email'].description)
