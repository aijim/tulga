"""Optional-reference diagnostic with metadata-only initial information views."""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime,timezone
from copy import deepcopy

from openpyxl import load_workbook
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.inspection import BindingInspectionBackend
from adapters.workplace.table_processing import TableProcessingBackend
from agent.model_client import ModelResponse,OpenAIResponsesClient
from runtime.unified.reactive_mapping import map_input as default_input_mapper
from experiments.live_reference_transfer_probe import (MODEL,TABLE,COLUMNS,EXPECTED,SpreadsheetFixture,
                                                          SeedThenModel,guarded_module)
from tulga import TulgaAgent

class ScopedInspector(BindingInspectionBackend):
    def attach_runtime(self,runtime):self.agent=SimpleNamespace(state=SimpleNamespace(runtime=runtime,active_frame=None))
    def activate_frame(self,frame):self.agent.state.active_frame=frame


def metadata_only(request,invocation_id):
    """Hide the two source values; preserve all reference mapping identities."""
    prompt,tools,context=default_input_mapper(request,invocation_id)
    for index,b in enumerate(prompt.get('bindings',[])):
        if b.get('id') not in ('task:table','task:action_1') or 'value' not in b:continue
        value=b['value'];out={k:deepcopy(v) for k,v in b.items() if k not in ('value','view','complete')}
        out.update(view='metadata',complete=False,notice='Full value omitted; inspect this binding using an authorized operation if needed.')
        if b['id']=='task:table':
            out.update(description='Source table',schema=deepcopy(value['schema']),row_count=len(value['rows']))
        else:
            rows=json.loads(value);out.update(description='Serialized spreadsheet rows',produced_by='table_to_rows',data_rows=len(rows)-1,columns=rows[0])
        prompt['bindings'][index]=out
    # The seed history normally contains a receipt, not the table; reject an
    # initial prompt rather than silently remove other provenance or content.
    initial_live=any(b.get('id')=='task:action_1' for b in prompt['bindings']) and len(prompt['history']) == 1
    if initial_live:
        serialized=json.dumps({'prompt':prompt,'tools':tools},ensure_ascii=False)
        if any(r['department'] in serialized for r in TABLE['rows']):raise ValueError('initial model context leaks row data')
    return prompt,tools,context

class InspectRehearsal(SeedThenModel):
    def complete_tools(self,prompt,tools):
        if self.seed:return super().complete_tools(prompt,tools)
        if self.live_calls==0:
            self.live_calls+=1
            call={'id':'fixture-inspect','name':'inspect_binding','arguments':{'binding':'task:action_1','operation':'full','options':'{}'}}
            return ModelResponse('',tool_calls=[call],raw={'fixture':True})
        if self.live_calls==1:
            self.live_calls+=1
            call={'id':'fixture-write','name':'write_spreadsheet','arguments':{'path':'/workspace/report.xlsx','rows_json':{'$ref':{'binding':'task:action_1','path':[]}}}}
            return ModelResponse('',tool_calls=[call],raw={'fixture':True})
        self.live_calls+=1;return ModelResponse('Done.',raw={'fixture':True})


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--offline',action='store_true');p.add_argument('--offline-inspect',action='store_true');args=p.parse_args()
    if args.offline_inspect:args.offline=True
    out=Path(args.output)
    if out.exists():raise ValueError('refusing to overwrite prior evidence')
    out.mkdir(parents=True,mode=0o700);os.chmod(out,0o700)
    guard=guarded_module();ledger=guard.BudgetLedger(out/'ledger.json',1,1,'reference-only');rec=guard.InferenceRecorder(out/'provider_inferences.json',ledger,'reference-only','native-reactive')
    client=None
    if not args.offline:
        client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),MODEL,os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=120)
        create=client._client.responses.create
        def bounded(**body):body['max_output_tokens']=1024;return create(**body)
        client._client.responses.create=bounded
    model=(InspectRehearsal if args.offline_inspect else SeedThenModel)(client,rec,guard,args.offline);fixture=SpreadsheetFixture(out)
    agent=TulgaAgent(model,CombinedBackend(TableProcessingBackend(),fixture,ScopedInspector()),artifact_root=out/'objects',artifact_threshold=1,reactive_interface='native',reactive_input_mapper=metadata_only,inference_record_dir=out/'guard_journal')
    record={'kind':'fixture-replay' if args.offline else 'live-synthetic-diagnostic','model':MODEL,'reasoning_effort':'medium','first_decision':'scripted table_to_rows','context':'metadata-only views for source table and generated row string; optional native reference and inspection','start_utc':datetime.now(timezone.utc).isoformat(),'reservation_cap_usd':1,'max_live_calls':3}
    try:
        task=agent.submit('Write the provided table as a spreadsheet at /workspace/report.xlsx.',task_id='task',inputs={'table':TABLE},budget=4)
        agent.advance(max_steps=1,snapshot=out/'runtime.snapshot.json')
        b=agent._controller.runtime.retrieve_binding(task,'task:action_1');assert b.value==EXPECTED
        record['underlying_value_exact']=True
        agent.advance(max_steps=3,snapshot=out/'runtime.snapshot.json')
        state=agent._controller.runtime.agent_state['__flat_reactive__'][task];traces=state['traces'][1:];decisions=[]
        for trace in traces:
            for call in trace.get('tool_calls',[]):decisions.append({'name':call.get('name'),'arguments':call.get('arguments')})
        value=fixture.received[0] if fixture.received else None
        record.update(runtime=agent.inspect(task)['status'],live_calls=model.live_calls,decisions=decisions,
            reference_selected=any(isinstance(x.get('arguments'),dict) and isinstance(x['arguments'].get('rows_json'),dict) and '$ref' in x['arguments']['rows_json'] for x in decisions),
            inspection_calls=sum(x['name']=='inspect_binding' for x in decisions),writer_called=bool(fixture.received),exact_hydration=value==EXPECTED if value is not None else None,
            errors=[x['error'] for x in state['history'] if 'error' in x])
        if (out/'report.xlsx').exists():
            with (out/'report.xlsx').open('rb') as stream:
                book=load_workbook(stream,data_only=False);record['workbook_exact']=list(book.active.values)==[tuple(row) for row in json.loads(EXPECTED)];book.close()
        else:record['workbook_exact']=False
    except Exception as exc:record.update(error_type=type(exc).__name__)
    finally:guard._atomic_json(out/'result.json',record);os.chmod(out/'result.json',0o600)
    print(json.dumps({k:record.get(k) for k in ('kind','runtime','live_calls','reference_selected','inspection_calls','writer_called','exact_hydration','workbook_exact','error_type')}))

if __name__=='__main__':main()
