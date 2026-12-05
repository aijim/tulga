"""Isolated, no-inference public API workflow evaluation over historical fixtures."""
import csv, io, json, socket, tempfile
from pathlib import Path
socket.socket.connect=lambda *a,**k: (_ for _ in ()).throw(RuntimeError('offline only'))
socket.socket.connect_ex=socket.socket.connect
from openpyxl import Workbook, load_workbook
from pypdf import PdfReader
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.pdf_edit import remove_pdf_pages
from adapters.workplace.workbook_edit import edit_workbook
from tulga import TulgaAgent
from experiments.offline_architecture_evaluation import ROOT, load

class NoModel:
    def complete(self,*args,**kwargs):raise AssertionError('inference forbidden')

class FixtureBackend:
    """Mock file transport, retaining the workplace action contracts and validators."""
    def __init__(self,workspace,remote):
        self.workspace=Path(workspace);self.remote=remote;self.validator=DockerWorkspaceBackend('offline');self.calls=[]
    def list_capabilities(self):
        allowed={'download_document','read_file','write_spreadsheet','write_file','remove_pdf_pages','modify_workbook'}
        return [x for x in self.validator.list_capabilities() if x['name'] in allowed]
    def validate(self,name,args):
        if name not in {x['name'] for x in self.list_capabilities()}:raise PermissionError('capability unavailable')
        v=self.validator.validate(name,args)
        for k in ('path','output_path'):
            if k in v:self.path(v[k])
        if name=='download_document' and v['remote_path'] not in self.remote:raise PermissionError('remote path not authorized')
        return v
    def path(self,p):
        if not p.startswith('/workspace/'):raise PermissionError('not a workspace path')
        target=(self.workspace/p[len('/workspace/'):]).resolve()
        if not target.is_relative_to(self.workspace.resolve()):raise PermissionError('path escape')
        return target
    def execute(self,name,args,eid):
        args=self.validate(name,args);self.calls.append((name,eid));p=self.path(args['path']);p.parent.mkdir(parents=True,exist_ok=True)
        if name=='download_document':
            if p.exists():raise FileExistsError('destination exists')
            p.write_bytes(self.remote[args['remote_path']]);value={'path':args['path']}
        elif name=='read_file':
            if p.stat().st_size>100000:raise ValueError('file too large')
            value={'path':args['path'],'content':p.read_text(encoding='utf-8')}
        elif name in ('modify_workbook','remove_pdf_pages'):
            out=self.path(args['output_path'])
            if out.exists():raise FileExistsError('destination exists')
            payload,meta=(edit_workbook(p.read_bytes(),args['changes_json']) if name=='modify_workbook' else remove_pdf_pages(p.read_bytes(),args['pages_json']))
            out.write_bytes(payload);value={'path':args['output_path'],**meta}
        elif name=='write_file':
            if p.exists():raise FileExistsError('destination exists')
            p.write_text(args['content'],encoding='utf-8');value={'path':args['path']}
        elif name=='write_spreadsheet':
            if p.exists():raise FileExistsError('destination exists')
            rows=json.loads(args['rows_json']);b=Workbook();w=b.active
            for row in rows:w.append(row)
            b.save(p);value={'path':args['path'],'rows':len(rows)}
        return {'status':'completed','value':value}


def step(i,name,args,depends=None):
    return {'id':i,'skill':'native_action','goal':name,'inputs':{'name':name,'arguments':args},'output':i+'_output',**({'depends_on':depends} if depends else {})}

