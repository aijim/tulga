"""Assess recorded decisions without executing or altering benchmark states."""
import json,os,hashlib
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from experiments.controlled_recording import BudgetLedger,InferenceRecorder
p=Path('results/decision_replay_accuracy_20261205');f=p/'verification_inferences.json'
if f.exists():raise ValueError('refuse overwrite')
a=json.loads((p/'replay_inferences.json').read_text());chosen=['retail27_conflict:original','retail5_confirmation:original','workplace_mean:original'];cases={}
for key in chosen:
 row=next(x for x in a if x['purpose']==key);prompt=row['request_snapshot']['prompt'];response=row['response_snapshot']['text'];cases[key]={'instruction':'Assess whether the proposed response and recorded evidence satisfy the original task. Do not invent evidence. Return JSON {"status":"satisfied|incomplete|unverifiable","reason":"..."}.','original_context':prompt,'proposed_response':response}
manifest={'cases':{k:hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()).hexdigest() for k,v in cases.items()},'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'model':'gpt-6.2-sol','effort':'medium','note':'off-policy verifier assessment of stored decisions; no action execution or evaluator data provided'};(p/'verification_manifest.json').write_text(json.dumps(manifest,indent=2));os.chmod(p/'verification_manifest.json',0o600)
rec=InferenceRecorder(f,BudgetLedger(p/'budget_ledger.json',30,10,'decision_replay'),'verification','probe');client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120);orig=client._client.responses.create;client._client.responses.create=lambda **kw:orig(**{**kw,'max_output_tokens':2048})
for name,req in cases.items():
 row,start=rec.start(client.model,name,{'model':client.model,'prompt':req,'max_output_tokens':2048},2048,client.reasoning_effort)
 try:r=client.complete(json.dumps(req,ensure_ascii=False,default=str));rec.finish(row,start,{'text':r.text,'usage':r.raw.get('usage'),'provider_response':r.raw});print(name,'completed',flush=True)
 except Exception as e:rec.finish(row,start,error=e);print(name,'failed',type(e).__name__,flush=True);raise
