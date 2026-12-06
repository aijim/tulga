import tempfile,unittest
from pathlib import Path
from tulga.runtime.unified import Action,ActionRegistry,StatefulAgent,LLMPlanner
from tulga.runtime.unified.events import Event
from tests.test_hybrid_agent import FakeClient

def plan(goal,task,binding,typ):return {'goal':goal,'tasks':[{'id':task,'goal':goal,'outputs':[{'id':binding,'name':binding,'data_type':typ}]}],'final_outputs':[binding]}
class Integration(unittest.TestCase):
 def test_two_generated_tasks_out_of_order_restore_and_duplicate(self):
  reg=ActionRegistry();sent=[];reg.register(Action('send',lambda recipient:(sent.append(recipient) or {'message_id':recipient+'-msg'}),{'recipient':'str'},'dict',kind='external'))
  queues=[
   [plan('Get meeting feedback','feedback','feedback_list','list'),{'kind':'execute_action','name':'send','arguments':{'recipient':'Mary'}},{'kind':'suspend_task','condition':{'event_type':'message_received','correlation_id':'Mary-msg'}},{'kind':'resolve_binding','binding_id':'feedback_list','value':['good'],'observation_id':'mary-reply'},{'kind':'complete_task'}],
   [plan('Collect expenses','expenses','expense_list','list'),{'kind':'execute_action','name':'send','arguments':{'recipient':'John'}},{'kind':'suspend_task','condition':{'event_type':'message_received','correlation_id':'John-msg'}},{'kind':'resolve_binding','binding_id':'expense_list','value':[4,6],'observation_id':'john-reply'},{'kind':'complete_task'}]]
  planners=[LLMPlanner(FakeClient(q)) for q in queues];factory=lambda:planners.pop(0)
  agent=StatefulAgent(factory,reg);a=agent.submit_task('Get meeting feedback',task_id='meeting');b=agent.submit_task('Collect expenses',task_id='expenses');agent.run_until_idle();self.assertEqual(sorted(sent),['John','Mary']);self.assertEqual(len([s for s in agent.manager.state['subscriptions'].values() if s['status']=='waiting']),2)
  john=Event('john-reply','message_received','2026-01-01T00:00:00+00:00','sim',{'text':'4 and 6'},sender='John',correlation_id='John-msg');self.assertTrue(agent.receive_event(john));self.assertFalse(agent.receive_event(john));agent.run_until_idle();self.assertEqual(agent.runtime.frames[b].status,'completed');self.assertEqual(agent.runtime.frames[a+'__feedback'].status,'waiting')
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'state';agent.save(path)
   # Planners are host integrations reattached on restore; resume the remaining script.
   restored=StatefulAgent.restore(path,lambda:LLMPlanner(FakeClient([{'kind':'resolve_binding','binding_id':'feedback_list','value':['good'],'observation_id':'mary-reply'},{'kind':'complete_task'}])),reg)
   restored.receive_event(Event('unmatched','message_received','2026-01-01T00:00:00+00:00','sim',{},sender='X',correlation_id='none'));restored.receive_event(Event('mary-reply','message_received','2026-01-01T00:00:00+00:00','sim',{'text':'good'},sender='Mary',correlation_id='Mary-msg'));restored.run_until_idle()
   self.assertEqual(restored.runtime.frames[a].status,'completed');self.assertEqual(restored.runtime.retrieve_binding(a,'feedback_list').value,['good']);self.assertEqual(restored.manager.state['inbox']['unmatched']['status'],'unmatched')
