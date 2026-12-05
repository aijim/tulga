"""Minimal paid model authentication checks within the shared reservation ledger."""
import argparse, os
from pathlib import Path
from openai import OpenAI
from experiments.controlled_recording import BudgetLedger, InferenceRecorder

p=argparse.ArgumentParser();p.add_argument('--output-dir',required=True);a=p.parse_args();root=Path(a.output_dir)
if (root/'preflight_inferences.json').exists():raise ValueError('refusing to overwrite preflight')
ledger=BudgetLedger(root/'budget_ledger.json',10,0.5,'preflight');rec=InferenceRecorder(root/'preflight_inferences.json',ledger,'preflight','authentication')
client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),max_retries=0,timeout=30)
for model in ('gpt-6.2-sol','gpt-4.1-mini'):
 request={'model':model,'messages':[{'role':'user','content':'Reply with OK.'}],'max_output_tokens':128,'reasoning_effort':'medium' if model=='gpt-6.2-sol' else None}
 row,start=rec.start(model,'authentication_preflight',request,128,request['reasoning_effort'])
 try:
  if model=='gpt-6.2-sol':r=client.responses.create(model=model,input='Reply with OK.',reasoning={'effort':'medium'},max_output_tokens=128)
  else:r=client.chat.completions.create(model=model,messages=request['messages'],max_tokens=128,temperature=0)
  rec.finish(row,start,r.model_dump(mode='json'))
  if getattr(r,'status','completed') not in ('completed',None):raise RuntimeError('incomplete response')
  print(model,'success',flush=True)
 except Exception as e:
  rec.finish(row,start,error=e)
  print(model,'failed',type(e).__name__,'status',getattr(e,'status_code',None),flush=True)
  raise SystemExit(1)
