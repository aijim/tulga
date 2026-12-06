import json,tempfile,unittest
from pathlib import Path
from tulga.adapters.workplace.browser_backend import CombinedBackend
from tulga.adapters.workplace.table_processing import TableProcessingBackend
from tulga.runtime.unified.information import InformationResolver
from tulga import TulgaAgent
from tests.test_hybrid_agent import FakeClient

class SharedTableObjects(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.table={'schema':{'department':'string','days':'integer'},'rows':[{'department':'A','days':2},{'department':'A','days':3}]}
  self.backend=TableProcessingBackend();self.agent=TulgaAgent(FakeClient([]),CombinedBackend(self.backend),artifact_root=self.temp.name,artifact_threshold=1)
  self.spec={'operation':'group_aggregate','missing':'reject','group_by':['department'],'aggregates':[{'column':'days','function':'sum','as':'days'}]}
 def test_sibling_output_common_resolution_and_snapshot(self):
  plan={'steps':[{'id':'one','skill':'native_action','goal':'group','inputs':{'name':'process_table','arguments':{'binding':'t:input','right_binding':'','spec_json':json.dumps(self.spec)}},'output':'first'},
  {'id':'two','skill':'native_action','goal':'group again','inputs':{'name':'process_table','arguments':{'binding':{'$output':'first'},'right_binding':'','spec_json':json.dumps(self.spec)}},'output':'final','depends_on':['one']}]}
  task=self.agent.execute('Group',plan,task_id='t',budget=0);r=self.agent._controller.runtime
  r.create_binding(task,{'id':'t:input','name':'source','data_type':'dict','visibility':'descendants'});r.resolve_binding(task,'t:input',self.table,{'source':'fixture'})
  self.agent.advance();self.assertEqual(self.agent.inspect(task)['status'],'completed')
  records=[{**o['provenance'][0],'data_ref':o['id']} for o in r.agent_state['__information__']['objects'].values() if o.get('provenance') and o['provenance'][0].get('action')=='process_table'];self.assertEqual(len(records),2)
  result=self.agent.artifact(task,records[1]['output_ref']);self.assertEqual(result['rows'],[{'department':'A','days':5}])
  obj=r.agent_state['__information__']['objects'][records[0]['data_ref']];self.assertEqual(obj['provenance'][0]['execution_id'],records[0]['execution_id'])
  path=Path(self.temp.name)/'snapshot';self.agent.save(path)
  restored=TulgaAgent.resume(path,FakeClient([]),CombinedBackend(TableProcessingBackend()))
  self.assertEqual(restored.artifact(task,records[1]['output_ref']),result)
 def test_independent_bindings_versions_and_authorization(self):
  r=self.agent._controller.runtime;r.create_task('A',task_id='A');r.create_task('B',task_id='B');self.backend.activate_frame('A')
  r.create_binding('A',{'id':'a','name':'source','data_type':'dict'});r.resolve_binding('A','a',self.table,{'source':'fixture'})
  args={'binding':'a','right_binding':'','spec_json':json.dumps(self.spec)};one=self.backend.execute('process_table',args,'one')['value'];two=self.backend.execute('process_table',args,'two')['value']
  self.assertNotEqual(one['data_ref'],two['data_ref']);self.assertEqual(one['artifact_ref'],two['artifact_ref'])
  auth=self.backend._authorization();resolver=InformationResolver(r)
  for task,bid,name in [('A','a_result','attendance'),('B','b_result','budget')]:
   r.create_binding(task,{'id':bid,'name':name,'data_type':'dict'});resolver.bind_object(task,one['data_ref'],bid,auth)
  self.assertEqual(r.retrieve_binding('A','a_result').value,r.retrieve_binding('B','b_result').value)
  old=r.retrieve_binding('A','a_result').version;resolver.rebind_object('A','a_result',two['data_ref'],auth,old)
  self.assertEqual(r.store._bindings['b_result'].data_ref,one['data_ref']);self.assertEqual(r.store._bindings['a_result'].data_ref,two['data_ref'])
  with self.assertRaises(ValueError):resolver.rebind_object('A','a_result',one['data_ref'],auth,old)
  changed={'schema':self.table['schema'],'rows':[{'department':'A','days':9}]}
  r.create_binding('A',{'id':'new_source','name':'new source','data_type':'dict'});r.resolve_binding('A','new_source',changed,{})
  newer=self.backend.execute('process_table',{**args,'binding':'new_source'},'newer')['value']
  from concurrent.futures import ThreadPoolExecutor
  with ThreadPoolExecutor(max_workers=2) as pool:
   values=list(pool.map(lambda ref:resolver.get_data(ref,auth)['rows'][0]['days'],[one['data_ref'],newer['data_ref']]))
  self.assertEqual(values,[5,9])
  self.assertNotIn('intention',resolver.state['objects'][newer['data_ref']])
  for bad in ({**auth,'principal':'other'},{**auth,'tenant':'other'}):
   with self.assertRaises(PermissionError):resolver.get_data(one['data_ref'],bad)
   other=TableProcessingBackend(r,authorization=bad);other.activate_frame('B')
   with self.assertRaises(PermissionError):other.execute('process_table',{**args,'binding':'b_result'},'denied')
  r.create_task('unrelated',task_id='unrelated');r.create_binding('unrelated',{'id':'forged','name':'forged','data_type':'dict'});r.resolve_binding('unrelated','forged',one,{})
  self.backend.activate_frame('unrelated')
  with self.assertRaises(PermissionError):self.backend.execute('process_table',{**args,'binding':'forged'},'forged')
  r.complete_task('A',[]);self.assertEqual(resolver.get_data(one['data_ref'],auth)['rows'][0]['days'],5)
  file=Path(self.temp.name)/(one['artifact_ref'][7:]+'.json');file.write_text('{}')
  with self.assertRaises(ValueError):resolver.get_data(one['data_ref'],auth)
  file.unlink()
  with self.assertRaises(FileNotFoundError):resolver.get_data(one['data_ref'],auth)
 def test_failed_operation_publishes_no_object(self):
  r=self.agent._controller.runtime;r.create_task('A',task_id='A');r.create_binding('A',{'id':'a','name':'source','data_type':'dict'});r.resolve_binding('A','a',self.table,{})
  self.backend.activate_frame('A');before=len(r.agent_state.get('__information__',{}).get('objects',{}))
  with self.assertRaises(ValueError):self.backend.execute('process_table',{'binding':'a','right_binding':'','spec_json':json.dumps({'operation':'select','missing':'reject','columns':['absent']})},'bad')
  self.assertEqual(len(r.agent_state.get('__information__',{}).get('objects',{})),before)
if __name__=='__main__':unittest.main()
