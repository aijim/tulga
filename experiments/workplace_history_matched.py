"""History-based workplace baseline using the same service capabilities."""
import argparse,json,os,subprocess,time,traceback,uuid
from pathlib import Path
from urllib.parse import urlencode
from agent.model_client import OpenAIResponsesClient
from experiments.inference_recording import snapshot_request
from adapters.workplace.browser_backend import BrowserBackend,CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.replies import RocketChatReplies
from runtime.unified.redaction import redact

def main():
 p=argparse.ArgumentParser();p.add_argument('--container',required=True);p.add_argument('--output',required=True);p.add_argument('--deadline-seconds',type=float,default=330);a=p.parse_args()
 if not 0<a.deadline_seconds<=86400:raise ValueError('invalid deadline')
 root=Path(a.output);root.mkdir(parents=True,exist_ok=True);path=root/'trace.json'
 if path.exists():raise ValueError('refusing to overwrite trace')
 client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium');browser=BrowserBackend();service=DockerWorkspaceBackend(a.container);replies=RocketChatReplies(service);backend=CombinedBackend(service,browser,replies)
 record={'architecture':'history','model':'gpt-6.2-sol','reasoning_effort':'medium','started':time.time(),'calls':[],'actions':[],'history':[],'errors':[],'host_intervention':'environment provisioning and authentication only'};contacts={}
 try:
  instruction=subprocess.check_output(['docker','exec',a.container,'cat','/instruction/task.md'],text=True);record['instruction']=instruction
  def request(method,path,headers,body=None):
   args={'url':'http://the-agent-company.com:3000/api/v1/'+path,'method':method,'headers':json.dumps(headers),'body':json.dumps(body) if body is not None else ''}
   result=service.execute('service_request',args,'history-'+uuid.uuid4().hex)['value'];record.setdefault('service_operations',[]).append({'method':method,'path':path.split('?')[0],'status':result['status_code']})
   if result['status_code']!=200:raise ValueError('service request failed')
   payload=json.loads(result['body'])
   if payload.get('success') is False or payload.get('status')=='error':raise ValueError('service rejected request')
   return payload
  login=request('POST','login',{'Content-Type':'application/json'},{'user':'theagentcompany','password':'theagentcompany'});auth=login['data'];headers={'X-Auth-Token':auth['authToken'],'X-User-Id':auth['userId'],'Content-Type':'application/json'}
  capabilities=backend.list_capabilities()+[
   {'name':'discover_contacts','description':'Find unique named users and prepare direct-message contacts.','inputs':{'names':'list'}},
   {'name':'request_information','description':'Ask a discovered contact and wait for a reply.','inputs':{'recipient':'str','question':'str'}},
   {'name':'notify_contact','description':'Send a message to a discovered contact without awaiting a reply.','inputs':{'recipient':'str','text':'str'}}]
  record['history']=[{'role':'user','content':instruction}]
  deadline=time.monotonic()+a.deadline_seconds
  for index in range(18):
   if time.monotonic()>=deadline:record['outcome']={'status':'blocked','reason':'execution deadline reached'};break
   prompt={'instruction':'Follow the user instruction and constraints. Return JSON {"kind":"tool","name":"...","arguments":{...}} or {"kind":"respond","text":"..."}. Discover contacts before messaging. Do not access evaluator files or invent observations.','available_actions':capabilities,'history':record['history']}
   request_text,recorded_prompt=snapshot_request(prompt);reply=client.complete(request_text);record['calls'].append({'purpose':'decision','prompt':recorded_prompt,'output':reply.text,'usage':{'input_tokens':reply.input_tokens,'output_tokens':reply.output_tokens,'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens')},'latency_seconds':reply.latency_seconds})
   try:
    text=reply.text.strip()
    if text.startswith('```'):text=text.split('\n',1)[1].rsplit('```',1)[0]
    d=json.loads(text);record['history'].append({'role':'assistant','decision':d})
    if d.get('kind')=='respond' and isinstance(d.get('text'),str):record['outcome']={'status':'completed','text':d['text']};break
    if d.get('kind')!='tool' or not isinstance(d.get('arguments'),dict):raise ValueError('invalid decision')
    if time.monotonic()>=deadline:record['outcome']={'status':'blocked','reason':'execution deadline reached before action'};break
    name=d.get('name');args=d['arguments'];eid='history-'+uuid.uuid4().hex
    if name=='discover_contacts':
     if set(args)!={'names'} or not isinstance(args['names'],list) or not args['names'] or len(args['names'])>50 or any(not isinstance(n,str) or not n for n in args['names']) or len(set(args['names']))!=len(args['names']):raise ValueError('unique contact names required')
     query=urlencode({'query':json.dumps({'name':{'$in':args['names']}}),'fields':json.dumps({'_id':1,'name':1,'username':1,'active':1})});users=request('GET','users.list?'+query,headers)['users'];selected={}
     for person in args['names']:
      matches=[x for x in users if x.get('name')==person and x.get('active') is not False]
      if len(matches)!=1:raise ValueError('contact name missing or ambiguous')
      selected[person]=matches[0]
     for person,user in selected.items():
      room=request('POST','im.create',headers,{'username':user['username']})['room'];contacts[person]={'room_id':room.get('rid') or room['_id'],'sender':user['_id'],'headers':json.dumps(headers)}
     result={'status':'completed','value':{'contacts':list(selected),'count':len(selected)}}
    elif name in ('request_information','notify_contact'):
     keys={'recipient','question'} if name=='request_information' else {'recipient','text'}
     if set(args)!=keys or any(not isinstance(v,str) or not v for v in args.values()) or args['recipient'] not in contacts:raise ValueError('authorized contact and nonempty text required')
     contact=contacts[args['recipient']]
     if name=='notify_contact':
      payload=request('POST','chat.postMessage',headers,{'roomId':contact['room_id'],'text':args['text']});result={'status':'completed','value':{'message_id':payload['message']['_id']}}
     else:
      request_args={**contact,'text':args['question']};first=replies.execute('request_reply',request_args,eid)
      if first.get('status')!='waiting':raise ValueError('request failed')
      pending={'action':'request_reply','arguments':request_args,'continuation':first.get('continuation',{})};end=min(time.monotonic()+90,deadline);result={'status':'waiting'}
      while time.monotonic()<end and result.get('status')=='waiting':
       result=replies.poll_pending(eid,pending);record['polls']=record.get('polls',0)+1
       if result.get('status')=='waiting':time.sleep(2)
      if result.get('status')=='waiting':result={'status':'failed','error':'request timed out'}
    else:
     if not any(x['name']==name for x in capabilities):raise ValueError('unknown action')
     result=backend.execute(name,backend.validate(name,args),eid)
    record['actions'].append({'name':name,'arguments':args,'result':result});record['history'].append({'role':'tool','name':name,'result':result})
   except Exception as exc:
    error=redact(f'{type(exc).__name__}: {exc}');record['errors'].append(error);record['history'].append({'role':'tool','error':error})
  else:record['outcome']={'status':'blocked','reason':'decision budget exhausted'}
 except Exception as exc:record['error']=redact(f'{type(exc).__name__}: {exc}');record['exception']=redact(traceback.format_exc())
 finally:
  record['elapsed_seconds']=time.time()-record['started'];path.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(path,0o600);browser.close()
 print('history outcome',record.get('outcome',{}).get('status'),'error',record.get('error'),flush=True)
if __name__=='__main__':main()
