"""Model-backed integration smoke test; uses paid API calls and simulated tools."""
import argparse,json,os,tempfile,traceback
from pathlib import Path
from agent.model_client import OpenAICompatibleClient
from runtime.unified.planner import LLMPlanner
from runtime.unified.agent import HybridAgent
from runtime.unified import TaskRuntime,Action,ActionRegistry
from workflows.neural_meeting import NeuralMeetingFeedback
from workflows.meeting_feedback import SimulatedMessenger

def main():
 p=argparse.ArgumentParser();p.add_argument('--model',default='gpt-4.1-mini');p.add_argument('--output',type=Path,default=Path('results/hybrid_model_smoke'));a=p.parse_args();key=os.environ.get('OPENAI_API_KEY')
 if not key:raise RuntimeError('OPENAI_API_KEY required')
 client=OpenAICompatibleClient(os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),a.model,key,temperature=0);planner=LLMPlanner(client);result={'model':a.model,'scenarios':{}}
 a.output.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory() as tmp:
  m=SimulatedMessenger();w=NeuralMeetingFeedback.create(m,'2027-02-10T00:00:00+00:00',Path(tmp)/'report.xlsx',planner);now='2027-02-01T00:00:00+00:00';w.advance(now)
  try:
   s=w.observe_natural({'id':'mary-1','sender':'Mary','text':'John and Alice attended, Bob joined halfway, and David was invited but could not make it.'},now);attendees=w._attendees();w.advance(now)
   f=w.observe_natural({'id':'john-1','sender':'John','text':'I would give it four out of five. The presentation was useful, but the Q&A was too short.'},now)
   result['scenarios']['natural_meeting']={'attendee_status':s,'attendees':attendees,'attendees_correct':set(attendees or [])=={'John','Alice','Bob'},'feedback_status':f,'feedback_binding':w.runtime.retrieve_binding('meeting',w._response_id(w._frame_for('John'))).value}
  except Exception as exc:result['scenarios']['natural_meeting']={'error':f'{type(exc).__name__}: {exc}'}
  reg=ActionRegistry();reg.register(Action('sum_expenses',lambda expenses:sum(expenses),{'expenses':'list'},'number',description='Compute the sum of numeric expenses'))
  r=TaskRuntime(reg);r.create_task('Calculate the total of the expense figures once the user sends them.',task_id='expense')
  agent=HybridAgent(r,planner,'expense',budget=15)
  try:
   created=agent.plan_task();result['scenarios']['expense_task_plan']={'created':created,'plan':agent.state['plan']}
   if created:
    steps=[];delivered=False
    for _ in range(14):
     agent.schedule();active=[fid for fid in agent.state['task_frames'].values() if r.frames[fid].status=='active']
     if not active:
      waiting=[fid for fid in agent.state['task_frames'].values() if r.frames[fid].status=='waiting']
      if waiting and not delivered:
       fid=waiting[0];event={'id':'expenses-event',**r.frames[fid].wait,'text':'The expenses are 4 and 6.'};r.resume_task(fid,event);delivered=True;steps.append({'host':'delivered observation','frame':fid});continue
      break
     fid=active[0]
     try:decision_result=agent.select_action(fid);steps.append({'frame':fid,'result':decision_result})
     except Exception as exc:
      steps.append({'frame':fid,'error':f'{type(exc).__name__}: {exc}'})
      if agent.state['remaining']>0:continue
      break
     if isinstance(decision_result,dict) and 'clarification' in decision_result and delivered:break
     if isinstance(decision_result,dict) and 'clarification' in decision_result and not delivered:
      r.suspend_task(fid,{'kind':'expense_reply'});r.resume_task(fid,{'id':'expenses-event','kind':'expense_reply','text':'The expenses are 4 and 6.'});delivered=True;steps.append({'host':'delivered observation','frame':fid})
    finished=agent.complete_root_if_ready()
    result['scenarios']['expense_task_plan'].update({'steps':steps,'completed':finished,'final_bindings':[b.as_dict() for b in r.find_bindings('expense')]})
  except Exception as exc:result['scenarios']['expense_task_plan']={'error':f'{type(exc).__name__}: {exc}'}
 (a.output/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str));(a.output/'traces.json').write_text(json.dumps(planner.traces,ensure_ascii=False,indent=2,default=str));print(json.dumps(result,ensure_ascii=False,indent=2,default=str))
if __name__=='__main__':main()
