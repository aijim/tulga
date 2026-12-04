"""Offline exact-request audit; hashes sensitive arguments and keeps runs isolated."""
import json,hashlib,collections
from pathlib import Path

def fingerprint(x):
 return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),default=str).encode()).hexdigest()
def read_only(a):
 name=a.get('action','');args=a.get('arguments') or {}
 if name=='service_request':return args.get('method') in ('GET','HEAD','PROPFIND')
 return name.startswith(('get_','list_','read_','inspect_','search_','find_','retrieve_')) or name in ('browser_read','download_file')
def collect(root,glob):
 total=collections.Counter();details=[]
 for path in root.glob(glob):
  try:d=json.loads(path.read_text());pending=d['runtime_snapshot']['agent_state']['__skills__']['pending']
  except (KeyError,TypeError,ValueError,OSError):continue
  seen={}; unique_values=set()
  for a in pending.values():
   if not read_only(a):continue
   total['read_attempts']+=1
   if a.get('status')!='completed':total['failed_or_waiting']+=1;continue
   total['successful_reads']+=1;key=fingerprint([a['action'],a.get('arguments')]);content=a.get('content');rh=fingerprint(content);unique_values.add(rh)
   if key in seen:
    total['repeated_exact_request']+=1
    if rh in seen[key]:total['repeated_identical_captured_result']+=1
    else:total['repeated_changed_captured_result']+=1
    if a.get('frame') not in seen[key].get('_frames',set()):total['repeated_across_frames']+=1
   else:seen[key]={'_frames':set()}
   seen[key][rh]=True;seen[key]['_frames'].add(a.get('frame'))
  total['distinct_result_hashes_per_run']+=len(unique_values);total['runs']+=1
  details.append({'run':path.parent.name if path.name=='trace.json' else path.stem,'distinct_requests':len(seen),'distinct_result_hashes':len(unique_values)})
 return {'aggregate':dict(total),'runs':details}
report={'workplace_w2plus':collect(Path('results/workplace_plus/W2plus'),'*/trace.json'),'workplace_state_context':collect(Path('results/workplace_state_eval/state_context'),'*/trace.json'),'retail_broad_a1':collect(Path('results/broad_retail'),'A1_*.json')}
Path('results/acquisition_audit/summary.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v['aggregate'] for k,v in report.items()},indent=2))
