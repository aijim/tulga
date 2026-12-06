import json,tempfile,unittest
from pathlib import Path
from openpyxl import load_workbook
from tulga.runtime.unified import TaskRuntime
from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
from tulga.runtime.unified.events import Event
from tulga.workflows.meeting_feedback import SimulatedMessenger,registry
from tests.test_hybrid_agent import FakeClient

class SkillsTests(unittest.TestCase):
 def test_record_sum_rejects_missing_and_non_numeric_values(self):
  for records in ([{'value':1},{}],[{'value':1},{'value':True}]):
   runtime=TaskRuntime(registry(SimulatedMessenger()));runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
   runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':records,'field':'value'},'output':'total'}]},'sum')
   result=runner.run_until_idle();self.assertTrue(result['errors']);self.assertNotEqual(runtime.frames['sum'].status,'completed')

 def test_currency_sum_requires_integer_minor_units(self):
  runtime=TaskRuntime(registry(SimulatedMessenger()));runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
  runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[1.25,2],'unit':'minor_currency'},'output':'total'}]},'sum')
  self.assertTrue(runner.run_until_idle()['errors']);self.assertNotEqual(runtime.frames['sum'].status,'completed')

 def test_weighted_currency_uses_exact_minor_units(self):
  runtime=TaskRuntime(registry(SimulatedMessenger()));runner=SkillExecutor(runtime,SkillPlanner(FakeClient([])))
  runner.install('sum',{'steps':[{'id':'sum','skill':'calculate','goal':'sum','inputs':{'values':[{'price':101,'quantity':3},{'price':57,'quantity':2}],'field':'price','weight_field':'quantity','unit':'minor_currency'},'output':'total'}]},'sum')
  self.assertFalse(runner.run_until_idle()['errors']);self.assertEqual(runtime.retrieve_binding('sum','sum:total').value,417)

 def test_parameterized_fanout_reverse_replies_restore_and_record_sum(self):
  messenger=SimulatedMessenger();runtime=TaskRuntime(registry(messenger))
  planner=SkillPlanner(FakeClient([{'status':'resolved','value':40},{'status':'resolved','value':30},{'status':'resolved','value':10},{'status':'resolved','value':20}]))
  runner=SkillExecutor(runtime,planner)
  plan={'steps':[{'id':'ask','skill':'collect_information','goal':'Collect numeric values',
                  'inputs':{'recipients':['A','B','C','D'],'requirement':'amount in minor units','expected_type':'number',
                            'question':'What is the amount?','deadline':'2026-12-10T00:00:00+00:00'},'output':'responses'},
                 {'id':'sum','skill':'calculate','goal':'Sum responses',
                  'inputs':{'values':{'$output':'responses'},'field':'value'},'output':'total','depends_on':['ask']}]}
  runner.install('Collect and add',plan,'fanout');runner.run_until_idle()
  self.assertEqual(len(messenger.messages),4);self.assertEqual(len(planner.traces),0)
  keys={value['recipient']:key for key,value in messenger.messages.items()}
  def receive(name):
   runner.events.receive(Event('reply-'+name,'message_received','2026-12-01T00:00:00+00:00','sim',{'text':name},correlation_id=keys[name]));runner.run_until_idle()
  receive('D')
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'state.json';runtime.save(path);runtime=TaskRuntime.load(path,registry(messenger));runner=SkillExecutor(runtime,planner)
   receive('C');receive('A');receive('B')
   self.assertEqual(runtime.frames['fanout'].status,'completed')
   self.assertEqual(runtime.retrieve_binding('fanout','fanout:total').value,100)
   self.assertEqual(len(planner.traces),4);self.assertEqual(len(messenger.messages),4)

 def test_concurrent_skills_deadline_restore(self):
  with tempfile.TemporaryDirectory() as d:
   messenger=SimulatedMessenger();rt=TaskRuntime(registry(messenger));planner=SkillPlanner(FakeClient([{'status':'resolved','value':[4,6]},{'status':'resolved','value':['Alice','Bob']},{'status':'resolved','value':{'feedback':'good','score':4}}]));runner=SkillExecutor(rt,planner)
   meeting={'steps':[{'id':'attend','skill':'request_information','goal':'Get attendees','inputs':{'recipient':'Mary','requirement':'attendees','expected_type':'list','question':'Who attended?'},'output':'attendees'}, {'id':'feedback','skill':'collect_information','goal':'Get feedback','inputs':{'recipients':{'$output':'attendees'},'requirement':'feedback and score','expected_type':'dict','question':'Feedback and score?','deadline':'2026-12-10T00:00:00+00:00'},'output':'responses','depends_on':['attend']},{'id':'report','skill':'generate_artifact','goal':'Write report','inputs':{'attendees':{'$output':'attendees'},'responses':{'$output':'responses'},'path':str(Path(d)/'feedback.xlsx')},'output':'report','depends_on':['attend','feedback']}]}
   expense={'steps':[{'id':'ask','skill':'request_information','goal':'Get expenses','inputs':{'recipient':'John','requirement':'expenses','expected_type':'list','question':'Expenses?'},'output':'expenses'},{'id':'sum','skill':'calculate','goal':'Calculate total','inputs':{'values':{'$output':'expenses'}},'output':'total','depends_on':['ask']}]}
   runner.install('meeting',meeting,'meeting');runner.install('expenses',expense,'expense');runner.run_until_idle();self.assertEqual(len(messenger.messages),2)
   def reply(id,key):return Event(id,'message_received','2026-12-01T00:00:00+00:00','sim',{'text':id},correlation_id=key)
   john=next(k for k,v in messenger.messages.items() if v['recipient']=='John');mary=next(k for k,v in messenger.messages.items() if v['recipient']=='Mary')
   runner.events.receive(reply('john',john));runner.run_until_idle();self.assertEqual(rt.retrieve_binding('expense','expense:total').value,10)
   runner.events.receive(reply('mary',mary));runner.run_until_idle();alice=next(k for k,v in messenger.messages.items() if v['recipient']=='Alice');runner.events.receive(reply('alice',alice));runner.run_until_idle()
   path=Path(d)/'state';rt.save(path);rt=TaskRuntime.load(path,registry(messenger));runner=SkillExecutor(rt,planner);self.assertFalse(runner.events.receive(reply('alice',alice)));runner.run_until_idle(now='2026-12-10T00:00:00+00:00')
   self.assertEqual(rt.frames['meeting'].status,'completed');self.assertEqual(list(load_workbook(Path(d)/'feedback.xlsx').active.values),[('Attendee','Feedback','Score'),('Alice','good',4),('Bob',None,None)])

 def test_clarification_resends_and_preserves_observation(self):
  m=SimulatedMessenger();r=TaskRuntime(registry(m));p=SkillPlanner(FakeClient([{'status':'clarify','question':'How many?'},{'status':'resolved','value':[2,3]}]));x=SkillExecutor(r,p)
  x.install('collect',{'steps':[{'id':'ask','skill':'request_information','goal':'ask','inputs':{'recipient':'A','requirement':'numbers','expected_type':'list','question':'numbers?'},'output':'nums'}]},'t');x.run_until_idle();first=next(iter(m.messages));x.events.receive(Event('one','message_received','2026-01-01T00:00:00+00:00','sim',{'text':'maybe'},correlation_id=first));x.run_until_idle();self.assertEqual(len(m.messages),2);second=next(k for k in m.messages if k!=first);x.events.receive(Event('two','message_received','2026-01-01T00:00:00+00:00','sim',{'text':'2, 3'},correlation_id=second));x.run_until_idle();self.assertEqual(r.retrieve_binding('t','t:nums').value,[2,3]);self.assertEqual(r.retrieve_observation('one')['event']['payload']['text'],'maybe')
