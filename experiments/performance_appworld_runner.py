"""Frozen public-agent or conventional-history AppWorld evaluation harness."""
import argparse,json,os,socket,time,uuid
from pathlib import Path
from appworld import AppWorld
from adapters.appworld.backend import AppWorldBackend
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import OpenAIResponsesClient
from experiments.controlled_recording import BudgetExceeded,BudgetLedger,InferenceRecorder,_atomic_json
from runtime.unified.reactive import POLICY
from runtime.unified.redaction import redact
from tulga import TulgaAgent

class BudgetStop(BaseException):pass
APPWORLD_CONSTRAINTS=[
 'Use only documented APIs for this task. Do not access evaluator or ground truth.',
 'Before your final response, call supervisor__complete_task; provide an answer only if the task asks for one.',
]
class Client(OpenAIResponsesClient):
 def __init__(self,recorder,*args,**kwargs):
  super().__init__(*args,**kwargs);self.recorder=recorder
  original=self._client.responses.create
  def bounded(**body):body['max_output_tokens']=2048;body['service_tier']='default';return original(**body)
  self._client.responses.create=bounded
 def complete(self,prompt):
  request={'model':self.model,'reasoning_effort':self.reasoning_effort,'prompt':prompt,'max_output_tokens':2048,'service_tier':'default'}
  if len(json.dumps(request,ensure_ascii=False).encode())>1000000:raise BudgetStop('prompt_size_limit')
  try:record,started=self.recorder.start(self.model,'agent_decision',request,2048,self.reasoning_effort)
  except BudgetExceeded as exc:raise BudgetStop('reservation_limit') from exc
  try:reply=super().complete(prompt)
  except Exception as exc:self.recorder.finish(record,started,error=exc);raise BudgetStop('provider_error') from exc
  try:self.recorder.finish(record,started,{'text':reply.text,'usage':(reply.raw or {}).get('usage'),'provider_response':reply.raw})
  except BudgetExceeded as exc:raise BudgetStop('usage_or_tier_error') from exc
  return reply

def main():
 p=argparse.ArgumentParser();p.add_argument('--task',required=True);p.add_argument('--condition',choices=['R','H'],required=True);p.add_argument('--output-dir',required=True);p.add_argument('--ledger',required=True);p.add_argument('--batch-budget',type=float,required=True);p.add_argument('--run-budget',type=float,required=True);a=p.parse_args()
 root=Path(a.output_dir);root.mkdir(mode=0o700,parents=True,exist_ok=True);path=root/(a.task+'_'+a.condition+'.json');snapshot=root/(a.task+'_'+a.condition+'.snapshot.json');inf=root/(a.task+'_'+a.condition+'_inferences.json')
 if path.exists() or snapshot.exists() or inf.exists():raise ValueError('refusing to overwrite evidence')
 ledger=BudgetLedger(a.ledger,a.batch_budget,a.run_budget,'appworld:'+a.task+':'+a.condition);rec=InferenceRecorder(inf,ledger,a.task,a.condition)
 record={'benchmark':'appworld','task':a.task,'condition':a.condition,'runtime_commit':'795278a','benchmark_commit':'42b5bcf3cd334fee33f0c37c02070a9f5807add5','data_version':'0.2.0','model':'gpt-6.2-sol','reasoning_effort':'medium','budget':30,'world_limit':60,'official_evaluation':None};agent=None;client=None;start=time.monotonic();history=[];actions=[]
 try:
  with AppWorld(task_id=a.task,experiment_name='tulga-baseline-'+a.condition+'-'+a.task,max_interactions=60) as world:
   backend=AppWorldBackend(world);record['capability_count']=len(backend.docs)
   client=Client(rec,'https://api.openai.com/v1','gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120)
   if a.condition=='R':
    agent=TulgaAgent(client,CombinedBackend(backend),artifact_root=root/(a.task+'-artifacts'),inference_record_dir=root/(a.task+'-journal'),reactive_output_mapper=backend.map_reactive_output)
    agent.submit(world.task.instruction,execution_mode='reactive',task_id='task',budget=30,constraints=APPWORLD_CONSTRAINTS)
    for _ in range(30):
     agent.advance(max_steps=1,snapshot=snapshot);status=agent.inspect('task')['status']
     if status in ('completed','blocked','cancelled'):break
    record['status']=agent.inspect('task')['status']
   else:
    record['status']='blocked'
    for index in range(30):
     prompt={'instruction':POLICY,'goal':world.task.instruction,'constraints':APPWORLD_CONSTRAINTS,'available_actions':backend.list_capabilities(),'history':history}
     reply=client.complete(json.dumps(prompt,ensure_ascii=False,default=str));raw=reply.text.strip()
     try:
      if raw.startswith('```'):raw=raw.split('\n',1)[1].rsplit('```',1)[0]
      decision=json.loads(raw);history.append({'role':'assistant','decision':decision})
      if decision.get('kind')=='respond' and isinstance(decision.get('text'),str):
       backend.require_task_completion();record['status']='completed';_atomic_json(snapshot,redact({'history':history,'actions':actions}));break
      if decision.get('kind')!='tool' or not isinstance(decision.get('arguments'),dict):raise ValueError('invalid decision')
      result=backend.execute(decision.get('name'),decision['arguments'],'history_'+uuid.uuid4().hex);actions.append({'name':decision['name'],'arguments':decision['arguments'],'result':result});history.append({'role':'tool','result':result})
     except Exception as exc:history.append({'role':'tool','error':redact(f'{type(exc).__name__}: {exc}')})
     _atomic_json(snapshot,redact({'history':history,'actions':actions}))
   record.update(world_interactions=world.num_interactions,world_completed=world.task_completed())
   # The official evaluator is invoked with provider credentials removed and
   # Python network sockets blocked; this is not an OS-level sandbox.
   client._client.close();original=socket.socket.connect;key=os.environ.pop('OPENAI_API_KEY',None);blocked=[]
   try:
    def guarded_connect(sock,address):
     if sock.family in (socket.AF_INET,socket.AF_INET6):
      blocked.append(True)
      raise OSError('evaluation network disabled')
     return original(sock,address)
    socket.socket.connect=guarded_connect
    record['official_evaluation']=world.evaluate().to_dict()
    if blocked:
     record['official_evaluation']=None
     raise RuntimeError('official evaluator attempted blocked network access')
   finally:
    socket.socket.connect=original
    if key is not None:os.environ['OPENAI_API_KEY']=key
 except BudgetStop as exc:record.update(status='guard_stopped',reason=str(exc))
 except Exception as exc:record.update(status='error',error_type=type(exc).__name__,error=redact(str(exc)))
 finally:
  if agent is not None:record['runtime_snapshot']=agent._controller.runtime.snapshot();record['evidence']=agent.evidence('task')
  record['elapsed_seconds']=time.monotonic()-start;_atomic_json(path,redact(record));os.chmod(path,0o600)
 print('AppWorld',a.task,a.condition,'status',record.get('status'),'official',(record.get('official_evaluation') or {}).get('success'),flush=True)
 if record.get('status') in ('guard_stopped','error'):raise SystemExit(2)
if __name__=='__main__':main()
