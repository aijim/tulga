"""Separate longer-budget directory experiment; previous runner stays frozen."""
import argparse,json,os,time,traceback
from pathlib import Path
from adapters.appworld.backend import AppWorldBackend
from adapters.appworld.directory import CapabilityDirectory,SelectableDirectory
from adapters.appworld.semantic_directory import SemanticDirectory
from openai import OpenAI
from types import SimpleNamespace
from adapters.workplace.inspection import BindingInspectionBackend

class ScopedInspector(BindingInspectionBackend):
 def attach_runtime(self,runtime):self.agent=SimpleNamespace(state=SimpleNamespace(runtime=runtime,active_frame=None))
 def activate_frame(self,frame):self.agent.state.active_frame=frame
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import OpenAIResponsesClient
from runtime.unified.redaction import redact
from tulga import TulgaAgent

class ContextClient:
 def __init__(self,client,condition,directory=None):self.client=client;self.condition=condition;self.directory=directory;self.agent=None;self.prompts=[]
 def complete(self,prompt):
  p=json.loads(prompt)
  if self.condition=='selected':
   p['available_actions']=[a for a in p['available_actions'] if '__' not in a['name'] or a['name'].split('__',1)[0] in self.directory.selected]
  if self.condition!='directory_bounded':
   r=self.agent._controller.runtime;frame=self.agent._controller.active_frame or 'task'
   def expand(v):
    if isinstance(v,list):return [expand(x) for x in v]
    if not isinstance(v,dict):return v
    if v.get('complete') is False and isinstance(v.get('id'),str):
     try:
      if v['id'].startswith('observation:') or v['id'].startswith('result:'):value=r.retrieve_observation(v['id'])
      else:value=r.retrieve_binding(frame,v['id']).value
      return {**v,'view':'full','complete':True,'value':value}
     except (KeyError,ValueError,PermissionError):pass
    return {k:expand(x) for k,x in v.items()}
   p['bindings']=expand(p['bindings']);p['history']=expand(p['history'])
  actual=json.dumps(p,ensure_ascii=False,default=str);self.prompts.append(redact(p))
  return self.client.complete(actual)

class CachedContextClient(ContextClient):
 def complete(self,prompt):
  data=json.loads(prompt);data['discovered_contracts']=self.directory.discovered
  return super().complete(json.dumps(data,ensure_ascii=False,default=str))

def main():
 from appworld import AppWorld
 ap=argparse.ArgumentParser();ap.add_argument('--task',required=True);ap.add_argument('--condition',required=True,choices=['semantic_batch_cache']);ap.add_argument('--output',required=True);a=ap.parse_args();path=Path(a.output)
 if path.exists():raise ValueError('refusing to overwrite a run')
 path.parent.mkdir(parents=True,exist_ok=True);start=time.monotonic();agent=None;wrapper=None
 record={'benchmark':'appworld','task':a.task,'condition':a.condition,'model':'gpt-6.2-sol','effort':'medium','inference_budget':20,'max_interactions':30,'tulga_commit':'c840ef5','benchmark_commit':'42b5bcf3cd334fee33f0c37c02070a9f5807add5'}
 try:
  with AppWorld(task_id=a.task,experiment_name='tulga-semantic-full20-'+a.condition+'-'+a.task,max_interactions=30) as world:
   directory=SemanticDirectory(world,OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),max_retries=0))
   components=[directory]
   # Full-value context condition: no inspection capability is registered.
   backend=CombinedBackend(*components)
   client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
   wrapper=CachedContextClient(client,'full',directory);agent=TulgaAgent(wrapper,backend,artifact_root=path.parent/(a.condition+'-'+a.task+'-context-artifacts'));wrapper.agent=agent
   agent.submit(world.task.instruction,execution_mode='reactive',task_id='task',budget=20,constraints=['Use only documented APIs for this task. Do not access evaluator or ground truth.'])
   record['advance']=agent.advance(max_steps=50);record['status']=agent.inspect('task');record['outputs']=agent.outputs('task',include_intermediate=True);record['evidence']=agent.evidence('task');record['world_interactions']=world.num_interactions;record['official_evaluation']=world.evaluate().to_dict()
 except Exception as exc:record.update(error=f'{type(exc).__name__}: {exc}',traceback=traceback.format_exc())
 if agent is not None:record['runtime_snapshot']=agent._controller.runtime.snapshot()
 if wrapper is not None:record['actual_prompts']=wrapper.prompts
 if 'directory' in locals() and directory is not None:record['embedding_calls']=directory.embedding_calls;record['discovered_contracts']=list(directory.discovered)
 record['elapsed_seconds']=time.monotonic()-start;path.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(path,0o600)
 print(a.condition,a.task,'official',record.get('official_evaluation',{}).get('success'),'error',bool(record.get('error')),flush=True)
if __name__=='__main__':main()
