import json
from pathlib import Path
D=json.load(open('results/controlled_tau2_smoke_20261205_revised/0_compact_optional.json'));r=D['runtime_snapshot'];cs=D['calls']; logs=r['agent_state']['__inspection_log__'];rec=r['receipts']
for n,l in enumerate(logs,1):
 ix=next(i for i,c in enumerate(cs) if isinstance(c.get('output'),str) and json.loads(c['output']).get('name')=='inspect_binding' and json.loads(c['output'])['arguments']['binding']==l['binding']);receipt=next(v for v in rec.values() if v.get('result',{}).get('execution_id')==l['execution_id']);outid=receipt['signature']['output_binding'];appear=[]
 for j in range(ix+1,len(cs)):
  p=cs[j]['actual_prompt'];bs=[b for b in p['bindings'] if b.get('id')==outid];hs=[h for h in p['history'] if h.get('action')=='inspect_binding' and h.get('arguments',{}).get('binding')==l['binding']]
  if bs or hs:appear.append((j+1,bool(bs),bool(hs)))
 print(n,'outputid',outid,'later prompts',appear)
