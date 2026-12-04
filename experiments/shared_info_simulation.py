"""Deterministic information-reuse acceptance case; not a workplace benchmark."""
import json,time
from pathlib import Path
from runtime.unified import TaskRuntime,Action,ActionRegistry,InformationResolver,InformationRequirement,FreshnessPolicy
AUTH={'environment':'sim','tenant':'tenant','account':'account','principal':'agent','permissions':['read'],'source':'catalog'}
def scenario(use_resolver):
 calls=[]
 def fetch():calls.append(1);return {'version':'v1','prices':{'item':12}}
 reg=ActionRegistry();reg.register(Action('catalog',fetch,{},'dict',execution_type='mutable_read',cache_enabled=True,implementation_version='1',source_version=lambda x:x['version']))
 r=TaskRuntime(reg);r.create_task('root',task_id='root');r.create_subtask('root','one',task_id='one');r.create_subtask('root','two',task_id='two');resolver=InformationResolver(r);t=time.perf_counter()
 for frame in ('one','two'):
  for i in range(2):
   req=f'{frame}:{i}';bid='binding:'+req;r.create_binding(frame,{'id':bid,'name':'catalog','data_type':'dict'})
   if use_resolver:
    resolver.create_requirement(InformationRequirement(req,'Catalog','dict',frame,FreshnessPolicy('max_age',max_age_seconds=60),['catalog']))
    r.execute_action(frame,'catalog',{},bid,information_requirement=req,authorization=AUTH)
   else:r.execute_action(frame,'catalog',{},bid)
   assert r.retrieve_binding(frame,bid).value=={'version':'v1','prices':{'item':12}}
 return {'external_acquisitions':len(calls),'llm_calls':0,'binding_values_correct':True,'decisions':resolver.state['decisions'],'elapsed_seconds':time.perf_counter()-t}
out={'scenario':'deterministic simulated sibling catalog reads; no model and no benchmark','without_reuse':scenario(False),'with_reuse':scenario(True)}
Path('results/acquisition_audit/simulation.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
