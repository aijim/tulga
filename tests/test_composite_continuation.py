import tempfile,unittest
from pathlib import Path
from tulga.runtime.unified import TaskRuntime
from tulga.runtime.unified.composite import CompositeExecution
from tulga.runtime.unified.skills import SkillPlanner
from tests.test_hybrid_agent import FakeClient

class CompositeTests(unittest.TestCase):
 def test_two_actions_snapshot_and_completion(self):
  r=TaskRuntime();r.create_task('task',task_id='t');p=SkillPlanner(FakeClient([]));c=CompositeExecution(r,p,{'lookup':lambda x:x})
  c.start('c','t',[{'kind':'external','name':'lookup','arguments':{'key':'a'},'output':'one'},{'kind':'external','name':'lookup','arguments':{'key':{'$ref':{'binding':'one','path':['id']}}},'output':'two'}]);first=c.advance('c')['request'];self.assertEqual(c.advance('c')['kind'],'waiting')
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'snapshot';r.save(path);r=TaskRuntime.load(path);c=CompositeExecution(r,p,{'lookup':lambda x:x});c.receive_result('c',first['id'],'{"id":"b"}');self.assertFalse(c.receive_result('c',first['id'],'{"id":"b"}'));second=c.advance('c')['request'];self.assertEqual(second['arguments']['key'],'b');c.receive_result('c',second['id'],'{"id":"c"}');self.assertEqual(c.advance('c')['kind'],'completed');self.assertEqual(r.retrieve_binding('t','two').value,{'id':'c'})
 def test_failed_external(self):
  r=TaskRuntime();r.create_task('task',task_id='t');c=CompositeExecution(r,SkillPlanner(FakeClient([])),{'lookup':lambda x:x});c.start('c','t',[{'kind':'external','name':'lookup','arguments':{},'output':'x'}]);a=c.advance('c')['request'];c.receive_result('c',a['id'],'failure',True);self.assertEqual(c.advance('c')['kind'],'failed')

 def test_internal_operation_then_export(self):
  r=TaskRuntime();r.create_task('parent',task_id='p');r.create_subtask('p','child',outputs=['answer'],task_id='c');runner=CompositeExecution(r,SkillPlanner(FakeClient([])),{})
  runner.start('composite','c',[{'kind':'expression','expression':{'op':'add','args':[1,2]},'output':'answer'}]);self.assertEqual(runner.advance('composite')['kind'],'completed');runner.finish('composite',['answer']);self.assertEqual(r.retrieve_binding('p','answer').value,3)
