"""Bounded live skill-planning and interpretation with simulated messaging."""
import json,os,uuid
from pathlib import Path
from agent.model_client import OpenAICompatibleClient,OpenAIResponsesClient
from runtime.unified import TaskRuntime
from runtime.unified.skills import SkillExecutor,SkillPlanner
from runtime.unified.events import Event
from workflows.meeting_feedback import SimulatedMessenger,registry

def main():
 out=Path(os.environ.get('SKILL_LIVE_OUTPUT','results/skill_live_'+uuid.uuid4().hex[:8]));out.mkdir(parents=True,exist_ok=False);m=SimulatedMessenger();r=TaskRuntime(registry(m));model=os.environ.get('SKILL_MODEL','gpt-4.1-mini');effort=os.environ.get('SKILL_REASONING');client=OpenAIResponsesClient(os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),model,os.environ['OPENAI_API_KEY'],reasoning_effort=effort);p=SkillPlanner(client);e=SkillExecutor(r,p);errors=[]
 tasks=[('meeting',f'Ask Mary for a list of attendees, collect feedback and a 1-5 score from each attendee by 2026-12-10T00:00:00+00:00, and generate a spreadsheet at {out.resolve()}/report.xlsx. Leave missing responses blank.'),('expenses','Ask John for a list of travel expense numbers and sum them.')]
 for name,instruction in tasks:
  try:e.submit(instruction,name)
  except Exception as exc:errors.append({'task':name,'error':f'{type(exc).__name__}: {exc}'})
 try:
  e.run_until_idle();sent=set()
  for _ in range(3):
   new=[(k,v) for k,v in m.messages.items() if k not in sent and v['recipient'] in ('John','Mary','Alice')]
   if not new:break
   for k,v in reversed(new):
    sent.add(k);text={'John':'My expenses were 4 and 6.','Mary':'Alice and Bob attended.','Alice':'It was useful, 4 out of 5.'}[v['recipient']]
    e.events.receive(Event('event:'+k,'message_received','2026-12-01T00:00:00+00:00','simulation',{'text':text},sender=v['recipient'],correlation_id=k))
   e.run_until_idle()
  r.save(out/'waiting_snapshot.json');r=TaskRuntime.load(out/'waiting_snapshot.json',registry(m));e=SkillExecutor(r,p);e.run_until_idle(now='2026-12-10T00:00:00+00:00');r.save(out/'final_snapshot.json')
 except Exception as exc:errors.append({'phase':'execution','error':f'{type(exc).__name__}: {exc}'})
 result={'model':model,'reasoning_effort':effort,'errors':errors,'skill_errors':e.state['errors'],'messages':m.messages,'tasks':{k:v.status for k,v in r.frames.items()},'plans':e.state['plans'],'trace':e.state['traces']};(out/'trace.json').write_text(json.dumps(result,indent=2,ensure_ascii=False,default=str));print(json.dumps({k:v for k,v in result.items() if k!='trace'},indent=2,default=str))
if __name__=='__main__':main()
