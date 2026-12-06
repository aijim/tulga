"""Bounded workspace file capabilities in an already-running official task container.

The container must be isolated/configured by the operator; this is not a sandbox.
"""
import json
import subprocess
import base64
import os
from tulga.runtime.unified.core import ActionExecutionError

_SCRIPT = r'''
import json, os, pathlib, re, sys
req=json.load(sys.stdin)
if req['op'] in ('list_documents','download_document','upload_document'):
 import requests,xml.etree.ElementTree as ET
 from urllib.parse import quote,urlsplit,unquote
 username=os.environ.get('TULGA_OWNCLOUD_USERNAME');password=os.environ.get('TULGA_OWNCLOUD_PASSWORD')
 if not username or not password:raise PermissionError('owncloud authorization_required')
 parts=req['remote_path'].split('/')
 if any(p in ('.','..') for p in parts) or req['remote_path'].startswith('/') or '\\' in req['remote_path'] or re.search(r'%2e|%2f|%5c',req['remote_path'],re.I):raise ValueError('invalid remote path')
 url='http://the-agent-company.com:8092/remote.php/webdav/'+ '/'.join(quote(p,safe='') for p in parts)
 local=None
 if req['op']!='list_documents':
  root=pathlib.Path('/workspace').resolve();local=pathlib.Path(req['path']).resolve()
  if not local.is_relative_to(root):raise ValueError('path outside workspace')
  if req['op']=='upload_document' and local.stat().st_size>10000000:raise ValueError('file too large')
 with requests.Session() as session:
  session.auth=(username,password)
  if req['op']=='list_documents':response=session.request('PROPFIND',url,headers={'Depth':'1'},timeout=20,allow_redirects=False)
  elif req['op']=='download_document':response=session.get(url,timeout=20,allow_redirects=False,stream=True)
  else:
   with local.open('rb') as f:response=session.put(url,data=f,timeout=20,allow_redirects=False)
  if req['op']=='download_document' and response.status_code==404:
   print(json.dumps({'_failure':{'effect_status':'failed_before_effect','error_code':'source_not_found'}}));sys.exit(0)
  if response.status_code in (401,403):raise PermissionError('owncloud authorization_required_or_denied')
  if not 200<=response.status_code<300:raise ValueError('owncloud request failed with HTTP '+str(response.status_code))
  if req['op']=='list_documents':
   if len(response.content)>1000000:raise ValueError('directory listing too large')
   doc=ET.fromstring(response.content);entries=[]
   for item in doc.findall('{DAV:}response'):
    href=item.findtext('{DAV:}href') or '';p=urlsplit(href).path
    if not p.startswith('/remote.php/webdav/'):continue
    entries.append({'remote_path':unquote(p[len('/remote.php/webdav/'):]).rstrip('/'),'collection':item.find('.//{DAV:}collection') is not None})
    if len(entries)>1000:raise ValueError('directory exceeds 1000 entries')
   value={'entries':entries,'complete':True}
  elif req['op']=='download_document':
   data=bytearray()
   for chunk in response.iter_content(65536):
    data.extend(chunk)
    if len(data)>10000000:raise ValueError('file too large')
   local.parent.mkdir(parents=True,exist_ok=True);local.write_bytes(data);value={'path':str(local),'bytes':len(data)}
  else:value={'remote_path':req['remote_path'],'bytes':local.stat().st_size}
 print(json.dumps(value));sys.exit(0)
if req['op']=='download_file':
 import requests
 from urllib.parse import urlsplit
 url=urlsplit(req['url'])
 if url.scheme!='http' or url.hostname!='the-agent-company.com' or url.port not in (3000,8091,8092,8929): raise ValueError('unapproved service endpoint')
 root=pathlib.Path('/workspace').resolve(); path=pathlib.Path(req['path']).resolve()
 if not path.is_relative_to(root):raise ValueError('path outside workspace')
 response=requests.get(req['url'],headers=json.loads(req['headers']),timeout=20,allow_redirects=False,stream=True)
 if response.status_code==401:raise PermissionError('download failed with HTTP 401: authorization for this file service is required; verify its own session or choose another authorized source')
 if not 200 <= response.status_code < 300:raise ValueError('download failed with HTTP '+str(response.status_code))
 data=bytearray()
 for chunk in response.iter_content(65536):
  data.extend(chunk)
  if len(data)>10000000:raise ValueError('file too large')
 path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
 print(json.dumps({'path':str(path),'bytes':len(data),'status_code':response.status_code}));sys.exit(0)
if req['op']=='service_request':
 import requests
 from urllib.parse import urlsplit
 url=urlsplit(req['url'])
 if url.scheme!='http' or url.hostname!='the-agent-company.com' or url.port not in (3000,8091,8092,8929): raise ValueError('unapproved service endpoint')
 response=requests.request(req['method'],req['url'],headers=json.loads(req['headers']),data=req['body'],timeout=10,allow_redirects=False)
 content_type=response.headers.get('Content-Type','').lower()
 if any(content_type.startswith(x) for x in ('application/pdf','application/zip','application/octet-stream','application/vnd.','image/','audio/','video/')) or response.content.startswith((b'%PDF',b'PK\x03\x04')):raise ValueError('binary response requires download_file for exact bytes')
 body=response.content.decode(response.encoding or 'utf-8',errors='strict')
 if len(body)>1000000:raise ValueError('service response exceeds 1000000 characters; use download_file for complete bytes')
 print(json.dumps({'status_code':response.status_code,'headers':dict(response.headers),'body':body,'body_complete':True,'body_characters':len(body)},ensure_ascii=False));sys.exit(0)
root=pathlib.Path('/workspace').resolve(); path=pathlib.Path(req['path']).resolve()
if not path.is_relative_to(root): raise ValueError('path outside workspace')
if req['op'] in ('read_pdf','read_pdf_page'):
 import base64
 if path.stat().st_size>10000000:raise ValueError('file too large')
 value={'path':str(path),'base64':base64.b64encode(path.read_bytes()).decode('ascii')}
elif req['op']=='inspect_workbook':
 from openpyxl import load_workbook
 from openpyxl.utils.cell import range_boundaries
 book=load_workbook(path,read_only=True,data_only=True)
 if req['mode']=='sheets':value={'path':str(path),'sheets':book.sheetnames}
 elif req['mode']=='cells':
  if req['sheet'] not in book.sheetnames:raise ValueError('sheet not found')
  lo_c,lo_r,hi_c,hi_r=range_boundaries(req['cell_range'])
  if None in (lo_c,lo_r,hi_c,hi_r) or (hi_c-lo_c+1)*(hi_r-lo_r+1)>1000:raise ValueError('cell range must contain at most 1000 cells')
  sheet=book[req['sheet']];value={'path':str(path),'sheet':req['sheet'],'range':req['cell_range'],'rows':[list(row) for row in sheet.iter_rows(min_row=lo_r,max_row=hi_r,min_col=lo_c,max_col=hi_c,values_only=True)]}
 else:raise ValueError('unknown workbook inspection mode')
 book.close()
elif req['op']=='read_file':
 if path.stat().st_size > 100000: raise ValueError('file too large')
 value={'path':str(path),'content':path.read_text(encoding='utf-8')}
elif req['op']=='write_spreadsheet':
 from openpyxl import Workbook
 rows=json.loads(req['rows_json'])
 if not isinstance(rows,list) or len(rows)>10000 or any(not isinstance(row,list) or len(row)>100 for row in rows): raise ValueError('invalid spreadsheet rows')
 path.parent.mkdir(parents=True,exist_ok=True); workbook=Workbook();sheet=workbook.active
 for row in rows: sheet.append(row)
 workbook.save(path);value={'path':str(path),'rows':len(rows)}
elif req['op']=='write_file':
 data=req['content']
 if len(data.encode('utf-8'))>100000: raise ValueError('file too large')
 path.parent.mkdir(parents=True,exist_ok=True);path.write_text(data,encoding='utf-8');value={'path':str(path),'bytes':len(data.encode('utf-8'))}
else:
 value={'path':str(path),'entries':sorted(p.name for p in path.iterdir())[:1000]}
print(json.dumps(value,ensure_ascii=False,default=str))
'''

