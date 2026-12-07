"""Frozen public-agent or conventional-history AppWorld evaluation harness."""
import argparse,json,os,socket,time,uuid
from pathlib import Path
from appworld import AppWorld
from adapters.appworld.backend import AppWorldBackend
from adapters.appworld.completion import finalize_appworld_submission
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import OpenAIResponsesClient,IncompleteModelResponse
from experiments.controlled_recording import BudgetExceeded,BudgetLedger,InferenceRecorder,_atomic_json
from runtime.unified.reactive import POLICY
from runtime.unified.redaction import redact
from tulga import TulgaAgent

class BudgetStop(BaseException):pass
class IncompleteDecision(BaseException):pass
APPWORLD_CONSTRAINTS=[
 'Use only documented APIs for this task. Do not access evaluator or ground truth.',
 'Before your final response, call supervisor__complete_task; provide an answer only if the task asks for one.',
]
class Client(OpenAIResponsesClient):
 def __init__(self,recorder,*args,cache_catalog=False,max_output_tokens=2048,**kwargs):
  super().__init__(*args,**kwargs);self.recorder=recorder;self.cache_catalog=cache_catalog;self.max_output_tokens=max_output_tokens
  original=self._client.responses.create
  def bounded(**body):
   body['max_output_tokens']=self.max_output_tokens;body['service_tier']='default'
   if self.cache_catalog:
    from experiments.appworld_catalog_cache import split_catalog_prompt
    body['input']=split_catalog_prompt(body['input'])
    body['prompt_cache_options']={'mode':'explicit'}
   return original(**body)
  self._client.responses.create=bounded
 def complete(self,prompt):
  return self._complete_recorded(prompt,None)
 def complete_tools(self,prompt,tools):
  return self._complete_recorded(prompt,tools)
 def _complete_recorded(self,prompt,tools):
  request={'model':self.model,'reasoning_effort':self.reasoning_effort,'prompt':prompt,'max_output_tokens':self.max_output_tokens,'service_tier':'default'}
  if tools is not None:request['tools']=tools
  if len(json.dumps(request,ensure_ascii=False).encode())>1000000:raise BudgetStop('prompt_size_limit')
  try:record,started=self.recorder.start(self.model,'agent_decision',request,self.max_output_tokens,self.reasoning_effort)
  except BudgetExceeded as exc:raise BudgetStop('reservation_limit') from exc
  try:reply=super().complete(prompt) if tools is None else super().complete_tools(prompt,tools)
  except IncompleteModelResponse as exc:
   raw=exc.raw or {};usage=raw.get('usage') or {}
   if raw.get('service_tier')=='default' and all(type(usage.get(k)) is int and usage[k]>=0 for k in ('input_tokens','output_tokens')) and usage['output_tokens']<=self.max_output_tokens:
    self.recorder.finish(record,started,{'text':'','usage':usage,'provider_response':raw})
   else:self.recorder.finish(record,started,error=exc)
   raise IncompleteDecision('incomplete_model_response') from exc
  except Exception as exc:self.recorder.finish(record,started,error=exc);raise BudgetStop('provider_error') from exc
  usage=(reply.raw or {}).get('usage') or {}
  if (reply.raw or {}).get('service_tier') != 'default' or any(type(usage.get(k)) is not int or usage[k] < 0 for k in ('input_tokens','output_tokens')) or usage['output_tokens'] > self.max_output_tokens:
   self.recorder.finish(record,started,error=ValueError('missing or invalid provider usage or tier'))
   raise BudgetStop('usage_or_tier_error')
  try:self.recorder.finish(record,started,{'text':reply.text,'usage':usage,'provider_response':reply.raw})
  except BudgetExceeded as exc:raise BudgetStop('usage_or_tier_error') from exc
  return reply

