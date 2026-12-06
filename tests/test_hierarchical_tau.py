import unittest
from tau2.runner import build_environment
from tau2.data_model.message import UserMessage,ToolMessage
from tulga.adapters.tau2.hierarchical_agent import HierarchicalTauAgent
from tests.test_hybrid_agent import FakeClient
class HierarchicalTests(unittest.TestCase):
 def test_export_archive_context_and_retrieval(self):
  env=build_environment('retail');client=FakeClient([{'goal':'Find customer','inputs':[]},{'kind':'tool','name':'find_user_id_by_email','arguments':{'email':'a@example.com'}},{'kind':'complete'},{'goal':'Continue','inputs':[]},{'kind':'respond','text':'Please confirm.'}]);a=HierarchicalTauAgent(env.get_tools(),env.get_policy(),client);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Find my order'),s);call=out.tool_calls[0];client.replies[1]['inputs']=[call.id+':result'];out,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content='"customer123"',requestor='assistant',error=False),s)
  self.assertEqual(out.content,'Please confirm.');self.assertEqual(len(s.archived_messages),1);self.assertEqual(s.runtime.retrieve_binding('tau',call.id+':result').value,'customer123');prompt=a.calls[-1]['prompt'];self.assertFalse(any(x.get('role')=='tool' for x in prompt['local_history']));self.assertTrue(any(b['value']=='customer123' for b in prompt['active_context']['bindings']));self.assertEqual(s.interactions[0]['content'],'Find my order')
 def test_archive_retrieval(self):
  import json
  from tulga.agent.model_client import ModelResponse
  class ArchiveClient:
   def __init__(self):self.i=0
   def complete(self,prompt):
    self.i+=1
    if self.i==1:d={'goal':'first','inputs':[]}
    elif self.i==2:d={'kind':'tool','name':'find_user_id_by_email','arguments':{'email':'a@example.com'}}
    elif self.i==3:d={'kind':'complete'}
    elif self.i==4:d={'goal':'second','inputs':[]}
    elif self.i==5:d={'kind':'retrieve_archive','frame':json.loads(prompt)['archived_frames'][0]['id']}
    else:d={'kind':'respond','text':'Proceed'}
    return ModelResponse(json.dumps(d))
  env=build_environment('retail');a=HierarchicalTauAgent(env.get_tools(),env.get_policy(),ArchiveClient());s=a.get_init_state();first,s=a.generate_next_message(UserMessage(role='user',content='Start'),s);call=first.tool_calls[0];_,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content='"user123"',requestor='assistant',error=False),s);self.assertEqual(len(s.archived_messages),1);self.assertTrue(any(x['event']=='archive_retrieved' for x in a.lifecycle));retrieved=[x for x in a.calls[-1]['prompt']['local_history'] if x.get('role')=='archive'];self.assertTrue(retrieved);self.assertTrue(any(x.get('content')=='"user123"' for x in retrieved[0]['messages']))

 def test_composite_inside_active_subtask(self):
  env=build_environment('retail');client=FakeClient([{'goal':'Count product variants','inputs':[]},{'kind':'skill','name':'retrieve_and_count','tool':'get_product_details','arguments':{'product_id':'p'},'path':['variants']},{'kind':'respond','text':'There are two.'}]);a=HierarchicalTauAgent(env.get_tools(),env.get_policy(),client);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='How many?'),s);call=out.tool_calls[0];out,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content='{"variants":{"a":{},"b":{}}}',requestor='assistant',error=False),s);self.assertEqual(a.skills[-1]['status'],'completed');self.assertEqual([b.value for b in s.runtime.store.find_bindings(scope=s.active_frame) if b.id.endswith(':count')],[2]);self.assertEqual(out.content,'There are two.')

 def test_pending_frame_restored(self):
  import tempfile
  from pathlib import Path
  from tulga.runtime.unified import TaskRuntime
  env=build_environment('retail');client=FakeClient([{'goal':'Find customer','inputs':[]},{'kind':'tool','name':'find_user_id_by_email','arguments':{'email':'a@example.com'}},{'kind':'respond','text':'Done'}]);a=HierarchicalTauAgent(env.get_tools(),env.get_policy(),client);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Find account'),s);call=out.tool_calls[0]
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'state';s.runtime.save(path);s=a.attach_runtime(TaskRuntime.load(path));self.assertIsNotNone(s.active_frame);out,s=a.generate_next_message(ToolMessage(role='tool',id=call.id,content='"user123"',requestor='assistant',error=False),s);self.assertEqual(out.content,'Done')
