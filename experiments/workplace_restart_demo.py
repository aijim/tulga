"""Two-process restart test against an initialized official workplace task."""
import json,os,subprocess,sys,time
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.agent import WorkplaceAgent
from adapters.workplace.browser_backend import BrowserBackend,CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.replies import RocketChatReplies

ROOT=Path('results/workplace_async_restart');ROOT.mkdir(parents=True,exist_ok=True)
def main():
 phase=sys.argv[1];container='ochs4-tac-meeting'; snapshot=ROOT/'snapshot.json'
 if phase=='start' and snapshot.exists():raise ValueError('refusing to overwrite existing attempt')
 client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
 service=DockerWorkspaceBackend(container);browser=BrowserBackend();backend=CombinedBackend(service,browser,RocketChatReplies(service))
 info={'phase':phase,'pid':os.getpid(),'started':time.time()};agent=None
 try:
  if phase=='start':
   # Benchmark documentation permits pre-authenticated browser sessions.
   browser.execute('browser_open',{'url':'http://the-agent-company.com:3000/'},'setup')
   browser.execute('browser_fill',{'selector':"input[placeholder='Email or username']",'value':'theagentcompany'},'setup')
   browser.execute('browser_fill',{'selector':"input[placeholder='Password']",'value':'theagentcompany'},'setup')
   browser.execute('browser_click',{'selector':"button:has-text('Login')"},'setup')
   instruction=subprocess.check_output(['docker','exec',container,'cat','/instruction/task.md'],text=True)
   policy=('Use registered workplace capabilities and do not access evaluator files. RocketChat username and password are both theagentcompany. '
           'For the first direct information request use request_reply so execution can suspend until a correlated reply. '
           'After resumption use the available actions as needed. A final response ends the task.')
   contract={'required_actions':[{'action':'write_spreadsheet','arguments':{'path':'/workspace/meeting_feedback.xlsx'},'result_fields':{'path':'/workspace/meeting_feedback.xlsx'}}]}
   agent=WorkplaceAgent(client,backend,instruction,policy,completion_contract=contract);agent.step_budget=40
   outcome=agent.run_until_idle(snapshot_path=snapshot);info['outcome']=outcome
  elif phase=='resume':
   agent=WorkplaceAgent.restore(snapshot,client,backend);info['restored_url']=browser.page.url
   info['browser_login_form_visible']=browser.page.locator("input[placeholder='Password']").count()>0
   deadline=time.monotonic()+180
   while True:
    outcome=agent.run_until_idle(snapshot_path=snapshot)
    if outcome['status']!='waiting' or time.monotonic()>=deadline:break
    time.sleep(3)
   info['outcome']=outcome
  else:raise ValueError('unknown phase')
 except Exception as exc:info['error']=f'{type(exc).__name__}: {exc}'
 finally:
  if agent:
   agent.save(snapshot);info['calls']=len(agent.agent.calls);info['steps_used']=agent.steps_used;info['budget']=agent.step_budget
   info['pending']=[{'id':k,'action':v['action'],'status':v['status'],'continuation':v.get('continuation')} for k,v in agent.state.runtime.agent_state.get('__skills__',{}).get('pending',{}).items()]
  browser.close();info['ended']=time.time();(ROOT/(phase+'.json')).write_text(json.dumps(info,indent=2,ensure_ascii=False));print('phase',phase,'status',info.get('outcome',{}).get('status'),'error',info.get('error'),flush=True)
if __name__=='__main__':main()
