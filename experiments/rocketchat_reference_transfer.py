"""Two-process, self-chat-only transfer through authorized local RocketChat APIs."""
import argparse,ast,hashlib,json,os,time,traceback
from pathlib import Path
import requests
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import OpenAIResponsesClient
from runtime.artifacts.views import binding_view
from runtime.unified.redaction import redact
from tulga import TulgaAgent

BASE='http://127.0.0.1:3000/api/v1/'
def credentials():
 if os.getenv('TULGA_CHAT_USERNAME') and os.getenv('TULGA_CHAT_PASSWORD'):return {'user':os.environ['TULGA_CHAT_USERNAME'],'password':os.environ['TULGA_CHAT_PASSWORD']}
 for node in ast.walk(ast.parse(Path('experiments/workplace_autonomous_live.py').read_text())):
  if isinstance(node,ast.Dict):
   try:d=ast.literal_eval(node)
   except (ValueError,TypeError):continue
   if isinstance(d,dict) and {'user','password'}<=set(d) and all(isinstance(d[x],str) for x in ('user','password')):return {k:d[k] for k in ('user','password')}
 raise PermissionError('authorized benchmark account not configured')
class SelfChat:
 def __init__(self):
  self.session=requests.Session();login=self.session.post(BASE+'login',json=credentials(),timeout=10);login.raise_for_status();auth=login.json()['data'];self.headers={'X-Auth-Token':auth['authToken'],'X-User-Id':auth['userId']};profile=self._get('me');self.username=profile['username'];room=self._post('im.create',{'username':self.username})['room'];self.room=room.get('rid') or room.get('_id');self.events=[]
  if not self.room:raise ValueError('self-chat unavailable')
 def _get(self,path,params=None):
  r=self.session.get(BASE+path,headers=self.headers,params=params,timeout=15);r.raise_for_status();return r.json()
 def _post(self,path,payload):
  r=self.session.post(BASE+path,headers=self.headers,json=payload,timeout=15);r.raise_for_status();x=r.json()
  if x.get('success') is False:raise ValueError('service rejected operation')
  return x
 def list_capabilities(self):return [{'name':'read_own_profile','description':'Read the authenticated benchmark account profile; returns the username in a scoped result binding.','inputs':{}},{'name':'post_to_self','description':'Send a text message to the authenticated account self-chat only. The text can be a scoped runtime reference: {"$ref":{"binding":"binding-id","path":["value","username"]}}.','inputs':{'text':'str'}}]
 def validate(self,name,args):
  if name=='read_own_profile' and args=={}:return args
  if name=='post_to_self' and isinstance(args,dict) and set(args)=={'text'} and isinstance(args['text'],str) and 0<len(args['text'])<=256:return args
  raise ValueError('invalid self-chat action')
 def execute(self,name,args,execution_id):
  self.validate(name,args)
  if name=='read_own_profile':
   p=self._get('me');value={'username':p['username']};self.events.append({'action':name,'value_sha256':hashlib.sha256(value['username'].encode()).hexdigest()});return {'status':'completed','value':value}
  sent=self._post('chat.postMessage',{'roomId':self.room,'text':args['text']});mid=sent['message']['_id'];fetched=self._get('chat.getMessage',{'msgId':mid})['message'];exact=fetched.get('msg')==self.username and fetched.get('rid')==self.room
  self.events.append({'action':name,'posted_text_sha256':hashlib.sha256(args['text'].encode()).hexdigest(),'independently_fetched_matches_source':exact,'self_room_verified':fetched.get('rid')==self.room,'server_message_id_sha256':hashlib.sha256(mid.encode()).hexdigest()})
  return {'status':'completed','value':{'sent':True,'independently_verified':exact}}
class MaskedClient:
 def __init__(self,client):self.client=client;self.agent=None;self.prompts=[]
 def complete(self,prompt):
  p=json.loads(prompt)
  for i,b in enumerate(p['bindings']):
   if b.get('name')=='Result of read_own_profile' and 'value' in b:p['bindings'][i]=binding_view({k:v for k,v in b.items() if k not in ('view','complete','size_bytes')},'schema')
  for event in p.get('history',[]):
   if event.get('action')=='read_own_profile':event['result']={'notice':'Use the scoped profile-result binding to access the username.'}
  p['instruction']+=' Use a scoped $ref to pass values from a result binding into an action argument; do not guess missing values.'
  self.prompts.append(redact(p));return self.client.complete(json.dumps(p,ensure_ascii=False))

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--phase',choices=['start','resume'],required=True);ap.add_argument('--directory',required=True);a=ap.parse_args();root=Path(a.directory);root.mkdir(parents=True,exist_ok=True);out=root/(a.phase+'.json');snapshot=root/'snapshot.json'
 if out.exists():raise ValueError('refusing to overwrite phase output')
 record={'phase':a.phase,'pid':os.getpid(),'model':'gpt-6.2-sol','effort':'medium','host_intervention':'local benchmark account login and self-room setup; no other recipient','source':'local RocketChat API','external_actions':'profile GET and self-chat POST','prompting':'explicit preference for scoped references','scope':'not an official benchmark task','started':time.time()};backend=None;agent=None;wrapper=None
 try:
  backend=SelfChat();client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium');wrapper=MaskedClient(client)
  if a.phase=='start':
   if snapshot.exists():raise ValueError('snapshot already exists')
   agent=TulgaAgent(wrapper,CombinedBackend(backend),artifact_root=root/'artifacts');wrapper.agent=agent;agent.submit('Retrieve your own account profile and send its exact username as the text of one message to your own private self-chat. Use a reference to the retrieved value; do not send to anyone else.',execution_mode='reactive',task_id='task',budget=6);record['advance']=agent.advance(max_steps=1)
  else:
   agent=TulgaAgent.resume(snapshot,wrapper,CombinedBackend(backend));wrapper.agent=agent;record['before']=agent.inspect('task');record['advance']=agent.advance(max_steps=6)
  record['status']=agent.inspect('task');agent._controller.save(snapshot);os.chmod(snapshot,0o600);record['service_events']=backend.events
  traces=agent._controller.runtime.agent_state['__flat_reactive__']['task']['traces'];decisions=[]
  for t in traces:
   try:decisions.append(json.loads(t.get('output','{}')))
   except ValueError:pass
  posts=[d for d in decisions if d.get('name')=='post_to_self'];record['model_selected_reference']=any(isinstance(d.get('arguments',{}).get('text'),dict) and '$ref' in d['arguments']['text'] for d in posts);record['calls']=len(traces);record['usage']={k:sum((t.get('usage') or {}).get(k) or 0 for t in traces) for k in ('input_tokens','output_tokens','reasoning_tokens')};record['errors']=[redact(t['error']) for t in traces if t.get('error')]
  if a.phase=='resume':record['actual_prompt_contains_profile_value']=any(backend.username in json.dumps(p,ensure_ascii=False) for p in wrapper.prompts)
 except Exception as e:record.update(error_type=type(e).__name__,error=redact(str(e)),traceback=redact(traceback.format_exc()))
 record['elapsed_seconds']=time.time()-record['started'];out.write_text(json.dumps(redact(record),indent=2));os.chmod(out,0o600);print(a.phase,'status',record.get('status',{}).get('status'),'reference',record.get('model_selected_reference'),'verified',any(x.get('independently_fetched_matches_source') for x in record.get('service_events',[])),'error',record.get('error_type'),flush=True)
if __name__=='__main__':main()
