import json,unittest
from tulga.runtime.data_processing.arithmetic import calculate_exact
from tulga import TulgaAgent
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient

def spec(op, values, places=2, rounding='half_even'):return json.dumps({'operation':op,'values':values,'places':places,'rounding':rounding})
class ExactArithmeticTests(unittest.TestCase):
 def test_division_mean_percentage_and_rounding(self):
  self.assertEqual(calculate_exact(spec('divide',['113','3']))['value'],'37.67')
  self.assertEqual(calculate_exact(spec('division',['113','3']))['value'],'37.67')
  self.assertEqual(calculate_exact(spec('mean',['35.3','41.8','35.9']))['value'],'37.67')
  self.assertEqual(calculate_exact(spec('percentage',['1','8']))['value'],'12.50')
  self.assertEqual(calculate_exact(spec('round',['1.005']))['value'],'1.00')
  self.assertEqual(calculate_exact(spec('round',['1.005'],rounding='half_up'))['value'],'1.01')
  self.assertEqual(calculate_exact(spec('sum',['0.1','0.2']))['value'],'0.30')
 def test_invalid_and_zero_denominator_rejected(self):
  for data in [spec('divide',['1','0']),spec('mean',[1.2]),spec('round',['NaN']),spec('divide',['1']),spec('round',['1'],places=13)]:
   with self.assertRaises(ValueError):calculate_exact(data)
 def test_same_contract_reactive_and_procedural(self):
  args={'spec_json':spec('mean',['35.3','41.8','35.9'])}
  r=TulgaAgent(FakeClient([{'kind':'tool','name':'calculate_exact','arguments':args},{'kind':'respond','text':'done'}]),Echo());task=r.submit('Calculate');r.advance();self.assertEqual(r._controller.runtime.retrieve_archived_binding(task,task+':action_1').value['value'],'37.67')
  plan={'steps':[{'id':'calc','skill':'native_action','goal':'mean','inputs':{'name':'calculate_exact','arguments':args},'output':'mean'}]};p=TulgaAgent(FakeClient([plan]),Echo());task=p.submit('Calculate',execution_mode='autonomous',budget=1);p.advance();self.assertEqual(p._controller.runtime.frames[task].status,'completed')
 def test_static_invalid_arithmetic_rejected_before_other_actions(self):
  backend=Echo();bad={'steps':[{'id':'echo','skill':'native_action','goal':'echo','inputs':{'name':'echo','arguments':{'value':'x'}},'output':'echoed'},{'id':'calc','skill':'native_action','goal':'bad arithmetic','inputs':{'name':'calculate_exact','arguments':{'spec_json':spec('unknown',[1])}},'output':'value'}]}
  p=TulgaAgent(FakeClient([bad]),backend)
  with self.assertRaises(ValueError):p.submit('Calculate',execution_mode='autonomous',budget=1)
  self.assertEqual(backend.calls,[])
if __name__=='__main__':unittest.main()
