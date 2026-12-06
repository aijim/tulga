import unittest
from types import SimpleNamespace
from tulga.adapters.workplace.state_context import remove_redundant_history
from tulga.adapters.workplace.inspection import BindingInspectionBackend

class StateContextTests(unittest.TestCase):
 def test_only_redundant_events_removed(self):
  events=[{'kind':'task_created','frame':'f','data':{'parent':'root'}},{'kind':'suspended','frame':'f','data':{'condition':{'execution_id':'e'}}},{'kind':'resumed','frame':'f','data':{'observation_id':'result:e'}},{'kind':'binding_resolved','frame':'f','data':{'binding':'b'}},{'kind':'observation_received','frame':'f','data':{'content':'unstructured fact'}},{'kind':'binding_resolved','frame':'f','data':{'binding':'hidden'}}]
  ctx={'bindings':[{'id':'b','value':'exact'}],'active_history':events};runtime=SimpleNamespace(frames={'f':SimpleNamespace(parent='root')},agent_state={'__skills__':{'pending':{'e':{'status':'completed','frame':'f','binding':'b'}}}})
  projected=remove_redundant_history(ctx,runtime,'f')
  self.assertEqual([x['kind'] for x in projected['active_history']],['observation_received','binding_resolved'])
  self.assertEqual(len(ctx['active_history']),6);self.assertEqual(projected['bindings'][0]['value'],'exact')
 def test_pending_or_failed_action_is_not_removed(self):
  event={'kind':'suspended','frame':'f','data':{'condition':{'execution_id':'e'}}};ctx={'bindings':[{'id':'b'}],'active_history':[event]}
  for status in ('waiting','failed','timed_out'):
   runtime=SimpleNamespace(frames={'f':SimpleNamespace(parent='root')},agent_state={'__skills__':{'pending':{'e':{'status':status,'frame':'f','binding':'b'}}}})
   self.assertEqual(remove_redundant_history(ctx,runtime,'f')['active_history'],[event])
 def test_unexpected_metadata_is_not_discarded(self):
  event={'kind':'binding_resolved','frame':'f','data':{'binding':'b','fact':'retain'}}
  runtime=SimpleNamespace(frames={'f':SimpleNamespace(parent='root')},agent_state={'__skills__':{'pending':{}}})
  self.assertEqual(remove_redundant_history({'bindings':[{'id':'b'}],'active_history':[event]},runtime,'f')['active_history'],[event])
 def test_inspection_limits_explained_before_execution(self):
  b=BindingInspectionBackend();args={'binding':'b','operation':'field','options':'{"path":["body"],"limit":5000}'}
  with self.assertRaisesRegex(ValueError,'1 and 4000'):b.validate('inspect_binding',args)
  args['options']='{"path":["body"],"limit":4000}';self.assertEqual(b.validate('inspect_binding',args),args)
  args.update(operation='search',options='{"query":"needle"}');self.assertEqual(b.validate('inspect_binding',args),args) # root may itself be text

