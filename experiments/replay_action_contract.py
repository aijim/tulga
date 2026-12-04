"""Reconstruct failed states; original failed prompts were not persisted."""
import json,os
from pathlib import Path
from agent.model_client import OpenAICompatibleClient
from runtime.unified import TaskRuntime,Action,ActionRegistry,LLMPlanner
from runtime.unified.agent import HybridAgent

def main():
 reg=ActionRegistry();reg.register(Action('send_message',lambda recipient,text:{'message_id':'simulated'}, {'recipient':'str','text':'str'},'dict',kind='external',description='Send a message, returning a message_id; a reply arrives later.',reply_event_type='message_received'));reg.register(Action('sum_expenses',lambda expenses:sum(expenses),{'expenses':'list'},'number'))
 r=TaskRuntime.load('results/concurrent_live/snapshot.json',reg);output=[]
 for root in [k for k in r.agent_state if k!='__event_manager__']:
  p=LLMPlanner(OpenAICompatibleClient(os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-4.1-mini',os.environ['OPENAI_API_KEY']))
  a=HybridAgent(r,p,root);frame=next(iter(a.state['task_frames'].values()));record={'root':root,'frame':frame,'scope':'reconstructed context, not original prompt replay'}
  record['attempts']=[]
  for attempt in range(3):
   try:
    decision=p.select_action(a.context(frame,'action_selection'));entry={'decision':decision.model_dump(mode='json',exclude_none=True)}
    try:entry['result']=a.execute_decision(frame,decision)
    except Exception as exc:
     entry['error']=f'{type(exc).__name__}: {exc}';r._event(frame,'validation_error',{'code':'INVALID_DECISION','message':entry['error'],'guidance':'Use bind_result_as OR output_binding, never both. A message result and the future reply are different.'})
    record['attempts'].append(entry)
    if 'error' not in entry:break
   except Exception as exc:
    record['attempts'].append({'error':f'{type(exc).__name__}: {exc}'});r._event(frame,'validation_error',{'message':str(exc)})
  record['traces']=p.traces;output.append(record)
 path=Path('results/action_contract_repair.json');path.write_text(json.dumps(output,indent=2,ensure_ascii=False,default=str));print(json.dumps([{k:v for k,v in x.items() if k!='traces'} for x in output],indent=2,default=str))
if __name__=='__main__':main()
