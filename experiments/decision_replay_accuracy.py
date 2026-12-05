"""Fixed recorded prompts; vary only instruction text, never execute decisions."""
import argparse,hashlib,json,os,time
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from experiments.controlled_recording import BudgetLedger,InferenceRecorder
from runtime.unified.redaction import redact

p=argparse.ArgumentParser();p.add_argument('--output-dir',required=True);a=p.parse_args();root=Path(a.output_dir);root.mkdir(parents=True,exist_ok=True);os.chmod(root,0o700)
if (root/'replay_inferences.json').exists():raise ValueError('refuse overwrite')
def read(path):return json.loads(Path(path).read_text())
def inf(task,index):
 a=read(f'results/accuracy_first_tau2_20261205/{task}_T1_inferences.json');return json.loads(next(e for e in a if e['id']==index)['request_snapshot']['prompt'])
cases={'retail27_conflict':inf('27',7),'retail5_confirmation':inf('5',14),'retail93_grounding':read('results/broad_retail/A1_93.json')['calls'][6]['prompt'],'workplace_mean':read('results/workplace_heldout_v1/ds-answer-spreadsheet-questions/skill/resume.json')['runtime_snapshot']['agent_state']['__skills__']['traces'][3]['prompt'],'appworld_completion':read('results/cross_benchmark/appworld_action_b119b1f_1_compact_signatures.json')['runtime_snapshot']['agent_state']['__flat_reactive__']['task']['traces'][12]['prompt']}
variants=['original','simplified','clarification'];ledger=BudgetLedger(root/'budget_ledger.json',30,10,'decision_replay');rec=InferenceRecorder(root/'replay_inferences.json',ledger,'fixed_contexts','replay');client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120);orig=client._client.responses.create
client._client.responses.create=lambda **kw:orig(**{**kw,'max_output_tokens':2048})
manifest={'cases':{k:{'context_sha256':hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest(),'source_instruction':v.get('instruction')} for k,v in cases.items()},'variants':variants,'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'model':'gpt-6.2-sol','effort':'medium','output_cap':2048,'budget':'30 USD conservative reservation','note':'Replay single decision without executing actions; same recorded context and contracts within each case. Native tool interface not included.'}
(root/'manifest.json').write_text(json.dumps(redact(manifest),indent=2));os.chmod(root/'manifest.json',0o600)
for name,base in cases.items():
 for variant in variants:
  prompt=json.loads(json.dumps(base,ensure_ascii=False));original=prompt.get('instruction','')
  if variant=='simplified':
   prompt['instruction']=('Use the supplied evidence and policy. Return JSON {"status":"resolved|clarify","value":...,"question":...}.' if name=='workplace_mean' else 'Use the supplied evidence and policy. Choose an available action or respond. Return JSON {"kind":"tool","name":"...","arguments":{...}} or {"kind":"respond","text":"..."}.')
  elif variant=='clarification':prompt['instruction']=original+' Before escalating or declaring a task impossible, consider whether clarification, an authorized alternative, or partial fulfillment could resolve the problem; follow all policy and confirmation requirements.'
  request={'model':client.model,'prompt':prompt,'max_output_tokens':2048};row,start=rec.start(client.model,name+':'+variant,request,2048,client.reasoning_effort)
  try:r=client.complete(json.dumps(prompt,ensure_ascii=False,default=str));rec.finish(row,start,{'text':r.text,'usage':(r.raw or {}).get('usage'),'provider_response':r.raw})
  except Exception as e:rec.finish(row,start,error=e);print(name,variant,'failed',type(e).__name__,flush=True);raise
  print(name,variant,'completed',flush=True)
