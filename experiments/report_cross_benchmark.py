"""Summarize saved cross-benchmark records without model or evaluator calls."""
import json
from pathlib import Path

ROOT=Path('results/cross_benchmark')
def usage(calls):
 metrics={};missing={}
 for key,alias in [('input_tokens','prompt_tokens'),('output_tokens','completion_tokens'),('reasoning_tokens','reasoning_tokens')]:
  values=[]
  for c in calls:
   u=c.get('usage') or {};v=u.get(key,u.get(alias))
   if v is None and key=='reasoning_tokens':v=(u.get('completion_tokens_details') or {}).get('reasoning_tokens')
   values.append(v if isinstance(v,int) else None)
  metrics[key]=sum(v for v in values if v is not None) if values else None
  missing[key]=sum(v is None for v in values)
 return {'known_totals':metrics,'missing_records':missing}
def main():
 rows=[]
 for path in sorted(ROOT.glob('tau2_*.json')):
  x=json.loads(path.read_text());calls=x.get('calls',[]);messages=x.get('simulation',{}).get('messages',[])
  actions=[t for m in messages for t in (m.get('tool_calls') or []) if t.get('requestor','assistant')=='assistant'];costs=[c.get('cost') for c in calls]
  rows.append({'file':path.name,'benchmark':'tau2','task':x.get('task'),'domain':x.get('domain'),'condition':x.get('condition'),'official':x.get('official_reward'),'termination':x.get('termination'),'error':x.get('error'),'calls':len(calls),'usage':usage(calls),'external_actions':len(actions),'invalid_decisions':sum(bool(c.get('error')) for c in calls),'agent_cost':sum(costs) if costs and all(isinstance(v,(int,float)) for v in costs) else None,'user_cost':x.get('simulation',{}).get('user_cost'),'elapsed_seconds':x.get('elapsed_seconds')})
 for path in sorted(ROOT.glob('appworld*.json')):
  x=json.loads(path.read_text())
  if x.get('condition') not in ('B1','T1','T2'):continue
  state=x.get('runtime_snapshot',{}).get('agent_state',{});flat=state.get('__flat_reactive__',{}).get('task',{});skills=state.get('__skills__',{});calls=x.get('calls') or flat.get('traces',[]) or skills.get('traces',[])
  rows.append({'file':path.name,'benchmark':'appworld','task':x.get('task'),'condition':x['condition'],'official':x.get('official_evaluation',{}).get('success'),'runtime_status':x.get('runtime_status',x.get('status',{}).get('status')),'world_completed':x.get('world_completed'),'error':x.get('error'),'calls':len(calls)+(1 if x.get('error','').startswith('RateLimitError') else 0),'usage':usage(calls),'external_actions':x.get('world_interactions'),'invalid_decisions':sum(bool(c.get('error')) for c in calls),'skill_errors':len(skills.get('errors',[])),'agent_cost':None,'elapsed_seconds':x.get('elapsed_seconds')})
 for path in sorted(ROOT.glob('toolsandbox*/run.json')):
  x=json.loads(path.read_text());calls=x.get('agent_calls',[])
  rows.append({'file':str(path.relative_to(ROOT)),'benchmark':'toolsandbox','task':x.get('scenario'),'condition':x.get('condition'),'agent_model':x.get('agent_model'),'official_similarity':x.get('official_similarity'),'milestone_similarity':x.get('milestone_similarity'),'minefield_similarity':x.get('minefield_similarity'),'runtime_status':x.get('runtime_status'),'error':x.get('error'),'calls':len(calls),'usage':usage(calls),'user_calls':len(x.get('user_calls',[])),'agent_cost':None,'elapsed_seconds':x.get('elapsed_seconds')})
 print(json.dumps(rows,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
