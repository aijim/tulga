"""Official task through the existing LLM planner and workplace event scheduler."""
import argparse,json,os,subprocess,time,traceback
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.event_agent import WorkplaceEventAgent
from adapters.workplace.browser_backend import BrowserBackend,CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.replies import RocketChatReplies
from runtime.unified.redaction import redact

def main():
 p=argparse.ArgumentParser();p.add_argument('--phase',choices=['start','resume'],required=True);p.add_argument('--container',required=True);p.add_argument('--output',required=True);p.add_argument('--budget',type=int,default=45);a=p.parse_args()
 root=Path(a.output);root.mkdir(parents=True,exist_ok=True);snapshot=root/'snapshot.json';trace=root/(a.phase+'.json')
 if trace.exists():raise ValueError('refusing to overwrite trace')
 client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
 browser=BrowserBackend();service=DockerWorkspaceBackend(a.container);backend=CombinedBackend(service,browser,RocketChatReplies(service));agent=None;record={'phase':a.phase,'pid':os.getpid(),'model':'gpt-6.2-sol','reasoning_effort':'medium','started':time.time()}
 try:
  if a.phase=='start':
   instruction=subprocess.check_output(['docker','exec',a.container,'cat','/instruction/task.md'],text=True)
   auth={'environment':a.container,'tenant':'theagentcompany','account':'theagentcompany','principal':'theagentcompany','permissions':['workspace.read'],'source':'workspace'}
   observed={name:auth for name in ('read_pdf','read_pdf_page','inspect_workbook','read_file','list_files')}
   agent=WorkplaceEventAgent(client,backend,timeout_seconds=120,observation_authorizations=observed);agent.runtime.enable_artifacts(root/'artifacts');record['instruction']=instruction
   constraints=['Use available workplace capabilities. Do not access evaluator or grading files. RocketChat and ownCloud username and password are both theagentcompany. Asynchronous actions require a future reply binding; independent tasks may proceed while another waits. Investigate available sources before requesting clarification when evidence may resolve uncertainty.']
   record['decision_budget']=a.budget;agent.submit_task(instruction,constraints,task_id='workplace',budget=a.budget);agent.save(snapshot)
  else:agent=WorkplaceEventAgent.restore(snapshot,client,backend)
  deadline=time.monotonic()+(180 if a.phase=='resume' else 60)
  while True:
   outcome=agent.run_until_idle(max_steps=45,snapshot_path=snapshot)
   if agent.runtime.frames['workplace'].status in ('completed','cancelled') or time.monotonic()>=deadline:break
   if outcome['waiting']:
    if a.phase=='start':break
    time.sleep(3);continue
   if outcome['scheduler']['steps']==0:break
  record['outcome']=outcome
 except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}';record['exception']=traceback.format_exc()
 finally:
  if agent:
   agent.save(snapshot);record['runtime_snapshot']=agent.runtime.snapshot();record['inspection']=agent.inspect()
  record['elapsed_seconds']=time.time()-record['started'];trace.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(trace,0o600);browser.close()
 print('phase',a.phase,'outcome',record.get('outcome',{}).get('tasks',{}),'waiting',record.get('outcome',{}).get('waiting'),'error',redact(record.get('error')),flush=True)
if __name__=='__main__':main()
