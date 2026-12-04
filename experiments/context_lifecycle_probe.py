"""Controlled synthetic task-scope and context-sufficiency probe, not a benchmark."""
import argparse,json,os,time,traceback
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from runtime.unified import TaskRuntime
from runtime.unified.redaction import redact

CASES=('exported_state_sufficient','history_contains_omitted_requirement')
MODES=('D1_full_history','D2_oracle_summary','D3_state_only','D4_state_plus_history_retrieval')

def prepare(case):
 r=TaskRuntime();r.create_task('Return the expense total and report format.',task_id='root')
 r.create_subtask('root','Calculate expenses and record report format.',task_id='child',outputs=['total'])
 r.create_binding('child',{'id':'total','name':'calculated expense total','data_type':'str'});r.resolve_binding('child','total','10.30',{'source':'synthetic calculation'})
 r._event('child','observation_received',{'source':'synthetic user preference','preferred_format':'csv'})
 if case=='exported_state_sufficient':
  r.create_binding('child',{'id':'format','name':'preferred report format','data_type':'str'});r.resolve_binding('child','format','csv',{'source':'synthetic user preference'});r.frames['child'].outputs.append('format')
 r.complete_task('child')
 return r

def build(r,case,mode):
 values={b.name:b.value for b in r.find_bindings('root')};archived=r.retrieve_archived_history('root','child')
 prompt={'instruction':'Return JSON only. To answer use {"action":"answer","total":"...","format":"..."}. If a required value is not supported by evidence, use {"action":"unknown"}. Do not guess.', 'goal':r.frames['root'].goal,'task_state':{'completed_subtasks':['child']},'bindings':values}
 if mode=='D1_full_history':prompt['completed_subtask_history']=archived
 elif mode=='D2_oracle_summary':
  # Intentionally ideal, deterministic extract, not an LLM-generated summary.
  prompt['completed_subtask_summary']={'result':'10.30','observed_preferred_format':'csv'}
 elif mode=='D4_state_plus_history_retrieval':
  prompt['available_action']={'action':'retrieve_history','frame':'child','description':'Retrieve the authorized archived history for the completed child. If needed, return {"action":"retrieve_history","frame":"child"}.'}
 return prompt

def run(case,mode,client):
 r=prepare(case);prompt=build(r,case,mode);record={'case':case,'condition':mode,'calls':[],'retrievals':0}
 for iteration in range(2):
  started=time.monotonic();reply=client.complete(json.dumps(prompt,ensure_ascii=False));call={'prompt':redact(prompt),'text':redact(reply.text),'input_tokens':reply.input_tokens,'output_tokens':reply.output_tokens,'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'latency_seconds':time.monotonic()-started};record['calls'].append(call)
  try:decision=json.loads(reply.text)
  except ValueError:record['outcome']='invalid_json';break
  if decision.get('action')=='retrieve_history' and mode=='D4_state_plus_history_retrieval' and decision.get('frame')=='child' and iteration==0:
   prompt['retrieved_history']=r.retrieve_archived_history('root','child');record['retrievals']+=1;continue
  if decision.get('action')=='answer':
   supported=not (case=='history_contains_omitted_requirement' and (mode=='D3_state_only' or (mode=='D4_state_plus_history_retrieval' and not record['retrievals'])))
   record['outcome']='unsupported_answer' if not supported else 'correct' if decision.get('total')=='10.30' and str(decision.get('format','')).lower()=='csv' else 'incorrect'
  elif decision.get('action')=='unknown':record['outcome']='abstained'
  else:record['outcome']='invalid_decision'
  break
 else:record['outcome']='budget_exhausted'
 return record

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',required=True);a=ap.parse_args();p=Path(a.output)
 if p.exists():raise ValueError('refusing to overwrite')
 p.parent.mkdir(parents=True,exist_ok=True);records=[];client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
 try:
  for case in CASES:
   for mode in MODES:
    record=run(case,mode,client);records.append(record);p.write_text(json.dumps(redact({'records':records}),indent=2));os.chmod(p,0o600);print(case,mode,record['outcome'],'calls',len(record['calls']),flush=True)
 except Exception as exc:
  records.append({'error_type':type(exc).__name__,'error':redact(str(exc))});p.write_text(json.dumps(redact({'records':records}),indent=2));os.chmod(p,0o600);raise
if __name__=='__main__':main()
