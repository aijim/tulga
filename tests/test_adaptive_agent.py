import unittest
from tau2.runner import build_environment
from tau2.data_model.message import UserMessage,ToolMessage
from tulga.runtime.unified import TaskRuntime
from tulga.runtime.unified.completion_contract import validate_contract
from tulga.adapters.tau2.adaptive_agent import AdaptiveTauAgent
from tests.test_hybrid_agent import FakeClient

class CompletionTests(unittest.TestCase):
 def test_output_fields_type_value_and_action(self):
  r=TaskRuntime();r.create_task('root',task_id='r');r.create_subtask('r','child',task_id='c');r.create_binding('c',{'id':'b','name':'b','data_type':'dict'});r.resolve_binding('c','b',{'id':'x','status':'ready'},{});self.assertEqual(validate_contract(r,'c',{'outputs':['b'],'checks':[{'kind':'type','binding':'b','type':'dict'},{'kind':'field_exists','binding':'b','path':['id']},{'kind':'equals','binding':'b','path':['status'],'value':'ready'}]}),['b'])
  with self.assertRaises(ValueError):validate_contract(r,'c',{'outputs':['b'],'checks':[{'kind':'field_exists','binding':'b','path':['missing']}]})
  with self.assertRaises(ValueError):validate_contract(r,'c',{'outputs':['b'],'checks':[{'kind':'action_completed','execution_id':'missing'}]})
 def test_selective_export_and_atomic_transition(self):
  env=build_environment('retail');a=AdaptiveTauAgent(env.get_tools(),env.get_policy(),FakeClient([]));s=a.get_init_state();a._open_frame(s);fid=s.active_frame
  for bid in ('keep','discard'):s.runtime.create_binding(fid,{'id':bid,'name':bid,'data_type':'str'});s.runtime.resolve_binding(fid,bid,bid,{})
  a.last_decision={'contract':{'outputs':['keep'],'checks':[{'kind':'field_exists','binding':'discard','path':['missing']}]},'next_action':{'kind':'tool','name':'list_all_product_types','arguments':{}}}
  with self.assertRaises(ValueError):a._complete(s)
  self.assertEqual(s.runtime.frames[fid].status,'active');self.assertIsNone(a.queued_action)
  s.local_messages[fid].append({'role':'tool','content':'private evidence'})
  a.last_decision={'contract':{'outputs':['keep'],'checks':[]},'next_goal':'Continue','next_action':{'kind':'tool','name':'list_all_product_types','arguments':{}}};a._complete(s)
  self.assertEqual(s.runtime.retrieve_binding('tau','keep').value,'keep');self.assertEqual(s.runtime.retrieve_archived_binding('tau','discard').value,'discard');self.assertEqual(a.queued_action['name'],'list_all_product_types');self.assertEqual(s.local_messages[fid],[]);self.assertEqual(s.archived_messages[fid][0]['content'],'private evidence');a._open_frame(s);self.assertEqual(s.local_messages[s.active_frame],[])
 def test_rejected_declared_output_contract_has_no_side_effects(self):
  env=build_environment('retail');a=AdaptiveTauAgent(env.get_tools(),env.get_policy(),FakeClient([]));s=a.get_init_state();a._open_frame(s);fid=s.active_frame;r=s.runtime
  for bid in ('required','other'):
   r.create_binding(fid,{'id':bid,'name':bid,'data_type':'str'});r.resolve_binding(fid,bid,bid,{})
  r.frames[fid].outputs=['required'];a.last_decision={'contract':{'outputs':['other'],'checks':[]}}
  with self.assertRaises(ValueError):a._complete(s)
  self.assertEqual(r.frames[fid].status,'active');self.assertEqual(r.store.get_binding('other').visibility,'local');self.assertEqual(s.active_frame,fid)
  r.frames[fid].outputs=[];r.create_subtask(fid,'unfinished child',task_id='child');a.last_decision={'contract':{'outputs':['other'],'checks':[]}}
  with self.assertRaises(ValueError):a._complete(s)
  self.assertEqual(r.store.get_binding('other').visibility,'local');self.assertEqual(r.frames[fid].status,'active')
 def test_model_can_revise_active_frame_without_new_frame(self):
  env=build_environment('retail');client=FakeClient([{'kind':'revise_frame','goal':'Check another issue','inputs':[],'next_action':{'kind':'respond','text':'Please clarify.'}}]);a=AdaptiveTauAgent(env.get_tools(),env.get_policy(),client);s=a.get_init_state();out,s=a.generate_next_message(UserMessage(role='user',content='Please help'),s);self.assertEqual(out.content,'Please clarify.');self.assertEqual(s.runtime.frames[s.active_frame].goal,'Check another issue');self.assertEqual(sum(x['event']=='created' for x in a.lifecycle),1)
