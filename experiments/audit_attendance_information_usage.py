"""Summarize recorded attendance information visibility without publishing values."""
import csv
import json
import socket
from collections import Counter
from pathlib import Path

socket.socket.connect=lambda *a,**kw: (_ for _ in ()).throw(OSError('offline'))
import tiktoken

ROOT=Path('results/attendance_derived_fix_continuation_20261206/runs/hr-check-attendance-multiple-days-department-with-chat/R')
OUTPUT=Path('research/attendance_information_usage.csv')
ENC=tiktoken.get_encoding('o200k_base')

def serialize(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),default=str)
def count(value):return len(ENC.encode(serialize(value),disallowed_special=()))

def main():
 records=json.loads((ROOT/'inferences.json').read_text());snapshot=json.loads((ROOT/'trajectory.json').read_text())['runtime_snapshot']
 prompts=[json.loads(r['request_snapshot']['prompt']) for r in records]
 decisions=[json.loads((r.get('response_snapshot') or {}).get('text') or '{}') for r in records]
 objects=snapshot['agent_state']['__information__']['objects'];bindings=snapshot['bindings']+snapshot['archived_bindings'];by_ref={b['data_ref']:b for b in bindings if b.get('data_ref')}
 rows=[]
 for index,(ref,obj) in enumerate(objects.items()):
  binding=by_ref.get(ref);bid=binding['id'] if binding else '';shown=[];full=0;estimated=0;duplicate=0;dup_tokens=0
  for call,prompt in enumerate(prompts):
   view=next((v for v in prompt.get('bindings',[]) if v.get('id')==bid),None) if bid else None
   if not view:continue
   shown.append(call);full+=view.get('complete') is True
   if 'value' not in view:continue
   val=view['value'];estimated+=count(val);encoded=serialize(val)
   if len(encoded)<40:continue
   for event in prompt.get('history',[]):
    if not isinstance(event,dict):continue
    for field in ('result','event'):
     if field not in event:continue
     value=event[field];value=value.get('value',value) if isinstance(value,dict) else value
     if serialize(value)==encoded:duplicate+=1;dup_tokens+=count(value)
  uses=[]
  for call,decision in enumerate(decisions):
   args=decision.get('arguments') or {}
   for field in ('binding','right_binding'):
    if bid and args.get(field)==bid:uses.append(f'{call}:{decision.get("name")}:{field}')
  rows.append({'object_index':index,'binding':bid or '(no binding)','description':obj.get('description',''),'data_type':obj.get('data_type',''),'storage':obj.get('storage',''),'shown_calls':','.join(map(str,shown)),'shown_count':len(shown),'complete_views':full,'local_binding_value_tokens':estimated,'exact_history_duplicate_pairs':duplicate,'local_duplicate_value_tokens':dup_tokens,'direct_binding_inputs':';'.join(uses)})
 fields=list(rows[0])
 with OUTPUT.open('w',encoding='utf-8',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');writer.writeheader();writer.writerows(rows)
 print('Recorded',len(rows),'objects and',len(records),'model decisions; local token estimates, not billed usage')
 for row in rows:print(row['object_index'],row['binding'],row['description'],'shown',row['shown_count'],'value tokens',row['local_binding_value_tokens'],'duplicate tokens',row['local_duplicate_value_tokens'],'direct inputs',row['direct_binding_inputs'])
if __name__=='__main__':main()
