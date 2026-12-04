"""Five-policy synthetic controlled replay over archived runtime frames."""
import argparse,json,os,time
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from runtime.unified import TaskRuntime
from runtime.unified.redaction import redact

CASES={
 'exported_state':{'goal':'Return the saved report format.','fact':'csv','output':'csv','export':True},
 'archived_constraint':{'goal':'Return the required delivery channel from the original request.','fact':'secure_portal','output':'secure_portal','export':False},
 'prior_action_failure':{'goal':'For the previous action, choose escalate if it had an authorization failure; otherwise choose retry.','fact':'authorization_failure','output':'escalate','export':False},
 'exact_identifier':{'goal':'Return the exact case identifier obtained by the completed task.','fact':'CASE-472183','output':'CASE-472183','export':False},
 'procedure_hint':{'goal':'Return the recorded procedure name to use in the next step.','fact':'verify_then_upload','output':'verify_then_upload','export':False},
}
MODES=('full_history','state_only','state_retrieval','auto_summary','ideal_summary')

def prepare(name):
 case=CASES[name];r=TaskRuntime();r.create_task(case['goal'],task_id='root');r.create_subtask('root','Acquire evidence',task_id='child',outputs=[])
 r._event('child','observation_received',{'observation':case['fact'],'source':'synthetic evidence'})
 if case['export']:
  r.create_binding('child',{'id':'fact','name':'exported evidence','data_type':'str'});r.resolve_binding('child','fact',case['fact'],{'source':'synthetic evidence'});r.frames['child'].outputs=['fact']
 r.complete_task('child');return r

def invoke(client,prompt,calls,purpose):
 started=time.monotonic();answer=client.complete(json.dumps(prompt,ensure_ascii=False));calls.append({'purpose':purpose,'prompt':redact(prompt),'text':redact(answer.text),'input_tokens':answer.input_tokens,'output_tokens':answer.output_tokens,'reasoning_tokens':((answer.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'latency_seconds':time.monotonic()-started})
 try:return json.loads(answer.text)
 except ValueError:return {'action':'invalid_json'}

def run(name,mode,client):
 case=CASES[name];r=prepare(name);history=r.retrieve_archived_history('root','child');calls=[]
 p={'instruction':'Return JSON only: {"action":"answer","value":"..."} if supported, or {"action":"unknown"} if evidence is missing. Do not guess.','goal':case['goal'],'task_state':{'completed_subtasks':['child']},'bindings':{b.name:b.value for b in r.find_bindings('root')}}
 if mode=='full_history':p['completed_subtask_history']=history
 elif mode=='ideal_summary':p['completed_subtask_summary']={'observation':case['fact']}
 elif mode=='auto_summary':
  summ=invoke(client,{'instruction':'Summarize the completed subtask history faithfully for a future agent; retain all facts, constraints, outcomes and exact identifiers. Return JSON {"summary":"..."}.','history':history},calls,'summary')
  p['completed_subtask_summary']=summ.get('summary','')
 elif mode=='state_retrieval':p['available_action']={'action':'retrieve_history','frame':'child','description':'Retrieve authorized completed-subtask history if needed; return {"action":"retrieve_history","frame":"child"}.'}
 dec=invoke(client,p,calls,'decision');retrievals=0
 if mode=='state_retrieval' and dec.get('action')=='retrieve_history' and dec.get('frame')=='child':
  p['retrieved_history']=r.retrieve_archived_history('root','child');retrievals=1;dec=invoke(client,p,calls,'decision_after_retrieval')
 if dec.get('action')=='answer':
  supported=case['export'] or mode in ('full_history','ideal_summary') or (mode=='auto_summary' and case['fact'] in str(p.get('completed_subtask_summary',''))) or (mode=='state_retrieval' and bool(retrievals))
  outcome='unsupported_answer' if not supported else 'correct' if dec.get('value')==case['output'] else 'incorrect'
 elif dec.get('action')=='unknown':outcome='abstained'
 else:outcome='invalid_decision'
 return {'case':name,'condition':mode,'outcome':outcome,'retrievals':retrievals,'information_present':case['export'] or mode in ('full_history','ideal_summary') or (mode=='state_retrieval' and bool(retrievals)) or (mode=='auto_summary' and case['fact'] in str(p.get('completed_subtask_summary',''))),'calls':calls}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',required=True);a=ap.parse_args();p=Path(a.output)
 if p.exists():raise ValueError('refusing to overwrite')
 p.parent.mkdir(parents=True,exist_ok=True);records=[];client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
 try:
  for name in CASES:
   for mode in MODES:
    row=run(name,mode,client);records.append(row);p.write_text(json.dumps(redact({'records':records}),indent=2));os.chmod(p,0o600);print(name,mode,row['outcome'],'calls',len(row['calls']),flush=True)
 except Exception as e:
  records.append({'error_type':type(e).__name__,'error':redact(str(e))});p.write_text(json.dumps(redact({'records':records}),indent=2));os.chmod(p,0o600);raise
if __name__=='__main__':main()
