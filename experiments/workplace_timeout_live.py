"""Live model with a controlled in-process delayed source; not a real-service test."""
import json,os,time
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.agent import WorkplaceAgent
class Backend:
 def __init__(self):self.actions=[]
 def list_capabilities(self):return [{'name':'request_reply','description':'Request an answer from a person; may wait','inputs':{'recipient':'str','question':'str'}},{'name':'read_notes','description':'Read available project notes','inputs':{'topic':'str'}}]
 def validate(self,name,args):
  spec=next((x for x in self.list_capabilities() if x['name']==name),None)
  if not spec or set(args)!=set(spec['inputs']) or any(not isinstance(x,str) for x in args.values()):raise ValueError('invalid arguments')
  return args
 def execute(self,name,args,eid):
  self.validate(name,args);self.actions.append({'id':eid,'name':name,'arguments':args})
  if name=='request_reply':return {'status':'waiting'}
  return {'status':'completed','value':{'status':'on track','source':'project notes'}}
 def poll_pending(self,eid,pending):return {'status':'waiting'}
root=Path('results/workplace_state_audit/timeout_live');root.mkdir(exist_ok=True,parents=True)
if (root/'trace.json').exists():raise ValueError('refusing overwrite')
client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium');backend=Backend()
a=WorkplaceAgent(client,backend,'Ask Alice for the project status. If no reply arrives, consult the project notes and report the status.',completion_contract={'required_actions':[]},wait_timeout_seconds=0);a.step_budget=8;start=time.time();outcomes=[]
try:
 outcomes.append(a.run_until_idle(snapshot_path=root/'snapshot.json'))
 if outcomes[-1]['status']=='waiting':outcomes.append(a.run_until_idle(snapshot_path=root/'snapshot.json'))
except Exception as e:outcomes.append({'status':'error','error':f'{type(e).__name__}: {e}'})
record={'environment':'controlled in-process delayed source','model':'gpt-6.2-sol','reasoning_effort':'medium','outcomes':outcomes,'actions':backend.actions,'calls':a.agent.calls,'events':a.events,'elapsed':time.time()-start};(root/'trace.json').write_text(json.dumps(record,indent=2,ensure_ascii=False));os.chmod(root/'trace.json',0o600);print('outcomes',[x['status'] for x in outcomes],'actions',[x['name'] for x in backend.actions])
