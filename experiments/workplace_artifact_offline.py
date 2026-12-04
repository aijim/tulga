"""Counterfactual replay of saved prompts with W2 views, without model calls."""
import copy,csv,hashlib,json
from pathlib import Path
import tiktoken
from adapters.workplace.agent import Capability
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.inspection import BindingInspectionBackend
from runtime.artifacts.views import binding_view
root=Path('results/workplace_five');out=Path('results/workplace_artifact_offline');out.mkdir(parents=True,exist_ok=True);enc=tiktoken.get_encoding('o200k_base');rows=[]
new=[c for c in DockerWorkspaceBackend('offline').list_capabilities() if c['name'] in ('read_pdf_page','inspect_workbook')]+BindingInspectionBackend().list_capabilities()
for path in sorted(root.glob('*/trace.json')):
 r=json.loads(path.read_text());name=path.parent.name
 for step,c in enumerate(r['calls'],1):
  original=c['prompt'];p=copy.deepcopy(original);ctx=p['active_context'];large=0
  for idx,b in enumerate(ctx['bindings']):
   v=binding_view(b,'auto')
   if v['view']=='preview':
    large+=1
    raw=json.dumps(b['value'],ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode();v['artifact_ref']='sha256:'+hashlib.sha256(raw).hexdigest()
   ctx['bindings'][idx]=v
  p['instruction']+=' Large bindings are partial views, not complete values. Use inspect_binding with the binding ID and appropriate operation to retrieve omitted information. Small bindings show complete values.'
  p['native_actions'] += [Capability(x).openai_schema for x in new]
  before=len(enc.encode(json.dumps(original,ensure_ascii=False,default=str)));after=len(enc.encode(json.dumps(p,ensure_ascii=False,default=str)))
  rows.append({'task':name,'step':step,'original_local_tokens':before,'projected_local_tokens':after,'saved_tokens':before-after,'large_views':large,'reported_input_tokens':(c.get('usage') or {}).get('prompt_tokens')})
with (out/'invocations.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
summary={'calls':len(rows),'original_local_tokens':sum(x['original_local_tokens'] for x in rows),'projected_local_tokens':sum(x['projected_local_tokens'] for x in rows),'reported_input_tokens':sum(x['reported_input_tokens'] or 0 for x in rows),'large_view_occurrences':sum(x['large_views'] for x in rows),'by_task':{n:{'original':sum(x['original_local_tokens'] for x in rows if x['task']==n),'projected':sum(x['projected_local_tokens'] for x in rows if x['task']==n)} for n in sorted({x['task'] for x in rows})}}
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
