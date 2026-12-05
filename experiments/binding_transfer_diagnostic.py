"""Deterministic synthetic data-flow diagnostic; no model calls or benchmark score."""
import hashlib,json,tempfile
from pathlib import Path
from runtime.unified import Action,TaskRuntime
from runtime.artifacts.views import binding_view

def digest(data):return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def exercise():
 data={'schema':{'id':'string','amount':'decimal'},'rows':[{'id':f'customer-{i:05d}','amount':f'{i%100}.37'} for i in range(2000)]}
 consumed=[]
 def source():return data
 def sink(payload):consumed.append(payload);return {'rows':len(payload['rows']),'sha256':digest(payload)}
 with tempfile.TemporaryDirectory() as tmp:
  r=TaskRuntime();r.enable_artifacts(Path(tmp)/'artifacts',threshold=512);r.create_task('Transfer a table unchanged.',task_id='root')
  r.registry.register(Action('read_table',source,{},'dict'));r.registry.register(Action('write_table',sink,{'payload':'dict'},'dict'))
  r.create_subtask('root','Acquire table',task_id='child',outputs=['table']);r.create_binding('child',{'id':'table','name':'source table','data_type':'dict'})
  r.execute_action('child','read_table',{},'table',idempotency_key='read');r.complete_task('child')
  b=r.retrieve_binding('root','table');view=binding_view({'id':b.id,'name':b.name,'type':b.data_type,'value':b.value},'semantic')
  snapshot=Path(tmp)/'state.json';r.save(snapshot);r=TaskRuntime.load(snapshot,registry=r.registry)
  r.create_subtask('root','Unauthorized sibling',task_id='other')
  try:r.execute_action('other','write_table',{'payload':{'$ref':{'binding':'table','path':[]}}});denied=False
  except PermissionError:denied=True
  r.create_binding('root',{'id':'written','name':'write result','data_type':'dict'})
  r.execute_action('root','write_table',{'payload':{'$ref':{'binding':'table','path':[]}}},'written',idempotency_key='write')
  exact=len(consumed)==1 and consumed[0]==data and r.retrieve_binding('root','written').value['sha256']==digest(data)
  return {'kind':'synthetic deterministic integration, no model','source_rows':len(data['rows']),'source_bytes':len(json.dumps(data,ensure_ascii=False).encode()),'source_sha256':digest(data),'binding_view':view,'artifact_backed':r.agent_state['__information__']['objects'][b.data_ref]['storage']=='artifact','scope_denied':denied,'snapshot_restored':True,'exact_destination_value':exact,'successful_sink_calls':len(consumed),'planner_calls':0}
if __name__=='__main__':
 result=exercise();assert result['exact_destination_value'] and result['scope_denied'] and result['artifact_backed'];print(json.dumps(result,indent=2))