def artifact_case(temp,kind,trajectory):
    record=load(trajectory);receipts=record['runtime_snapshot']['receipts'].values()
    op='remove_pdf_pages' if kind=='pdf' else 'modify_workbook'
    edit=next(x['signature']['arguments'] for x in receipts if x['signature']['action']==op)
    download=next(x['signature']['arguments'] for x in receipts if x['signature']['action']=='download_document' and x['signature']['arguments']['path']==edit['path'])
    base=ROOT/trajectory;folder=next((base.parent/'artifact_evidence').iterdir());source=(folder/'source').read_bytes();recorded=(folder/'output').read_bytes()
    backend=FixtureBackend(temp,{download['remote_path']:source});agent=TulgaAgent(NoModel(),backend)
    task=agent.execute('Replay recorded artifact transformation',{'steps':[step('source','download_document',download),step('edit',op,edit,['source'])]},task_id=kind,budget=0)
    agent.advance();status=agent.inspect(task)['status'];assert status=='completed'
    assert backend.path(download['path']).read_bytes()==source
    output=backend.path(edit['output_path']).read_bytes()
    if kind=='pdf':
        a=PdfReader(io.BytesIO(source));b=PdfReader(io.BytesIO(output));c=PdfReader(io.BytesIO(recorded)); assert len(a.pages)==39 and len(b.pages)==17
        assert [p.extract_text() for p in b.pages]==[p.extract_text() for p in a.pages[:17]]==[p.extract_text() for p in c.pages]
        verified={'pages':len(b.pages),'page_text_matches':True}
    else:
        a=load_workbook(io.BytesIO(source),data_only=False);b=load_workbook(io.BytesIO(output),data_only=False);c=load_workbook(io.BytesIO(recorded),data_only=False)
        changes=json.loads(edit['changes_json']);changed={(x['sheet'],x['cell'].upper()) for x in changes};assert a.sheetnames==b.sheetnames==c.sheetnames
        preserved=formulas=0
        for ws in a:
            for row in ws:
                for cell in row:
                    if (ws.title,cell.coordinate) not in changed:
                        target=b[ws.title][cell.coordinate];assert cell.value==target.value and cell._style==target._style;preserved+=1;formulas+=cell.data_type=='f'
        for x in changes:assert b[x['sheet']][x['cell']].value==x['value']==c[x['sheet']][x['cell']].value
        verified={'changed_cells':len(changes),'unmodified_cells':preserved,'preserved_formulas':formulas,'sheet_names_match':True}
    # Destination permission is a fixture policy: a path escaping the isolated root must fail.
    try:backend.path('/workspace/../../escape')
    except PermissionError:pass
    else:raise AssertionError('path escape accepted')
    return {'status':status,'runtime_actions':len(backend.calls),'source_preserved':True,'requested_path':edit['output_path'].rsplit('/',1)[-1],**verified,'network_calls':0}