def main():
 p=argparse.ArgumentParser();p.add_argument('--task',required=True);p.add_argument('--condition',choices=['R','H'],required=True);p.add_argument('--output-dir',required=True);p.add_argument('--ledger',required=True);p.add_argument('--batch-budget',type=float);p.add_argument('--run-budget',type=float);p.add_argument('--model',default='gpt-6.2-sol');p.add_argument('--decision-budget',type=int,default=30);p.add_argument('--max-output-tokens',type=int,default=2048);p.add_argument('--experiment-prefix',default='tulga-baseline');p.add_argument('--cache-catalog',action='store_true');p.add_argument('--compact-references',action='store_true');p.add_argument('--interface',choices=['json','native'],default='json')
 p.add_argument('--collection-primitives',action='store_true');a=p.parse_args()
 if a.decision_budget<1:raise ValueError('decision budget must be positive')
 if not 1<=a.max_output_tokens<=16384:raise ValueError('invalid output token cap')
 if a.interface=='native' and (a.condition!='R' or a.cache_catalog):raise ValueError('native interface is currently supported for reactive runs without catalog splitting')
 if a.compact_references and a.condition!='R':raise ValueError('compact references currently require the reactive agent')
 if a.collection_primitives and a.condition!='R':raise ValueError('collection primitives require the reactive agent')
 root=Path(a.output_dir);root.mkdir(mode=0o700,parents=True,exist_ok=True);path=root/(a.task+'_'+a.condition+'.json');snapshot=root/(a.task+'_'+a.condition+'.snapshot.json');inf=root/(a.task+'_'+a.condition+'_inferences.json')
 if path.exists() or snapshot.exists() or inf.exists():raise ValueError('refusing to overwrite evidence')
 ledger=BudgetLedger(a.ledger,a.batch_budget,a.run_budget,'appworld:'+a.task+':'+a.condition);rec=InferenceRecorder(inf,ledger,a.task,a.condition)
 record={'benchmark':'appworld','task':a.task,'condition':a.condition,'runtime_commit':os.getenv('TULGA_RUNTIME_COMMIT','unrecorded'),'benchmark_commit':'42b5bcf3cd334fee33f0c37c02070a9f5807add5','data_version':'0.2.0','model':a.model,'reasoning_effort':'medium','budget':a.decision_budget,'world_limit':60,'max_output_tokens':a.max_output_tokens,'cache_catalog':a.cache_catalog,'interface':a.interface,'compact_references':a.compact_references,'collection_primitives':a.collection_primitives,'official_evaluation':None};agent=None;client=None;start=time.monotonic();history=[];actions=[]
 try:
  with AppWorld(task_id=a.task,experiment_name=a.experiment_prefix+'-'+a.condition+'-'+a.task,max_interactions=60) as world:
   backend=AppWorldBackend(world);record['capability_count']=len(backend.docs)
   client=Client(rec,'https://api.openai.com/v1',a.model,os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120,cache_catalog=a.cache_catalog,max_output_tokens=a.max_output_tokens)
   if a.condition=='R':
    agent=TulgaAgent(client,CombinedBackend(backend),artifact_root=root/(a.task+'-artifacts'),inference_record_dir=root/(a.task+'-journal'),reactive_output_mapper=backend.map_reactive_output,reactive_interface=a.interface,enable_collection_primitives=a.collection_primitives)
    agent.submit(world.task.instruction,execution_mode='reactive',task_id='task',budget=a.decision_budget,constraints=APPWORLD_CONSTRAINTS,compact_references=a.compact_references)
    for _ in range(a.decision_budget):
     try:agent.advance(max_steps=1,snapshot=snapshot)
     except IncompleteDecision:
      record['incomplete_model_response']=True
      break
     if finalize_appworld_submission(agent,backend,'task'):
      record['termination_reason']='appworld_submission'
      agent.save(snapshot)
      break
     status=agent.inspect('task')['status']
     if status in ('completed','blocked','cancelled'):break
    inspected=agent.inspect('task')
    if inspected['status']=='active' and inspected['remaining_calls']==0:
     # One extra scheduler tick records budget exhaustion without an inference.
     agent.advance(max_steps=1,snapshot=snapshot)
    record['status']=agent.inspect('task')['status']
   else:
    # Read the same registry metadata and expose the same exact-arithmetic
    # function as the reactive runtime; execution and history remain independent.
    from runtime.data_processing.arithmetic import calculate_exact
    probe=TulgaAgent(client,CombinedBackend(backend))
    catalog=[{'name':x.name,'inputs':x.inputs,'description':x.description,'execution_type':x.execution_type} for x in probe._controller.runtime.registry.actions.values()]
    record['status']='blocked'
    for index in range(a.decision_budget):
     prompt={'instruction':POLICY,'goal':world.task.instruction,'constraints':APPWORLD_CONSTRAINTS,'available_actions':catalog,'history':history}
     try:reply=client.complete(json.dumps(prompt,ensure_ascii=False,default=str))
     except IncompleteDecision:
      record['incomplete_model_response']=True
      break
     raw=reply.text.strip()
     try:
      if raw.startswith('```'):raw=raw.split('\n',1)[1].rsplit('```',1)[0]
      decision=json.loads(raw);history.append({'role':'assistant','decision':decision})
      if decision.get('kind')=='respond' and isinstance(decision.get('text'),str):
       backend.require_task_completion();record['status']='completed';_atomic_json(snapshot,redact({'history':history,'actions':actions}));break
      if decision.get('kind')!='tool' or not isinstance(decision.get('arguments'),dict):raise ValueError('invalid decision')
      name=decision.get('name');args=decision['arguments']
      if name=='calculate_exact':
       if set(args)!={'spec_json'}:raise ValueError('invalid exact arithmetic arguments')
       result=calculate_exact(**args)
      else:
       result=backend.execute(name,args,'history_'+uuid.uuid4().hex)
       if result.get('status')=='failed':raise RuntimeError(str(result.get('error','action failed')))
      actions.append({'name':name,'arguments':args,'result':result});history.append({'role':'tool','result':result})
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
