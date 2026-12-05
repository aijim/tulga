"""Summarize a completed local probe without copying raw responses."""
import collections,json
from pathlib import Path
x=json.loads(Path('results/local_decision_evaluation_20261205/full.json').read_text());summary={};rows=[]
for a in x['records']:
 s=a['score'];manual=bool(s['decision_match']);reason=None
 if a['case']=='clarification' and a['condition']=='L2' and manual:
  manual=False;reason='question contrasts transfer with return rather than exchange with return'
 usable=manual and (a['condition']!='L3' or bool(s.get('plan_valid')))
 rows.append({'case':a['case'],'split':a['split'],'condition':a['condition'],'valid_action':s['valid_action'],'type_shape_valid':s['valid_arguments'],'structural_match':s['decision_match'],'manual_action_match':manual,'usable_under_tested_schema':usable,'plan_valid':s.get('plan_valid'),'reference_selected':s.get('reference_selected',False),'dependency_coverage':s.get('dependency_coverage'),'input_tokens':a['input_tokens'],'output_tokens':a['output_tokens'],'manual_reason':reason})
for cond in ['L0','L1','L2','L3']:
 subset=[a for a in rows if a['condition']==cond];summary[cond]={'cases':len(subset),'valid_action':sum(a['valid_action'] for a in subset),'type_shape_valid':sum(a['type_shape_valid'] for a in subset),'structural_match':sum(a['structural_match'] for a in subset),'manual_action_match':sum(a['manual_action_match'] for a in subset),'usable_under_tested_schema':sum(a['usable_under_tested_schema'] for a in subset),'plan_valid':sum(bool(a['plan_valid']) for a in subset) if cond=='L3' else None,'reference_selected':sum(a['reference_selected'] for a in subset),'input_tokens':sum(a['input_tokens'] for a in subset),'output_tokens':sum(a['output_tokens'] for a in subset)}
print(json.dumps({'kind':'post-hoc diagnostic summary; L3 is not actual TULGA procedural schema','model':x['model'],'cases':rows,'summary':summary},indent=2))
