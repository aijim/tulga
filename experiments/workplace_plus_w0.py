"""Conventional history agent on the same workplace backends and evaluator."""
import argparse,json,os,subprocess,time,traceback,uuid
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from experiments.inference_recording import snapshot_request
from adapters.workplace.agent import Capability
from adapters.workplace.decision_client import DecisionClient
from adapters.workplace.browser_backend import BrowserBackend,CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.replies import RocketChatReplies
from adapters.workplace.visual_documents import VisualDocumentBackend

def main():
 p=argparse.ArgumentParser();p.add_argument('--container',required=True);p.add_argument('--output',required=True);p.add_argument('--contract',required=True);p.add_argument('--max-steps',type=int,default=25);a=p.parse_args()
 root=Path(a.output);root.mkdir(parents=True,exist_ok=True)
 if any(root.iterdir()):raise ValueError('refusing to overwrite')
 instruction=subprocess.check_output(['docker','exec',a.container,'cat','/instruction/task.md'],text=True);contract=json.loads(Path(a.contract).read_text())
 model='gpt-6.2-sol';client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),model,os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
 policy=('Use the available workplace capabilities to complete the instruction. Do not access evaluator files. RocketChat and ownCloud username and password are both theagentcompany. Coworker replies can take time; use browser_wait and inspect the results. When finished provide a final response.')
 record={'architecture':'W0plus','model':model,'reasoning_effort':'medium','instruction':instruction,'contract':contract,'started':time.time(),'calls':[],'history':[{'role':'user','content':instruction}],'actions':[],'errors':[]};browser=None;norm=None;vision=None;budget_used=[0]
 def charge():
  if budget_used[0]>=a.max_steps:raise ValueError('execution budget exhausted')
  budget_used[0]+=1
 def save():
  record['vision_calls']=vision.calls if vision else [];record['budget_used']=budget_used[0];record['elapsed_seconds']=time.time()-record['started'];record['normalizations']=norm.normalizations if norm else [];(root/'trace.json').write_text(json.dumps(record,indent=2,ensure_ascii=False,default=str));os.chmod(root/'trace.json',0o600)
 try:
  browser=BrowserBackend();service=DockerWorkspaceBackend(a.container);vision=VisualDocumentBackend(a.container,root/'artifacts',client,charge);backend=CombinedBackend(service,browser,RocketChatReplies(service),vision);caps=backend.list_capabilities();tools=[Capability(c) for c in caps];norm=DecisionClient(client,[c['name'] for c in caps]);validators={t.name:t.params for t in tools};deadline=time.monotonic()+180
  for i in range(a.max_steps):
   if budget_used[0]>=a.max_steps:record['outcome']={'status':'blocked','reason':'execution budget exhausted'};break
   charge()
   prompt={'instruction':'Follow the user task and policy. Choose one available tool or respond. Return JSON {"kind":"tool","name":"...","arguments":{...}} or {"kind":"respond","text":"..."}. Do not invent observations.','policy':policy,'native_actions':[t.openai_schema for t in tools],'history':record['history']}
   request_text,recorded_prompt=snapshot_request(prompt);reply=norm.complete(request_text);record['calls'].append({'kind':'decision','prompt':recorded_prompt,'output':reply.text,'usage':{'prompt_tokens':reply.input_tokens,'completion_tokens':reply.output_tokens},'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'latency':reply.latency_seconds})
   try:
    text=reply.text.strip()
    if text.startswith('```'):text=text.split('\n',1)[1].rsplit('```',1)[0]
    decision=json.loads(text);record['history'].append({'role':'assistant','decision':decision});kind=decision.get('kind')
    if kind=='respond' and isinstance(decision.get('text'),str):
     required=contract.get('required_actions',[]);missing=[]
     for spec in required:
      matching=[x for x in record['actions'] if x['name']==spec['action'] and x['result'].get('status')=='completed' and all(x['arguments'].get(k)==v for k,v in spec['arguments'].items()) and all(isinstance(x['result'].get('value'),dict) and k in x['result']['value'] and type(x['result']['value'][k]) is type(v) and x['result']['value'][k]==v for k,v in spec.get('result_fields',{}).items())]
      if not matching:missing.append(spec['action'])
     record['outcome']={'status':'blocked' if missing else 'completed','missing_requirements':missing,'text':decision['text']};break
    if kind!='tool' or decision.get('name') not in validators:raise ValueError('invalid action decision')
    name=decision['name'];arguments=validators[name].model_validate(decision.get('arguments'),strict=True).model_dump(exclude_unset=True);arguments=backend.validate(name,arguments);eid='w0_'+uuid.uuid4().hex
    try:result=backend.execute(name,arguments,eid)
    except Exception as exc:result={'status':'failed','error':f'{type(exc).__name__}: {exc}'}
    if result.get('status')=='waiting':
     pending={'action':name,'arguments':arguments,'continuation':result.get('continuation',{})}
     while result.get('status')=='waiting' and time.monotonic()<deadline:
      time.sleep(3);result=backend.poll_pending(eid,pending)
    record['actions'].append({'id':eid,'name':name,'arguments':arguments,'result':result});record['history'].append({'role':'tool','id':eid,'name':name,'result':result});save()
    if result.get('status')=='waiting':record['outcome']={'status':'waiting','execution_id':eid};break
   except Exception as exc:record['errors'].append(f'{type(exc).__name__}: {exc}');record['outcome']={'status':'blocked','reason':'invalid decision or execution'};break
  else:record['outcome']={'status':'blocked','reason':'execution budget exhausted'}
 except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}';record['exception']=traceback.format_exc()
 finally:
  save()
  if browser:browser.close()
 dest='/tmp/ochs4_w0_trajectory.json';result='/tmp/ochs4_w0_evaluation.json';subprocess.run(['docker','cp',str(root/'trace.json'),a.container+':'+dest],check=True)
 env=dict(os.environ);env['LITELLM_API_KEY']=env['OPENAI_API_KEY']
 cmd=['docker','exec','-e','LITELLM_API_KEY','-e','LITELLM_BASE_URL=https://api.openai.com/v1','-e','LITELLM_MODEL=openai/gpt-4.1-mini','-e','DECRYPTION_KEY=theagentcompany is all you need',a.container,'python_default','/utils/eval.py','--trajectory_path',dest,'--result_path',result]
 try:
  r=subprocess.run(cmd,env=env,text=True,capture_output=True,timeout=180);(root/'evaluator.log').write_text(r.stdout+r.stderr);(root/'evaluator.exit').write_text(str(r.returncode)+'\n')
  if r.returncode==0:subprocess.run(['docker','cp',a.container+':'+result,str(root/'evaluation.json')],check=True)
 except Exception as exc:(root/'evaluator.error').write_text(f'{type(exc).__name__}: {exc}\n')
if __name__=='__main__':main()
