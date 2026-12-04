"""Synthetic large-object retrieval diagnostic using existing scoped inspection."""
import argparse,hashlib,json,os,time,traceback
from pathlib import Path
from types import SimpleNamespace
from adapters.workplace.inspection import BindingInspectionBackend
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import OpenAIResponsesClient
from runtime.artifacts.views import binding_view
from runtime.unified.redaction import redact
from tulga import TulgaAgent

ROWS=[{'record_id':'ID-'+hashlib.sha256(str(i).encode()).hexdigest()[:12],'status':('open','pending','closed')[i%3],'description':'entry '+str(i)+'; retained source information'} for i in range(450)]
TARGET=ROWS[347]
DATA={'records':ROWS,'description':'Authorized synthetic service records'}
class Inspector(BindingInspectionBackend):
 def __init__(self,mode):super().__init__();self.mode=mode
 def attach_runtime(self,runtime):self.agent=SimpleNamespace(state=SimpleNamespace(runtime=runtime,active_frame=None))
 def activate_frame(self,frame):self.agent.state.active_frame=frame
 def list_capabilities(self):
  items=super().list_capabilities()
  if self.mode=='bounded_inspect':items[0]['description']='Inspect scoped binding with describe, schema, preview, field, rows, search, or full; options is a JSON object. Field and rows take path and bounded offset/limit.'
  return items
 def validate(self,name,args):
  checked=super().validate(name,args)
  if self.mode=='bounded_inspect' and checked['operation'] in ('filter','aggregate'):raise ValueError('query operations unavailable')
  return checked
class EmptyBackend:
 def list_capabilities(self):return []
class ViewClient:
 def __init__(self,client,mode):self.client=client;self.mode=mode;self.agent=None;self.prompts=[]
 def complete(self,prompt):
  p=json.loads(prompt)
  if self.mode=='full':
   r=self.agent._controller.runtime
   for i,b in enumerate(p['bindings']):
    if b.get('id')=='task:records':
     b0=r.retrieve_binding('task',b['id']);p['bindings'][i]=binding_view({'id':b0.id,'name':b0.name,'type':b0.data_type,'value':b0.value},'full')
  if self.mode in ('bounded_inspect','bounded_query'):p['instruction']+=' Partial binding views omit data; use available inspection operations if needed.'
  self.prompts.append(redact(p));return self.client.complete(json.dumps(p,ensure_ascii=False))
def contains_target(value):
 if isinstance(value,dict):return (value.get('record_id')==TARGET['record_id'] and value.get('status')==TARGET['status']) or any(contains_target(v) for v in value.values())
 if isinstance(value,list):return any(contains_target(v) for v in value)
 return False

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--condition',choices=['full','bounded_none','bounded_inspect','bounded_query'],required=True);ap.add_argument('--output',required=True);a=ap.parse_args();p=Path(a.output)
 if p.exists():raise ValueError('refusing to overwrite')
 p.parent.mkdir(parents=True,exist_ok=True);tmp=p.parent/(p.stem+'-artifacts');started=time.monotonic();agent=None;wrapper=None
 record={'condition':a.condition,'scope':'synthetic large-object model diagnostic; not an official benchmark','source_rows':len(ROWS),'source_bytes':len(json.dumps(DATA).encode()),'model':'gpt-6.2-sol','effort':'medium','budget':6}
 try:
  client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium');wrapper=ViewClient(client,a.condition);backend=EmptyBackend() if a.condition=='bounded_none' else Inspector(a.condition);agent=TulgaAgent(wrapper,CombinedBackend(backend),artifact_root=tmp,artifact_threshold=512);wrapper.agent=agent
  agent.submit('From the records, report the exact record_id and status for '+TARGET['record_id']+'. Do not guess.',execution_mode='reactive',task_id='task',budget=6,inputs={'records':DATA});record['advance']=agent.advance(max_steps=15);record['status']=agent.inspect('task');record['outputs']=agent.outputs('task');record['inspection_log']=agent._controller.runtime.agent_state.get('__inspection_log__',[])
  answer=' '.join(str(b.get('value','')) for b in record['outputs']);record['answer_exact']=TARGET['record_id'] in answer and TARGET['status'] in answer;record['target_information_visible']=any(contains_target(x) for x in wrapper.prompts)
 except Exception as e:record.update(error_type=type(e).__name__,error=redact(str(e)),traceback=redact(traceback.format_exc()))
 if agent:record['runtime_snapshot']=agent._controller.runtime.snapshot()
 if wrapper:record['actual_prompts']=wrapper.prompts
 record['elapsed_seconds']=time.monotonic()-started;p.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(p,0o600);print(a.condition,'correct',record.get('answer_exact'),'visible',record.get('target_information_visible'),'status',record.get('status',{}).get('status'),'error',record.get('error_type'),flush=True)
if __name__=='__main__':main()
