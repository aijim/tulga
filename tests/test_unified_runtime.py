import tempfile,unittest
from pathlib import Path
from openpyxl import load_workbook
from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry,WorkflowController
from tulga.workflows.meeting_feedback import MeetingFeedback,SimulatedMessenger

class CoreTests(unittest.TestCase):
 def test_scope_export_archive_and_constraints(self):
  r=TaskRuntime();r.create_task('root',['keep'],task_id='r');r.create_subtask('r','child',outputs=['out'],task_id='c');r.create_subtask('r','sibling',task_id='s')
  r.create_binding('c',{'id':'out','name':'output','data_type':'str'});r.create_binding('c',{'id':'private','name':'private','data_type':'str'});r.resolve_binding('c','out','123',{'source':'tool'});r.resolve_binding('c','private','secret',{'source':'tool'})
  with self.assertRaises(PermissionError):r.retrieve_binding('s','private')
  with self.assertRaises(PermissionError):r.retrieve_binding('s','out')
  r.complete_task('c');self.assertEqual(r.retrieve_binding('r','out').value,'123');self.assertEqual(r.store.archived('private').value,'secret')
  self.assertEqual(r.frames['c'].history,[]);self.assertTrue(r.retrieve_archived_history('r','c'));self.assertEqual(r.retrieve_archived_binding('r','private').value,'secret');self.assertIn('keep',r.build_context('r')['constraints'])
 def test_output_validation_and_isolated_update(self):
  r=TaskRuntime();r.create_task('root',task_id='r');r.create_subtask('r','child',outputs=['x'],task_id='c');r.create_binding('c',{'id':'x','name':'x','data_type':'str'});r.create_binding('c',{'id':'y','name':'y','data_type':'str'});r.resolve_binding('c','y','unchanged',{})
  with self.assertRaises(ValueError):r.complete_task('c')
  r.resolve_binding('c','x','one',{});r.update_binding('c','x','two',{},expected_version=1);self.assertEqual(r.retrieve_binding('c','y').value,'unchanged')
  with self.assertRaises(ValueError):r.update_binding('c','x','three',{},expected_version=1)
  with self.assertRaises(TypeError):r.apply_state_updates('c',[{'binding':'x','value':'ok','source':{}},{'binding':'y','value':3,'source':{}}])
  self.assertEqual(r.retrieve_binding('c','x').value,'two')
 def test_action_contract_refs_expression_and_retry(self):
  reg=ActionRegistry();calls=[];reg.register(Action('double',lambda x:(calls.append(x) or x*2),{'x':'int'},'int',precondition=lambda a:a['x']>0));r=TaskRuntime(reg);r.create_task('r',task_id='r');r.create_binding('r',{'id':'v','name':'v','data_type':'int'});r.resolve_binding('r','v',3,{})
  arg={'x':{'$ref':{'binding':'v','path':[]}}};self.assertEqual(r.execute_action('r','double',arg,idempotency_key='k'),6);self.assertEqual(r.execute_action('r','double',arg,idempotency_key='k'),6);self.assertEqual(calls,[3])
  self.assertEqual(r.evaluate_expression('r',{'op':'add','args':[1,2]}),3)
  with self.assertRaises(ValueError):r.execute_action('r','double',{'x':0})
  with self.assertRaises(ValueError):r.execute_action('r','double',{'x':4},idempotency_key='k')
  self.assertEqual(WorkflowController(r).execute_plan('r',[{'kind':'wait','condition':{'kind':'ready'}}]),[]);self.assertEqual(r.frames['r'].status,'waiting')
 def test_expression_action_and_snapshot(self):
  from decimal import Decimal
  reg=ActionRegistry();reg.register(Action('identity',lambda x:x,{'x':'number'},'number'))
  r=TaskRuntime(reg);r.create_task('root',task_id='r')
  expr={'op':'subtract','args':[{'decimal':'2.50'},{'decimal':'1.25'}]}
  self.assertEqual(r.execute_action('r','identity',{'x':{'$expr':expr}},idempotency_key='calc'),Decimal('1.25'))
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'snapshot';r.save(path);r=TaskRuntime.load(path,reg)
   self.assertEqual(r.execute_action('r','identity',{'x':{'$expr':expr}},idempotency_key='calc'),Decimal('1.25'))
 def test_observation_persistence(self):
  r=TaskRuntime();r.create_task('r',task_id='r');r.suspend_task('r',{'kind':'reply'})
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'state.json';r.save(path);loaded=TaskRuntime.load(path);self.assertEqual(loaded.frames['r'].status,'waiting');loaded.resume_task('r',{'id':'e','kind':'reply','text':'ok'});self.assertEqual(loaded.retrieve_observation('e')['text'],'ok')
   self.assertFalse(loaded.receive_observation({'id':'e','kind':'reply','text':'ok'}))
   with self.assertRaises(ValueError):loaded.receive_observation({'id':'e','kind':'reply','text':'changed'})

class MeetingTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.msg=SimulatedMessenger();self.path=Path(self.tmp.name)/'feedback.xlsx';self.w=MeetingFeedback.create(self.msg,'2026-12-10T12:00:00+00:00',self.path);self.now='2026-12-09T12:00:00+00:00'
 def attendees(self,names):
  self.assertEqual(self.w.advance(self.now),'waiting_attendees');return self.w.observe({'id':'attendees1','kind':'attendees','sender':'Mary','names':names},self.now)
 def test_parallel_delayed_resume_deadline_and_missing(self):
  self.attendees(['Alice','Bob']);self.assertEqual(self.w.advance(self.now),'waiting_feedback');self.assertEqual(len(self.msg.messages),3)
  self.assertEqual(self.w.observe({'id':'a','kind':'feedback','sender':'Alice','feedback':'Great','score':5},self.now),'feedback_recorded')
  state=Path(self.tmp.name)/'state.json';self.w.save(state);self.w=MeetingFeedback.load(state,self.msg);self.assertEqual(self.w.advance(self.now),'waiting_feedback');self.assertEqual(len(self.msg.messages),3)
  self.assertEqual(self.w.observe({'id':'a','kind':'feedback','sender':'Alice','feedback':'Great','score':5},self.now),'duplicate')
  self.assertEqual(self.w.advance('2026-12-10T12:00:00+00:00'),'completed')
  rows=list(load_workbook(self.path).active.values);self.assertEqual(rows,[('Attendee','Feedback','Score'),('Alice','Great',5),('Bob',None,None)])
  self.assertEqual(self.w.runtime.frames['meeting'].status,'completed')
 def test_failures_retry_and_invalid(self):
  self.msg.failures=1
  with self.assertRaises(RuntimeError):self.w.advance(self.now)
  self.assertEqual(self.w.advance(self.now),'waiting_attendees');self.w.observe({'id':'one','kind':'attendees','sender':'Mary','names':['A']},self.now);self.w.advance(self.now)
  self.assertEqual(self.w.observe({'id':'bad','kind':'feedback','sender':'A','feedback':'OK','score':9},self.now),'invalid_feedback')
  self.assertEqual(self.w.observe({'id':'good','kind':'feedback','sender':'A','feedback':'=1+1','score':4},self.now),'feedback_recorded');self.assertEqual(self.w.advance(self.now),'completed')
  self.assertEqual(load_workbook(self.path).active['B2'].value,"'=1+1")
 def test_changed_attendees(self):
  self.attendees(['A','B']);self.w.advance(self.now);self.w.observe({'id':'change','kind':'attendees','sender':'Mary','names':['A','C']},self.now);self.w.advance(self.now)
  self.assertEqual(self.w.runtime.frames['feedback_'+__import__('workflows.meeting_feedback',fromlist=['person_id']).person_id('B')].status,'cancelled')
  self.assertEqual(self.w.observe({'id':'c','kind':'feedback','sender':'C','feedback':'Good','score':3},self.now),'feedback_recorded')
  self.w.advance('2026-12-10T12:00:00+00:00');rows=list(load_workbook(self.path).active.values);self.assertEqual(rows,[('Attendee','Feedback','Score'),('A',None,None),('C','Good',3)])
 def test_remove_and_readd_attendee(self):
  self.attendees(['A','B']);self.w.advance(self.now)
  self.w.observe({'id':'remove','kind':'attendees','sender':'Mary','names':['A']},self.now)
  self.w.observe({'id':'readd','kind':'attendees','sender':'Mary','names':['A','B']},self.now);self.w.advance(self.now)
  self.assertEqual(len([x for x in self.msg.messages.values() if x['recipient']=='B']),2)
  self.assertEqual(self.w.observe({'id':'b','kind':'feedback','sender':'B','feedback':'Back','score':4},self.now),'feedback_recorded')
  self.w.advance('2026-12-10T12:00:00+00:00');self.assertEqual(list(load_workbook(self.path).active.values)[2],('B','Back',4))
 def test_missing_attendees_and_late_observation(self):
  self.assertEqual(self.w.advance('2026-12-10T12:00:00+00:00'),'blocked_missing_attendees');self.assertFalse(self.path.exists())
  self.assertEqual(self.w.observe({'id':'late','kind':'attendees','sender':'Mary','names':['A']},'2026-12-10T12:00:00+00:00'),'late')
