"""One configured attendance task over local recorded fixtures; no service or model."""
import csv,io,json,socket,tempfile
from pathlib import Path
from unittest.mock import patch
socket.socket.connect=lambda *a,**k: (_ for _ in ()).throw(RuntimeError('offline'))
socket.socket.connect_ex=socket.socket.connect
from openpyxl import load_workbook
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.table_processing import TableProcessingBackend
from experiments.offline_workflow_evaluation import ROOT, FixtureBackend, NoModel, load, step
from tulga import TulgaAgent

def main():
 source=(ROOT/'results/workplace_regression_20261205/readiness/attendance_source.csv').read_bytes()
 rosters=load('results/offline_architecture_20261205/attendance_rosters.json')
 expected=load('results/workplace_regression_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/H/independent_attendance_check.json')['results']
 roster=io.StringIO(newline='');writer=csv.writer(roster);writer.writerow(['Name','Department'])
 for department,people in rosters.items():
  for person in people:writer.writerow([person,department])
 attendance_schema={'Name':'string','Date':'string','Clock-in':'string','Clock-out':'string'};roster_schema={'Name':'string','Department':'string'}
 def operation(i,spec,left,right='',deps=None):
  return step(i,'process_table',{'binding':{'$output':left},'right_binding':({'$output':right} if right else ''),'spec_json':json.dumps(spec)},deps)
 def aggregate(col,name,fn='sum'):return {'column':col,'function':fn,'as':name}
 def divide(num,den,name,unit_divisor=1):return {'function':'divide','numerator':num,'denominator':den,'unit_divisor':unit_divisor,'places':12,'as':name}
 def derived(rules):return {'operation':'derive','missing':'reject','derived':rules}
 grouped=lambda keys,aggs:{'operation':'group_aggregate','missing':'reject','group_by':keys,'aggregates':aggs}
 steps=[
  step('download_attendance','download_document',{'remote_path':'attendance.csv','path':'/workspace/source.csv'}),
  step('read_attendance','read_file',{'path':'/workspace/source.csv'},['download_attendance']),
  step('parse_attendance','parse_csv_table',{'binding':{'$output':'read_attendance_output'},'schema_json':json.dumps(attendance_schema)},['read_attendance']),
  step('download_roster','download_document',{'remote_path':'roster.csv','path':'/workspace/roster.csv'}),
  step('read_roster','read_file',{'path':'/workspace/roster.csv'},['download_roster']),
  step('parse_roster','parse_csv_table',{'binding':{'$output':'read_roster_output'},'schema_json':json.dumps(roster_schema)},['read_roster']),
  operation('join',{'operation':'join','missing':'reject','join':{'keys':['Name'],'how':'left','cardinality':'many_to_one'}},'parse_attendance_output','parse_roster_output',['parse_attendance','parse_roster']),
  operation('derive_times',derived([{'function':'time_difference','start':'Clock-in','end':'Clock-out','as':'minutes'}, {'function':'time_between','column':'Clock-out','lower':'17:30','upper':'18:00','inclusive':True,'as':'departure'}, {'function':'time_after','column':'Clock-in','threshold':'09:00','as':'late'}]),'join_output',deps=['join']),
  operation('employee_totals',grouped(['Name','Department'],[aggregate('minutes','minutes'),aggregate('departure','departure'),aggregate('late','late'),aggregate('Name','days','count')]),'derive_times_output',deps=['derive_times']),
  operation('employee_hours',derived([divide('minutes','days','hours',60)]),'employee_totals_output',deps=['employee_totals']),
  operation('department_totals',grouped(['Department'],[aggregate('hours','hours_sum'),aggregate('departure','departures_sum'),aggregate('late','late_sum'),aggregate('Name','people','count')]),'employee_hours_output',deps=['employee_hours']),
  operation('department_means',derived([divide('hours_sum','people','mean_hours'),divide('departures_sum','people','mean_departure'),divide('late_sum','people','mean_late')]),'department_totals_output',deps=['department_totals']),
  step('rows','table_to_rows',{'binding':{'$output':'department_means_output'},'columns_json':json.dumps([{'column':'Department','header':'Name','type':'text'},{'column':'mean_hours','header':'Department Average Work Length','type':'number'},{'column':'mean_departure','header':'Departmetn Average On-time Departure Count','type':'number'},{'column':'mean_late','header':'Department Average Late Arrival Count','type':'number'}])},['department_means']),
  step('write','write_spreadsheet',{'path':'/workspace/department-april-attendace.xlsx','rows_json':{'$output':'rows_output'}},['rows'])]
 with tempfile.TemporaryDirectory() as tmp:
  backend=FixtureBackend(Path(tmp)/'workspace',{'attendance.csv':source,'roster.csv':roster.getvalue().encode()})
  agent=TulgaAgent(NoModel(),CombinedBackend(backend,TableProcessingBackend()),artifact_root=Path(tmp)/'objects')
  task=agent.execute('Calculate and deliver department attendance',{'steps':steps},task_id='attendance',budget=0)
  with patch.object(agent._controller.runtime,'export_binding',side_effect=AssertionError('native output export is not permitted')) as exports:
   agent.advance(max_steps=100)
  assert exports.call_count==0
  status=agent.inspect(task)['status']
  if status!='completed':
   print(json.dumps({'status':status,'errors':agent._controller.skill_runner.state['errors']},indent=2));raise SystemExit(1)
  assert backend.path('/workspace/source.csv').read_bytes()==source
  book=load_workbook(backend.path('/workspace/department-april-attendace.xlsx'),data_only=False);assert len(book.sheetnames)==1
  rows=list(book.active.values);assert len(rows)==7 and all(len(row)==4 for row in rows)
  assert rows[0]==('Name','Department Average Work Length','Departmetn Average On-time Departure Count','Department Average Late Arrival Count')
  actual={r[0]:r[1:] for r in rows[1:]};assert len(actual)==len(expected)==6
  assert all(all(abs(a-b)<1e-8 for a,b in zip(actual[name],data['expected'])) for name,data in expected.items())
  r=agent._controller.runtime
  print(json.dumps({'status':status,'workflow_steps':len(steps),'model_calls':0,'department_rows':len(actual),'verified_metrics':18,'filename':'department-april-attendace.xlsx','source_preserved':True,'host_intermediate_processing':False,'roster_fixture':'transcribed from recorded replies before execution','native_export_calls':exports.call_count,'output_bindings':len(agent.outputs(task))},indent=2))
if __name__=='__main__':main()
