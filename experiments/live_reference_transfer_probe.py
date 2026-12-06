"""One guarded live reference-selection probe with a synthetic workbook fixture.

The first table_to_rows decision is prerecorded; only subsequent decisions use
an actual model. No task instruction asks the model to select a reference.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from datetime import datetime,timezone

from openpyxl import Workbook,load_workbook
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.table_processing import TableProcessingBackend
from agent.inference_safeguards import InferenceLimitError
from agent.model_client import ModelResponse,OpenAIResponsesClient
from tulga import TulgaAgent

ROOT=Path('results/live_reference_transfer_20261206')
GUARD=Path('results/post_stage6_diagnostic_20_20261206/frozen_source/experiments/controlled_recording.py')
MODEL='gpt-6.2-sol'
TABLE={'schema':{'department':'string','days':'integer'},'rows':[{'department':f'Team {i:02d}','days':i*7} for i in range(1,18)]}
COLUMNS=[{'column':'department','header':'Department','type':'text'},{'column':'days','header':'Days','type':'number'}]
EXPECTED=json.dumps([['Department','Days']]+[[r['department'],r['days']] for r in TABLE['rows']],ensure_ascii=False)


class SpreadsheetFixture:
    def __init__(self, directory):self.directory=Path(directory);self.received=[]
    def list_capabilities(self):
        return [{'name':'write_spreadsheet','inputs':{'path':'str','rows_json':'str'},'execution_type':'external_mutation','description':'Write a spreadsheet from a JSON array of row arrays.'}]
    def validate(self,name,arguments):
        if name!='write_spreadsheet' or set(arguments)!={'path','rows_json'} or arguments['path']!='/workspace/report.xlsx':raise PermissionError('unauthorized destination')
        if not isinstance(arguments['rows_json'],str):raise ValueError('rows must be JSON text')
        return dict(arguments)
    def execute(self,name,arguments,execution_id):
        self.validate(name,arguments);self.received.append(arguments['rows_json']);workbook=Workbook()
        for row in json.loads(arguments['rows_json']):workbook.active.append(row)
        workbook.save(self.directory/'report.xlsx');workbook.close()
        return {'status':'completed','value':{'path':arguments['path']}}


def guarded_module():
    spec=importlib.util.spec_from_file_location('frozen_probe_recorder',GUARD)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


class SeedThenModel:
    def __init__(self,client,recorder,guard,offline=False):
        self.client=client;self.recorder=recorder;self.guard=guard;self.seed=True;self.offline=offline;self.live_calls=0
    def complete_tools(self,prompt,tools):
        if self.seed:
            self.seed=False
            call={'id':'fixture-seed','name':'table_to_rows','arguments':{'binding':'task:table','columns_json':json.dumps(COLUMNS)}}
            return ModelResponse('',input_tokens=0,output_tokens=0,tool_calls=[call],raw={'fixture':True})
        if self.offline:
            if not self.live_calls:
                call={'id':'fixture-write','name':'write_spreadsheet','arguments':{'path':'/workspace/report.xlsx','rows_json':{'$ref':{'binding':'task:action_1','path':[]}}}}
                self.live_calls+=1;return ModelResponse('',tool_calls=[call],raw={'fixture':True})
            self.live_calls+=1;return ModelResponse('Done.',raw={'fixture':True})
        if self.live_calls>=3:raise InferenceLimitError('live model call limit reached')
        request={'model':MODEL,'prompt':prompt,'tools':tools,'max_output_tokens':1024,'reasoning_effort':'medium'}
        if len(json.dumps(request,ensure_ascii=False).encode())>100000:raise InferenceLimitError('prompt byte limit exceeded')
        try:record,started=self.recorder.start(MODEL,'reference_decision',request,1024,'medium')
        except self.guard.BudgetExceeded as exc:raise InferenceLimitError('reservation rejected') from exc
        self.live_calls+=1
        try:result=self.client.complete_tools(prompt,tools)
        except Exception as exc:self.recorder.finish(record,started,error=exc);raise
        try:self.recorder.finish(record,started,{'text':result.text,'tool_calls':result.tool_calls,'usage':(result.raw or {}).get('usage'),'provider_response':result.raw})
        except self.guard.BudgetExceeded as exc:raise InferenceLimitError('usage missing or exceeded reservation') from exc
        return result


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',required=True);ap.add_argument('--offline',action='store_true');args=ap.parse_args()
    out=Path(args.output)
    if out.exists():raise ValueError('refusing to overwrite evidence')
    out.mkdir(parents=True,mode=0o700);os.chmod(out,0o700)
    module=guarded_module();ledger=module.BudgetLedger(out/'ledger.json',1,1,'reference-probe');recorder=module.InferenceRecorder(out/'provider_inferences.json',ledger,'reference-probe','native-reactive')
    client=None
    if not args.offline:
        client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),MODEL,os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120)
        create=client._client.responses.create
        def bounded(**body):body['max_output_tokens']=1024;return create(**body)
        client._client.responses.create=bounded
    model=SeedThenModel(client,recorder,module,args.offline);fixture=SpreadsheetFixture(out)
    agent=TulgaAgent(model,CombinedBackend(TableProcessingBackend(),fixture),artifact_root=out/'objects',artifact_threshold=1,reactive_interface='native',inference_record_dir=out/'guard_journal')
    record={'kind':'fixture-replay' if args.offline else 'live-synthetic-diagnostic','runtime_commit':'f134772','model':MODEL,'reasoning_effort':'medium','first_decision':'scripted table_to_rows','reference_contract':'native policy and tool schema expose optional $ref; goal does not request a reference','budget_reservation_usd':1,'max_live_calls':3,'start_utc':datetime.now(timezone.utc).isoformat()}
    try:
        task=agent.submit('Write the provided table as a spreadsheet at /workspace/report.xlsx.',task_id='task',inputs={'table':TABLE},budget=4)
        agent.advance(max_steps=1,snapshot=out/'runtime.snapshot.json')
        b=agent._controller.runtime.retrieve_binding(task,'task:action_1');assert b.value==EXPECTED
        record['seed_output_exact']=True;record['seed_binding_type']=b.data_type
        agent.advance(max_steps=3,snapshot=out/'runtime.snapshot.json')
        state=agent._controller.runtime.agent_state['__flat_reactive__'][task];traces=state['traces'][1:];decisions=[]
        for trace in traces:
            for c in trace.get('tool_calls',[]):decisions.append({'name':c.get('name'),'arguments':c.get('arguments')})
        written=fixture.received[0] if fixture.received else None
        record.update(runtime=agent.inspect(task)['status'],live_calls=model.live_calls,decisions=decisions,exact_hydration=written==EXPECTED if written is not None else None,reference_selected=any(isinstance(x.get('arguments'),dict) and isinstance(x['arguments'].get('rows_json'),dict) and '$ref' in x['arguments']['rows_json'] for x in decisions),writer_called=bool(fixture.received),errors=[h['error'] for h in state['history'] if 'error' in h])
        if (out/'report.xlsx').exists():
            with (out/'report.xlsx').open('rb') as f:book=load_workbook(f,data_only=False);record['workbook_exact']=list(book.active.values)==[tuple(row) for row in json.loads(EXPECTED)];book.close()
        else:record['workbook_exact']=False
    except Exception as exc:record.update(error_type=type(exc).__name__)
    finally:
        module._atomic_json(out/'result.json',record);os.chmod(out/'result.json',0o600)
    print(json.dumps({k:record.get(k) for k in ('kind','runtime','live_calls','reference_selected','writer_called','exact_hydration','workbook_exact','error_type')}))

if __name__=='__main__':main()
