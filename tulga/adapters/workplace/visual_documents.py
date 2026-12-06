"""Bounded, generic PDF rendering and model-assisted visual inspection.

This adapter is not a sandbox. PDF bytes are read via the existing workspace
boundary; originals and page images are immutable, content-addressed artifacts.
"""
import base64
import hashlib
import json
import subprocess
import time

from tulga.adapters.workplace.docker_backend import _SCRIPT
from tulga.runtime.artifacts.store import FileArtifactStore


class VisualDocumentBackend:
    def __init__(self, container, artifact_root, client, budget_hook=None):
        self.container = container
        self.store = FileArtifactStore(artifact_root)
        self.client = client
        self.budget_hook = budget_hook
        self.calls = []

    def list_capabilities(self):
        return [
            {'name':'render_pdf_pages', 'description':'Render up to four 1-based PDF pages to PNG artifacts. pages_json is a JSON array of page numbers; returns artifact references.', 'inputs':{'path':'str','pages_json':'str'}},
            {'name':'interpret_visual_content', 'description':'Use a vision model to inspect rendered page image artifacts, including scans, handwriting or visual tables. pages_json is a JSON array of page artifact references; state the information required.', 'inputs':{'pages_json':'str','requirement':'str'}},
        ]

    def validate(self, name, args):
        specs = {c['name']: c['inputs'] for c in self.list_capabilities()}
        if name not in specs or not isinstance(args,dict) or set(args)!=set(specs[name]) or any(not isinstance(v,str) for v in args.values()):
            raise ValueError('invalid visual document arguments')
        pages = json.loads(args['pages_json'])
        if not isinstance(pages,list) or not 1<=len(pages)<=4:
            raise ValueError('provide one to four pages')
        if name=='render_pdf_pages':
            if not args['path'].startswith('/workspace/') or any(type(p) is not int or not 1<=p<=10000 for p in pages):
                raise ValueError('workspace PDF and 1-based page numbers required')
        elif any(not isinstance(p,str) or not p.startswith('sha256:') for p in pages) or not args['requirement'].strip() or len(args['requirement'])>4000:
            raise ValueError('page artifact references and a bounded requirement are required')
        return dict(args)

    def execute(self, name, args, execution_id):
        self.validate(name,args)
        pages=json.loads(args['pages_json'])
        if name=='render_pdf_pages':
            proc=subprocess.run(['docker','exec','-i','--user','nobody',self.container,'python_default','-c',_SCRIPT], input=json.dumps({'op':'read_pdf','path':args['path']}),text=True,capture_output=True,timeout=20)
            if proc.returncode: raise RuntimeError('workspace PDF read failed: '+proc.stderr[-1000:])
            pdf=base64.b64decode(json.loads(proc.stdout)['base64'],validate=True)
            if not pdf.startswith(b'%PDF') or len(pdf)>10_000_000: raise ValueError('invalid or oversized PDF')
            source,_=self.store.put({'mime_type':'application/pdf','data_base64':base64.b64encode(pdf).decode('ascii')})
            results=[]
            for page in pages:
                result=subprocess.run(['pdftoppm','-f',str(page),'-l',str(page),'-scale-to','1600','-png','-singlefile','-'],input=pdf,capture_output=True,timeout=30)
                image=result.stdout
                if result.returncode or not image.startswith(b'\x89PNG\r\n\x1a\n') or len(image)>4_000_000: raise ValueError('PDF page rendering failed or page is unavailable')
                ref,size=self.store.put({'mime_type':'image/png','data_base64':base64.b64encode(image).decode('ascii'),'source_pdf':source,'page':page})
                results.append({'page':page,'artifact_ref':ref,'bytes':len(image),'artifact_bytes':size,'sha256':hashlib.sha256(image).hexdigest()})
            return {'status':'completed','value':{'source_pdf':source,'pages':results}}
        images=[]
        for ref in pages:
            item=self.store.get(ref)
            if not isinstance(item,dict) or item.get('mime_type')!='image/png':raise ValueError('reference is not a rendered PNG')
            images.append(base64.b64decode(item['data_base64'],validate=True))
        prompt=('Inspect the supplied document pages for the following requirement. Report uncertainty and distinguish unreadable content from absent content. Do not infer unsupported details.\n\nRequirement: '+args['requirement'])
        record={'execution_id':execution_id,'prompt':prompt,'page_artifacts':pages,'model':self.client.model,'reasoning_effort':self.client.reasoning_effort,'started':time.time()}
        self.calls.append(record)
        try:
            if self.budget_hook: self.budget_hook()
            response=self.client.complete_with_images(prompt,images)
            record.update({'output':response.text,'input_tokens':response.input_tokens,'output_tokens':response.output_tokens,'reasoning_tokens':((response.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens'),'latency_seconds':response.latency_seconds,'raw_response':response.raw})
            return {'status':'completed','value':{'interpretation':response.text,'page_artifacts':pages,'model':self.client.model}}
        except Exception as exc:
            record['error']=f'{type(exc).__name__}: {exc}'
            raise

    def poll(self,execution_id): raise KeyError('visual document actions complete synchronously')
