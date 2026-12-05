"""Replay the baseline's recorded native interface without executing its choice."""
import json,os,hashlib
from pathlib import Path
from pydantic import TypeAdapter
from tau2.data_model.message import SystemMessage,ValidInputMessage
from tau2.runner import build_environment
from tau2.utils.llm_utils import generate
from experiments.controlled_recording import BudgetLedger,InferenceRecorder
root=Path('results/decision_replay_accuracy_20261205');f=root/'baseline_inferences.json'
if f.exists():raise ValueError('refuse overwrite')
a=json.loads(Path('results/accuracy_first_tau2_20261205/27_B1_inferences.json').read_text());req=next(x for x in a if x['id']==7)['request_snapshot'];tools=build_environment('retail').get_tools()
if [x.openai_schema for x in tools]!=req['tools']:raise ValueError('recorded tool contracts differ')
messages=[SystemMessage.model_validate(m) if m['role']=='system' else TypeAdapter(ValidInputMessage).validate_python(m) for m in req['messages']]
manifest={'source':'results/accuracy_first_tau2_20261205/27_B1_inferences.json record 7','request_sha256':hashlib.sha256(json.dumps(req,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'note':'baseline native tool replay; conversation differs from reactive record, not a fixed-context architecture comparison'}
(root/'baseline_manifest.json').write_text(json.dumps(manifest,indent=2));os.chmod(root/'baseline_manifest.json',0o600)
rec=InferenceRecorder(f,BudgetLedger(root/'budget_ledger.json',30,10,'decision_replay'),'retail27_conflict','baseline_native');row,start=rec.start('gpt-6.2-sol','baseline_native',req,2048,'medium')
try:r=generate(model='openai/responses/gpt-6.2-sol',messages=messages,tools=tools,extra_body={'reasoning':{'effort':'medium'}},max_tokens=2048,num_retries=0);rec.finish(row,start,r.model_dump(mode='json',exclude_none=True));print('baseline native replay completed',flush=True)
except Exception as exc:rec.finish(row,start,error=exc);print('baseline native replay failed',type(exc).__name__,flush=True);raise