class TimeoutFallbackTests(unittest.TestCase):
 def test_timeout_allows_alternative_without_repeating_request(self):
  from tulga.adapters.workplace.agent import WorkplaceAgent
  from tests.test_hybrid_agent import FakeClient
  class Backend:
   def __init__(self):self.actions=[]
   def list_capabilities(self):return [{'name':'request','description':'Request information','inputs':{'target':'str'}},{'name':'lookup','description':'Look up information','inputs':{'target':'str'}}]
   def execute(self,name,args,eid):
    self.actions.append(name)
    return {'status':'waiting'} if name=='request' else {'status':'completed','value':{'answer':'available'}}
   def poll_pending(self,eid,pending):return {'status':'waiting'}
  backend=Backend();client=FakeClient([{'kind':'tool','name':'request','arguments':{'target':'alice'}},{'kind':'tool','name':'lookup','arguments':{'target':'archive'}},{'kind':'respond','text':'Found alternative.'}])
  agent=WorkplaceAgent(client,backend,'Find information',completion_contract={'required_actions':[]},wait_timeout_seconds=0)
  self.assertEqual(agent.advance()['status'],'waiting');out=agent.run_until_idle()
  self.assertEqual(out['status'],'completed');self.assertEqual(backend.actions,['request','lookup'])
  self.assertEqual(len(client.prompts),3)

 def test_default_timeout_is_scheduled_and_can_be_disabled(self):
  from tulga.adapters.workplace.agent import WorkplaceAgent
  from tests.test_hybrid_agent import FakeClient
  class Backend:
   def list_capabilities(self):return [{'name':'request','description':'Request','inputs':{'recipient':'str'}}]
   def execute(self,name,args,eid):return {'status':'waiting'}
   def poll_pending(self,eid,pending):return {'status':'waiting'}
  for timeout,expected in [(120,True),(None,False)]:
   a=WorkplaceAgent(FakeClient([{'kind':'tool','name':'request','arguments':{'recipient':'Alice'}}]),Backend(),'Ask',completion_contract={'required_actions':[]},wait_timeout_seconds=timeout)
   out=a.advance();item=a.state.runtime.agent_state['__skills__']['pending'][out['execution_id']]
   self.assertEqual('timeout_timer' in item,expected)
 def test_duplicate_timed_out_request_is_not_sent_again(self):
  from tulga.adapters.workplace.agent import WorkplaceAgent
  from tests.test_hybrid_agent import FakeClient
  class Backend:
   def __init__(self):self.actions=[]
   def list_capabilities(self):return [{'name':'request','description':'Request info','inputs':{'recipient':'str'}},{'name':'lookup','description':'Look up','inputs':{'target':'str'}}]
   def execute(self,name,args,eid):
    self.actions.append(name);return {'status':'waiting'} if name=='request' else {'status':'completed','value':'found'}
   def poll_pending(self,eid,pending):return {'status':'waiting'}
  b=Backend();c=FakeClient([{'kind':'tool','name':'request','arguments':{'recipient':'Alice'}},{'kind':'tool','name':'request','arguments':{'recipient':'Alice'}},{'kind':'tool','name':'lookup','arguments':{'target':'notes'}},{'kind':'respond','text':'found'}])
  a=WorkplaceAgent(c,b,'Find information',completion_contract={'required_actions':[]},wait_timeout_seconds=0)
  self.assertEqual(a.advance()['status'],'waiting');self.assertEqual(a.run_until_idle()['status'],'completed')
  self.assertEqual(b.actions,['request','lookup']);pending=a.state.runtime.agent_state['__skills__']['pending']
  self.assertTrue(any('Identical request already timed out' in str(x.get('content')) for x in pending.values()))

class ContextRestoreTests(unittest.TestCase):
 def test_state_projection_agent_restores_waiting_frame(self):
  import tempfile
  from pathlib import Path
  from tulga.adapters.workplace.state_context import StateContextWorkplaceAgent
  from tulga.adapters.workplace.inspection import BindingInspectionBackend
  from tulga.adapters.workplace.browser_backend import CombinedBackend
  from tests.test_hybrid_agent import FakeClient
  class Delayed:
   def list_capabilities(self):return [{'name':'request','description':'Request info','inputs':{'recipient':'str'}}]
   def validate(self,name,args):return args
   def execute(self,name,args,eid):return {'status':'waiting'}
   def poll_pending(self,eid,pending):return {'status':'waiting'}
  inspector=BindingInspectionBackend();b=CombinedBackend(Delayed(),inspector)
  a=StateContextWorkplaceAgent(FakeClient([{'kind':'tool','name':'request','arguments':{'recipient':'Alice'}}]),b,'Ask',completion_contract={'required_actions':[]})
  out=a.advance();self.assertEqual(out['status'],'waiting')
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'snapshot';a.save(p);a=StateContextWorkplaceAgent.restore(p,FakeClient([{'kind':'respond','text':'Received'}]),b)
   self.assertIs(inspector.agent,a);self.assertTrue(a.receive_event({'type':'action_result','execution_id':out['execution_id'],'result':{'status':'completed','value':{'answer':'yes'}}}))
   self.assertEqual(a.run_until_idle()['status'],'completed')

class FrameCorrelationTests(unittest.TestCase):
 def test_misrouted_result_does_not_enter_other_frame_history(self):
  from tulga.adapters.tau2.adaptive_agent import AdaptiveTauAgent
  from tulga.runtime.unified.skills import SkillExecutor
  from tau2.data_model.message import ToolMessage
  from tests.test_hybrid_agent import FakeClient
  agent=AdaptiveTauAgent([],'policy',FakeClient([]));state=agent.get_init_state()
  state.runtime.create_subtask('tau','one',task_id='one');state.runtime.create_subtask('tau','two',task_id='two')
  state.local_messages['one']=[];state.local_messages['two']=[];state.active_frame='two'
  execution=SkillExecutor(state.runtime,None).delegate('one','external',{},lambda x:x)
  with self.assertRaisesRegex(ValueError,'different task frame'):
   agent.generate_next_message(ToolMessage(id=execution['id'],role='tool',content='{"answer":"yes"}',error=False),state)
  self.assertEqual(state.local_messages['two'],[])
  self.assertEqual(state.runtime.agent_state['__skills__']['pending'][execution['id']]['status'],'waiting')
