"""One native-tool representation probe on an already recorded fixed context."""
import json,os,hashlib
from pathlib import Path
from openai import OpenAI
from experiments.controlled_recording import BudgetLedger,InferenceRecorder
p=Path('results/decision_replay_accuracy_20261205');records=json.loads(Path('results/accuracy_first_tau2_20261205/27_T1_inferences.json').read_text());context=json.loads(next(x for x in records if x['id']==7)['request_snapshot']['prompt']);items=context.pop('available_actions');context.pop('instruction')
tools=[]
for a in items:
 props={k:{'type':{'str':'string','int':'integer','number':'number','dict':'object','list':'array','bool':'boolean'}.get(v,'string')} for k,v in a['inputs'].items()}
 tools.append({'type':'function','name':a['name'],'description':a['description'],'parameters':{'type':'object','properties':props,'required':list(props),'additionalProperties':False},'strict':False})
tools.append({'type':'function','name':'respond_to_customer','description':'Send a response to the customer.','parameters':{'type':'object','properties':{'text':{'type':'string'}},'required':['text'],'additionalProperties':False},'strict':False})
request={'model':'gpt-6.2-sol','input':'Use the supplied evidence and policy. Choose a tool or respond to the customer.\n'+json.dumps(context,ensure_ascii=False),'tools':tools,'reasoning':{'effort':'medium'},'max_output_tokens':2048}
if (p/'native_inferences.json').exists():raise ValueError('refuse overwrite')
manifest={'context_source':'results/accuracy_first_tau2_20261205/27_T1_inferences.json record 7','context_sha256':hashlib.sha256(json.dumps(context,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'model':'gpt-6.2-sol','effort':'medium','note':'one native tool representation probe; no actions executed'}
(p/'native_manifest.json').write_text(json.dumps(manifest,indent=2));os.chmod(p/'native_manifest.json',0o600)
record=InferenceRecorder(p/'native_inferences.json',BudgetLedger(p/'budget_ledger.json',30,10,'decision_replay'),'retail27_conflict','native');row,start=record.start('gpt-6.2-sol','native_tool_probe',request,2048,'medium')
try:
 r=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),max_retries=0,timeout=120).responses.create(**request);record.finish(row,start,r.model_dump(mode='json'));print('native probe',r.status,flush=True)
except Exception as e:record.finish(row,start,error=e);print('native probe failed',type(e).__name__,flush=True);raise
