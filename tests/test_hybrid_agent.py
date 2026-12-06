import json,tempfile,unittest
from pathlib import Path
from tulga.runtime.unified import TaskRuntime,Action,ActionRegistry
from tulga.runtime.unified.agent import HybridAgent
from tulga.runtime.unified.planner import LLMPlanner,Decision,Interpretation,TaskPlan
from tulga.agent.model_client import ModelResponse
from tulga.workflows.meeting_feedback import SimulatedMessenger
from tulga.workflows.neural_meeting import NeuralMeetingFeedback,NeuralActionMeetingFeedback

class FakeClient:
 def __init__(self,replies):self.replies=list(replies);self.prompts=[]
 def complete(self,prompt):self.prompts.append(json.loads(prompt));return ModelResponse(json.dumps(self.replies.pop(0)))

def plan():
 return {'goal':'Prepare a cost total','tasks':[{'id':'collect','goal':'Get expense figures','inputs':[],'outputs':[{'id':'expenses','name':'expenses','data_type':'list'}],'information_requirements':['expense figures'],'depends_on':[],'completion_conditions':['expenses provided']},{'id':'calculate','goal':'Total expenses','inputs':['expenses'],'outputs':[{'id':'total','name':'total','data_type':'number'}],'information_requirements':[],'depends_on':['collect'],'completion_conditions':['total computed']}],'final_outputs':['total']}

