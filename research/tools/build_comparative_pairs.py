"""Build source-indexed matched pairs; no model calls and no raw trace content."""
import csv,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
with (ROOT/'research/task_failure_matrix.csv').open(newline='') as f: rows=list(csv.DictReader(f))
by={r['supporting_log_reference']:r for r in rows}
out=[]
def full(s):
 if s in ('1','1.0','true'): return True
 if s in ('0','0.0','false'): return False
 m=re.fullmatch(r'(\d+)/(\d+)',s)
 return int(m[1])==int(m[2]) if m and int(m[2]) else None
def add(group,left,right,note):
 if left not in by or right not in by:return
 a,b=by[left],by[right]; aa,bb=full(a['official_score']),full(b['official_score'])
 if aa is None or bb is None: result='comparison invalid or unavailable'
 elif aa and bb: result='both succeeded'
 elif aa: result='baseline succeeded, TULGA failed'
 elif bb: result='TULGA succeeded, baseline failed'
 elif re.fullmatch(r'\d+/\d+',a['official_score']) and int(a['official_score'].split('/')[0])>0 and re.fullmatch(r'\d+/\d+',b['official_score']) and int(b['official_score'].split('/')[0])>0: result='both partially succeeded'
 else: result='both failed to achieve full official success'
 out.append(dict(group=group,task_id=a['task_id'],benchmark=a['benchmark'],baseline_condition=a['condition'],tulga_condition=b['condition'],baseline_score=a['official_score'],tulga_score=b['official_score'],baseline_runtime=a['runtime_status'],tulga_runtime=b['runtime_status'],official_outcome=result,baseline_record=left,tulga_record=right,comparability_note=note))
for a in rows:
 p=a['supporting_log_reference']
 if re.fullmatch(r'results/workplace_heldout_v1/[^/]+/history/evaluation.json',p): add('workplace held-out',p,p.replace('/history/','/skill/'),'Different controllers; official score is not independent correctness.')
for task in ('pm-update-gitlab-issue-from-plane-status','pm-check-backlog-update-issues'):
 p=f'results/workplace_heldout_v1/{task}/history; results/workplace_heldout_v1/selection.json'
 q=p.replace('/history;', '/skill;')
 add('workplace held-out',p,q,'Both environment initializations failed; no agent task score.')
for a in rows:
 p=a['supporting_log_reference']; m=re.fullmatch(r'results/broad_retail/A0_(\d+)\.json',p)
 if m:add('tau2 broad retail',p,f'results/broad_retail/A1_{m[1]}.json','Same frozen benchmark study; different architecture interfaces and trajectories.')
 m=re.fullmatch(r'results/frozen_matrix_matched/A0_(mini|sol|astra)_(\d+)\.json',p)
 if m:add('tau2 frozen matrix',p,f'results/frozen_matrix_matched/A1_{m[1]}_{m[2]}.json','Compare within the same model and task only.')
for stem in ('retail0','retail_second','airline','airline_second','telecom','telecom_second'):
 right=f'results/cross_benchmark/tau2_{stem}_t1_retest.json' if stem=='retail0' else f'results/cross_benchmark/tau2_{stem}_t1.json'
 add('tau2 v0.1 pilot',f'results/cross_benchmark/tau2_{stem}_b1.json',right,'Baseline and T1 expose different action interfaces; initial retest is frozen separately.')
for stem in ('','second_'):
 left=f'results/cross_benchmark/appworld_{stem}b1_rate_retest.json' if stem else 'results/cross_benchmark/appworld_b1.json'
 right=f'results/cross_benchmark/appworld_{stem}t1_rate_retest.json' if stem else 'results/cross_benchmark/appworld_t1_retest2.json'
 add('AppWorld pilot',left,right,'Sequential retries and provider failures; model and capability differences must be checked.')
for scenario,t in [('cellular_off','toolsandbox_t1'),('get_cellular','toolsandbox_second_t1')]:
 add('ToolSandbox same-model pilot',f'results/cross_benchmark/toolsandbox_responses_{scenario}/run.json',f'results/cross_benchmark/{t}/run.json','Similarity is continuous; no binary success threshold imposed. Interfaces differ.')
cols=['group','task_id','benchmark','baseline_condition','tulga_condition','baseline_score','tulga_score','baseline_runtime','tulga_runtime','official_outcome','baseline_record','tulga_record','comparability_note']
with (ROOT/'research/paired_outcomes.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(out)
print('pairs',len(out))
from collections import Counter
for group in sorted({r['group'] for r in out}): print(group,dict(Counter(r['official_outcome'] for r in out if r['group']==group)))
