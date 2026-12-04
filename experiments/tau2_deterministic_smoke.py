"""Official τ² orchestrator/evaluator with scripted user/model; not an agent benchmark."""
import json
from types import SimpleNamespace
from tau2.runner import build_environment,get_tasks,run_simulation
from tau2.orchestrator.orchestrator import Orchestrator
from tau2.evaluator.evaluator import EvaluationType
from tau2.data_model.message import UserMessage
from tau2.user.user_simulator import DummyUser
from adapters.tau2.v01_reactive import TulgaReactiveTauAgent

class ScriptedUser(DummyUser):
 def __init__(self):super().__init__();self.count=0
 def generate_next_message(self,message,state):
  self.count+=1;return UserMessage(role='user',content='Find a user by email.' if self.count==1 else '###STOP###'),state
 def is_stop(self,message):return message.content=='###STOP###'
class ScriptedModel:
 def __init__(self):self.count=0
 def complete(self,prompt):
  self.count+=1;d={'kind':'tool','name':'find_user_id_by_email','arguments':{'arguments_json':'{"email":"not-found@example.invalid"}'}} if self.count==1 else {'kind':'respond','text':'I could not find the account.'}
  return SimpleNamespace(text=json.dumps(d),input_tokens=None,output_tokens=None,latency_seconds=0,raw=None)
def main():
 env=build_environment('retail');task=get_tasks('retail',task_ids=['0'])[0];model=ScriptedModel();agent=TulgaReactiveTauAgent(env.get_tools(),env.get_policy(),model,budget=4)
 orches=Orchestrator(domain='retail',agent=agent,user=ScriptedUser(),environment=env,task=task,max_steps=10,max_errors=5,seed=42)
 result=run_simulation(orches,evaluation_type=EvaluationType.ENV)
 print(json.dumps({'kind':'scripted_compatibility_only','task':'0','evaluation':'official ENV component, not full task score','reward':result.reward_info.reward if result.reward_info else None,'model_calls':model.count,'termination':str(result.termination_reason)}))
if __name__=='__main__':main()
