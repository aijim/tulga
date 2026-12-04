"""Bounded workspace file capabilities in an already-running official task container.

The container must be isolated/configured by the operator; this is not a sandbox.
"""
import json
import subprocess
import base64

_SCRIPT = r'''
import json, os, pathlib, sys
req=json.load(sys.stdin)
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
    def __init__(self, container, *, timeout=15):
        if not container or not all(c.isalnum() or c in '_.-' for c in container):
            raise ValueError('invalid container name')
        self.container=container; self.timeout=timeout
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
            {'name':'service_request','description':'HTTP request to an official workplace service. Headers are a JSON object string; redirects are not followed.','inputs':{'url':'str','method':'str','headers':'str','body':'str'}},
        ]
    def validate(self,name,args):
        specs={c['name']:c['inputs'] for c in self.list_capabilities()}
        if name not in specs or not isinstance(args,dict) or set(args)!=set(specs[name]):raise ValueError('invalid capability arguments')
        if any(not isinstance(v,str) for v in args.values()):raise ValueError('string arguments required')
        if name in ('service_request','download_file'):
            from urllib.parse import urlsplit
            url=urlsplit(args['url'])
            if url.scheme!='http' or url.hostname!='the-agent-company.com' or url.port not in (3000,8091,8092,8929):raise ValueError('unapproved service endpoint')
            if name=='service_request' and args['method'] not in ('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS','PROPFIND'):raise ValueError('invalid HTTP method')
            if name=='download_file' and not args['path'].startswith('/workspace/'):raise ValueError('workspace path required')
            if not isinstance(json.loads(args['headers']),dict):raise ValueError('headers must be a JSON object')
        elif not args['path'].startswith('/workspace/') and args['path']!='/workspace':raise ValueError('workspace path required')
        return dict(args)
    def execute(self,name,arguments,execution_id):
        args=self.validate(name,arguments)
        proc=subprocess.run(['docker','exec','-i','--user','nobody',self.container,'python_default','-c',_SCRIPT],input=json.dumps({'op':name,**args}),text=True,capture_output=True,timeout=self.timeout)
        if proc.returncode:raise RuntimeError('container file action failed: '+proc.stderr[-2000:])
        value=json.loads(proc.stdout)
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
