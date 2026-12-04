"""Replay three saved decisions with only inspection description changed."""
import json,os,tempfile,traceback
from pathlib import Path
from types import SimpleNamespace
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.inspection import BindingInspectionBackend
from runtime.unified import TaskRuntime
root=Path('results/workplace_state_audit/inspection_replay');root.mkdir(parents=True,exist_ok=True)
client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
cases=[('ds-merge-multiple-sheets',2),('admin-make-spreadsheet',9),('admin-make-spreadsheet',10)]
for task,index in cases:
 d=json.loads((Path('results/workplace_plus/W2plus')/task/'trace.json').read_text());original=d['calls'][index];prompt=original['prompt'];description=BindingInspectionBackend().list_capabilities()[0]['description']
 for tool in prompt['native_actions']:
  if tool['function']['name']=='inspect_binding':tool['function']['description']=description
 record={'task':task,'original_call':index+1,'original_output':original['output'],'prompt':prompt,'model':'gpt-6.2-sol','reasoning_effort':'medium','source':'frozen W2+ prompt; inspect_binding description replaced with clarified working description'}
 target=root/(task+'_'+str(index+1)+'.json')
 try:
  reply=client.complete(json.dumps(prompt,ensure_ascii=False,default=str));record.update(output=reply.text,usage=(reply.raw or {}).get('usage'),latency=reply.latency_seconds,raw_response=reply.raw)
  text=reply.text.strip();text=text.split('\n',1)[1].rsplit('```',1)[0] if text.startswith('```') else text;decision=json.loads(text)
  if decision.get('kind')=='tool' and decision.get('name')=='inspect_binding':
   with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/'snapshot.json';p.write_text(json.dumps(d['runtime_snapshot'],ensure_ascii=False));runtime=TaskRuntime.load(p);inspector=BindingInspectionBackend();inspector.agent=SimpleNamespace(state=SimpleNamespace(runtime=runtime,active_frame=prompt['active_context']['active_task']['id']));record['execution']=inspector.execute('inspect_binding',decision['arguments'],'replay')
  else:record['execution']={'status':'not_an_inspection','note':'Alternative decision was not executed; correctness is not established.'}
 except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}';record['traceback']=traceback.format_exc()
 target.write_text(json.dumps(record,ensure_ascii=False,indent=2,default=str));os.chmod(target,0o600)
 print(task,index+1,record.get('execution',{}).get('status'),record.get('error',''),flush=True)
