"""Offline fixture replay and oracle artifact checks; no model or service calls.

Run from repository root: python -m experiments.offline_architecture_evaluation
Raw observations stay in ignored results; stdout contains counts and hashes only.
"""
import copy, csv, hashlib, io, json, tempfile
from pathlib import Path
from openpyxl import load_workbook
from pypdf import PdfReader
from runtime.unified.core import TaskRuntime, Action, ScopedStore
from runtime.execution_binding.references import resolve_reference
from adapters.workplace.pdf_edit import remove_pdf_pages
from adapters.workplace.workbook_edit import edit_workbook
from runtime.data_processing.table import transform
from runtime.data_processing.arithmetic import calculate_exact

ROOT=Path(__file__).resolve().parents[1]
def load(p):return json.loads((ROOT/p).read_text())
def hash_file(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def leaves(value, path=()):
    if isinstance(value,dict):
        for k,v in value.items(): yield from leaves(v,path+(k,))
    elif isinstance(value,list):
        for i,v in enumerate(value): yield from leaves(v,path+(i,))
    elif isinstance(value,str) and len(value)>=8:yield path,value

def replay():
    path='results/workplace_regression_20261205/runs/admin-remove-pages-pdf/R/trajectory.json'
    source=load(path); receipts=source['runtime_snapshot']['receipts']; r=TaskRuntime();r.create_task('isolated receipt replay',task_id='replay');r.create_task('isolated scope',task_id='other')
    prior=[]; exact=ambiguous=candidates=0; restored=0; replayed=0; reference_invocations=0; literal_bytes=reference_bytes=0
    with tempfile.TemporaryDirectory() as tmp:
        r.enable_artifacts(tmp+'/artifacts',threshold=1)
        for idx,(key,rec) in enumerate(receipts.items()):
            signature=rec['signature'];args=signature['arguments']; action=signature['action'];expected=rec['result']
            # This is receipt replay with a fixture action, not the historic service or model.
            substitutions=[]
            for argument_path,literal in leaves(args):
                matches=[]
                for bid,val in prior:
                    matches += [(bid,p) for p,v in leaves(val) if v==literal]
                if matches:
                    candidates+=1
                    if len(matches)==1:
                        bid,p=matches[0];ref={'binding':bid,'path':list(p)}
                        assert resolve_reference(ScopedStore(r,'replay'),ref)==literal
                        try:resolve_reference(ScopedStore(r,'other'),ref)
                        except PermissionError:pass
                        else:raise AssertionError('scope failure')
                        b=r.retrieve_binding('replay',bid);assert b.version==1 and b.provenance
                        exact+=1;substitutions.append((argument_path,ref));literal_bytes+=len(json.dumps(literal,ensure_ascii=False).encode());reference_bytes+=len(json.dumps({'$ref':ref},ensure_ascii=False).encode())
                    else:ambiguous+=1
            name='fixture_'+str(idx);calls=[]
            def operation(_expected=expected,_calls=calls,**kwargs):
                _calls.append(copy.deepcopy(kwargs));return copy.deepcopy(_expected)
            r.registry.register(Action(name,operation,{k:'json' for k in args},output_type='json'))
            if substitutions:
                substituted=copy.deepcopy(args)
                for argument_path,ref in substitutions:
                    parent=substituted
                    for part in argument_path[:-1]:parent=parent[part]
                    parent[argument_path[-1]]={'$ref':ref}
                assert r.check_preconditions('replay',name,substituted)==args
                reference_invocations+=1
            bid='fixture_'+str(idx);r.create_binding('replay',{'id':bid,'name':action,'data_type':'json'})
            actual=r.execute_action('replay',name,args,output_binding=bid,idempotency_key=key)
            assert actual==expected and calls==[args]
            assert r.execute_action('replay',name,args,output_binding=bid,idempotency_key=key)==expected and len(calls)==1
            prior.append((bid,expected));replayed+=1
            if idx==len(receipts)//2:
                snapshot=Path(tmp)/'snapshot.json';r.save(snapshot);r=TaskRuntime.load(snapshot,registry=r.registry)
                for b,v in prior:assert r.retrieve_binding('replay',b).value==v
                restored=len(prior)
    return {'source':path,'recorded_successful_receipts':len(receipts),'replayed_receipts':replayed,'restored_bindings':restored,'candidate_matching_literal_arguments':candidates,'unambiguous_exact_hydrations':exact,'ambiguous_matches':ambiguous,'equivalent_reference_invocations':reference_invocations,'literal_json_bytes':literal_bytes,'reference_json_bytes':reference_bytes,'limits':'Fixture contracts inferred from saved arguments; no live service, failed actions, model decision, or historical prompt equivalence replayed.'}

def artifacts():
    pdf=ROOT/'results/workplace_regression_20261205/runs/admin-remove-pages-pdf/R';wb=ROOT/'results/workplace_modes_20261205/runs/ds-fix-table-values-and-missing-answers/P'
    result={}
    for name,base,action,fn,arg in [('pdf',pdf,'remove_pdf_pages',remove_pdf_pages,'pages_json'),('workbook',wb,'modify_workbook',edit_workbook,'changes_json')]:
        traj=json.loads((base/'trajectory.json').read_text());rec=next(x for x in traj['runtime_snapshot']['receipts'].values() if x['signature']['action']==action)
        ed=next((base/'artifact_evidence').iterdir());src=(ed/'source').read_bytes();source_hash=hashlib.sha256(src).hexdigest();assert src==(ed/'source_after').read_bytes()
        out,metadata=fn(src,rec['signature']['arguments'][arg]);recorded=(ed/'output').read_bytes()
        if name=='pdf':
            a=PdfReader(io.BytesIO(src));b=PdfReader(io.BytesIO(out));c=PdfReader(io.BytesIO(recorded))
            expected=[x.extract_text() for x in a.pages[:17]];assert [x.extract_text() for x in b.pages]==expected==[x.extract_text() for x in c.pages]
            result[name]={'source_pages':len(a.pages),'output_pages':len(b.pages),'page_text_verified':len(expected),'source_unchanged':True,'limitations':metadata['fidelity']}
        else:
            s=load_workbook(io.BytesIO(src),data_only=False);b=load_workbook(io.BytesIO(out),data_only=False);c=load_workbook(io.BytesIO(recorded),data_only=False)
            changes=json.loads(rec['signature']['arguments'][arg]);changed={(x['sheet'],x['cell'].upper()) for x in changes};assert s.sheetnames==b.sheetnames==c.sheetnames
            preserved=formulas=0
            for ws in s:
                for row in ws:
                    for cell in row:
                        if (ws.title,cell.coordinate) not in changed:
                            dest=b[ws.title][cell.coordinate];assert cell.value==dest.value and cell._style==dest._style;preserved+=1
                            if cell.data_type=='f':formulas+=1
            for x in changes:assert b[x['sheet']][x['cell']].value==x['value']==c[x['sheet']][x['cell']].value
            result[name]={'changed_cells':len(changes),'unchanged_cells_checked':preserved,'unchanged_formulas_checked':formulas,'sheet_names_preserved':True,'source_unchanged':True,'limitations':metadata['preservation']}
        result[name]['source_sha256']=source_hash
    return result

def calculation():
    calc=lambda op,vals:calculate_exact(json.dumps({'operation':op,'values':vals,'places':2,'rounding':'half_even'}))['value']
    assert calc('mean',['35.3','41.8','35.9'])=='37.67'
    table={'schema':{'department':'string','employee':'string','minutes':'integer'},'rows':[{'department':'A','employee':'a','minutes':480},{'department':'A','employee':'b','minutes':450},{'department':'B','employee':'c','minutes':510}]}
    spec={'operation':'group_aggregate','missing':'reject','group_by':['department'],'aggregates':[{'column':'minutes','function':'sum','as':'minutes'},{'column':'employee','function':'count','as':'people'}]}
    output,metadata=transform(table,spec);assert output['rows']==[{'department':'A','minutes':930,'people':2},{'department':'B','minutes':510,'people':1}]
    return {'historical_average':'37.67','grouped_fixture_rows':3,'groups':2,'note':'Attendance-shaped synthetic fixture; not the historical employee/department workflow.'}

def historical_attendance():
    # Oracle rosters were transcribed from three recorded received messages in the
    # original independent check; no evaluator output is supplied to an agent.
    rosters=load('results/offline_architecture_20261205/attendance_rosters.json')
    department={person:dept for dept,people in rosters.items() for person in people}
    rows=[]
    with (ROOT/'results/workplace_regression_20261205/readiness/attendance_source.csv').open(newline='') as f:
        for raw in csv.DictReader(f,skipinitialspace=True):
            r={k.strip():v.strip() for k,v in raw.items()}; start=r['Clock-in'];end=r['Clock-out']
            h,m=map(int,start.split(':')); a=h*60+m;h,m=map(int,end.split(':'));b=h*60+m
            assert b>=a and r['Name'] in department
            rows.append({'department':department[r['Name']],'employee':r['Name'],'minutes':b-a,'departure':int(1050<=b<=1080),'late':int(a>540)})
    table={'schema':{'department':'string','employee':'string','minutes':'integer','departure':'integer','late':'integer'},'rows':rows}
    sums=[{'column':x,'function':'sum','as':x} for x in ('minutes','departure','late')]
    per_employee,_=transform(table,{'operation':'group_aggregate','missing':'reject','group_by':['department','employee'],'aggregates':sums+[{'column':'employee','function':'count','as':'days'}]})
    assert len(per_employee['rows'])==17 and all(x['days']==10 for x in per_employee['rows'])
    per_department,_=transform(per_employee,{'operation':'group_aggregate','missing':'reject','group_by':['department'],'aggregates':sums+[{'column':'employee','function':'count','as':'people'}]})
    reference=load('results/workplace_regression_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/H/independent_attendance_check.json')['results']
    for r in per_department['rows']:
        values=[r['minutes']/(r['people']*600),r['departure']/r['people'],r['late']/r['people']]
        assert all(abs(a-b)<1e-8 for a,b in zip(values,reference[r['department']]['expected'])), (r['department'], values, reference[r['department']]['expected'])
    return {'source_rows':len(rows),'employees':len(per_employee['rows']),'departments':len(per_department['rows']),'metrics_compared':18,'matches_prior_independent_calculation':True,'note':'Oracle uses recorded membership, known ten-day observations and the prior independent interpretation; not an autonomous planner or official score.'}

def configured_arithmetic_workflow():
    from tulga import TulgaAgent
    class NoModel:
        def __getattr__(self, name):raise AssertionError('model inference forbidden')
    class EmptyBackend:
        def list_capabilities(self):return []
        def validate(self,name,args):raise ValueError('unavailable')
    spec={'operation':'mean','values':['35.3','41.8','35.9'],'places':2,'rounding':'half_even'}
    plan={'steps':[{'id':'mean','skill':'native_action','goal':'Compute exact historical average',
        'inputs':{'name':'calculate_exact','arguments':{'spec_json':json.dumps(spec)}},'output':'mean'}]}
    agent=TulgaAgent(NoModel(),EmptyBackend());task=agent.execute('Compute percentage average',plan,task_id='oracle',budget=0)
    agent.advance();assert agent.inspect(task)['status']=='completed'
    assert agent.outputs(task)[0]['value']['value']=='37.67'
    return {'runtime_status':'completed','answer':'37.67','model_calls':0,'note':'Configured procedure over recorded numbers; no autonomous decision.'}

def main():
    result={'receipt_replay':replay(),'oracle_artifacts':artifacts(),'oracle_calculation':calculation(),'historical_attendance':historical_attendance(),'configured_arithmetic':configured_arithmetic_workflow()}
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
