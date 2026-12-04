"""Offline component estimates; no model calls. Estimates are not additive billing."""
import csv,json,collections
from pathlib import Path
import tiktoken
enc=tiktoken.get_encoding('cl100k_base')
def tok(x):return len(enc.encode(json.dumps(x,ensure_ascii=False,separators=(',',':'),default=str)))
out=Path('results/workplace_state_audit');out.mkdir(exist_ok=True)
rows=[];counts=collections.Counter(); totals=collections.Counter()
for f in sorted(Path('results/workplace_plus/W2plus').glob('*/trace.json')):
 d=json.loads(f.read_text())
 for i,c in enumerate(d['calls'],1):
  p=c.get('prompt',{});ctx=p.get('active_context',{});parts={'instruction':p.get('instruction'),'policy':p.get('policy'),'root_goal':p.get('root_goal'),'capabilities':p.get('native_actions'),'user_interactions':p.get('user_interactions'),'local_history':p.get('local_history'),'bindings':ctx.get('bindings'),'runtime_history':ctx.get('active_history'),'remaining_context':{k:v for k,v in ctx.items() if k not in ('bindings','active_history')},'task_contract':p.get('task_contract'),'archives':p.get('archived_frames')}; measures={k:tok(v) for k,v in parts.items()}; provider=(c.get('usage') or {}).get('prompt_tokens');row={'task':f.parent.name,'call':i,'purpose':c.get('kind'),'provider_input':provider,'local_full':tok(p),**measures};rows.append(row);counts[c.get('kind')]+=1;totals.update(measures)
  for e in ctx.get('active_history',[]):counts['history:'+str(e.get('kind'))]+=1
 for i,c in enumerate(d.get('vision_calls',[]),1):rows.append({'task':f.parent.name,'call':i,'purpose':'vision','provider_input':c.get('input_tokens'),'local_full':'','instruction':tok(c.get('prompt',''))})
with (out/'calls.csv').open('w',newline='') as g:
 w=csv.DictWriter(g,fieldnames=['task','call','purpose','provider_input','local_full','instruction','policy','root_goal','capabilities','user_interactions','local_history','bindings','runtime_history','remaining_context','task_contract','archives']);w.writeheader();w.writerows(rows)
(out/'summary.json').write_text(json.dumps({'counts':counts,'component_estimates':totals,'planner_calls':len([r for r in rows if r['purpose']!='vision']),'vision_calls':len([r for r in rows if r['purpose']=='vision'])},indent=2));print((out/'summary.json').read_text())
