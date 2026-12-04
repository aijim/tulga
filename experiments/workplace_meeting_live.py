"""Run one official initialized task using the existing A3.1 workplace bridge."""
import json,os,subprocess,time,traceback
from pathlib import Path
from adapters.workplace.agent import WorkplaceAgent
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.browser_backend import BrowserBackend,CombinedBackend
from agent.model_client import OpenAIResponsesClient

ROOT=Path('results/workplace_meeting_live');ROOT.mkdir(parents=True,exist_ok=True)
def main():
 if (ROOT/'trace.json').exists():raise RuntimeError('refusing to overwrite a prior run')
 container='ochs4-tac-meeting'
 instruction=subprocess.check_output(['docker','exec',container,'cat','/instruction/task.md'],text=True)
 client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
 policy=('You work in the official benchmark workspace. Use only available capabilities; do not access evaluator files. '
         'RocketChat username and password are both theagentcompany. Use the workplace capabilities to complete the task. '
         'Coworker replies can take time; use browser_wait and inspect the page. A final response ends this run.')
 trace={'model':'gpt-6.2-sol','reasoning_effort':'medium','task':'admin-ask-for-meeting-feedback','instruction':instruction,'steps':[],'started':time.time()};browser=None;agent=None
 def save():
  if agent:
   trace.update(calls=agent.agent.calls,agent_errors=agent.agent.errors,lifecycle=agent.agent.lifecycle,skills=agent.agent.skills,events=agent.events,snapshot=agent.state.runtime.snapshot())
  (ROOT/'trace.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2,default=str))
 try:
  browser=BrowserBackend();backend=CombinedBackend(DockerWorkspaceBackend(container),browser);agent=WorkplaceAgent(client,backend,instruction,policy)
  for i in range(35):
   outcome=agent.advance();trace['steps'].append(outcome);save();print('step',i+1,'status',outcome['status'],flush=True)
   if outcome['status']!='running':break
  else:trace['termination']='step_budget'
 except Exception as exc:
  trace['error']=f'{type(exc).__name__}: {exc}';trace['exception']=traceback.format_exc()
 finally:
  trace['elapsed_seconds']=time.time()-trace['started'];save()
  if browser:browser.close()
if __name__=='__main__':main()
