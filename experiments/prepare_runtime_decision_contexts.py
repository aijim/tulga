"""Offline construction of actual TULGA prompt shapes for synthetic decisions."""
import hashlib,json,socket
from pathlib import Path
socket.socket.connect=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('offline'));socket.socket.connect_ex=socket.socket.connect
from runtime.unified.reactive import POLICY
from runtime.unified.skills import SkillPlanner
from adapters.workplace.table_processing import TableProcessingBackend
from adapters.workplace.inspection import BindingInspectionBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.event_agent import WorkplaceEventAgent
from tests.test_flat_reactive import Echo

class Captured(Exception):pass
class Capture:
 def complete(self,prompt):self.prompt=prompt;raise Captured()

def main():
 cases=json.loads(Path('experiments/local_decision_cases.json').read_text())['cases']
 specs={x['name']:x for b in [TableProcessingBackend(),BindingInspectionBackend(),DockerWorkspaceBackend('offline')] for x in b.list_capabilities()}
 agent=WorkplaceEventAgent(Capture(),Echo());specs['calculate_exact']={'description':agent.runtime.registry.actions['calculate_exact'].description}
 result=[]
 for case in cases:
  actions=[]
  for name,args in case['tools'].items():
   description=specs.get(name,{}).get('description','Perform '+name+' using the supplied arguments.')
   types={'string':'str','integer':'int','array':'list','json':'json'}
   actions.append({'name':name,'inputs':{k:types[v] for k,v in args.items()},'output_type':'dict','description':description,'execution_type':'unknown'})
  context={'goal':case['goal'],'constraints':[],'bindings':[],'history':[{'observation':case['evidence']}]}
  reactive={'instruction':POLICY,**context,'available_actions':actions}
  simplified={**reactive,'instruction':'Use the supplied evidence and authorized actions. Return JSON {"kind":"tool","name":"...","arguments":{...}} or {"kind":"respond","text":"..."}.'}
  cap=Capture();planner=SkillPlanner(cap)
  try:planner.plan(case['goal'],context,actions)
  except Captured:pass
  plan=json.loads(cap.prompt)
  result.append({'case':case['id'],'reactive':reactive,'simplified':simplified,'procedural':plan,'actions':actions})
 raw=json.dumps(result,ensure_ascii=False,indent=2);out=Path('results/local_decision_evaluation_20261205/runtime_contexts.json');out.parent.mkdir(parents=True,exist_ok=True)
 if out.exists():raise ValueError('refuse overwrite')
 out.write_text(raw);out.chmod(0o600)
 print('cases',len(result),'sha256',hashlib.sha256(raw.encode()).hexdigest())
if __name__=='__main__':main()
