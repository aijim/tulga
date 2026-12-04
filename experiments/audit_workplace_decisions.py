"""Classify the frozen v8 decisions without invoking a model or exposing payloads."""
import json
import hashlib
from collections import defaultdict, Counter
from pathlib import Path

root=Path('results/workplace_event_live_v8')
snapshot=json.loads((root/'resume.json').read_text())['runtime_snapshot']
manager=snapshot['agent_state']['__event_manager__']

def category(frame, trace, failure):
    if failure:return 'rejected decision / recovery'
    if trace.get('purpose')=='task_decomposition':return 'task decomposition'
    proposal=trace.get('proposal') or {};kind=proposal.get('kind');name=proposal.get('name')
    if kind=='complete_task':return 'completion and lifecycle'
    if name=='request_reply':return 'request generation and acquisition'
    if '__collect_' in frame and kind=='resolve_binding':return 'reply interpretation and binding'
    if '__prepare_rocketchat' in frame:return 'recipient discovery and authentication'
    if '__download_catalog' in frame or '__extract_catalog' in frame:return 'catalog retrieval and extraction'
    if '__reconcile_requests' in frame:return 'reconciliation and temporary evidence'
    if '__calculate_report' in frame:return 'report calculation and formatting'
    if '__save_report' in frame:return 'artifact writing and verification'
    return 'other'

rows=[]
prompts=[]
for is_failure, entries in ((False,manager.get('decisions',[])),(True,manager.get('failures',[]))):
    for entry in entries:
        trace=entry.get('trace') or {};usage=trace.get('usage') or {};proposal=trace.get('proposal') or {}
        if isinstance(trace.get('prompt'),dict):prompts.append(trace['prompt'])
        rows.append({'trace_id':trace.get('id'),'frame':entry.get('frame'),'purpose':trace.get('purpose'),'category':category(entry.get('frame') or '',trace,is_failure),
                     'decision':proposal.get('kind'),'action':proposal.get('name'),'rejected':is_failure,
                     'input_tokens':usage.get('input_tokens') or 0,'output_tokens':usage.get('output_tokens') or 0,
                     'reasoning_tokens':usage.get('reasoning_tokens')})
groups=defaultdict(lambda:{'calls':0,'input_tokens':0,'output_tokens':0})
for row in rows:
    group=groups[row['category']];group['calls']+=1;group['input_tokens']+=row['input_tokens'];group['output_tokens']+=row['output_tokens']
work=snapshot['agent_state']['__workplace_events__'];actions=Counter(t.get('action') for t in work.get('timeline',[]) if t.get('event')=='action_started')
audit={'source':'resume.json; successful and rejected model traces, not ordered chronologically across lists',
       'model_calls':len(rows),'groups':dict(groups),'native_action_starts':dict(actions),'rows':rows}
(root/'decision_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
lines=['# Equipment-task decision audit','','The frozen v8 trace contains one decomposition call and 46 action-selection calls, including two rejected proposals. Categorization uses each recorded frame and decision; rejected calls are grouped separately. A category describes the primary purpose of a call, and a single decision may have more than one purpose.','', '| Primary purpose | Calls | Input tokens | Output tokens |','|---|---:|---:|---:|']
for name,g in groups.items():lines.append(f'| {name} | {g["calls"]} | {g["input_tokens"]:,} | {g["output_tokens"]:,} |')
lines+=['',f'Total: {len(rows)} calls, {sum(r["input_tokens"] for r in rows):,} input tokens and {sum(r["output_tokens"] for r in rows):,} output tokens. Counts are provider-reported usage captured by the agent; coworker and evaluator calls are excluded. `decision_audit.json` contains one record per invocation, without prompt contents or credentials.','', 'The four recipient-specific request decisions and four subsequent semantic interpretation decisions are similar, but the interpretation decisions carry different evidence. Four additional completion decisions followed the reply binding resolutions. They are candidates for a parameterized collection procedure and deterministic lifecycle handling, not proof that all 12 calls can be eliminated safely. Routing of the four replies and scheduling did not require separate model calls.','', 'The trace does not show a deterministic aggregation tool or composite skill invocation. The model generated the calculation and report text, and the runtime wrote and reread files; the independently checked arithmetic does not prove that the model used deterministic computation. Reconciliation and report preparation also used temporary files and binding resolution; their safety and semantic content need to be preserved if optimized.','', 'The registered `collect_information` skill already creates one child per recipient, uses deterministic fan-out, independently waits, invokes semantic interpretation per reply, and collects results. It currently uses the skill executor’s `send_message`/`message_received` interface, not the workplace bridge’s `request_reply`/`tool_result` continuations. The sequential composite executor supports external continuation and expressions but is not the workplace parallel collection controller. Registration alone is not evidence of live use.','', 'Input contexts repeatedly include action definitions and task constraints, and active-frame contexts include previously recorded local observations. Exact repeated components are estimated below; the net savings of a different procedure require a matched execution, including all interpretation and recovery calls.']
try:
 import tiktoken
 enc=tiktoken.get_encoding('o200k_base'); lines+=['','Local token estimates for repeated exact components (using sanitized saved prompts and `o200k_base`; repeated means identical to an earlier value in the same component, not necessarily removable):','','| Component | Total estimated tokens | Repeated estimated tokens |','|---|---:|---:|']
 for key in ('instruction','output_json_schema','available_actions','constraints','parent_goal','goal','bindings','active_history','recent_observations'):
  seen=set();total=dup=0
  for prompt in prompts:
   item=prompt.get(key) if key in ('instruction','output_json_schema') else (prompt.get('context') or {}).get(key)
   if item is None:continue
   text=json.dumps(item,ensure_ascii=False,sort_keys=True,default=str);token_count=len(enc.encode(text));digest=hashlib.sha256(text.encode()).digest();total+=token_count
   if digest in seen:dup+=token_count
   seen.add(digest)
  lines.append(f'| {key} | {total:,} | {dup:,} |')
 lines+=['','These component totals are local estimates, not provider-billed attribution. Cross-component overlaps are not counted, serialization costs are omitted, and repeated instructions or constraints may still be necessary.']
except ImportError:lines+=['','Local tokenizer unavailable; component estimates omitted.']
lines+=['','## Controlled procedure regression','','The existing collection skill was tested with a preinstalled, parameterized plan for four recipients. It issued four messages without per-recipient planning calls, restored after the first reverse-order reply, interpreted four replies with four scripted model calls, and used the existing calculation skill to sum the returned numeric `value` fields in integer minor units. Missing or nonnumeric fields fail rather than silently summing. This adds generic record-field aggregation to the existing calculation skill.','', 'The comparison is directional, not a matched benchmark: v8 used four request-generation calls, four interpretation/binding calls and four completion calls, whereas this controlled skill test used four scripted interpretation calls after a preinstalled plan. It used a simulated messenger, not the workplace adapter; it does not measure real model tokens, setup calls, error recovery, task correctness, or official score. A workplace-specific comparison requires connecting the existing collection continuation to workplace actions and then executing a separate frozen run.']
Path('WORKPLACE_DECISION_AUDIT.md').write_text('\n'.join(lines)+'\n')