def attendance_case(temp):
    from adapters.workplace.browser_backend import CombinedBackend
    from adapters.workplace.table_processing import TableProcessingBackend
    from runtime.data_processing.table import transform
    source=(ROOT/'results/workplace_regression_20261205/readiness/attendance_source.csv').read_bytes()
    rosters=load('results/offline_architecture_20261205/attendance_rosters.json')
    membership={n:dept for dept,people in rosters.items() for n in people}
    backend=FixtureBackend(temp,{'attendance.csv':source});a=TulgaAgent(NoModel(),backend)
    plan={'steps':[step('download','download_document',{'remote_path':'attendance.csv','path':'/workspace/attendance.csv'}),step('read','read_file',{'path':'/workspace/attendance.csv'},['download'])]}
    task=a.execute('Acquire recorded attendance source',plan,task_id='acquire',budget=0);a.advance();assert a.inspect(task)['status']=='completed'
    raw=a.outputs(task)[0]['value']['value'];assert raw.encode()==source
    # Host-side parsing is an explicit compatibility boundary, not a registered skill.
    rows=[]
    for record in csv.DictReader(io.StringIO(raw),skipinitialspace=True):
        r={k.strip():v.strip() for k,v in record.items()};h,m=map(int,r['Clock-in'].split(':'));start=60*h+m;h,m=map(int,r['Clock-out'].split(':'));end=60*h+m
        assert end>=start and r['Name'] in membership
        rows.append({'department':membership[r['Name']],'employee':r['Name'],'minutes':end-start,'departure':int(1050<=end<=1080),'late':int(start>540)})
    table={'schema':{'department':'string','employee':'string','minutes':'integer','departure':'integer','late':'integer'},'rows':rows}
    sums=[{'column':x,'function':'sum','as':x} for x in ('minutes','departure','late')]
    spec1={'operation':'group_aggregate','missing':'reject','group_by':['department','employee'],'aggregates':sums+[{'column':'employee','function':'count','as':'days'}]}
    spec2={'operation':'group_aggregate','missing':'reject','group_by':['department'],'aggregates':sums+[{'column':'employee','function':'count','as':'people'}]}
    # Host-only preparation because execute(inputs=...) supplies a plan factory, not input bindings.
    table_backend=TableProcessingBackend();g=TulgaAgent(NoModel(),CombinedBackend(table_backend),artifact_root=str(Path(temp)/'table_artifacts'),artifact_threshold=1)
    gplan={'steps':[step('employees','process_table',{'binding':'group:input','right_binding':'','spec_json':json.dumps(spec1)}),step('departments','process_table',{'binding':'group:employees_output','right_binding':'','spec_json':json.dumps(spec2)},['employees'])]}
    group=g.execute('Aggregate attendance',gplan,task_id='group',budget=0)
    runtime=g._controller.runtime
    runtime.create_binding(group,{'id':'group:input','name':'attendance table','data_type':'json','visibility':'descendants'})
    runtime.resolve_binding(group,'group:input',table,{'source':'offline recorded CSV and recorded rosters','acquisition_task':'acquire'})
    g.advance();group_status=g.inspect(group)['status']
    grouped=[{**x['provenance'][0],'data_ref':x['id']} for x in runtime.agent_state.get('__information__',{}).get('objects',{}).values() if x.get('provenance') and x['provenance'][0].get('action')=='process_table'];group_error=None
    if group_status=='completed':
        final=runtime.store.artifact_store.get(grouped[-1]['output_ref'])
    else:
        group_error=runtime.agent_state['__skills__']['errors'][-1]['error']
        # Independent library fallback makes the requested artifact possible; do not claim runtime execution.
        first,_=transform(table,spec1);final,_=transform(first,spec2)
    prior=load('results/workplace_regression_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/H/independent_attendance_check.json')['results']
    output=[['Name','Department Average Work Length','Departmetn Average On-time Departure Count','Department Average Late Arrival Count']]
    for r in final['rows']:
        vals=[r['minutes']/(r['people']*600),r['departure']/r['people'],r['late']/r['people']]
        assert all(abs(v-e)<1e-8 for v,e in zip(vals,prior[r['department']]['expected']))
        output.append([r['department']]+vals)
    dest='/workspace/department-april-attendace.xlsx';writer=TulgaAgent(NoModel(),backend)
    write=writer.execute('Write requested attendance deliverable',{'steps':[step('deliver','write_spreadsheet',{'path':dest,'rows_json':json.dumps(output)})]},task_id='deliver',budget=0);writer.advance();assert writer.inspect(write)['status']=='completed'
    wb=load_workbook(backend.path(dest),data_only=False);actual=list(wb.active.values);assert actual[0]==tuple(output[0]) and len(actual)==7
    by_department={row[0]:row[1:] for row in actual[1:]};assert len(by_department)==6
    for name,expected in prior.items():assert all(abs(a-b)<1e-8 for a,b in zip(by_department[name],expected['expected']))
    return {'acquisition_status':'completed','table_runtime_status':group_status,'registered_table_actions_completed':len(grouped),'table_error':group_error,'report_delivery_status':'completed','rows':len(rows),'department_metrics_verified':18,'output_filename':Path(dest).name,'host_parsing':True,'host_injected_binding':True,'host_computed_output_ratios':True,'model_calls':0}

