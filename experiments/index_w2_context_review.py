"""Index decisions made with partial binding views; does not infer sufficiency."""
import csv,json
from pathlib import Path
rows=[]
for trace in sorted(Path('results/workplace_w2').glob('*/trace.json')):
 data=json.loads(trace.read_text())
 for index,call in enumerate(data.get('calls',[]),1):
  context=call.get('prompt',{}).get('active_context',{})
  partial=[b for b in context.get('bindings',[]) if b.get('complete') is False or b.get('view') in ('preview','schema','semantic','identity')]
  if not partial:continue
  try:decision=json.loads(call.get('output',''))
  except (TypeError,ValueError):decision={}
  rows.append({'task':trace.parent.name,'call':index,'kind':decision.get('kind',''),'action':decision.get('name',''),'partial_binding_ids':';'.join(str(b.get('id')) for b in partial),'binding_views':';'.join(str(b.get('view')) for b in partial),'requires_independent_review':'yes'})
out=Path('results/workplace_plus/w2_context_decision_index.csv')
with out.open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['task','call','kind','action','partial_binding_ids','binding_views','requires_independent_review']);w.writeheader();w.writerows(rows)
print(f'{len(rows)} decisions indexed in {out}; this is not a context-sufficiency classification')
