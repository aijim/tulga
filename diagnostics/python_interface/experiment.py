"""Four-condition representation/action diagnostic over saved τ² decision prefixes."""
import argparse,ast,json,os,re,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from agent.model_client import OpenAIResponsesClient
from tau2.runner import build_environment
from diagnostics.symbolic.reference_experiment import CASES,evaluate
from diagnostics.symbolic.computation_experiment import get_case as get_count
from diagnostics.symbolic.refund_experiment import get_case as get_refund
from runtime.python_interface.core import Interpreter,aliases,render_context
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.expression import evaluate as expr_eval
from diagnostics.symbolic.pin import verify_benchmark_revision

OUT=Path('results/python_interface');MODES=('P0','P1','P2','P3')
def parse_json(text):
 t=text.strip();m=re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```',t);return json.loads(m.group(1) if m else t)
def parse_code(text):
 t=text.strip();m=re.fullmatch(r'```(?:python)?\s*([\s\S]*?)\s*```',t);return m.group(1) if m else t

def reference_case(c,mode,client):
 env=build_environment('retail');tool=next(t for t in env.get_tools() if t.name==c['tool_name']);bindings=[{'id':b['id'],'name':b['name'],'value':b['value']} for b in c['bindings']];amap=aliases(bindings);variables={name:b['value'] for name,b in amap.items()};schema=tool.openai_schema;py_state=mode in ('P1','P3');py_action=mode in ('P2','P3')
 inputs=list(schema['function']['parameters'].get('properties',{}));action={tool.name:inputs}
 state=render_context('Prepare arguments for '+tool.name,[],bindings,action) if py_state else {'bindings':[{ 'variable':n,**b} for n,b in amap.items()]}
 rule=('Use only visible information and the provided tool schema. Return ONLY Python statements, calling the named action exactly once with keyword arguments. Binding variables are available directly. JSON objects may use attribute access for fields or bracket notation. You may assign variables and use bounded list comprehensions. Do not import or call unlisted functions.' if py_action else 'Use only visible information and the provided tool schema. Return ONLY JSON {"name":"tool name","arguments":{...}}. Arguments may contain literal values or references {"$ref":{"binding":"original binding id","path":[...]}}.')
 prompt={'instruction':rule,'policy':env.get_policy(),'tool_schema':schema,'visible_conversation':c['conversation'],'state':state}
 record={'case_id':c['case_id'],'condition':mode,'task_id':c['task_id'],'prompt':prompt,'review_status':'pending_independent_review'};start=time.monotonic()
 try:
  reply=client.complete(json.dumps(prompt,ensure_ascii=False));record.update(output=reply.text,usage={'input_tokens':reply.input_tokens,'output_tokens':reply.output_tokens,'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens')},latency=reply.latency_seconds,model=(reply.raw or {}).get('model'))
  if py_action:
   code=parse_code(reply.text);action_calls=[]
   def capture(**kw):action_calls.append(kw);return {'submitted':True}
   machine=Interpreter(variables,{tool.name:capture});machine.evaluate(code)
   if len(action_calls)!=1:raise ValueError('exactly one action required')
   proposal={'name':tool.name,'arguments':action_calls[0]};record['python_assignments']=machine.assignments;record['python_sources']=machine.sources
   tree=ast.parse(code);record['binding_variables_used']=sorted(set(n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and n.id in variables));record['identifier_transcription_check']='requires manual provenance review'
  else:proposal=parse_json(reply.text)
  record['proposal']=proposal;record['evaluation']=evaluate(c,'R2' if not py_action else 'R1',proposal,tool)
 except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}'
 record['elapsed_seconds']=time.monotonic()-start;return record

def computation_case(kind,mode,client):
 case=get_count() if kind=='count' else get_refund();values={'product':case['product']} if kind=='count' else case['values'];bindings=[{'id':k,'name':'observed '+k,'value':v} for k,v in values.items()];py_state=mode in ('P1','P3');py_action=mode in ('P2','P3');state=render_context(case['question'],[],bindings,{}) if py_state else {'bindings':bindings}
 task='Compute the number of available product variants.' if kind=='count' else 'Compute replacement total minus original total for the requested exchange.'
 common='Return only an assignment answer = <expression>. Data objects are directly accessible as named variables; dict fields support attribute or subscript access. Supported: list comprehensions over lists or dictionary .values(), len, sum, arithmetic, comparisons, conditions, list/dict access. No imports or loops.' if py_action else 'Return only JSON {"answer": expression_or_number}. Expression grammar: {"ref":{"binding":"id","path":[...]}} or {"op":"name","args":[...]}; literals and lists allowed. Operations: get_field(value,path), select(collection,path), filter(collection,path,equals), count(collection), sum(collection), add(a,b), subtract(a,b), multiply(a,b), divide(a,b), compare(a,b,operator).'
 prompt={'instruction':task+' '+common,'question':case['question'],'visible_prior_context':case.get('visible_context',[]),'state':state};r={'case_id':kind,'condition':mode,'prompt':prompt,'review_status':'pending_independent_review'};start=time.monotonic()
 try:
  reply=client.complete(json.dumps(prompt,ensure_ascii=False));r.update(output=reply.text,usage={'input_tokens':reply.input_tokens,'output_tokens':reply.output_tokens,'reasoning_tokens':((reply.raw or {}).get('usage',{}).get('output_tokens_details') or {}).get('reasoning_tokens')},latency=reply.latency_seconds,model=(reply.raw or {}).get('model'))
  if py_action:
   code=parse_code(reply.text);machine=Interpreter(values);machine.evaluate(code);answer=machine.env['answer'];r['sources']=machine.sources
   r['bindings_used']=sorted({n.id for n in ast.walk(ast.parse(code)) if isinstance(n,ast.Name) and n.id in values})
  else:
   proposal=parse_json(reply.text);store=ExecutionBindings()
   for k,v in values.items():store.create({'id':k,'name':k});store.resolve(k,v,{'source':'visible observation'})
   answer=expr_eval(proposal['answer'],store);r['proposal']=proposal
  from decimal import Decimal
  expected=case['expected_count'] if kind=='count' else case['expected_difference'];r['runtime_result']=str(answer);r['numeric_match']=Decimal(str(answer))==Decimal(str(expected))
 except Exception as exc:r['error']=f'{type(exc).__name__}: {exc}'
 r['elapsed_seconds']=time.monotonic()-start;return r

def main():
 p=argparse.ArgumentParser();p.add_argument('--model',default='gpt-4.1-mini');p.add_argument('--workers',type=int,default=5);p.add_argument('--limit',type=int);a=p.parse_args();verify_benchmark_revision();client=lambda:OpenAIResponsesClient(os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),a.model,os.environ['OPENAI_API_KEY']);cases=[json.loads(x) for x in CASES.read_text().splitlines() if x][:a.limit];OUT.mkdir(parents=True,exist_ok=True)
 jobs=[('reference',c,m) for c in cases for m in MODES]+[('computation',k,m) for k in ('count','refund') for m in MODES]
 def job(group,case,mode):
  r=reference_case(case,mode,client()) if group=='reference' else computation_case(case,mode,client());name=r['case_id'];(OUT/f'{group}_{name}_{mode}.json').write_text(json.dumps(r,indent=2,ensure_ascii=False,default=str));return group,name,mode
 with ThreadPoolExecutor(max_workers=a.workers) as pool:
  for f in as_completed([pool.submit(job,*j) for j in jobs]):print('Completed',f.result(),flush=True)
if __name__=='__main__':main()
