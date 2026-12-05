import json,tiktoken,collections
from pathlib import Path
enc=tiktoken.get_encoding('o200k_base');root=Path('results/controlled_tau2_smoke_20261205_revised')
for mode in ('full_history','compact_optional'):
 d=json.loads((root/f'0_{mode}.json').read_text());record=json.loads((root/f'0_{mode}_inferences.json').read_text());recs=[x for x in record if x['purpose']=='agent_decision' and x['status']=='completed'];cs=d['calls']; print('\nCONDITION',mode,'calls',len(cs),'inference',len(recs)); sums=collections.Counter()
 for i,(c,r) in enumerate(zip(cs,recs)):
  p=c['actual_prompt']; req=json.loads(r['request_snapshot']['prompt']);same=(req==p)
  comps={k:len(enc.encode(json.dumps(p.get(k),ensure_ascii=False,default=str))) for k in ('instruction','goal','constraints','available_actions','bindings','history')};
  for k,v in comps.items():sums[k]+=v
  print('call',i+1,'provider',r['response_snapshot']['usage']['input_tokens'],'localtotal',len(enc.encode(json.dumps(p,ensure_ascii=False,default=str))),'bindings',comps['bindings'],'history',comps['history'],'goal',comps['goal'],'actions',comps['available_actions'],'same',same)
 print('component averages', {k:round(v/len(cs),1) for k,v in sums.items()})
