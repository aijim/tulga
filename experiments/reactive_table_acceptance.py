"""Two small model-driven table cases; no benchmark or evaluator access."""
import json
import os
from pathlib import Path
import time
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.table_processing import TableProcessingBackend
from runtime.unified.redaction import redact
from tulga import TulgaAgent


def main():
 root=Path('results/reactive_v01_acceptance');root.mkdir(parents=True,exist_ok=False)
 data={'schema':{'employee':'string','days':'integer','cost':'decimal'},'rows':[{'employee':'A','days':2,'cost':'0.10'},{'employee':'A','days':3,'cost':'0.20'},{'employee':'B','days':1,'cost':'2.50'}]}
 for mode in ('voluntary','explicit'):
  task='attendance';goal='Calculate total days and total cost by employee from the attendance table. Preserve exact monetary values.'
  if mode=='explicit':goal+=' Use a registered deterministic table-processing capability for the aggregation.'
  record={'mode':mode,'model':'gpt-6.2-sol','reasoning_effort':'medium','goal':goal,'budget':5};start=time.monotonic()
  client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium',timeout=90)
  agent=TulgaAgent(client,CombinedBackend(TableProcessingBackend()),artifact_root=root/(mode+'-artifacts'),artifact_threshold=1)
  try:
   agent.submit(goal,execution_mode='reactive',task_id=task,inputs={'attendance':data},budget=5);record['advance']=agent.advance(max_steps=5)
   record['status']=agent.inspect(task);r=agent._controller.runtime;state=r.agent_state['__flat_reactive__'][task];record['traces']=state['traces'];record['history']=state['history'];record['outputs']=agent.outputs(task,include_intermediate=True);record['evidence']=agent.evidence(task)
   processing=[x['provenance'][0] for x in r.agent_state.get('__information__',{}).get('objects',{}).values() if x.get('provenance') and x['provenance'][0].get('action')=='process_table'];record['processing']=processing;record['tables']=[r.store.artifact_store.get(x['output_ref']) for x in processing]
   verified=any(any(row.get('employee')=='A' and 5 in row.values() and '0.30' in row.values() for row in table['rows']) and any(row.get('employee')=='B' and 1 in row.values() and '2.50' in row.values() for row in table['rows']) for table in record['tables'])
   record['independent_check']={'expected_rows_observed':verified};
  except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}'
  record['elapsed_seconds']=time.monotonic()-start;path=root/(mode+'.json');path.write_text(json.dumps(redact(record),indent=2,ensure_ascii=False,default=str));os.chmod(path,0o600)
  print(mode,'status',record.get('status',{}).get('status'),'group_calls',len(record.get('processing',[])),'verified',record.get('independent_check',{}).get('expected_rows_observed'),'error',bool(record.get('error')),flush=True)
if __name__=='__main__':main()