class PlannerTests(unittest.TestCase):
 def test_schema_and_purpose_prompts(self):
  c=FakeClient([plan(),{'kind':'suspend_task','condition':{'kind':'reply'}},{'status':'clarify','topic':'attendees','clarification':'Who attended?'}]);p=LLMPlanner(c)
  self.assertEqual(p.plan_task({'goal':'total'}).tasks[1].depends_on,['collect']);self.assertEqual(p.select_action({}).kind,'suspend_task');self.assertEqual(p.interpret_observation({'text':'maybe'},{}).status,'clarify');self.assertEqual([x['purpose'] for x in c.prompts],['task_decomposition','action_selection','observation_interpretation'])
  bad=LLMPlanner(FakeClient([{'kind':'execute_action','name':'missing arguments'}]))
  with self.assertRaises(ValueError):bad.select_action({})
 def test_general_unseen_expense_task_with_wait_resume_and_persistence(self):
  reg=ActionRegistry();reg.register(Action('sum_expenses',lambda expenses:sum(expenses),{'expenses':'list'},'number'))
  rt=TaskRuntime(reg);rt.create_task('Please work out the total of the expenses I send you',task_id='cost')
  decisions=[plan(),{'kind':'suspend_task','condition':{'kind':'expenses'}},{'kind':'resolve_binding','binding_id':'expenses','value':[4,6],'observation_id':'expense-event'},{'kind':'complete_task'}, {'kind':'execute_action','name':'sum_expenses','arguments':{'expenses':{'$ref':{'binding':'expenses','path':[]}}},'output_binding':'total'},{'kind':'complete_task'}]
  planner=LLMPlanner(FakeClient(decisions));agent=HybridAgent(rt,planner,'cost',budget=10);self.assertEqual(agent.plan_task(),['cost__collect']);agent.select_action('cost__collect')
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'state';rt.save(path);rt=TaskRuntime.load(path,reg);agent=HybridAgent(rt,planner,'cost',budget=999);self.assertEqual(agent.state['remaining'],8)
   rt.resume_task('cost__collect',{'id':'expense-event','kind':'expenses','text':'4 and 6'});agent.select_action('cost__collect');agent.select_action('cost__collect');self.assertIn('cost__calculate',rt.frames)
   agent.select_action('cost__calculate');agent.select_action('cost__calculate');self.assertTrue(agent.complete_root_if_ready());self.assertEqual(rt.retrieve_binding('cost','total').value,10)
 def test_plan_validation_budget_and_atomic_rejection(self):
  rt=TaskRuntime();rt.create_task('root',task_id='root');a=HybridAgent(rt,None,'root',budget=1);p=plan();p['tasks'][0]['depends_on']=['calculate']
  with self.assertRaises(ValueError):a.install_plan(p)
  self.assertEqual(len(rt.frames),1)
  a.execute_decision('root',{'kind':'request_clarification','question':'What amount?'})
  with self.assertRaises(RuntimeError):a.execute_decision('root',{'kind':'request_clarification','question':'What amount?'})
 def test_action_selection_in_existing_meeting_frame(self):
  messenger=SimulatedMessenger();w=NeuralMeetingFeedback.create(messenger,'2027-01-01T00:00:00+00:00','/tmp/unused-hybrid-test.xlsx',None)
  dec=[{'kind':'execute_action','name':'send_message','arguments':{'recipient':'Mary','text':'Who attended?','key':'meeting-request'}},{'kind':'suspend_task','condition':{'kind':'attendees','sender':'Mary'}}]
  agent=HybridAgent(w.runtime,LLMPlanner(FakeClient(dec)),'meeting',allowed_actions=['send_message']);agent.state['task_frames']['acquisition']='meeting_attendees'
  agent.select_action('meeting_attendees');agent.select_action('meeting_attendees');self.assertEqual(len(messenger.messages),1);self.assertEqual(w.runtime.frames['meeting_attendees'].status,'waiting')
 def test_action_output_type_rejected_before_execution(self):
  calls=[];reg=ActionRegistry();reg.register(Action('number',lambda:(calls.append(1) or 4),{},'number'));r=TaskRuntime(reg);r.create_task('root',task_id='r');r.create_binding('r',{'id':'items','name':'items','data_type':'list'})
  with self.assertRaises(ValueError):r.execute_action('r','number',{},'items')
  self.assertEqual(calls,[]);self.assertEqual(r.retrieve_binding('r','items').resolution,'unresolved')
 def test_generic_interpretation_updates_are_scoped_and_atomic(self):
  r=TaskRuntime();r.create_task('root',task_id='r');r.create_binding('r',{'id':'x','name':'x','data_type':'int'});r.create_binding('r',{'id':'y','name':'y','data_type':'int'});r.suspend_task('r',{'kind':'numbers'});r.resume_task('r',{'id':'obs','kind':'numbers','text':'one and two'})
  p=LLMPlanner(FakeClient([{'status':'resolved','topic':'other','binding_updates':[{'binding_id':'x','operation':'resolve','value':1},{'binding_id':'y','operation':'resolve','value':'bad'}]}]));a=HybridAgent(r,p,'r');interpretation=a.interpret_observation('r','obs')
  with self.assertRaises(TypeError):a.apply_interpretation('r','obs',interpretation)
  self.assertEqual(r.retrieve_binding('r','x').resolution,'unresolved')
  self.assertEqual(a.apply_interpretation('r','obs',{'status':'resolved','binding_updates':[{'binding_id':'x','operation':'resolve','value':1},{'binding_id':'y','operation':'resolve','value':2}]} )['updated'],['x','y'])
 def test_invalid_schema_feedback_reaches_next_prompt(self):
  r=TaskRuntime();r.create_task('root',task_id='r');p=LLMPlanner(FakeClient([{'kind':'resolve_binding','binding_id':'x','observation_id':'o'},{'kind':'request_clarification','question':'Please clarify.'}]))
  a=HybridAgent(r,p,'r')
  with self.assertRaises(ValueError):a.select_action('r')
  self.assertEqual(a.select_action('r')['clarification'],'Please clarify.')
  self.assertIn('explicit value',p.traces[-1]['prompt']['context']['active_history'][-1]['data']['error'])
 def test_rejected_decision_is_available_for_recovery(self):
  reg=ActionRegistry();reg.register(Action('double',lambda x:x*2,{'x':'int'},'int'));r=TaskRuntime(reg);r.create_task('root',task_id='r')
  p=LLMPlanner(FakeClient([{'kind':'execute_action','name':'double','arguments':{'x':'bad'}},{'kind':'execute_action','name':'double','arguments':{'x':3}}]));a=HybridAgent(r,p,'r')
  with self.assertRaises(TypeError):a.select_action('r')
  self.assertEqual(a.select_action('r'),6);self.assertEqual(p.traces[-1]['prompt']['context']['active_history'][-1]['kind'],'decision_rejected')
 def test_neural_meeting_action_hook(self):
  m=SimulatedMessenger();p=LLMPlanner(FakeClient([{'kind':'execute_action','name':'send_message','arguments':{'recipient':'Mary','text':'Who was at the all-hands?','key':'ask_attendees'}}]))
  w=NeuralActionMeetingFeedback.create(m,'2027-01-01T00:00:00+00:00','/tmp/not-used.xlsx',p)
  self.assertEqual(w.advance('2026-12-01T00:00:00+00:00'),'waiting_attendees');self.assertEqual(m.messages['ask_attendees']['recipient'],'Mary')
 def test_model_cannot_create_preresolved_binding(self):
  r=TaskRuntime();r.create_task('root',task_id='root');a=HybridAgent(r,None,'root')
  with self.assertRaises(ValueError):a.execute_decision('root',{'kind':'create_binding','binding':{'id':'x','name':'x','data_type':'str','value':'invented','resolution':'resolved'}})
  self.assertEqual(r.store.find_bindings(),[])
 def test_plan_revision_and_observation_access(self):
  rt=TaskRuntime();rt.create_task('root',task_id='r');agent=HybridAgent(rt,None,'r',budget=20);agent.install_plan({'goal':'r','tasks':[{'id':'a','goal':'a','depends_on':[],'outputs':[]},{'id':'b','goal':'b','depends_on':['a'],'outputs':[]}],'final_outputs':[]})
  revised={'goal':'r','tasks':[{'id':'a','goal':'a','depends_on':[],'outputs':[]},{'id':'c','goal':'new','depends_on':['a'],'outputs':[]}],'final_outputs':[]}
  agent.revise_plan(revised);self.assertNotIn('r__c',rt.frames)
  rt.receive_observation({'id':'secret','kind':'x'});
  with self.assertRaises(PermissionError):agent.execute_decision('r__a',{'kind':'request_context','observation_id':'secret'})

