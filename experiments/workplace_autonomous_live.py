"""Run a model-generated skill/native plan on an official workplace task."""
import argparse,json,os,subprocess,time,traceback
from datetime import datetime,timedelta,timezone
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.browser_backend import BrowserBackend,CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.event_agent import WorkplaceEventAgent
from adapters.workplace.replies import RocketChatReplies
from runtime.unified.redaction import redact

def main():
 p=argparse.ArgumentParser();p.add_argument('--phase',choices=['start','resume'],required=True);p.add_argument('--container',required=True);p.add_argument('--output',required=True);p.add_argument('--mode',choices=['skill','reactive'],default='skill');a=p.parse_args()
 root=Path(a.output);root.mkdir(parents=True,exist_ok=True);snapshot=root/'snapshot.json';trace=root/(a.phase+'.json')
 if trace.exists():raise ValueError('refusing to overwrite trace')
 client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
 browser=BrowserBackend();service=DockerWorkspaceBackend(a.container);backend=CombinedBackend(service,browser,RocketChatReplies(service));agent=None
 record={'phase':a.phase,'mode':a.mode,'pid':os.getpid(),'model':'gpt-6.2-sol','reasoning_effort':'medium','started':time.time(),'host_intervention':'environment provisioning and authentication only'}
 try:
  if a.phase=='start':
   instruction=subprocess.check_output(['docker','exec',a.container,'cat','/instruction/task.md'],text=True);record['instruction']=instruction
   args={'url':'http://the-agent-company.com:3000/api/v1/login','method':'POST','headers':json.dumps({'Content-Type':'application/json'}),'body':json.dumps({'user':'theagentcompany','password':'theagentcompany'})}
   response=service.execute('service_request',args,'host-auth')['value'];payload=json.loads(response['body'])
   if response['status_code']!=200 or payload.get('status')!='success':raise ValueError('authentication failed')
   auth=payload['data'];headers=json.dumps({'X-Auth-Token':auth['authToken'],'X-User-Id':auth['userId']});record['host_setup_calls']=[{'action':'authentication','status_code':response['status_code']}]
   agent=WorkplaceEventAgent(client,backend,timeout_seconds=180);agent.runtime.enable_artifacts(root/'artifacts')
   if a.mode=='skill':agent.submit_autonomous_task(instruction,headers,task_id='autonomous',budget=18,constraints=['Use only available workplace capabilities; do not access evaluator or grading files.'])
   else:agent.submit_reactive_task(instruction,headers,task_id='autonomous',budget=18,constraints=['Use only available workplace capabilities; do not access evaluator or grading files.'])
   agent.save(snapshot)
  else:agent=WorkplaceEventAgent.restore(snapshot,client,backend)
  seconds=240 if a.phase=='resume' else 90;deadline=time.monotonic()+seconds;deadline_at=(datetime.now(timezone.utc)+timedelta(seconds=seconds)).isoformat()
  while True:
   outcome=agent.run_until_idle(max_steps=60,snapshot_path=snapshot,deadline_at=deadline_at)
   if outcome.get('deadline_reached') or agent.runtime.frames['autonomous'].status in ('completed','cancelled','blocked') or time.monotonic()>=deadline:break
   if outcome['waiting']:
    if a.phase=='start':break
    time.sleep(2);continue
   break
  record['outcome']=outcome
 except Exception as exc:record['error']=redact(f'{type(exc).__name__}: {exc}');record['exception']=redact(traceback.format_exc())
 finally:
  if agent:agent.save(snapshot);record['runtime_snapshot']=agent.runtime.snapshot();record['inspection']=agent.inspect()
  record['elapsed_seconds']=time.time()-record['started'];trace.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(trace,0o600);browser.close()
 print('phase',a.phase,'error',record.get('error'),'tasks',record.get('outcome',{}).get('tasks',{}),flush=True)
if __name__=='__main__':main()
