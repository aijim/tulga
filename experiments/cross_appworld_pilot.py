"""Predeclared AppWorld dev smoke with official world execution and evaluator."""
import argparse,json,os,time,traceback
from pathlib import Path
from appworld import AppWorld
from adapters.appworld.backend import AppWorldBackend
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import OpenAIResponsesClient
from runtime.unified.redaction import redact
from tulga import TulgaAgent


def main():
 p=argparse.ArgumentParser();p.add_argument('--task',required=True);p.add_argument('--condition',required=True,choices=['T1','T2']);p.add_argument('--output',required=True);a=p.parse_args();path=Path(a.output)
 if path.exists():raise ValueError('refusing to overwrite a run')
 path.parent.mkdir(parents=True,exist_ok=True);start=time.monotonic()
 record={'benchmark':'appworld','benchmark_commit':'42b5bcf3cd334fee33f0c37c02070a9f5807add5','data_version':'0.2.0','tulga_commit':'c840ef5','task':a.task,'dataset':'dev','condition':a.condition,'model':'gpt-6.2-sol','reasoning_effort':'medium','inference_budget':8,'max_interactions':30,'host_intervention':'environment provisioning only'}
 agent=None
 try:
  with AppWorld(task_id=a.task,experiment_name='tulga-cross-'+a.condition+'-'+a.task,max_interactions=30) as world:
   backend=AppWorldBackend(world);record['capability_count']=len(backend.docs)
   client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120)
   agent=TulgaAgent(client,CombinedBackend(backend),artifact_root=path.parent/(a.condition+'-'+a.task+'-artifacts'))
   root=agent.submit(world.task.instruction,execution_mode='reactive' if a.condition=='T1' else 'autonomous',task_id='task',budget=8,constraints=['Use only documented APIs for this task. Do not access evaluator or ground truth.'])
   record['advance']=agent.advance(max_steps=50);record['status']=agent.inspect(root);record['outputs']=agent.outputs(root,include_intermediate=True);record['evidence']=agent.evidence(root);record['runtime_snapshot']=agent._controller.runtime.snapshot();record['world_interactions']=world.num_interactions;record['world_completed']=world.task_completed();record['official_evaluation']=world.evaluate().to_dict()
 except Exception as e:
  record.update(error=f'{type(e).__name__}: {e}',traceback=traceback.format_exc())
  if agent is not None:record['runtime_snapshot']=agent._controller.runtime.snapshot()
 record['elapsed_seconds']=time.monotonic()-start;path.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(path,0o600)
 print(a.condition,'task',a.task,'runtime',record.get('status',{}).get('status'),'official',record.get('official_evaluation',{}).get('success'),'error',bool(record.get('error')),flush=True)
if __name__=='__main__':main()
