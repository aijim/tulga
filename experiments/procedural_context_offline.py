"""Reconstruct recorded planning contexts locally; no model or service calls."""
import csv,hashlib,json
from copy import deepcopy
from pathlib import Path
import tiktoken
from adapters.tau2.inspectable_reactive import ScopedInspector
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.event_agent import WorkplaceEventAgent
from runtime.unified import TaskRuntime
from tests.test_flat_reactive import Echo
from tests.test_hybrid_agent import FakeClient

base=Path('results/workplace_modes_20261205/runs/finance-create-10k-income-report/P')
records=json.loads((base/'inferences.json').read_text());runtime=TaskRuntime.load(base/'snapshot.json');runtime.frames['workplace'].status='active'
agent=WorkplaceEventAgent(FakeClient([]),CombinedBackend(Echo(),ScopedInspector()));runtime.registry=agent.runtime.registry;agent.runtime=runtime;agent._attach()
encoding=tiktoken.get_encoding('o200k_base');out=[]
for index in (2,3,4,5):
 record=records[index];original=json.loads(record['request_snapshot']['prompt']);revised=deepcopy(original)
 if index!=2:agent._project_skill_context('workplace',revised['context'])
 raw=json.dumps(original,ensure_ascii=False,default=str);new=json.dumps(revised,ensure_ascii=False,default=str)
 projected=[];restored=deepcopy(revised)
 if index!=2:
  for item in restored['context']['bindings']:
   if item.get('view')=='preview' and item.get('complete') is False:
    b=runtime.retrieve_binding('workplace',item['id']);projected.append(item['id']);old=next(x for x in original['context']['bindings'] if x['id']==b.id);assert b.value==old['value'];item.clear();item.update(old)
  assert restored==original
 result={'record':index,'purpose':record['purpose'],'provider_input_tokens':(record.get('response_snapshot',{}).get('usage') or {}).get('input_tokens'),'original_bytes':len(raw.encode()),'revised_bytes':len(new.encode()),'estimated_original_tokens_o200k':len(encoding.encode(raw,disallowed_special=())),'estimated_revised_tokens_o200k':len(encoding.encode(new,disallowed_special=())),'projected_bindings':len(projected),'projection_reconstructs_original':restored==original,'semantic_inputs_unchanged':index==2 and revised==original}
 out.append(result);print(json.dumps(result))
path=Path('research/benchmarks/procedural_context_offline_measurements.csv');path.parent.mkdir(parents=True,exist_ok=True)
with path.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
# Original interpretation explicitly declared eight values. Compare them with
# the final snapshot only when their contents are identical.
semantic=json.loads(records[2]['request_snapshot']['prompt'])['observation'];equal=0
for item in semantic:
 for b in runtime.find_bindings('workplace'):
  if b.name.endswith('_filing_text') and b.value==item:equal+=1;break
print('semantic declared inputs',len(semantic),'equal to recorded scoped bindings',equal)
