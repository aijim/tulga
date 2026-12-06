import unittest
from tulga.runtime.unified import Action,ActionRegistry,TaskRuntime,LLMPlanner
from tulga.runtime.unified.agent import HybridAgent
from tulga.runtime.unified.events import EventManager,Event
from tests.test_hybrid_agent import FakeClient
class Stabilization(unittest.TestCase):
 def setup_case(self,decisions):
  sent=[];reg=ActionRegistry();reg.register(Action('send',lambda recipient:(sent.append(recipient) or {'message_id':'m1'}),{'recipient':'str'},'dict',kind='external',reply_event_type='message_received'))
  r=TaskRuntime(reg);r.create_task('root',task_id='root');p=LLMPlanner(FakeClient(decisions));a=HybridAgent(r,p,'root',budget=6);a.install_plan({'goal':'root','tasks':[{'id':'get','goal':'get','outputs':[{'id':'answer','name':'answer','data_type':'list'}]}],'final_outputs':['answer']});return r,p,sent
 def test_immediate_result_distinct_from_future_observation(self):
  r,p,sent=self.setup_case([{'kind':'execute_action','name':'send','arguments':{'recipient':'Mary'},'bind_result_as':'request','intention_binding':'answer'}]);m=EventManager(r,{'root':p});m.run();self.assertEqual(sent,['Mary']);self.assertEqual(r.frames['root__get'].status,'waiting');self.assertEqual(r.retrieve_binding('root__get','answer').resolution,'unresolved');result=[b for b in r.store.find_bindings(scope='root__get') if b.name=='request'][0];self.assertEqual(result.value['message_id'],'m1');m.receive(Event('e','message_received','2026-01-01T00:00:00+00:00','sim',{'text':'Alice'},correlation_id='m1'));m.process_pending();self.assertEqual(r.retrieve_observation('e')['intention_binding'],'answer')
 def test_repair_is_bounded_and_invalid_action_has_no_side_effect(self):
  bad={'kind':'execute_action','name':'send','arguments':{'recipient':'Mary'},'output_binding':'answer'}
  r,p,sent=self.setup_case([bad,bad,bad]);m=EventManager(r,{'root':p});res=m.run();self.assertEqual(sent,[]);self.assertEqual(len(m.state['failures']),3);self.assertEqual(m.state['failures'][0]['validation_error']['code'],'OUTPUT_TYPE_MISMATCH');self.assertEqual(r.agent_state['root']['remaining'],3);self.assertEqual(res['blocked'],['root__get'])
