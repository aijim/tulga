"""Small model-driven capability checks on synthetic files; not a benchmark."""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import traceback
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from pypdf import PdfReader, PdfWriter
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.table_processing import TableProcessingBackend
from runtime.unified.redaction import redact
from tulga import TulgaAgent

TABLE={'schema':{'employee':'string','department':'string','days':'integer','cost':'decimal'},'rows':[{'employee':'Alice','department':'A','days':2,'cost':'0.10'},{'employee':'Alice','department':'A','days':3,'cost':'0.20'},{'employee':'Bob','department':'B','days':4,'cost':'2.50'}]}


def prepare(container,tmp):
    w=Workbook();s=w.active;s.title='data';s['A1']='unchanged';s['A1'].font=Font(bold=True);s['B2']='=SUM(1,2)';s['C3']='x';w.create_sheet('other')['A1']='keep';w.save(tmp/'source.xlsx');w.close()
    pdf=PdfWriter()
    for width in (100,200,300):pdf.add_blank_page(width=width,height=100)
    with (tmp/'source.pdf').open('wb') as f:pdf.write(f)
    subprocess.run(['docker','exec',container,'sh','-c','mkdir -p /workspace && chmod 777 /workspace'],check=True,capture_output=True)
    for name in ('source.xlsx','source.pdf'):
        subprocess.run(['docker','cp',str(tmp/name),container+':/workspace/'+name],check=True,capture_output=True)
        subprocess.run(['docker','exec',container,'chmod','644','/workspace/'+name],check=True,capture_output=True)


def run():
    p=argparse.ArgumentParser();p.add_argument('--container',required=True);p.add_argument('--output',required=True);p.add_argument('--case',choices=['attendance','workbook','pdf']);p.add_argument('--require-grouping',action='store_true');a=p.parse_args()
    root=Path(a.output);root.mkdir(parents=True,exist_ok=False);client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=90)
    cases=[('attendance','For the supplied attendance table, calculate total days and total cost for each employee and department. Preserve exact decimal costs.',{'attendance':TABLE}),('workbook','In /workspace/source.xlsx replace the value in data!C3 with 0. Write /workspace/updated.xlsx. Preserve other workbook content.',None),('pdf','Create /workspace/shortened.pdf from /workspace/source.pdf with page 2 removed, preserving the other pages in order.',None)]
    if a.case:cases=[case for case in cases if case[0]==a.case]
    if a.require_grouping:cases=[(name,goal+' Use a deterministic table-processing capability to perform the aggregation.',inputs) if name=='attendance' else (name,goal,inputs) for name,goal,inputs in cases]
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d);prepare(a.container,tmp)
        for name,goal,inputs in cases:
            destination=root/(name+'.json');record={'scenario':name,'goal':goal,'model':'gpt-6.2-sol','reasoning_effort':'medium','budget':3,'started':time.time(),'host_setup':'synthetic data and disposable container'}
            agent=TulgaAgent(client,CombinedBackend(DockerWorkspaceBackend(a.container),TableProcessingBackend()),artifact_root=root/(name+'-artifacts'),artifact_threshold=1)
            try:
                task=agent.submit(goal,execution_mode='autonomous',task_id=name,budget=3,inputs=inputs)
                record['advance']=agent.advance(max_steps=20)
                record['status']=agent.inspect(task);record['outputs']=agent.outputs(task);record['evidence']=agent.evidence(task)
                r=agent._controller.runtime;record['traces']=agent._controller.skill_runner.state.get('traces',[]);record['errors']=agent._controller.skill_runner.state.get('errors',[])
                if name=='attendance':
                    entries=[x['provenance'][0] for x in r.agent_state.get('__information__',{}).get('objects',{}).values() if x.get('provenance') and x['provenance'][0].get('action')=='process_table'];record['processing']=entries
                    if entries:
                        tables=[r.store.artifact_store.get(entry['output_ref']) for entry in entries];record['actual_tables']=tables
                        rows=[row for table in tables for row in table['rows']]
                        expected=[{'employee':'Alice','total_days':5,'total_cost':'0.30'},{'employee':'Bob','total_days':4,'total_cost':'2.50'},{'department':'A','total_days':5,'total_cost':'0.30'},{'department':'B','total_days':4,'total_cost':'2.50'}]
                        record['independent_check']={'expected_employee_and_department_rows_present':all(want in rows for want in expected),'note':'Checks exact column names; other correct schemas require manual review.'}
                if name=='workbook':
                    cp=subprocess.run(['docker','cp',a.container+':/workspace/updated.xlsx',str(tmp/'updated.xlsx')],capture_output=True)
                    if cp.returncode==0:
                        w=load_workbook(tmp/'updated.xlsx',data_only=False);record['independent_check']={'requested_value':w['data']['C3'].value==0,'sheet_names':w.sheetnames==['data','other'],'formula':w['data']['B2'].value=='=SUM(1,2)','style':bool(w['data']['A1'].font.bold),'other_sheet':w['other']['A1'].value=='keep'};w.close()
                if name=='pdf':
                    cp=subprocess.run(['docker','cp',a.container+':/workspace/shortened.pdf',str(tmp/'shortened.pdf')],capture_output=True)
                    if cp.returncode==0:record['independent_check']={'retained_page_widths':[float(x.mediabox.width) for x in PdfReader(tmp/'shortened.pdf').pages],'matches_expected':[float(x.mediabox.width) for x in PdfReader(tmp/'shortened.pdf').pages]==[100,300]}
            except Exception as exc:
                record['error']=f'{type(exc).__name__}: {exc}';record['traceback']=traceback.format_exc();record['traces']=agent._controller.skill_runner.state.get('traces',[]);record['errors']=agent._controller.skill_runner.state.get('errors',[])
            record['elapsed_seconds']=time.time()-record['started'];destination.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(destination,0o600)
            print(name,'status',record.get('status',{}).get('status'),'error',bool(record.get('error')),'check',record.get('independent_check'),flush=True)

if __name__=='__main__':run()
