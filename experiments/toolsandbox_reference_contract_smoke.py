"""Deterministic ToolSandbox bridge contract test; not model adoption."""
import json,tempfile
from pathlib import Path
from runtime.unified import TaskRuntime
from adapters.toolsandbox.reference_role import ReferenceBackend

def main():
 with tempfile.TemporaryDirectory() as tmp:
  r=TaskRuntime();r.enable_artifacts(Path(tmp)/'artifacts',threshold=1);r.create_task('root',task_id='root');r.create_binding('root',{'id':'item','name':'item','data_type':'dict'});r.resolve_binding('root','item',{'id':'ABC-123'},{'source':'test'});r.save(Path(tmp)/'snapshot.json');r=TaskRuntime.load(Path(tmp)/'snapshot.json')
  b=object.__new__(ReferenceBackend);b.schemas={'lookup':{'schema':{'type':'object','properties':{'id':{'type':'string'}},'required':['id'],'additionalProperties':False},'description':'test'}};b.queue=[];b.events=[];b.mode='reference_contract';b.attach_runtime(r);b.activate_frame('root')
  args={'arguments_json':json.dumps({'id':{'$ref':{'binding':'item','path':['id']}}})};b.execute('lookup',args,'exec');assert b.queue[-1]['arguments']=={'id':'ABC-123'} and b.events[-1]['reference_count']==1
  r.create_task('other',task_id='other');b.activate_frame('other')
  try:b.execute('lookup',args,'deny');raise AssertionError('scope not enforced')
  except PermissionError:pass
  print('Exact hydration, snapshot restoration and scope rejection: passed')
if __name__=='__main__':main()
