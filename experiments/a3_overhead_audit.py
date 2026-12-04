"""Offline frame and call-level audit; no semantic usefulness inferred."""
import csv,json,statistics
from collections import Counter
from pathlib import Path
import tiktoken
enc=tiktoken.get_encoding('o200k_base');out=Path('results/a3_overhead');out.mkdir(parents=True,exist_ok=True);frames=[];purposes=Counter();calltokens=Counter()
for path in sorted(Path('results/a3_scoped').glob('[0-4].json')):
 r=json.loads(path.read_text());snap=r['runtime_snapshot'];memory=snap['agent_state']['__a3__'];all_bindings={b['id']:b for b in snap['bindings']+snap['archived_bindings']};pending=snap['agent_state']['__skills__'].get('pending',{});events=r['lifecycle'];calls=r['calls'];created=[e for e in events if e['event']=='created'];used=set()
 by_frame={e['frame']:[] for e in created}
 for c in calls:
  p=c.get('prompt') or {};kind=c.get('kind');purpose='subtask_creation' if kind=='task_planning' else 'action_selection'
  try:decision=json.loads(c['output'].removeprefix('```json').removesuffix('```').strip())
  except Exception:decision={}
  if kind=='action_planning' and decision.get('kind')=='complete':purpose='completion_assessment'
  purposes[purpose]+=1;calltokens[purpose]+=(c.get('usage') or {}).get('prompt_tokens',0)
  fid=(p.get('active_context') or {}).get('active_task',{}).get('id')
  if kind=='task_planning':
   goal=decision.get('goal');match=next((e['frame'] for e in created if e['goal']==goal and e['frame'] not in used),None);fid=match
   if fid:used.add(fid)
  if fid in by_frame:by_frame[fid].append(c)
 for e in created:
  fid=e['frame'];completed=next((x for x in events if x['event']=='completed' and x['frame']==fid),None);outputs=(completed or {}).get('outputs',[]);history=(memory.get('archived_messages') or {}).get(fid,(memory.get('local_messages') or {}).get(fid,[]));actions=[x for x in pending.values() if x.get('frame')==fid];items=[all_bindings[x]['value'] for x in outputs if x in all_bindings]
  frames.append({'task_id':r['task_id'],'frame_id':fid,'goal':e['goal'],'status':'completed' if completed else 'active','native_actions':len(actions),'model_calls_associated':len(by_frame[fid]),'local_history_tokens_estimate':len(enc.encode(json.dumps(history,ensure_ascii=False))),'exported_value_tokens_estimate':len(enc.encode(json.dumps(items,ensure_ascii=False))),'export_count':len(outputs),'output_evidence':'has structured output' if outputs else 'no structured output','meaningful_independent_output':'requires independent review'})
with (out/'frames.csv').open('w',newline='') as f:
 writer=csv.DictWriter(f,fieldnames=list(frames[0]));writer.writeheader();writer.writerows(frames)
summary={'frames':len(frames),'completed':sum(x['status']=='completed' for x in frames),'completed_with_zero_actions':sum(x['status']=='completed' and x['native_actions']==0 for x in frames),'completed_with_one_action':sum(x['status']=='completed' and x['native_actions']==1 for x in frames),'completed_with_multiple_actions':sum(x['status']=='completed' and x['native_actions']>1 for x in frames),'invocation_classification':dict(purposes),'reported_input_tokens_by_purpose':dict(calltokens),'note':'Task-planning calls mapped by matching generated goal to frame; unmatched calls are excluded from per-frame counts. Semantic utility cannot be determined by action counts.'}
(out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
