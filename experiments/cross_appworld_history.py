"""Conventional history-only comparison with AppWorld's same documented APIs."""
import argparse,json,os,time,traceback,uuid
from pathlib import Path
from appworld import AppWorld
from adapters.appworld.backend import AppWorldBackend
from agent.model_client import OpenAIResponsesClient
from experiments.inference_recording import snapshot_request
from runtime.unified.reactive import POLICY
from runtime.unified.redaction import redact

def main():
 p=argparse.ArgumentParser();p.add_argument('--task',required=True);p.add_argument('--output',required=True);a=p.parse_args();path=Path(a.output)
 if path.exists():raise ValueError('refusing to overwrite a run')
 path.parent.mkdir(parents=True,exist_ok=True);start=time.monotonic();calls=[];actions=[];history=[]
 rec={'benchmark':'appworld','benchmark_commit':'42b5bcf3cd334fee33f0c37c02070a9f5807add5','data_version':'0.2.0','tulga_commit':'c840ef5','task':a.task,'dataset':'dev','condition':'B1','model':'gpt-6.2-sol','reasoning_effort':'medium','inference_budget':8,'max_interactions':30,'host_intervention':'environment provisioning only'}
 try:
  with AppWorld(task_id=a.task,experiment_name='tulga-cross-B1-'+a.task,max_interactions=30) as world:
   backend=AppWorldBackend(world);rec['capability_count']=len(backend.docs);client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120)
   for index in range(8):
    prompt={'instruction':POLICY,'goal':world.task.instruction,'constraints':['Use only documented APIs for this task. Do not access evaluator or ground truth.'],'available_actions':backend.list_capabilities(),'history':history}
    request_text,recorded_prompt=snapshot_request(prompt,default=None);reply=client.complete(request_text);trace={'prompt':recorded_prompt,'output':reply.text,'usage':{'input_tokens':reply.input_tokens,'output_tokens':reply.output_tokens,'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens')},'latency_seconds':reply.latency_seconds};calls.append(trace)
    try:
     text=reply.text.strip()
     if text.startswith('```'):text=text.split('\n',1)[1].rsplit('```',1)[0]
     d=json.loads(text);history.append({'role':'assistant','decision':d})
     if d.get('kind')=='respond' and isinstance(d.get('text'),str):rec['runtime_status']='completed';break
     if d.get('kind')!='tool' or not isinstance(d.get('arguments'),dict):raise ValueError('invalid decision')
     result=backend.execute(d.get('name'),d['arguments'],'history_'+uuid.uuid4().hex);actions.append({'name':d['name'],'arguments':d['arguments'],'result':result});history.append({'role':'tool','result':result})
    except Exception as e:trace['error']=f'{type(e).__name__}: {e}';history.append({'role':'tool','error':trace['error']})
   else:rec['runtime_status']='blocked'
   rec['world_interactions']=world.num_interactions;rec['world_completed']=world.task_completed();rec['official_evaluation']=world.evaluate().to_dict()
 except Exception as e:rec.update(error=f'{type(e).__name__}: {e}',traceback=traceback.format_exc())
 rec.update(calls=calls,actions=actions,elapsed_seconds=time.monotonic()-start);path.write_text(json.dumps(redact(rec),indent=2,ensure_ascii=False,default=str));os.chmod(path,0o600)
 print('B1 task',a.task,'runtime',rec.get('runtime_status'),'official',rec.get('official_evaluation',{}).get('success'),'error',bool(rec.get('error')),flush=True)
if __name__=='__main__':main()