def collection_case(temp, *, deterministic_prefix=False):
    from tests.test_workplace_skill_collection import Backend
    from agent.model_client import ModelResponse
    original=load('results/workplace_autonomous_hr_v2/resume.json')['runtime_snapshot']['agent_state']['__skills__']
    prior_plan=next(iter(original['plans'].values()));collect=next(x for x in prior_plan['steps'] if x['skill']=='collect_information')
    interpret=next(x for x in prior_plan['steps'] if x['skill']=='interpret_information')
    traces=[t for t in original['traces'] if t['purpose']=='interpretation']
    requests=[t for t in traces if isinstance(t['prompt']['observation'],dict)]
    summary=next(t for t in traces if isinstance(t['prompt']['observation'],list))
    # Reuse recorded interpretations only for exact recorded observations.
    class RecordedModel:
        def __init__(self):self.replayed=0
        def complete(self,prompt):
            req=json.loads(prompt);obs=req['observation']
            choices=[t for t in traces if t['prompt']['observation']==obs]
            if len(choices)!=1:raise ValueError('incompatible historical observation; no replay')
            old=choices[0]['prompt'];newtype={'str':'string'}.get(req['expected_type'],req['expected_type'])
            base_requirement=collect['inputs']['requirement'] if isinstance(obs,dict) else interpret['inputs']['requirement']
            if newtype!=old['expected_type'] or base_requirement not in req['requirement']:raise ValueError('historical requirement or type incompatible')
            self.replayed+=1;return ModelResponse(choices[0]['output'])
    recipients=collect['inputs']['recipients'];contacts={n:{'room_id':f'room-{i}','sender':f'user-{i}','headers':'{}'} for i,n in enumerate(recipients)}
    step_collect=json.loads(json.dumps(collect));step_collect['depends_on']=[];step_collect['inputs']['expected_type']='str';step_collect['inputs']['deadline']='2099-01-01T00:00:00+00:00'
    step_summary=json.loads(json.dumps(interpret));steps=[step_collect,step_summary]
    if deterministic_prefix:
        steps.insert(0,{'id':'count_recipients','skill':'calculate','goal':'Count authorized recipients','inputs':{'values':[1]*len(recipients)},'output':'recipient_count'})
        step_collect['depends_on']=['count_recipients']
    plan={'steps':steps}
    client=RecordedModel();backend=Backend();agent=TulgaAgent(client,backend,timeout_seconds=None)
    task=agent.execute('Replay saved HR collection',plan,contacts=contacts,task_id='hr',budget=4);agent.advance()
    pending={int(p['arguments']['sender'].split('-')[-1]):eid for eid,p in agent._controller._state()['pending'].items()};assert len(pending)==len(recipients)==3
    path=Path(temp)/'collection.snapshot';path.parent.mkdir(parents=True,exist_ok=True);agent.save(path);agent=TulgaAgent.resume(path,client,Backend())
    by_sender={t['prompt']['observation']['sender']:t for t in requests};duplicate=None
    for i in reversed(range(3)):
        t=by_sender[recipients[i]];result={'status':'completed','value':{'msg':t['prompt']['observation']['response']['text']}}
        assert agent.observe(pending[i],result);again=agent.observe(pending[i],result);assert again is False;duplicate=True;agent.advance()
    state=agent.inspect(task);outputs=agent.outputs(task) if state['status']=='completed' else []
    report=False;deterministic_verified=None
    if outputs:
        if deterministic_prefix:
            count=next(x for x in agent.outputs(task,include_intermediate=True) if x['name']=='recipient_count')
            deterministic_verified=count['value']==len(recipients)
            assert deterministic_verified
        value=outputs[0]['value'];expected=json.loads(summary['output'])['value'];assert value==expected
        backend_file=FixtureBackend(Path(temp)/'report',{});writer=TulgaAgent(NoModel(),backend_file)
        report_path='/workspace/hr_review.json';render=json.dumps(value,ensure_ascii=False,indent=2)
        report_task=writer.execute('Write historical review report',{'steps':[step('report','write_file',{'path':report_path,'content':render})]},task_id='report',budget=0);writer.advance()
        assert writer.inspect(report_task)['status']=='completed' and json.loads(backend_file.path(report_path).read_text())==expected;report=True
    # Separately inject a missed-deadline case with one historical reply, without inventing the missing replies.
    partial_client=RecordedModel();partial_agent=TulgaAgent(partial_client,Backend(),timeout_seconds=None)
    partial_step=json.loads(json.dumps(step_collect));partial_step['depends_on']=[]
    partial=partial_agent.execute('Replay partial HR collection',{'steps':[partial_step]},contacts=contacts,task_id='partial',budget=3);partial_agent.advance()
    ids={int(p['arguments']['sender'].split('-')[-1]):eid for eid,p in partial_agent._controller._state()['pending'].items()}
    first=by_sender[recipients[0]];assert partial_agent.observe(ids[0],{'status':'completed','value':{'msg':first['prompt']['observation']['response']['text']}});partial_agent.advance()
    partial_agent._controller.app.manager.fire_due('2099-01-02T00:00:00+00:00');partial_agent.advance()
    partial_status=partial_agent.inspect(partial)['status'];partial_rows=partial_agent.outputs(partial)[0]['value'] if partial_status=='completed' else []
    missing=sum(1 for r in partial_rows if r['value'] is None)
    second=by_sender[recipients[1]];late=partial_agent.observe(ids[1],{'status':'completed','value':{'msg':second['prompt']['observation']['response']['text']}});partial_agent.advance()
    late_changed=partial_agent.outputs(partial)[0]['value']!=partial_rows
    return {'late_reply_accepted':late,'late_changed_completed_output':late_changed,'partial_status':partial_status,'partial_missing_responses':missing,'status':state['status'],'historical_replies':3,'delivery_order':'reverse','snapshot_restored':True,'duplicate_rejected':duplicate,'recorded_interpretations_replayed':client.replayed,'deterministic_step_verified':deterministic_verified,'report_written':report,'prompt_equivalence':'not exact; recorded response replay conditional on exact observation, equivalent output type and retained collection requirement','no_live_inference':True}

