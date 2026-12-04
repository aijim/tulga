"""Forced expression construction probe, separate from whether computation is selected."""
import json,time
from decimal import Decimal
from pathlib import Path
from tau2.data_model.message import SystemMessage,UserMessage
from tau2.runner import build_environment
from tau2.utils.llm_utils import generate,extract_json_from_llm_response
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.expression import evaluate
from diagnostics.symbolic.refund_experiment import get_case
from diagnostics.symbolic.pin import verify_benchmark_revision

def main():
 verify_benchmark_revision();case=get_case();store=ExecutionBindings()
 for k,v in case['values'].items():store.create({'id':k,'name':k});store.resolve(k,v,{'source':case['source']})
 instruction=('Construct a JSON expression for the net price difference (replacement total minus original total) relevant to the user request. Return only {"expression":...}. '
 'Grammar: expression is an integer, string, boolean, null, list, {"decimal":"12.34"}, {"ref":{"binding":"id","path":[...]}} or {"op":"name","args":[...]}. '
 'Operations: get_field(value,path), select(collection,path), filter(collection,path,equals), count(collection), sum(collection), add(a,b), subtract(a,b), multiply(a,b), divide(a,b), compare(a,b,operator). '
 'Object keys are strings and array indices are integers. filter is equality filtering. Arithmetic uses decimal values. Use only visible data; do not guess.')
 data={'instruction':instruction,'question':case['question'],'visible_context':case['visible_context'],'bindings':case['values']}
 msgs=[SystemMessage(role='system',content=build_environment('retail').get_policy()),UserMessage(role='user',content=json.dumps(data,ensure_ascii=False))]
 out=Path('results/expression_probe');out.mkdir(parents=True,exist_ok=True)
 for trial in range(3):
  r={'trial':trial,'case_id':case['id'],'model':'openai/gpt-4.1-mini','prompt':[m.model_dump(mode='json',exclude_none=True) for m in msgs],'scope':'forced construction; source and mathematical reasoning pending independent review','expected_difference':case['expected_difference']};start=time.monotonic()
  try:
   reply=generate(model='openai/gpt-4.1-mini',messages=msgs,temperature=0,seed=trial,num_retries=2,call_name='expression_probe');r.update(output=reply.content,usage=reply.usage)
   proposal=json.loads(extract_json_from_llm_response(reply.content or ''));r['expression']=proposal['expression'];value=evaluate(proposal['expression'],store);r['runtime_result']=str(value);r['numeric_match']=Decimal(str(value))==Decimal(case['expected_difference'])
  except Exception as exc:r['error']=f'{type(exc).__name__}: {exc}'
  r['elapsed_seconds']=time.monotonic()-start;(out/f'{trial}.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));print('Completed',trial,r.get('error'),flush=True)
if __name__=='__main__':main()
