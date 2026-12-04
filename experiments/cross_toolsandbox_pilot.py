"""Predeclared ToolSandbox smoke using its official scenario/user/evaluator."""
import argparse,json,os,random,subprocess,sys,time,traceback
from pathlib import Path
from types import SimpleNamespace
from tool_sandbox.common.execution_context import RoleType
from tool_sandbox.common.tool_discovery import ToolBackend
from tool_sandbox.roles.execution_environment import ExecutionEnvironment
from tool_sandbox.roles.openai_api_agent import OpenAIAPIAgent
from tool_sandbox.roles.openai_api_user import OpenAIAPIUser
from tool_sandbox.scenarios import named_scenarios
from adapters.toolsandbox.role import TulgaSandboxRole
from runtime.unified.redaction import redact

class ProxyClient:
 def complete(self,prompt):
  proc=subprocess.run(['/home/shui/OCHS4/.venv/bin/python','-m','experiments.isolated_model_bridge'],input=prompt,text=True,capture_output=True,timeout=150,cwd='/home/shui/OCHS4')
  if proc.returncode:raise RuntimeError('isolated model request failed: '+redact(proc.stdout[-1500:]))
  data=json.loads(proc.stdout);return SimpleNamespace(**data)
class OfficialAgent(OpenAIAPIAgent):
 model_name='gpt-6.2-sol'
 def __init__(self,model_name='gpt-6.2-sol'):
  super().__init__();self.calls=[];self.model_name=model_name
 def model_inference(self,*args,**kwargs):
  start=time.monotonic();extra={'reasoning_effort':'none'} if self.model_name=='gpt-6.2-sol' else {};response=self.openai_client.chat.completions.create(model=self.model_name,messages=kwargs['openai_messages'],tools=kwargs['openai_tools'],extra_body=extra);self.calls.append({'usage':response.usage.model_dump() if response.usage else None,'latency_seconds':time.monotonic()-start});return response
class User(OpenAIAPIUser):
 model_name='gpt-4.1-mini'
 def __init__(self):super().__init__();self.calls=[]
 def model_inference(self,*args,**kwargs):
  start=time.monotonic();response=super().model_inference(*args,**kwargs);self.calls.append({'usage':response.usage.model_dump() if response.usage else None,'latency_seconds':time.monotonic()-start});return response

def main():
 p=argparse.ArgumentParser();p.add_argument('--scenario',required=True);p.add_argument('--agent-model',default='gpt-6.2-sol');p.add_argument('--condition',choices=['B0','T1'],required=True);p.add_argument('--output',required=True);a=p.parse_args();path=Path(a.output)
 if path.exists():raise ValueError('refusing to overwrite a run')
 path.mkdir(parents=True);start=time.monotonic();agent=None;user=None;record={'benchmark':'ToolSandbox','benchmark_commit':'c8571d7854316d2e1c5f288e59fe1e34e53f6dd1','tulga_commit':'c840ef5','scenario':a.scenario,'condition':a.condition,'agent_model':'gpt-6.2-sol' if a.condition=='T1' else a.agent_model,'reasoning_effort':'medium' if a.condition=='T1' else ('none' if a.agent_model=='gpt-6.2-sol' else 'model_default'),'user_model':'gpt-4.1-mini','seed':42,'python':'3.11','host_intervention':'environment provisioning only','warning':'B0 uses benchmark chat-completions with reasoning disabled; T1 uses Responses medium and a JSON wrapper; budgets and interfaces differ'}
 try:
  random.seed(42);scenario=named_scenarios(ToolBackend.DEFAULT)[a.scenario];record['max_messages']=scenario.max_messages;agent=OfficialAgent(a.agent_model) if a.condition=='B0' else TulgaSandboxRole(ProxyClient(),budget=30);user=User()
  result=scenario.play_and_evaluate({RoleType.AGENT:agent,RoleType.USER:user,RoleType.EXECUTION_ENVIRONMENT:ExecutionEnvironment()},path,a.scenario);score=result.evaluation_result
  record.update(official_similarity=score.similarity,milestone_similarity=score.milestone_similarity,minefield_similarity=score.minefield_similarity,milestone_mapping=dict(score.milestone_mapping),turn_count=score.turn_count)
  if a.condition=='T1' and agent.agent is not None:record.update(runtime_status=agent.agent.inspect(agent.active)['status'],runtime_snapshot=agent.agent._controller.runtime.snapshot(),agent_errors=agent.errors)
 except Exception as e:record.update(error=f'{type(e).__name__}: {e}',traceback=traceback.format_exc())
 record['agent_calls']=agent.calls if agent else [];record['user_calls']=user.calls if user else [];record['elapsed_seconds']=time.monotonic()-start
 file=path/'run.json';file.write_text(json.dumps(redact(record),ensure_ascii=False,indent=2,default=str));os.chmod(file,0o600)
 print(a.condition,a.scenario,'official',record.get('official_similarity'),'error',bool(record.get('error')),'agent_calls',len(record['agent_calls']),flush=True)
if __name__=='__main__':main()