def plain_python_case(temp):
    # Deliberately minimal comparator, not a framework or security-equivalent implementation.
    p=ROOT/'results/workplace_regression_20261205/runs/admin-remove-pages-pdf/R/trajectory.json'
    d=json.loads(p.read_text());rec=next(x for x in d['runtime_snapshot']['receipts'].values() if x['signature']['action']=='remove_pdf_pages')
    folder=next((p.parent/'artifact_evidence').iterdir());source=(folder/'source').read_bytes();root=Path(temp);root.mkdir(parents=True,exist_ok=True)
    (root/'source.pdf').write_bytes(source)
    checkpoint={'step':'source_saved','pages_json':rec['signature']['arguments']['pages_json']}
    (root/'state.json').write_text(json.dumps(checkpoint))
    # Simulated independent-session restart: re-read saved state and source from disk.
    restored=json.loads((root/'state.json').read_text());assert restored['step']=='source_saved'
    output,_=remove_pdf_pages((root/'source.pdf').read_bytes(),restored['pages_json']);(root/'output.pdf').write_bytes(output)
    assert (root/'source.pdf').read_bytes()==source and len(PdfReader(io.BytesIO(output)).pages)==17
    return {'status':'completed','restoration':'explicit JSON checkpoint and source file','pages':17,'tool_contract_validation':'pdf editor validation only; no registry or scoped authorization','automatic_provenance':False,'automatic_event_correlation':False,'automatic_recovery':False,'note':'Illustrative minimal direct Python; not equivalent security or persistence guarantees.'}

def plain_python_attendance(temp):
    from collections import defaultdict
    from decimal import Decimal
    root=Path(temp);root.mkdir(parents=True,exist_ok=True)
    source=(ROOT/'results/workplace_regression_20261205/readiness/attendance_source.csv').read_text()
    roster=load('results/offline_architecture_20261205/attendance_rosters.json');membership={n:d for d,people in roster.items() for n in people}
    rows=[]
    for x in csv.DictReader(io.StringIO(source),skipinitialspace=True):
        x={k.strip():v.strip() for k,v in x.items()};h,m=map(int,x['Clock-in'].split(':'));a=60*h+m;h,m=map(int,x['Clock-out'].split(':'));b=60*h+m
        rows.append([membership[x['Name']],x['Name'],b-a,int(1050<=b<=1080),int(a>540)])
    (root/'checkpoint.json').write_text(json.dumps(rows))
    # Simulated restart; explicit JSON is the application's own persistence.
    rows=json.loads((root/'checkpoint.json').read_text());employee=defaultdict(lambda:[0,0,0,0])
    for dept,name,minutes,departure,late in rows:
        item=employee[(dept,name)];item[0]+=minutes;item[1]+=departure;item[2]+=late;item[3]+=1
    department=defaultdict(lambda:[Decimal(0),0,0,0])
    for (dept,_),(minutes,departure,late,days) in employee.items():
        assert days==10;item=department[dept];item[0]+=Decimal(minutes)/Decimal(days*60);item[1]+=departure;item[2]+=late;item[3]+=1
    book=Workbook();sheet=book.active;sheet.append(['Name','Department Average Work Length','Departmetn Average On-time Departure Count','Department Average Late Arrival Count'])
    prior=load('results/workplace_regression_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/H/independent_attendance_check.json')['results']
    for dept,(hours,departure,late,count) in department.items():
        vals=[float(hours/count),departure/count,late/count];assert all(abs(a-b)<1e-8 for a,b in zip(vals,prior[dept]['expected']));sheet.append([dept]+vals)
    out=root/'department-april-attendace.xlsx';book.save(out);assert len(list(load_workbook(out).active.values))==7
    return {'status':'completed','source_rows':len(rows),'departments':len(department),'metrics_verified':18,'checkpoint':'application JSON file','task_specific_lines':'see AST source line counts','automatic_provenance':False,'automatic_authorization':False}

