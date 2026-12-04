import unittest
from decimal import Decimal
from diagnostics.symbolic.candidate_grounding import candidates,resolve_candidates
from runtime.execution_binding.expression import evaluate
from runtime.execution_binding.store import ExecutionBindings

class NewInterfaces(unittest.TestCase):
 def test_expression(self):
  s=ExecutionBindings();s.create({'id':'x','name':'x'});s.resolve('x',{'rows':[{'price':1.25,'ok':True},{'price':2.5,'ok':False}]},{})
  ref={'ref':{'binding':'x','path':['rows']}}
  e={'op':'sum','args':[{'op':'select','args':[{'op':'filter','args':[ref,['ok'],True]},['price']]}]}
  self.assertEqual(evaluate(e,s),Decimal('1.25'))
  self.assertEqual(evaluate({'op':'subtract','args':[{'decimal':'2.50'},e]},s),Decimal('1.25'))
  with self.assertRaises(ValueError):evaluate({'op':'divide','args':[1,0]},s)
 def test_candidate_scope(self):
  used=[];lookup={'c1':('id','123','b',['id'])}
  self.assertEqual(resolve_candidates({'$candidate':'c1'},'id',lookup,used),'123')
  with self.assertRaises(ValueError):resolve_candidates({'$candidate':'c1'},'other',lookup,used)

 def test_candidates_depend_on_observed_bindings_not_label(self):
  class Tool:
   openai_schema={'function':{'parameters':{'properties':{'item_id':{'type':'string'}}}}}
  c={'bindings':[{'id':'b1','name':'visible','value':{'item_id':'visible-id'}}], 'recorded_arguments':{'item_id':'future-id'}}
  entries,_=candidates(c,Tool())
  self.assertEqual([x['value'] for x in entries['item_id']],['visible-id'])
  c['recorded_arguments']['item_id']='different-future-id'
  self.assertEqual(entries,candidates(c,Tool())[0])
 def test_expression_invalid_reference_path(self):
  s=ExecutionBindings();s.create({'id':'x','name':'x'});s.resolve('x',{'rows':[]},{})
  with self.assertRaises(ValueError): evaluate({'op':'get_field','args':[{'ref':{'binding':'x','path':['rows']}},['id']]},s)
