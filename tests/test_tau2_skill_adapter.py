import json,tempfile,unittest
from pathlib import Path
from tau2.runner import build_environment
from tau2.data_model.message import UserMessage,ToolMessage
from tulga.adapters.tau2.skill_agent import SkillTauAgent
from tulga.runtime.unified import TaskRuntime
from tulga.runtime.unified.skills import SkillExecutor,SkillPlanner
from tests.test_hybrid_agent import FakeClient

class Continuations(unittest.TestCase):
 def test_suspend_restore_duplicate_failure(self):
  r=TaskRuntime();r.create_task('task',task_id='t');ex=SkillExecutor(r,SkillPlanner(FakeClient([])));req=ex.delegate('t','tool',{'x':'y'},lambda x:x)
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'state';r.save(p);r=TaskRuntime.load(p);ex=SkillExecutor(r,SkillPlanner(FakeClient([])));self.assertTrue(ex.receive_delegated(req['id'],'{"id":"exact"}'));self.assertFalse(ex.receive_delegated(req['id'],'{"id":"exact"}'));self.assertEqual(r.retrieve_binding('t',req['id']+':result').value,{'id':'exact'})
   with self.assertRaises(ValueError):ex.receive_delegated(req['id'],'different')
   req2=ex.delegate('t','tool',{},lambda x:x);ex.receive_delegated(req2['id'],'failed',True);self.assertEqual(r.retrieve_binding('t',req2['id']+':result').validity,'invalid')
 def test_scripted_orchestrator_messages(self):
  env=build_environment('retail');client=FakeClient([{'kind':'tool','name':'find_user_id_by_email','arguments':{'email':'a@example.com'}},{'kind':'respond','text':'I found the account.'}]);agent=SkillTauAgent(env.get_tools(),env.get_policy(),client);state=agent.get_init_state();out,state=agent.generate_next_message(UserMessage(role='user',content='Find the account.'),state)
  call=out.tool_calls[0];self.assertEqual(call.name,'find_user_id_by_email');self.assertEqual(state.runtime.frames['tau'].status,'waiting')
  m=ToolMessage(role='tool',id=call.id,content='"user_1"',requestor='assistant',error=False);out,state=agent.generate_next_message(m,state);self.assertEqual(out.content,'I found the account.');self.assertEqual(state.runtime.retrieve_binding('tau',call.id+':result').value,'user_1');self.assertEqual(len(state.runtime.registry.actions),len(env.get_tools()))