class NeuralMeetingTests(unittest.TestCase):
 def setUp(self):
  self.d=tempfile.TemporaryDirectory();self.addCleanup(self.d.cleanup);self.m=SimulatedMessenger();self.now='2026-12-01T00:00:00+00:00';self.path=Path(self.d.name)/'report.xlsx'
 def test_natural_observations_corrections_deadline_and_recovery(self):
  replies=[{'status':'resolved','topic':'attendees','attendees':['John','Alice','Bob'],'relevant_facts':['Bob joined halfway','David was absent']}, {'status':'clarify','topic':'feedback','clarification':'What score out of five?'}, {'status':'resolved','topic':'feedback','feedback':'Useful presentation','score':8}, {'status':'resolved','topic':'feedback','feedback':'Useful presentation; Q&A was short','score':4}, {'status':'resolved','topic':'feedback','feedback':'Correction: very useful','score':5}, {'status':'resolved','topic':'attendees','attendees':['John','Bob'],'relevant_facts':['Alice did not attend']}, {'status':'resolved','topic':'deadline','deadline':'2026-12-15T00:00:00+00:00'}]
  p=LLMPlanner(FakeClient(replies));w=NeuralMeetingFeedback.create(self.m,'2026-12-10T00:00:00+00:00',self.path,p);w.advance(self.now)
  def obs(i,s,text):return w.observe_natural({'id':i,'sender':s,'text':text},self.now)
  self.assertEqual(obs('1','Mary','John and Alice were there. Bob joined halfway; David was absent.'),'attendees_updated');w.advance(self.now)
  self.assertEqual(obs('2','John','Nice, I guess'),'clarification_requested');self.assertEqual(obs('3','John','eight out of five'),'clarification_requested');self.assertEqual(obs('4','John','four out of five, useful but short Q&A'),'feedback_recorded')
  self.assertEqual(obs('5','John','Actually five and very useful'),'feedback_corrected');self.assertEqual(obs('6','Mary','Correction: only John and Bob attended'),'attendees_updated');self.assertEqual(obs('7','user','Move deadline to December 15 UTC'),'deadline_updated')
  state=Path(self.d.name)/'state';w.save(state);w=NeuralMeetingFeedback.load(state,self.m,p);self.assertEqual(w._config()['deadline'],'2026-12-15T00:00:00+00:00');self.assertEqual(w.runtime.retrieve_observation('raw:1')['text'].split('.')[0],'John and Alice were there')
  self.assertEqual(w.advance('2026-12-15T00:00:00+00:00'),'completed')
  from openpyxl import load_workbook
  self.assertEqual(list(load_workbook(self.path).active.values),[('Attendee','Feedback','Score'),('John','Correction: very useful',5),('Bob',None,None)])
