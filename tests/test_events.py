import tempfile,unittest
from pathlib import Path
from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
from tulga.runtime.unified.events import Event,EventManager

def event(id,correlation,sender='Mary'):
 return Event(id,'message_received','2026-01-01T00:00:00+00:00','sim',{'text':'reply'},sender=sender,correlation_id=correlation)
class EventTests(unittest.TestCase):
 def test_two_waiting_restore_and_out_of_order(self):
  r=TaskRuntime();r.create_task('one',task_id='a');r.create_task('two',task_id='b');e=EventManager(r);e.subscribe('s1','a','message_received',{'correlation_id':'m1'});e.subscribe('s2','b','message_received',{'correlation_id':'m2'})
  e.receive(event('e2','m2'));e.process_pending();self.assertEqual(r.frames['b'].status,'active');self.assertEqual(r.frames['a'].status,'waiting')
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'snapshot';r.save(path);r=TaskRuntime.load(path);e=EventManager(r);self.assertFalse(e.receive(event('e2','m2')));e.receive(event('e1','m1'));e.process_pending();self.assertEqual(r.frames['a'].status,'active');self.assertEqual(r.retrieve_observation('e1')['event']['payload']['text'],'reply')
 def test_ambiguous_and_duplicate_collision(self):
  r=TaskRuntime();r.create_task('a',task_id='a');r.create_task('b',task_id='b');e=EventManager(r);e.subscribe('s1','a','message_received',{'sender':'Mary'});e.subscribe('s2','b','message_received',{'sender':'Mary'});e.receive(event('e','unknown'));self.assertEqual(e.route('e'),[]);self.assertEqual(e.state['inbox']['e']['status'],'ambiguous');self.assertEqual(r.frames['a'].status,'waiting')
  with self.assertRaises(ValueError):e.receive(event('e','changed'))
 def test_timer_and_unmatched(self):
  r=TaskRuntime();r.create_task('a',task_id='a');e=EventManager(r);e.subscribe('deadline','a','timer',{'task_id':'a'});e.add_timer('t','a','2026-01-01T00:00:00+00:00');e.fire_due('2026-01-02T00:00:00+00:00');e.process_pending();self.assertEqual(r.frames['a'].status,'active');e.fire_due('2026-01-03T00:00:00+00:00');self.assertEqual(len(e.state['inbox']),1)
 def test_async_action_and_retry(self):
  reg=ActionRegistry();calls=[];reg.register(Action('send',lambda text:(calls.append(text) or {'message_id':'m'}),{'text':'str'},'dict',kind='external'));r=TaskRuntime(reg);r.create_task('a',task_id='a');e=EventManager(r);e.send_and_subscribe('a','send',{'text':'hello'},'sub');e.receive(event('e','m'));e.process_pending();self.assertEqual(r.frames['a'].status,'active');self.assertEqual(calls,['hello'])

 def test_scheduler_model_wait_and_resume(self):
  from tulga.runtime.unified.agent import HybridAgent
  from tulga.runtime.unified.planner import LLMPlanner
  from tests.test_hybrid_agent import FakeClient
  r=TaskRuntime();r.create_task('root',task_id='r');p=LLMPlanner(FakeClient([{'kind':'suspend_task','condition':{'event_type':'message_received','sender':'Mary'}},{'kind':'resolve_binding','binding_id':'answer','observation_id':'reply','value':'yes'},{'kind':'complete_task'}]))
  a=HybridAgent(r,p,'r');a.install_plan({'goal':'root','tasks':[{'id':'ask','goal':'ask','outputs':[{'id':'answer','name':'answer','data_type':'str'}]}],'final_outputs':['answer']})
  manager=EventManager(r,{'r':p});manager.run();self.assertEqual(r.frames['r__ask'].status,'waiting');self.assertEqual(len(p.traces),1)
  manager.run();self.assertEqual(len(p.traces),1)
  manager.receive(event('reply','m'));manager.run();self.assertEqual(r.frames['r'].status,'completed');self.assertEqual(r.retrieve_binding('r','answer').value,'yes')

 def test_waiting_sibling_does_not_block_independent_sibling(self):
  from tulga.runtime.unified.agent import HybridAgent
  from tulga.runtime.unified.planner import LLMPlanner
  from tests.test_hybrid_agent import FakeClient
  executed=[];registry=ActionRegistry();registry.register(Action('record',lambda: (executed.append('ran') or 'done'),{},'str'))
  r=TaskRuntime(registry);r.create_task('root',task_id='r')
  p=LLMPlanner(FakeClient([{'kind':'suspend_task','condition':{'event_type':'message_received','sender':'Mary'}},{'kind':'execute_action','name':'record','arguments':{},'output_binding':'other'},{'kind':'complete_task'}]))
  a=HybridAgent(r,p,'r');a.install_plan({'goal':'root','tasks':[{'id':'wait','goal':'wait','outputs':[]},{'id':'other','goal':'other','outputs':[{'id':'other','name':'other','data_type':'str'}]}],'final_outputs':['other']})
  manager=EventManager(r,{'r':p});manager.run()
  self.assertEqual(r.frames['r__wait'].status,'waiting')
  self.assertEqual(r.frames['r__other'].status,'completed');self.assertEqual(executed,['ran'])
  count=len(p.traces);manager.run();self.assertEqual(len(p.traces),count)
