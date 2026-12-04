"""Readiness checks in an initialized disposable official workplace container; no LLM calls.

The caller supplies authorized benchmark credentials in TULGA_OWNCLOUD_USERNAME and
TULGA_OWNCLOUD_PASSWORD. This creates and removes a uniquely named test file.
"""
import argparse,base64,json,os,subprocess,sys,uuid
from pathlib import Path
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.replies import RocketChatReplies
from adapters.workplace.visual_documents import VisualDocumentBackend

def main():
 p=argparse.ArgumentParser();p.add_argument('--container',required=True);p.add_argument('--catalog',required=True);p.add_argument('--output',required=True);a=p.parse_args()
 b=DockerWorkspaceBackend(a.container);results={};run_id=uuid.uuid4().hex
 def check(name,fn):
  try:results[name]={'status':'passed','evidence':fn()}
  except Exception as exc:results[name]={'status':'failed','error_type':type(exc).__name__,'reason':str(exc)[:300]}
 def service(method,path,headers,body=None):
  value=b.execute('service_request',{'url':'http://the-agent-company.com:3000/api/v1/'+path,'method':method,'headers':json.dumps(headers),'body':json.dumps(body) if body is not None else ''},'readiness')['value']
  if value['status_code']!=200:raise ValueError('service status '+str(value['status_code']))
  payload=json.loads(value['body'])
  if not payload.get('success') and payload.get('status')!='success':raise ValueError('service request rejected')
  return payload
 username=os.environ.get('TULGA_OWNCLOUD_USERNAME','');password=os.environ.get('TULGA_OWNCLOUD_PASSWORD','')
 auth={};room={}
 def login():
  payload=service('POST','login',{'Content-Type':'application/json'},{'user':username,'password':password})
  auth.update({'X-Auth-Token':payload['data']['authToken'],'X-User-Id':payload['data']['userId'],'Content-Type':'application/json'})
  return {'authenticated':True}
 check('rocketchat_authentication',login)
 def discover():
  from urllib.parse import urlencode
  query=urlencode({'query':json.dumps({'username':username}),'fields':json.dumps({'_id':1,'username':1,'active':1})})
  users=service('GET','users.list?'+query,auth)['users'];matches=[x for x in users if x.get('username')==username and x.get('active') is not False]
  if len(matches)!=1:raise ValueError('authorized contact not uniquely found')
  room['sender']=matches[0]['_id'];return {'unique':True}
 check('contact_discovery',discover)
 def messages():
  found=service('POST','im.create',auth,{'username':username})['room'];room['id']=found.get('rid') or found.get('_id')
  if not room['id']:raise ValueError('missing room')
  replies=RocketChatReplies(b);args={'room_id':room['id'],'sender':room['sender'],'headers':json.dumps(auth),'text':'TULGA capability readiness '+run_id}
  first=replies.execute('request_reply',args,'readiness');cont=first.get('continuation',{})
  if not cont.get('outgoing_id'):raise ValueError('missing server message identifier')
  service('POST','chat.postMessage',auth,{'roomId':room['id'],'text':'TULGA correlated test reply '+run_id})
  result=replies.poll_pending('readiness',{'action':'request_reply','arguments':args,'continuation':cont})
  if result.get('status')!='completed' or result['value'].get('msg')!='TULGA correlated test reply '+run_id:raise ValueError('reply not correlated')
  return {'delivered':True,'reply_correlated':True,'test_recipient':'authenticated account'}
 check('message_delivery_and_reply_correlation',messages)
 check('file_discovery',lambda:{'entries':len(b.execute('list_documents',{'remote_path':a.catalog.rsplit('/',1)[0]},'readiness')['value']['entries'])})
 check('file_download',lambda:b.execute('download_document',{'remote_path':a.catalog,'path':'/workspace/tulga-readiness-source.pdf'},'readiness')['value'])
 check('pdf_text',lambda:{'characters':len(b.execute('read_pdf',{'path':'/workspace/tulga-readiness-source.pdf'},'readiness')['value']['text'])})
 def render():
  backend=VisualDocumentBackend(a.container,str(Path(a.output).parent/'visual_artifacts'),None)
  pages=backend.execute('render_pdf_pages',{'path':'/workspace/tulga-readiness-source.pdf','pages_json':'[1]'},'readiness')['value']['pages']
  if len(pages)!=1 or pages[0]['bytes']<=0:raise ValueError('page was not rendered')
  return {'pages':len(pages),'image_bytes':pages[0]['bytes']}
 check('pdf_rendering',render)
 check('spreadsheet_generation',lambda:b.execute('write_spreadsheet',{'path':'/workspace/tulga-readiness.xlsx','rows_json':json.dumps([['name','value'],['sample',42]])},'readiness')['value'])
 def cells():
  out=b.execute('inspect_workbook',{'path':'/workspace/tulga-readiness.xlsx','mode':'cells','sheet':'Sheet','cell_range':'A1:B2'},'readiness')['value']['rows']
  if out!=[['name','value'],['sample',42]]:raise ValueError('cell mismatch')
  return {'exact_cells':True}
 check('spreadsheet_inspection',cells)
 remote='tulga-readiness-'+run_id+'.xlsx'
 check('file_upload',lambda:b.execute('upload_document',{'remote_path':remote,'path':'/workspace/tulga-readiness.xlsx'},'readiness')['value'])
 def restored():
  code="""import sys
from adapters.workplace.docker_backend import DockerWorkspaceBackend
b=DockerWorkspaceBackend(sys.argv[1]);b.execute('download_document',{'remote_path':sys.argv[2],'path':'/workspace/tulga-readiness-copy.xlsx'},'restored')
rows=b.execute('inspect_workbook',{'path':'/workspace/tulga-readiness-copy.xlsx','mode':'cells','sheet':'Sheet','cell_range':'A1:B2'},'restored')['value']['rows']
if rows!=[['name','value'],['sample',42]]:raise ValueError('restored data mismatch')
"""
  result=subprocess.run([sys.executable,'-c',code,a.container,remote],capture_output=True,timeout=60,env=os.environ.copy())
  if result.returncode:raise ValueError('separate-process restoration failed')
  hashes=subprocess.check_output(['docker','exec',a.container,'sha256sum','/workspace/tulga-readiness.xlsx','/workspace/tulga-readiness-copy.xlsx'],text=True).splitlines()
  if len(hashes)!=2 or hashes[0].split()[0]!=hashes[1].split()[0]:raise ValueError('round trip bytes differ')
  return {'separate_process':True,'exact_cells':True,'exact_bytes':True,'credentials_supplied_by_host':True}
 check('file_session_reestablishment',restored)
 def cleanup():
  basic=base64.b64encode((username+':'+password).encode()).decode()
  args={'url':'http://the-agent-company.com:8092/remote.php/webdav/'+remote,'method':'DELETE','headers':json.dumps({'Authorization':'Basic '+basic}),'body':''}
  status=b.execute('service_request',args,'readiness-cleanup')['value']['status_code']
  if status not in (200,204,404):raise ValueError('cleanup HTTP '+str(status))
  return {'removed':True}
 check('cleanup_test_upload',cleanup)
 with open(a.output,'w') as f:json.dump(results,f,indent=2)
 os.chmod(a.output,0o600)
 print(json.dumps({k:v['status'] for k,v in results.items()}))
if __name__=='__main__':main()