class DockerWorkspaceBackend:
    def __init__(self, container, *, timeout=30, owncloud_credentials=None):
        if not container or not all(c.isalnum() or c in '_.-' for c in container):
            raise ValueError('invalid container name')
        if owncloud_credentials is not None and (not isinstance(owncloud_credentials,tuple) or len(owncloud_credentials)!=2 or any(not isinstance(x,str) or not x for x in owncloud_credentials)):raise ValueError('invalid owncloud credentials')
        self.container=container; self.timeout=timeout;self._owncloud_credentials=owncloud_credentials
    def _credentials(self):
        return self._owncloud_credentials or (os.environ.get('TULGA_OWNCLOUD_USERNAME',''),os.environ.get('TULGA_OWNCLOUD_PASSWORD',''))
    def capability_readiness(self):
        return {'owncloud':{'status':'configured' if all(self._credentials()) else 'authorization_required','verified':False,'restoration':'credentials supplied by host after restart'}}
    @property
    def tulga_controller_factory(self):
        from tulga.adapters.workplace.event_agent import WorkplaceEventAgent
        return WorkplaceEventAgent
    def list_capabilities(self):
        return [
            {'name':'read_file','execution_type':'mutable_read','description':'Read a UTF-8 file under /workspace','inputs':{'path':'str'}},
            {'name':'read_pdf','execution_type':'mutable_read','description':'Extract text from a PDF file under /workspace','inputs':{'path':'str'}},
            {'name':'read_pdf_page','execution_type':'mutable_read','description':'Extract text from one numbered PDF page; does not interpret images or handwriting','inputs':{'path':'str','page':'str'}},
            {'name':'inspect_workbook','execution_type':'mutable_read','description':'Inspect workbook sheet names or a bounded cell range (at most 1000 cells); mode is sheets or cells','inputs':{'path':'str','mode':'str','sheet':'str','cell_range':'str'}},
            {'name':'download_file','execution_type':'external_mutation','description':'Download a file from an official workplace service into /workspace; headers is a JSON object string','inputs':{'url':'str','headers':'str','path':'str'}},
            {'name':'write_file','execution_type':'external_mutation','description':'Write a UTF-8 file under /workspace','inputs':{'path':'str','content':'str'}},
            {'name':'list_files','execution_type':'mutable_read','description':'List a directory under /workspace','inputs':{'path':'str'}},
            {'name':'write_spreadsheet','execution_type':'external_mutation','description':'Write a spreadsheet from a JSON array of row arrays','inputs':{'path':'str','rows_json':'str'}},
            {'name':'remove_pdf_pages','execution_type':'external_mutation','description':'Create a new PDF without specified 1-based pages. pages_json is a list; rejects encrypted PDFs and forms. Page content is copied, but outlines, attachments and document structure may not be preserved.','inputs':{'path':'str','output_path':'str','pages_json':'str'}},
            {'name':'modify_workbook','execution_type':'external_mutation','description':'Edit up to 1000 explicit cells in a supported XLSX workbook and write a new file; preserves supported unmodified formulas and formatting, does not recalculate formulas, and rejects unsupported workbook features. changes_json is a list of {sheet,cell,value}.','inputs':{'path':'str','output_path':'str','changes_json':'str'}},
            {'name':'service_request','description':'HTTP request to an official workplace service. Headers are a JSON object string; redirects are not followed.','inputs':{'url':'str','method':'str','headers':'str','body':'str'}},
            {'name':'list_documents','execution_type':'mutable_read','description':'List an ownCloud directory using the host-configured authorized file-service session; remote_path is relative to the user root (empty for root).','inputs':{'remote_path':'str'}},
            {'name':'download_document','execution_type':'external_mutation','description':'Download an ownCloud file to a workspace path using the authorized file-service session.','inputs':{'remote_path':'str','path':'str'}},
            {'name':'upload_document','execution_type':'external_mutation','description':'Upload a workspace file to ownCloud using the authorized file-service session.','inputs':{'remote_path':'str','path':'str'}},
        ]
    def validate(self,name,args):
        specs={c['name']:c['inputs'] for c in self.list_capabilities()}
        if name not in specs or not isinstance(args,dict) or set(args)!=set(specs[name]):raise ValueError('invalid capability arguments')
        if any(not isinstance(v,str) for v in args.values()):raise ValueError('string arguments required')
        if name in ('list_documents','download_document','upload_document'):
            import re
            remote=args['remote_path']
            if remote.startswith('/') or '\\' in remote or re.search(r'%2e|%2f|%5c',remote,re.I) or any(x in ('.','..') for x in remote.split('/')) or (name!='list_documents' and not remote):raise ValueError('invalid remote path')
            if name!='list_documents' and not args['path'].startswith('/workspace/'):raise ValueError('workspace path required')
        elif name in ('service_request','download_file'):
            from urllib.parse import urlsplit
            url=urlsplit(args['url'])
            if url.scheme!='http' or url.hostname!='the-agent-company.com' or url.port not in (3000,8091,8092,8929):raise ValueError('unapproved service endpoint')
            if name=='service_request' and args['method'] not in ('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS','PROPFIND'):raise ValueError('invalid HTTP method')
            if name=='download_file' and not args['path'].startswith('/workspace/'):raise ValueError('workspace path required')
            if not isinstance(json.loads(args['headers']),dict):raise ValueError('headers must be a JSON object')
        elif not args['path'].startswith('/workspace/') and args['path']!='/workspace':raise ValueError('workspace path required')
        if name in ('modify_workbook','remove_pdf_pages'):
            import posixpath
            source=posixpath.normpath(args['path']);target=posixpath.normpath(args['output_path'])
            extension='.xlsx' if name=='modify_workbook' else '.pdf'
            if not source.startswith('/workspace/') or not target.startswith('/workspace/') or source==target or not source.lower().endswith(extension) or not target.lower().endswith(extension):raise ValueError('distinct workspace artifact paths with required extension needed')
        return dict(args)
    def execute(self,name,arguments,execution_id):
        args=self.validate(name,arguments)
        if name in ('inspect_workbook','write_spreadsheet','modify_workbook','remove_pdf_pages'):
            # The official task image need not contain openpyxl; use the host's
            # installed parser and transfer only bounded bytes across the broker.
            import io
            from openpyxl import Workbook,load_workbook
            from openpyxl.utils.cell import range_boundaries
            script="import pathlib,sys; p=pathlib.Path(sys.argv[1]).resolve(); r=pathlib.Path('/workspace').resolve(); assert p.is_relative_to(r); "
            if name in ('inspect_workbook','modify_workbook','remove_pdf_pages'):
                script+="assert p.stat().st_size<=10000000; sys.stdout.buffer.write(p.read_bytes())"
                proc=subprocess.run(['docker','exec','--user','nobody',self.container,'python_default','-c',script,args['path']],capture_output=True,timeout=self.timeout)
                if proc.returncode:raise RuntimeError('artifact read failed')
                if name in ('modify_workbook','remove_pdf_pages'):
                    if name=='modify_workbook':
                        from tulga.adapters.workplace.workbook_edit import edit_workbook
                        payload,summary=edit_workbook(proc.stdout,args['changes_json'])
                    else:
                        from tulga.adapters.workplace.pdf_edit import remove_pdf_pages
                        payload,summary=remove_pdf_pages(proc.stdout,args['pages_json'])
                    write_script="import pathlib,sys; p=pathlib.Path(sys.argv[1]).resolve(); r=pathlib.Path('/workspace').resolve(); assert p.is_relative_to(r); data=sys.stdin.buffer.read(10000001); assert len(data)<=10000000; p.parent.mkdir(parents=True,exist_ok=True); f=p.open('xb'); f.write(data); f.close()"
                    out=subprocess.run(['docker','exec','-i','--user','nobody',self.container,'python_default','-c',write_script,args['output_path']],input=payload,capture_output=True,timeout=self.timeout)
                    if out.returncode:raise RuntimeError('artifact edit output could not be created')
                    return {'status':'completed','value':{'source_path':args['path'],'path':args['output_path'],**summary}}
                book=load_workbook(io.BytesIO(proc.stdout),read_only=True,data_only=True)
                try:
                    if args['mode']=='sheets':value={'path':args['path'],'sheets':book.sheetnames}
                    elif args['mode']=='cells':
                        if args['sheet'] not in book.sheetnames:raise ValueError('sheet not found')
                        lo_c,lo_r,hi_c,hi_r=range_boundaries(args['cell_range'])
                        if None in (lo_c,lo_r,hi_c,hi_r) or (hi_c-lo_c+1)*(hi_r-lo_r+1)>1000:raise ValueError('cell range must contain at most 1000 cells')
                        value={'path':args['path'],'sheet':args['sheet'],'range':args['cell_range'],'rows':[list(row) for row in book[args['sheet']].iter_rows(min_row=lo_r,max_row=hi_r,min_col=lo_c,max_col=hi_c,values_only=True)]}
                    else:raise ValueError('unknown workbook inspection mode')
                finally:book.close()
            else:
                rows=json.loads(args['rows_json'])
                if not isinstance(rows,list) or len(rows)>10000 or any(not isinstance(row,list) or len(row)>100 for row in rows):raise ValueError('invalid spreadsheet rows')
                book=Workbook()
                for row in rows:book.active.append(row)
                data=io.BytesIO();book.save(data);book.close();payload=data.getvalue()
                if len(payload)>10000000:raise ValueError('file too large')
                script+="data=sys.stdin.buffer.read(10000001); assert len(data)<=10000000; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data)"
                proc=subprocess.run(['docker','exec','-i','--user','nobody',self.container,'python_default','-c',script,args['path']],input=payload,capture_output=True,timeout=self.timeout)
                if proc.returncode:raise RuntimeError('workbook write failed')
                value={'path':args['path'],'rows':len(rows)}
            return {'status':'completed','value':value}
        env=None;command=['docker','exec','-i','--user','nobody']
        if name in ('list_documents','download_document','upload_document'):
            username,password=self._credentials()
            if not username or not password:raise PermissionError('owncloud authorization_required')
            env=dict(os.environ,TULGA_OWNCLOUD_USERNAME=username,TULGA_OWNCLOUD_PASSWORD=password)
            command+=['-e','TULGA_OWNCLOUD_USERNAME','-e','TULGA_OWNCLOUD_PASSWORD']
        proc=subprocess.run(command+[self.container,'python_default','-c',_SCRIPT],input=json.dumps({'op':name,**args}),text=True,capture_output=True,timeout=self.timeout,env=env)
        if proc.returncode:
            if 'owncloud authorization_required_or_denied' in proc.stderr:raise PermissionError('owncloud authorization_required_or_denied')
            raise RuntimeError('container file action failed: '+proc.stderr[-2000:])
        value=json.loads(proc.stdout)
        if name=='download_document' and value=={'_failure':{'effect_status':'failed_before_effect','error_code':'source_not_found'}}:
            raise ActionExecutionError('owncloud source not found (HTTP 404) before destination write',effect_status='failed_before_effect',error_code='source_not_found')
        if name in ('read_pdf','read_pdf_page'):
            pdf=base64.b64decode(value['base64'],validate=True)
            command=['pdftotext']
            if name=='read_pdf_page':
                page=int(args['page'])
                if not 1<=page<=10000:raise ValueError('invalid page number')
                command+=['-f',str(page),'-l',str(page)]
            converted=subprocess.run(command+['-','-'],input=pdf,capture_output=True,timeout=self.timeout)
            if converted.returncode:raise RuntimeError('PDF extraction failed')
            text=converted.stdout.decode('utf-8',errors='replace')
            if len(text)>1000000:raise ValueError('PDF text exceeds 1000000 characters; request individual pages')
            value={'path':value['path'],'text':text,'complete':True,'total_characters':len(text),'visual_content_interpreted':False}
        return {'status':'completed','value':value}
    def poll(self,execution_id):
        raise KeyError('file operations complete synchronously')
