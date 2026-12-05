"""Replay recorded failed attendance arguments in isolated local runtimes.

Requires ignored local benchmark artifacts; prints only aggregate checks, never
source rows, names, prompts or credentials. Makes no network connections.
"""
import json
import socket
import tempfile
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path

socket.socket.connect=lambda *a,**k: (_ for _ in ()).throw(RuntimeError('offline only'))
socket.socket.connect_ex=socket.socket.connect
from adapters.workplace.table_processing import TableProcessingBackend
from runtime.artifacts.store import FileArtifactStore
from runtime.data_processing.table import transform
from runtime.unified.core import TaskRuntime
from runtime.unified.information import InformationResolver

ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/'results/post_csv_fix_attendance_20261205/runs/hr-check-attendance-multiple-days-department-with-chat'

def read_json(path):return json.loads(path.read_text())
def response(row):
    text=row['response_snapshot']['text']
    if text.startswith('```'):text=text.split('\n',1)[1].rsplit('```',1)[0]
    return json.loads(text)
def object_value(snapshot, obj):
    return FileArtifactStore(snapshot['artifact_config']['root']).get(obj['artifact_ref']) if obj['storage']=='artifact' else obj['inline_value']

def main():
    calls=read_json(RUN/'R/inferences.json');decision=response(calls[8]);assert decision['name']=='parse_csv_table';args=decision['arguments']
    snapshot=read_json(RUN/'R/trajectory.json')['runtime_snapshot'];binding=next(b for b in snapshot['bindings'] if b['id']==args['binding']);obj=snapshot['agent_state']['__information__']['objects'][binding['data_ref']];source=object_value(snapshot,obj)
    with tempfile.TemporaryDirectory() as tmp:
        runtime=TaskRuntime();runtime.enable_artifacts(tmp);runtime.create_task('recorded CSV replay',task_id='root');runtime.create_binding('root',{'id':args['binding'],'name':'recorded source','data_type':'json'});runtime.resolve_binding('root',args['binding'],source,{'source':'recorded source fixture'})
        backend=TableProcessingBackend(runtime);backend.activate_frame('root');result=backend.execute('parse_csv_table',args,'recorded-csv-replay');parsed=InformationResolver(runtime).get_data(result['value']['data_ref'],backend._authorization())
        assert len(parsed['rows'])==170 and len(parsed['schema'])==4
    calls=read_json(RUN/'P/inferences.json');plan=response(calls[8]);step=next(s for s in plan['steps'] if s.get('id')=='derive_employee_average_work_hours');spec=json.loads(step['inputs']['arguments']['spec_json']);snapshot=read_json(RUN/'P/trajectory.json')['runtime_snapshot'];objects=snapshot['agent_state']['__information__']['objects'];table=None
    for obj in objects.values():
        if any(p.get('action')=='process_table' and (p.get('specification') or {}).get('operation')=='group_aggregate' for p in obj.get('provenance',[])):
            table=object_value(snapshot,obj);break
    assert table is not None and len(table['rows'])==17
    try:transform(table,spec)
    except ValueError as e:
        assert 'unit_divisor' in str(e) and 'numerator / (denominator * unit_divisor)' in str(e)
    else:raise AssertionError('ambiguous recorded fractional divisor was accepted')
    rule=spec['derived'][0];del rule['scale'];rule['unit_divisor']=60
    result,_=transform(table,spec)
    with localcontext() as ctx:
        ctx.prec=64
        for a,b in zip(table['rows'],result['rows']):
            expected=(Decimal(a['Total Work Minutes'])/(Decimal(a['Recorded Days'])*60)).quantize(Decimal('0.000000000001'),rounding=ROUND_HALF_EVEN)
            assert Decimal(b['Average Work Length Hours'])==expected
    print(json.dumps({'recorded_csv_arguments':'accepted','parsed_rows':len(parsed['rows']),'recorded_fractional_scale':'rejected_with_actionable_error','corrected_unit_divisor':60,'employee_rows_verified':len(result['rows']),'exact_decimal_rounding':'half_even_12_places','model_calls':0}))

if __name__=='__main__':main()
