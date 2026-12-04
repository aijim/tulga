"""Estimate lifecycle projection on saved W2+ prompts; no model calls."""
import csv,json
from pathlib import Path
from types import SimpleNamespace
import tiktoken
from adapters.workplace.state_context import remove_redundant_history
enc=tiktoken.get_encoding('cl100k_base')
def tokens(x):return len(enc.encode(json.dumps(x,ensure_ascii=False,default=str)))
rows=[]
for path in sorted(Path('results/workplace_plus/W2plus').glob('*/trace.json')):
 d=json.loads(path.read_text());snap=d['runtime_snapshot'];r=SimpleNamespace(frames={k:SimpleNamespace(parent=v.get('parent')) for k,v in snap['frames'].items()},agent_state=snap['agent_state'])
 for i,c in enumerate(d['calls'],1):
  p=c.get('prompt',{});ctx=p.get('active_context');
  if not isinstance(ctx,dict):continue
  fid=ctx['active_task']['id'];new=remove_redundant_history(ctx,r,fid);revised={**p,'active_context':new};rows.append({'task':path.parent.name,'call':i,'original_tokens':tokens(p),'projected_tokens':tokens(revised),'removed_events':len(ctx['active_history'])-len(new['active_history'])})
out=Path('results/workplace_state_audit');out.mkdir(exist_ok=True)
with (out/'projection.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['task','call','original_tokens','projected_tokens','removed_events']);w.writeheader();w.writerows(rows)
print('calls',len(rows),'original',sum(r['original_tokens'] for r in rows),'projected',sum(r['projected_tokens'] for r in rows),'removed',sum(r['original_tokens']-r['projected_tokens'] for r in rows),'events',sum(r['removed_events'] for r in rows))
