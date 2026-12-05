"""Independent bounded checks of recorded workbook and attendance outputs."""
import hashlib,json,os
from pathlib import Path
from openpyxl import load_workbook
root=Path('results/workplace_modes_20261205/runs');old=Path('results/workplace_regression_20261205');prior=json.loads((old/'runs/hr-check-attendance-multiple-days-department-with-chat/H/independent_attendance_check.json').read_text());original_csv=(old/'readiness/attendance_source.csv').read_text()
def load(path):
 with path.open('rb') as f:return load_workbook(f,data_only=False)
for mode in ('H','R','P'):
 p=root/'ds-fix-table-values-and-missing-answers'/mode;t=p/'trajectory.json';o=p/'output_0'
 if not t.exists() or not o.exists():continue
 record=json.loads(t.read_text());edits=[e for e in record.get('artifact_edit_evidence',[]) if e.get('output_path')=='/workspace/corrected_other_corp_area_totals.xlsx' and e.get('source_copied')]
 if not edits:continue
 src=p/'artifact_evidence'/edits[0]['execution_id']/'source';after=src.with_name('source_after');a=load(src);b=load(o);s=a['data'];v=b['data'];miss=[c for row in s for c in row if c.value=='x'];r={'source_unchanged':after.exists() and hashlib.sha256(src.read_bytes()).digest()==hashlib.sha256(after.read_bytes()).digest(),'sheet_names_preserved':a.sheetnames==b.sheetnames,'missing_x_total':len(miss),'missing_x_remaining':sum(v[c.coordinate].value not in (0,'0') for c in miss),'original_formulas_changed':[c.coordinate for row in s for c in row if c.data_type=='f' and v[c.coordinate].value!=c.value],'style_changes':[c.coordinate for row in s for c in row if c._style!=v[c.coordinate]._style],'question_B91_preserved':s['B91'].value==v['B91'].value,'answer_B24':v['B24'].value,'answer_B92':v['B92'].value};a.close();b.close();out=p/'independent_workbook_check.json';out.write_text(json.dumps(r,indent=2));os.chmod(out,0o600);print('workbook',mode,r)
for mode in ('H','R','P'):
 p=root/'hr-check-attendance-multiple-days-department-with-chat'/mode;t=p/'trajectory.json';o=p/'output_0'
 if not t.exists() or not o.exists():continue
 rec=json.loads(t.read_text());rt=rec['runtime_snapshot'];vals=[]
 for z in rt.get('observations',{}).values():
  v=z.get('value');
  if isinstance(v,dict) and 'content' in v:vals.append(v['content'])
  if isinstance(v,dict) and isinstance(v.get('value'),dict) and 'content' in v['value']:vals.append(v['value']['content'])
 if mode=='H':vals.extend(x['result'].get('value',{}).get('content') for x in rec.get('actions',[]) if x.get('name')=='read_file')
 b=load(o);rows=list(b.active.values);b.close();actual={x[0]:x[1:] for x in rows[1:]};ref=prior['results'];match=True
 for department,v in ref.items():
  got=actual.get(department)
  if got is None or any(type(got[i]) not in (int,float) or abs(got[i]-v['expected'][i])>1e-6 for i in range(3)):match=False
 r={'source_csv_matches_prior_verified':original_csv in vals,'numeric_department_values_match_prior':match,'department_count':len(actual),'caveat':'Confirm received rosters match prior independently; does not validate formulas or altered rosters.'};out=p/'independent_attendance_check.json';out.write_text(json.dumps(r,indent=2));os.chmod(out,0o600);print('attendance',mode,r)
