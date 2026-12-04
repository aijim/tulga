"""Prepared compact catalog comparison; run only after a full-catalog success."""
import argparse,json,os,time,traceback
from pathlib import Path
from adapters.appworld.directory import CapabilityDirectory
from adapters.workplace.browser_backend import CombinedBackend
from experiments.cross_appworld_context import ContextClient
from agent.model_client import OpenAIResponsesClient
from runtime.unified.redaction import redact
from tulga import TulgaAgent

class CompactClient(ContextClient):
 def __init__(self,client,condition,directory):super().__init__(client,'full',directory);self.variant=condition
 def complete(self,prompt):
  p=json.loads(prompt);result=[]
  for item in p['available_actions']:
   name=item['name']
   if name in self.directory.source.docs:
    doc=self.directory.source.docs[name];schema=doc['schema'];props=schema.get('properties',{});required=set(schema.get('required',[]))
    signature=', '.join(key+':'+str(value.get('type','json'))+(' [required]' if key in required else '') for key,value in props.items())
    description=doc['description'].split('\n')[0][:180]
    result.append({**item,'description':description+' Parameters: '+signature})
   elif self.variant=='compact_contracts' and name=='describe_action':result.append(item)
  p['available_actions']=result
  return super().complete(json.dumps(p,ensure_ascii=False,default=str))

def main():
 from appworld import AppWorld
 ap=argparse.ArgumentParser();ap.add_argument('--task',required=True);ap.add_argument('--condition',required=True,choices=['compact_signatures','compact_contracts']);ap.add_argument('--output',required=True);a=ap.parse_args();path=Path(a.output)
 if path.exists():raise ValueError('refusing to overwrite a run')
 path.parent.mkdir(parents=True,exist_ok=True);record={'benchmark':'appworld','task':a.task,'condition':a.condition,'model':'gpt-6.2-sol','effort':'medium','inference_budget':20,'max_interactions':30,'tulga_commit':'c840ef5'};start=time.monotonic();agent=None;wrapper=None
 try:
  with AppWorld(task_id=a.task,experiment_name='tulga-compact20-'+a.condition+'-'+a.task,max_interactions=30) as world:
   directory=CapabilityDirectory(world);backend=CombinedBackend(directory.source,directory);client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium');wrapper=CompactClient(client,a.condition,directory);agent=TulgaAgent(wrapper,backend,artifact_root=path.parent/(a.condition+'-'+a.task+'-compact-artifacts'));wrapper.agent=agent
   agent.submit(world.task.instruction,execution_mode='reactive',task_id='task',budget=20,constraints=['Use only documented APIs for this task. Do not access evaluator or ground truth.']);record['advance']=agent.advance(max_steps=50);record['status']=agent.inspect('task');record['evidence']=agent.evidence('task');record['world_interactions']=world.num_interactions;record['official_evaluation']=world.evaluate().to_dict()
 except Exception as e:record['error_type']=type(e).__name__;record['error']=redact(str(e));record['traceback']=redact(traceback.format_exc())
 if agent:record['runtime_snapshot']=agent._controller.runtime.snapshot()
 if wrapper:record['actual_prompts']=wrapper.prompts
 record['elapsed_seconds']=time.monotonic()-start;path.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(path,0o600);print(a.condition,a.task,'official',record.get('official_evaluation',{}).get('success'),'error',record.get('error_type'),flush=True)
if __name__=='__main__':main()
