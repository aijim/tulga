"""Offline structural analysis of saved local outputs; never executes model decisions."""
import collections,json,re,socket
from pathlib import Path
socket.socket.connect=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('offline'));socket.socket.connect_ex=socket.socket.connect
from runtime.unified.core import Action,ActionRegistry,TaskRuntime
from runtime.unified.skills import SkillExecutor,SkillPlanner

def main():
 run=json.loads(Path('results/local_decision_evaluation_20261205/runtime_comparison.json').read_text());cases={c['id']:c for c in json.loads(Path('experiments/local_decision_cases.json').read_text())['cases']};contexts={x['case']:x for x in json.loads(Path('results/local_decision_evaluation_20261205/runtime_contexts.json').read_text())}
 rows=[];summary=collections.defaultdict(lambda:collections.Counter())
 for rec in run['records']:
  condition=rec['condition'];case=cases[rec['case']];pre=rec['preliminary'];entry={'case':rec['case'],'split':rec['split'],'condition':condition,'input_tokens':rec['input_tokens'],'output_tokens':rec['output_tokens']}
  if condition=='L3':
   valid=False;first=None;coverage=None;error=None
   try:
    raw=re.sub(r'^```(?:json)?\s*|\s*```$','',rec['response'].strip());plan=json.loads(raw)
    reg=ActionRegistry()
    for a in contexts[rec['case']]['actions']:reg.register(Action(a['name'],lambda **kw:{},a['inputs'],'dict'))
    validated=SkillExecutor(TaskRuntime(reg),SkillPlanner(None)).validate_plan(plan);valid=True
    if validated.steps:
     st=validated.steps[0]
     if st.skill=='native_action':first=st.inputs.get('name')
    if rec['case']=='procedure':
     steps=validated.steps
     coverage=bool(len(steps)>=2 and steps[0].skill=='native_action' and steps[0].inputs.get('name')=='read_file' and steps[1].skill=='native_action' and steps[1].inputs.get('name')=='write_file' and steps[0].id in steps[1].depends_on and steps[1].inputs.get('arguments',{}).get('content')=={'$output':steps[0].output})
   except Exception as exc:error=type(exc).__name__
   entry.update(plan_valid=valid,first_native_action=first,first_action_match=bool(valid and first in case['expected']),dependency_coverage=coverage,error_class=error)
  else:
   entry.update(valid_action=pre['valid_action'],valid_arguments=pre['valid_arguments'],structural_decision_match=pre['decision_match'],reference_selected=pre.get('reference_selected',False),selected_name=pre.get('selected_name'))
  rows.append(entry);s=summary[condition];s['cases']+=1;s['input_tokens']+=rec['input_tokens'];s['output_tokens']+=rec['output_tokens']
  if condition=='L3':s['plan_valid']+=int(entry['plan_valid']);s['first_action_match']+=int(entry['first_action_match'])
  else:s['valid_action']+=int(entry['valid_action']);s['valid_arguments']+=int(entry['valid_arguments']);s['structural_match']+=int(entry['structural_decision_match']);s['reference_selected']+=int(entry['reference_selected'])
 print(json.dumps({'kind':'structural analysis of local model decisions; no actions or official evaluation','summary':{k:dict(v) for k,v in summary.items()},'cases':rows},indent=2))
if __name__=='__main__':main()
