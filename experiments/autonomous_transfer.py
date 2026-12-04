"""Synthetic model-driven data transfer; no benchmark score or external service."""
import argparse,hashlib,json,os,time,traceback
from pathlib import Path
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.inspection import BindingInspectionBackend
from types import SimpleNamespace
from agent.model_client import OpenAIResponsesClient
from runtime.artifacts.views import binding_view
from runtime.unified.redaction import redact
from tulga import TulgaAgent

def canonical(data):return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def sha(data):return hashlib.sha256(canonical(data).encode()).hexdigest()
DATA={'schema':{'id':'string','amount':'decimal','note':'string'},'records':[{'id':f'cust-{i:04d}','amount':f'{i%100}.37','note':f'line-{i:04d}-exact'} for i in range(450)]}

class LocalTransfer:
 def __init__(self,path):self.runtime=None;self.frame=None;self.path=path;self.calls=[]
 def attach_runtime(self,runtime):self.runtime=runtime
 def activate_frame(self,frame):self.frame=frame
 def list_capabilities(self):return [
  {'name':'read_records','description':'Read the authorized source dataset. The exact output is captured in a task binding.','inputs':{}},
  {'name':'write_records_json','description':'Write an entire dataset, supplied as records_json matching the source dataset structure.','inputs':{'records_json':'str'}},
  {'name':'write_records_from_binding','description':'Write the dataset stored in a visible scoped binding by binding ID; the runtime reads its complete exact value without model transcription.','inputs':{'binding':'str'}},
 ]
 def validate(self,name,args):
  specs={x['name']:x['inputs'] for x in self.list_capabilities()}
  if name not in specs or not isinstance(args,dict) or set(args)!=set(specs[name]) or any(not isinstance(v,str) for v in args.values()):raise ValueError('invalid action arguments')
  if name=='write_records_json' and len(args['records_json'])>100000:raise ValueError('dataset too large')
  return dict(args)
 def execute(self,name,args,execution_id):
  self.validate(name,args)
  if name=='read_records':self.calls.append({'action':name});return {'status':'completed','value':DATA}
  if name=='write_records_from_binding':
   b=self.runtime.retrieve_binding(self.frame,args['binding'])
   if b.resolution!='resolved' or b.validity!='valid':raise ValueError('binding unavailable')
   value=b.value
   if isinstance(value,dict) and value.get('status')=='completed':value=value.get('value')
  else:value=json.loads(args['records_json'])
  if not isinstance(value,dict) or set(value)!={'schema','records'} or not isinstance(value['records'],list):raise ValueError('expected dataset object')
  self.path.write_text(canonical(value));self.calls.append({'action':name,'sha256':sha(value),'count':len(value['records'])})
  return {'status':'completed','value':{'count':len(value['records']),'sha256':sha(value)}}

class Inspector(BindingInspectionBackend):
 def attach_runtime(self,runtime):self.agent=SimpleNamespace(state=SimpleNamespace(runtime=runtime,active_frame=None))
 def activate_frame(self,frame):self.agent.state.active_frame=frame

class ViewClient:
 def __init__(self,client,condition):self.client=client;self.condition=condition;self.agent=None;self.prompts=[]
 def complete(self,text):
  p=json.loads(text);r=self.agent._controller.runtime;frame=self.agent._controller.active_frame or 'task'
  for i,b in enumerate(p['bindings']):
   if b.get('name')!='Result of read_records':continue
   value=r.retrieve_binding(frame,b['id']).value
   if self.condition=='full_history':p['bindings'][i]=binding_view({'id':b['id'],'name':b['name'],'type':b['type'],'value':value},'full')
   else:p['bindings'][i]=binding_view({'id':b['id'],'name':b['name'],'type':b['type'],'value':value},'schema')
  if self.condition!='full_history':
   for h in p.get('history',[]):
    if h.get('action')=='read_records':h['result']={'notice':'Exact source is available in a scoped binding; value omitted.'}
  else:
   for h in p.get('history',[]):
    if h.get('action')=='read_records' and isinstance(h.get('result'),dict):
     bid=h['result'].get('id')
     if bid:
      b=r.retrieve_binding(frame,bid);h['result']=binding_view({'id':b.id,'name':b.name,'type':b.data_type,'value':b.value},'full')
  if self.condition=='reference_contract':p['instruction']+=' Prefer passing the source binding ID to write_records_from_binding when available; do not transcribe the dataset.'
  self.prompts.append(redact(p));return self.client.complete(json.dumps(p,ensure_ascii=False))

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--condition',required=True,choices=['full_history','compact_optional','reference_contract']);ap.add_argument('--output',required=True);a=ap.parse_args();p=Path(a.output)
 if p.exists():raise ValueError('refusing to overwrite')
 p.parent.mkdir(parents=True,exist_ok=True);start=time.monotonic();tmp=p.parent/(p.stem+'-data');tmp.mkdir(exist_ok=False);backend=LocalTransfer(tmp/'destination.json');agent=None;wrapper=None
 record={'condition':a.condition,'source_rows':len(DATA['records']),'source_bytes':len(canonical(DATA).encode()),'source_sha256':sha(DATA),'model':'gpt-6.2-sol','effort':'medium','budget':6,'note':'Synthetic local transfer; not official benchmark or external service'}
 try:
  client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium');wrapper=ViewClient(client,a.condition)
  agent=TulgaAgent(wrapper,CombinedBackend(backend,Inspector()),artifact_root=tmp/'artifacts');wrapper.agent=agent
  agent.submit('Read the complete authorized dataset and write an exact unchanged copy to the destination. Preserve every row and field.',execution_mode='reactive',task_id='task',budget=6)
  record['advance']=agent.advance(max_steps=15);record['status']=agent.inspect('task');record['evidence']=agent.evidence('task')
  record['destination_exact']=backend.path.exists() and json.loads(backend.path.read_text())==DATA;record['action_calls']=backend.calls
  snapshot=tmp/'snapshot.json';agent._controller.save(snapshot);new_backend=LocalTransfer(tmp/'restored-destination.json');restored=TulgaAgent.resume(snapshot,client,CombinedBackend(new_backend,Inspector()));record['snapshot_restored']=restored.inspect('task')['status']==record['status']['status']
 except Exception as e:record['error_type']=type(e).__name__;record['error']=redact(str(e));record['traceback']=redact(traceback.format_exc())
 if agent:record['runtime_snapshot']=agent._controller.runtime.snapshot()
 if wrapper:record['actual_prompts']=wrapper.prompts
 record['elapsed_seconds']=time.monotonic()-start;p.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(p,0o600);print(a.condition,'exact',record.get('destination_exact'),'status',record.get('status',{}).get('status'),'error',record.get('error_type'),flush=True)
if __name__=='__main__':main()