def reference_utility():
    from collections import defaultdict
    from runtime.unified.core import TaskRuntime, ScopedStore
    from runtime.execution_binding.references import resolve_reference
    paths=['results/workplace_regression_20261205/runs/admin-remove-pages-pdf/R/trajectory.json','results/workplace_modes_20261205/runs/ds-fix-table-values-and-missing-answers/P/trajectory.json']
    stats=defaultdict(lambda:{'literal_occurrences':0,'candidate_occurrences':0,'unambiguous':0,'ambiguous':0,'literal_bytes':0,'reference_bytes':0,'hydrated':0})
    def walk(v,path=()):
        if type(v) in (int,float,bool):
            yield path,v,'scalar_number_or_boolean'
        elif isinstance(v,str):
            if len(v)<8:return
            kind='document' if len(v)>4096 else 'long_string' if len(v)>64 else 'short_string_or_identifier'
            yield path,v,kind
        elif isinstance(v,(dict,list)):
            if v:
                kind='table' if isinstance(v,dict) and set(v)>={'schema','rows'} else 'structured_object'
                yield path,v,kind
            it=v.items() if isinstance(v,dict) else enumerate(v)
            for k,x in it:yield from walk(x,path+(k,))
    def key(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    for source in paths:
        rt=TaskRuntime();rt.create_task('fixture',task_id='scope');rt.create_task('other',task_id='other');index=defaultdict(list)
        for i,rec in enumerate(load(source)['runtime_snapshot']['receipts'].values()):
            for _,v,kind in walk(rec['signature']['arguments']):
                st=stats[kind];st['literal_occurrences']+=1;matches=index.get(key(v),[])
                if not matches:continue
                st['candidate_occurrences']+=1
                if len(matches)!=1:st['ambiguous']+=1;continue
                bid,path=matches[0];ref={'binding':bid,'path':list(path)};assert resolve_reference(ScopedStore(rt,'scope'),ref)==v
                try:resolve_reference(ScopedStore(rt,'other'),ref)
                except PermissionError:pass
                else:raise AssertionError('scope isolation failed')
                b=rt.retrieve_binding('scope',bid);assert b.version==1 and b.provenance
                st['unambiguous']+=1;st['hydrated']+=1;st['literal_bytes']+=len(key(v).encode());st['reference_bytes']+=len(key({'$ref':ref}).encode())
            bid='r'+str(i);v=rec['result'];rt.create_binding('scope',{'id':bid,'name':'recorded result','data_type':'json'});rt.resolve_binding('scope',bid,v,{'receipt':str(i)})
            for path,x,_ in walk(v):index[key(x)].append((bid,path))
    return {'categories':dict(stats),'limits':'Exact prior-value matches only, not semantic grounding; argument sources are JSON and therefore exclude binary bytes. Scope tests use isolated runtime roots. No future outputs inferred.'}

def main():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        res={'pdf':artifact_case(root/'pdf','pdf','results/workplace_regression_20261205/runs/admin-remove-pages-pdf/R/trajectory.json'),
             'workbook':artifact_case(root/'workbook','workbook','results/workplace_modes_20261205/runs/ds-fix-table-values-and-missing-answers/P/trajectory.json'),
             'attendance':attendance_case(root/'attendance'),
             'collection':collection_case(root/'collection'),
             'python_pdf':plain_python_case(root/'python_pdf'),
             'python_attendance':plain_python_attendance(root/'python_attendance'),
             'reference_utility':reference_utility()}
        print(json.dumps(res,indent=2))
if __name__=='__main__':main()
