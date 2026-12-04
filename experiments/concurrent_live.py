"""Bounded live two-task smoke run; simulated send tool, no external messages."""
import json,os
from pathlib import Path
from agent.model_client import OpenAICompatibleClient
from runtime.unified import StatefulAgent,Action,ActionRegistry,LLMPlanner
from runtime.unified.events import Event

def main():
 key=os.environ['OPENAI_API_KEY'];reg=ActionRegistry();sent=[]
 def send(recipient,text):
  msg={'message_id':f'msg-{len(sent)+1}','recipient':recipient,'text':text};sent.append(msg);return msg
 reg.register(Action('send_message',send,{'recipient':'str','text':'str'},'dict',kind='external',reply_event_type='message_received',description='Send a simulated request; returns message_id. Set intention_binding to the unresolved local information binding; the runtime subscribes for the reply.'))
 reg.register(Action('sum_expenses',lambda expenses:sum(expenses),{'expenses':'list'},'number',description='Compute the sum of numeric expenses.'))
 def factory():return LLMPlanner(OpenAICompatibleClient(os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-4.1-mini',key))
 agent=StatefulAgent(factory,reg);result={'errors':[],'submitted':[]}
 for instruction in ['Ask Mary for the meeting attendees and collect their feedback.','Ask John for travel expenses and calculate the total.']:
  try:result['submitted'].append(agent.submit_task(instruction,budget=12))
  except Exception as exc:result['errors'].append(f'{type(exc).__name__}: {exc}')
 agent.run_until_idle(max_steps=16)
 for m in list(reversed(sent)):
  text='Expenses: 4 and 6' if m['recipient']=='John' else 'Alice attended and said the meeting was useful.'
  agent.receive_event(Event('reply-'+m['message_id'],'message_received','2026-12-03T00:00:00+00:00','simulation',{'text':text},sender=m['recipient'],correlation_id=m['message_id']))
 agent.run_until_idle(max_steps=16)
 out=Path('results/concurrent_stabilization');out.mkdir(parents=True,exist_ok=True);agent.save(out/'snapshot.json');result.update({'messages':sent,'inspection':agent.inspect()});(out/'trace.json').write_text(json.dumps(result,indent=2,ensure_ascii=False,default=str));print(json.dumps({'messages':sent,'errors':result['errors'],'tasks':{k:v.status for k,v in agent.runtime.frames.items()},'failures':agent.manager.state['failures']},indent=2))
if __name__=='__main__':main()
