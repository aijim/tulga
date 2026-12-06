import unittest
from tulga.runtime.python_interface.core import Interpreter,UnsafeCode,render_context,commit_assignments
from tulga.runtime.unified import TaskRuntime
class PythonInterfaceTests(unittest.TestCase):
 def test_comprehension_and_binding(self):
  x=Interpreter({'product':{'variants':{'a':{'available':True},'b':{'available':False}}}});x.evaluate('available = [v for v in product.variants.values() if v.available]\nanswer = len(available)');self.assertEqual(x.env['answer'],1)
  r=TaskRuntime();r.create_task('task',task_id='t');commit_assignments(r,'t',x,'run');self.assertEqual(r.retrieve_binding('t','run:answer').value,1);self.assertIn('expression',r.retrieve_binding('t','run:answer').provenance[0])
 def test_forbidden_access_and_budgets(self):
  for code in ['import os','x = obj.__class__','x = open("/tmp/a")','x = [n for n in range(999999)]','x = 2 ** 99999','while True: pass','x = obj.clear()']:
   with self.subTest(code=code),self.assertRaises(UnsafeCode):Interpreter({'obj':{}}).evaluate(code)
  with self.assertRaises(UnsafeCode):Interpreter({'items':list(range(10))},max_steps=3).evaluate('answer = [v for v in items]')
 def test_render_escapes_descriptions(self):
  s=render_context('goal',[],[{'id':'b','name':'label\nimport os','value':{'a':1}}],{'foo':['arg']});self.assertIn('# label import os',s);self.assertIn('b: dict',s)
 def test_bounded_generator(self):
  x=Interpreter({'items':[{'ok':True},{'ok':False}]});x.evaluate('answer = sum(1 for item in items if item.ok)');self.assertEqual(x.env['answer'],1)
 def test_restricted_conditional_and_formatting(self):
  x=Interpreter({'order':{'id':'123','ready':True}});x.evaluate('message = f"Order {order.id}" if order.ready else "not ready"');self.assertEqual(x.env['message'],'Order 123')
  with self.assertRaises(UnsafeCode):Interpreter({'x':1}).evaluate('a = f"{x:100000000}"')
