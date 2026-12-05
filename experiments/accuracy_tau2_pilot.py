"""Small frozen paired τ² evaluation; records agent and simulated-user inference."""
import argparse,json,os,sys
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from experiments.controlled_recording import BudgetLedger,InferenceRecorder
import experiments.cross_tau2_pilot as pilot
import adapters.tau2.agents as history
import tau2.user.user_simulator as users
from tau2.runner import get_tasks

p=argparse.ArgumentParser();p.add_argument('--task',required=True,choices=['5','6','8','27']);p.add_argument('--condition',required=True,choices=['B1','T1']);p.add_argument('--output-dir',required=True);a=p.parse_args();root=Path(a.output_dir);root.mkdir(parents=True,exist_ok=True);os.chmod(root,0o700);name=a.task+'_'+a.condition
if (root/(name+'.json')).exists() or (root/(name+'_inferences.json')).exists():raise ValueError('refuse overwrite')
task=get_tasks('retail',task_ids=[a.task])[0]
if task.evaluation_criteria.nl_assertions or task.evaluation_criteria.communicate_info:raise ValueError('unmetered evaluator model required')
rec=InferenceRecorder(root/(name+'_inferences.json'),BudgetLedger(root/'budget_ledger.json',30,7.5,name),a.task,a.condition)
class Client(OpenAIResponsesClient):
 def __init__(self,*args,**kw):
  super().__init__(*args,**kw);orig=self._client.responses.create
  def create(**body):body['max_output_tokens']=2048;return orig(**body)
  self._client.responses.create=create
 def complete(self,prompt):
  entry,start=rec.start(self.model,'agent_decision',{'model':self.model,'prompt':prompt,'reasoning_effort':self.reasoning_effort,'max_output_tokens':2048},2048,self.reasoning_effort)
  try:r=super().complete(prompt)
  except Exception as e:rec.finish(entry,start,error=e);raise
  rec.finish(entry,start,{'text':r.text,'usage':(r.raw or {}).get('usage'),'provider_response':r.raw});return r

def wrap(fn,model,purpose,cap):
 def call(*args,**kw):
  kw['max_tokens']=cap;kw['num_retries']=0
  msgs=[m.model_dump(mode='json',exclude_none=True) for m in kw.get('messages',[])];tools=[t.openai_schema for t in (kw.get('tools') or [])]
  entry,start=rec.start(model,purpose,{'model':kw.get('model'),'messages':msgs,'tools':tools,'max_tokens':cap},cap,'medium' if purpose=='agent_decision' else None)
  try:r=fn(*args,**kw)
  except Exception as e:rec.finish(entry,start,error=e);raise
  rec.finish(entry,start,r.model_dump(mode='json',exclude_none=True));return r
 return call
history.generate=wrap(history.generate,'gpt-6.2-sol','agent_decision',2048)
users.generate=wrap(users.generate,'gpt-4.1-mini','user_simulator',1024)
pilot.OpenAIResponsesClient=Client
sys.argv=['accuracy_tau2_pilot','--domain','retail','--task',a.task,'--condition',a.condition,'--output',str(root/(name+'.json'))]
pilot.main()
