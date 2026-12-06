import json
import tempfile
import unittest
from pathlib import Path
from tulga.adapters.workplace.browser_backend import CombinedBackend
from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
from tulga.adapters.workplace.table_processing import TableProcessingBackend
from tulga.runtime.data_processing.table import transform
from tulga.runtime.unified import TaskRuntime


class TableProcessingTests(unittest.TestCase):
 def setUp(self):
  self.table={'schema':{'employee':'string','department':'string','days':'integer','cost':'decimal'},'rows':[
   {'employee':'Alice','department':'A','days':2,'cost':'0.10'},
   {'employee':'Alice','department':'A','days':3,'cost':'0.20'},
   {'employee':'Bob','department':'A','days':1,'cost':'10.00'},
   {'employee':'Chen','department':'B','days':4,'cost':'2.50'}]}
 def op(self,operation,**kwargs):return {'operation':operation,'missing':'reject',**kwargs}
 def test_attendance_grouping_and_exact_money(self):
  result,_=transform(self.table,self.op('group_aggregate',group_by=['employee','department'],aggregates=[{'column':'days','function':'sum','as':'total_days'},{'column':'cost','function':'sum','as':'total_cost'}]))
  self.assertEqual(result['rows'][0],{'employee':'Alice','department':'A','total_days':5,'total_cost':'0.30'})
  department,_=transform(result,self.op('group_aggregate',group_by=['department'],aggregates=[{'column':'total_cost','function':'sum','as':'cost'}]))
  self.assertEqual(department['rows'][0]['cost'],'10.30')
  overall,_=transform(self.table,self.op('group_aggregate',group_by=[],aggregates=[{'column':'cost','function':'sum','as':'total'},{'column':'employee','function':'count','as':'count'}]))
  self.assertEqual(overall['rows'],[{'total':'12.80','count':4}])
 def test_filter_select_sort_and_join(self):
  filtered,_=transform(self.table,self.op('filter',filters=[{'column':'days','operator':'ge','value':3}]))
  selected,_=transform(filtered,self.op('select',columns=['employee','days']))
  ordered,_=transform(selected,self.op('sort',sort=[{'column':'days','ascending':False}]))
  self.assertEqual([x['employee'] for x in ordered['rows']],['Chen','Alice'])
  right={'schema':{'department':'string','manager':'string'},'rows':[{'department':'A','manager':'Mary'},{'department':'B','manager':'John'}]}
  joined,_=transform(self.table,self.op('join',join={'keys':['department'],'how':'left','cardinality':'many_to_one'}),right)
  self.assertEqual(joined['rows'][0]['manager'],'Mary')
  right['rows'].append({'department':'A','manager':'duplicate'})
  with self.assertRaises(ValueError):transform(self.table,self.op('join',join={'keys':['department'],'how':'left','cardinality':'many_to_one'}),right)
 def test_bounded_time_derivation_and_exact_division(self):
  table={'schema':{'start':'string','end':'string','days':'integer'},'rows':[
   {'start':'09:00','end':'17:30','days':2},{'start':'09:01','end':'18:00','days':3},
   {'start':'08:00','end':'17:29','days':1},{'start':'08:00','end':'18:01','days':1}]}
  rules=[{'function':'time_difference','start':'start','end':'end','as':'minutes'},
   {'function':'time_between','column':'end','lower':'17:30','upper':'18:00','inclusive':True,'as':'on_time'},
   {'function':'time_after','column':'start','threshold':'09:00','as':'late'},
   {'function':'divide','numerator':'minutes','denominator':'days','scale':60,'places':12,'as':'hours'}]
  result,_=transform(table,self.op('derive',derived=rules))
  self.assertEqual([r['on_time'] for r in result['rows']],[1,1,0,0]);self.assertEqual([r['late'] for r in result['rows']],[0,1,0,0])
  self.assertEqual(result['rows'][0]['hours'],'4.250000000000')
  table['rows'][0]['days']=0
  with self.assertRaisesRegex(ValueError,'division by zero'):transform(table,self.op('derive',derived=rules))
  table['rows'][0]['days']=1;table['rows'][0]['end']='02:00'
  with self.assertRaisesRegex(ValueError,'overnight'):transform(table,self.op('derive',derived=rules))
 def test_csv_and_spreadsheet_rows_are_bounded_and_authorized(self):
  from tulga.runtime.unified.information import InformationResolver
  with tempfile.TemporaryDirectory() as tmp:
   r=TaskRuntime();r.enable_artifacts(tmp);r.create_task('root',task_id='root');r.create_binding('root',{'id':'csv','name':'CSV','data_type':'str'});r.resolve_binding('root','csv','Name,Count\n=unsafe,2\n',{})
   b=TableProcessingBackend(r);b.activate_frame('root');parsed=b.execute('parse_csv_table',{'binding':'csv','schema_json':json.dumps({'Name':'string','Count':'integer'})},'parse')['value']
   r.create_binding('root',{'id':'table','name':'parsed','data_type':'dict'});InformationResolver(r).bind_object('root',parsed['data_ref'],'table',b._authorization())
   columns=[{'column':'Name','header':'Name','type':'text'},{'column':'Count','header':'Count','type':'number'}]
   rendered=b.execute('table_to_rows',{'binding':'table','columns_json':json.dumps(columns)},'render')['value']
   values=json.loads(InformationResolver(r).get_data(rendered['data_ref'],b._authorization()));self.assertEqual(values,[['Name','Count'],["'=unsafe",2]])
   with self.assertRaises(ValueError):b.execute('parse_csv_table',{'binding':'csv','schema_json':json.dumps({'missing':'string'})},'bad')
   r.create_task('other',task_id='other');b.activate_frame('other')
   with self.assertRaises(PermissionError):b.execute('table_to_rows',{'binding':'table','columns_json':json.dumps(columns)},'denied')
 def test_validation_and_missing_policy(self):
  bad={'schema':{'amount':'decimal'},'rows':[{'amount':0.1}]}
  with self.assertRaises(ValueError):transform(bad,self.op('select',columns=['amount']))
  bad['rows']=[{'amount':None},{'amount':'0.10'}]
  with self.assertRaises(ValueError):transform(bad,self.op('select',columns=['amount']))
  result,meta=transform(bad,{'operation':'select','missing':'drop','columns':['amount']})
  self.assertEqual((result['rows'],meta['dropped_rows']),([{'amount':'0.10'}],1))
  with self.assertRaises(ValueError):transform(self.table,self.op('select',columns=['missing']))
  with self.assertRaises(ValueError):transform(self.table,self.op('execute_code'))
  with self.assertRaises(ValueError):transform(self.table,self.op('select',columns=['employee'],filters=[]))
  huge={'schema':{'key':'string','v':'integer'},'rows':[{'key':'x','v':10**24},{'key':'x','v':1}]}
  with self.assertRaises(ValueError):transform(huge,self.op('group_aggregate',group_by=['key'],aggregates=[{'column':'v','function':'sum','as':'total'}]))
  with self.assertRaises(ValueError):transform({'schema':{'x':'integer'},'rows':[{'x':1}]*10001},self.op('select',columns=['x']))
 def test_artifact_scope_chaining_and_restore(self):
  with tempfile.TemporaryDirectory() as tmp:
   backend=TableProcessingBackend();agent=WorkplaceEventAgent(None,CombinedBackend(backend));r=agent.runtime;r.enable_artifacts(Path(tmp)/'artifacts',threshold=1)
   r.create_task('root',task_id='root');r.create_binding('root',{'id':'table','name':'table','data_type':'dict'});r.resolve_binding('root','table',self.table,{'source':'fixture'})
   r.create_subtask('root','sibling',task_id='sibling');backend.activate_frame('sibling')
   args={'binding':'table','right_binding':'','spec_json':json.dumps(self.op('select',columns=['employee','days']))}
   with self.assertRaises(PermissionError):backend.execute('process_table',args,'denied')
   backend.activate_frame('root');v=backend.execute('process_table',args,'first')['value'];self.assertEqual(v['provenance']['input_refs'],[r.agent_state['__information__']['objects'][r.store._bindings['table'].data_ref]['artifact_ref']]);self.assertEqual(len(r.store.artifact_store.get(v['artifact_ref'])['rows']),4)
   r.create_binding('root',{'id':'delegated','name':'delegated','data_type':'dict'})
   agent._activate('root');delegated=r.execute_action('root','process_table',args,'delegated',idempotency_key='test:table')
   self.assertEqual(delegated['value']['artifact_ref'],v['artifact_ref'])
   self.assertEqual(r.receipts['test:table']['signature']['action'],'process_table')
   self.assertEqual(backend._input('delegated')[1],v['artifact_ref'])
   from tulga.runtime.unified.information import InformationResolver
   r.create_binding('root',{'id':'output','name':'output','data_type':'dict'});InformationResolver(r).bind_object('root',v['data_ref'],'output',backend._authorization())
   args.update(binding='output',spec_json=json.dumps(self.op('group_aggregate',group_by=['employee'],aggregates=[{'column':'days','function':'sum','as':'days'}])))
   second=backend.execute('process_table',args,'second')['value'];self.assertEqual(r.store.artifact_store.get(second['artifact_ref'])['rows'][0]['days'],5)
   snapshot=Path(tmp)/'state.json';agent.save(snapshot);new_backend=TableProcessingBackend();restored=WorkplaceEventAgent.restore(snapshot,None,CombinedBackend(new_backend));new_backend.activate_frame('root')
   third=new_backend.execute('process_table',args,'third')['value'];self.assertEqual(third['artifact_ref'],second['artifact_ref'])
   self.assertEqual(restored.runtime.agent_state['__information__']['objects'][third['data_ref']]['provenance'][0]['input_refs'],[v['artifact_ref']])
 def test_no_forged_reference_access(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=TaskRuntime();r.enable_artifacts(tmp,1);r.create_task('x',task_id='x');ref,_=r.store.artifact_store.put(self.table);r.create_binding('x',{'id':'fake','name':'fake','data_type':'dict'});r.resolve_binding('x','fake',{'artifact_ref':ref},{})
   b=TableProcessingBackend(r);b.activate_frame('x')
   with self.assertRaises(PermissionError):b.execute('process_table',{'binding':'fake','right_binding':'','spec_json':json.dumps(self.op('select',columns=['employee']))},'e')
 def test_authorized_shared_artifact_binding(self):
  from tulga.runtime.unified import Action, InformationResolver, InformationRequirement, FreshnessPolicy
  auth={'environment':'test','tenant':'team','account':'acct','principal':'user','permissions':['read'],'source':'catalog'}
  with tempfile.TemporaryDirectory() as tmp:
   r=TaskRuntime();r.enable_artifacts(tmp,threshold=1);r.create_task('root',task_id='root')
   r.registry.register(Action('read_table',lambda:self.table,{},'dict',execution_type='immutable_read'))
   r.create_binding('root',{'id':'table','name':'table','data_type':'dict'})
   r.execute_action('root','read_table',{},'table',idempotency_key='read:table')
   resolver=InformationResolver(r);data_ref=resolver.publish_observed_binding('root','table',auth)
   r.create_subtask('root','sibling',task_id='sibling')
   resolver.create_requirement(InformationRequirement('req','table','dict','sibling',FreshnessPolicy('snapshot',snapshot_data_ref=data_ref),['catalog']))
   r.create_binding('sibling',{'id':'shared','name':'shared','data_type':'dict'})
   resolver.bind_existing('sibling','req',data_ref,'shared',auth)
   b=TableProcessingBackend(r);b.activate_frame('sibling')
   result=b.execute('process_table',{'binding':'shared','right_binding':'','spec_json':json.dumps(self.op('select',columns=['employee']))},'shared:select')['value']
   self.assertEqual(result['provenance']['input_refs'],[resolver.state['objects'][data_ref]['artifact_ref']])
