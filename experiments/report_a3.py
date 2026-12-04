"""Summarize hierarchical regression and actual task-frame activity."""
import json,statistics,os
from pathlib import Path
import tiktoken
enc=tiktoken.get_encoding('o200k_base');rows=[];root=Path(os.environ.get('A3_RESULTS','results/a3_regression'))
for path in sorted(root.glob('[0-4].json')):
 r=json.loads(path.read_text());snap=r.get('runtime_snapshot') or {};memory=(snap.get('agent_state') or {}).get('__a3__') or {};archived=memory.get('archived_messages') or {};lifecycle=r.get('lifecycle') or [];calls=r.get('calls') or []
 rows.append({'task_id':r['task_id'],'official_reward':(r.get('metrics') or {}).get('official_reward'),'error':r.get('error'),'agent_errors':r.get('errors'),'input_tokens':(r.get('metrics') or {}).get('input_tokens'),'output_tokens':(r.get('metrics') or {}).get('output_tokens'),'calls':len(calls),'task_planner_calls':sum(c.get('kind')=='task_planning' for c in calls),'action_planner_calls':sum(c.get('kind')=='action_planning' for c in calls),'frames_created':sum(x['event']=='created' for x in lifecycle),'frames_completed':sum(x['event']=='completed' for x in lifecycle),'exported_bindings':sum(len(x.get('outputs',[])) for x in lifecycle if x['event']=='completed'),'archive_retrievals':sum(x['event']=='archive_retrieved' for x in lifecycle),'archived_local_tokens_estimate':sum(len(enc.encode(json.dumps(v,ensure_ascii=False))) for v in archived.values()),'composite_starts':sum(x['status']=='started' for x in (r.get('skill_calls') or [])),'composite_completions':sum(x['status']=='completed' for x in (r.get('skill_calls') or [])),'latency_seconds':(r.get('metrics') or {}).get('latency_seconds')})
(root/'summary.json').write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))
