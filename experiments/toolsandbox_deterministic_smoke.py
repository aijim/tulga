"""Official ToolSandbox execution/evaluator with scripted roles; not an agent benchmark."""
import json,random,sys
from pathlib import Path
from types import SimpleNamespace
from tool_sandbox.common.execution_context import RoleType,DatabaseNamespace
from tool_sandbox.common.message_conversion import Message
from tool_sandbox.common.tool_discovery import ToolBackend
from tool_sandbox.roles.base_role import BaseRole
from tool_sandbox.roles.execution_environment import ExecutionEnvironment
from tool_sandbox.scenarios import named_scenarios
from adapters.toolsandbox.role import TulgaSandboxRole
class ScriptedUser(BaseRole):
 role_type=RoleType.USER
 def __init__(self):self.count=0
 def respond(self,ending_index=None):
  self.count+=1
  if self.count==1:self.add_messages([Message(sender=RoleType.USER,recipient=RoleType.AGENT,content='Please turn off cellular service.')])
  else:self.add_messages([Message(sender=RoleType.USER,recipient=RoleType.EXECUTION_ENVIRONMENT,content='end_conversation()')])
class ScriptedModel:
 def __init__(self):self.calls=0
 def complete(self,prompt):
  self.calls+=1;result=({'kind':'tool','name':'set_cellular_service_status','arguments':{'arguments_json':'{"on": false}'}} if self.calls==1 else {'kind':'respond','text':'Cellular service is off.'})
  return SimpleNamespace(text=json.dumps(result),input_tokens=None,output_tokens=None,raw=None,latency_seconds=0)
def main():
 random.seed(42);scenario=named_scenarios(ToolBackend.DEFAULT)['cellular_off'];model=ScriptedModel();role=TulgaSandboxRole(model,budget=4)
 out=Path(sys.argv[1]);result=scenario.play_and_evaluate({RoleType.AGENT:role,RoleType.USER:ScriptedUser(),RoleType.EXECUTION_ENVIRONMENT:ExecutionEnvironment()},out,'cellular_off')
 assert result.ending_context.get_database(DatabaseNamespace.SETTING)['cellular'][0] is False
 assert role.agent.inspect(role.active)['status']=='completed' and len(role.agent._controller.runtime.observations)>0
 assert model.calls<=4
 print(json.dumps({'scenario':'cellular_off','kind':'scripted_compatibility_only','model_calls':model.calls,'runtime_status':role.agent.inspect(role.active)['status'],'state_change_verified':True,'observation_delivery_verified':True,'milestone_similarity':result.evaluation_result.milestone_similarity,'official_similarity':result.evaluation_result.similarity,'errors':role.errors}))
if __name__=='__main__':main()
