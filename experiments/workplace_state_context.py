"""Run an official initialized TheAgentCompany task and its evaluator.

The task container must already be initialized. Its instruction is the only
benchmark task content sent to the planner. Runs never overwrite prior records.
"""
import argparse,json,os,subprocess,time,traceback
from pathlib import Path
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.state_context import StateContextWorkplaceAgent
from adapters.workplace.inspection import BindingInspectionBackend
from adapters.workplace.browser_backend import BrowserBackend,CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.replies import RocketChatReplies
from adapters.workplace.visual_documents import VisualDocumentBackend

def main():
    p=argparse.ArgumentParser();p.add_argument('--container',required=True);p.add_argument('--output',required=True);p.add_argument('--contract',required=True);p.add_argument('--max-steps',type=int,default=35);args=p.parse_args()
    root=Path(args.output);root.mkdir(parents=True,exist_ok=True)
    if any(root.iterdir()):raise ValueError('refusing to overwrite existing run')
    instruction=subprocess.check_output(['docker','exec',args.container,'cat','/instruction/task.md'],text=True)
    contract=json.loads(Path(args.contract).read_text());model='gpt-6.2-sol'
    client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),model,os.environ['OPENAI_API_KEY'],reasoning_effort='medium')
    policy=('Use the available workplace capabilities to complete the instruction. Do not access evaluator files. '
            'RocketChat and ownCloud username and password are both theagentcompany. Coworker replies can take time; '
            'use browser_wait and inspect the results. When finished provide a final response.')
    record={'architecture':'state_context','model':model,'reasoning_effort':'medium','instruction':instruction,'contract':contract,'started':time.time()};browser=None;agent=None;vision=None
    try:
        browser=BrowserBackend();service=DockerWorkspaceBackend(args.container);vision=VisualDocumentBackend(args.container,root/'artifacts',client);backend=CombinedBackend(service,browser,RocketChatReplies(service),BindingInspectionBackend(),vision)
        agent=StateContextWorkplaceAgent(client,backend,instruction,policy,completion_contract=contract,artifact_root=root/'artifacts');agent.step_budget=args.max_steps
        def charge():
            if agent.steps_used>=agent.step_budget:raise ValueError('execution budget exhausted')
            agent.steps_used+=1
        vision.budget_hook=charge
        deadline=time.monotonic()+180
        while True:
            record['outcome']=agent.run_until_idle(snapshot_path=root/'snapshot.json')
            if record['outcome']['status']!='waiting' or time.monotonic()>=deadline:break
            time.sleep(3)
    except Exception as exc:
        record['error']=f'{type(exc).__name__}: {exc}';record['exception']=traceback.format_exc()
    finally:
        record['vision_calls']=vision.calls if vision else [];record['elapsed_seconds']=time.time()-record['started']
        if agent:
            agent.save(root/'snapshot.json');record['calls']=agent.agent.calls;record['events']=agent.events;record['errors']=agent.agent.errors;record['lifecycle']=agent.agent.lifecycle;record['skills']=agent.agent.skills;record['runtime_snapshot']=agent.state.runtime.snapshot();record['normalizations']=agent.decision_client.normalizations
        (root/'trace.json').write_text(json.dumps(record,indent=2,ensure_ascii=False,default=str))
        if browser:browser.close()
    # Official grader is kept outside agent capabilities and run even on failure.
    dest='/tmp/ochs4_workplace_trajectory.json';result='/tmp/ochs4_workplace_evaluation.json'
    subprocess.run(['docker','cp',str(root/'trace.json'),args.container+':'+dest],check=True)
    env=dict(os.environ);env['LITELLM_API_KEY']=env['OPENAI_API_KEY']
    cmd=['docker','exec','-e','LITELLM_API_KEY','-e','LITELLM_BASE_URL=https://api.openai.com/v1','-e','LITELLM_MODEL=openai/gpt-4.1-mini','-e','DECRYPTION_KEY=theagentcompany is all you need',args.container,'python_default','/utils/eval.py','--trajectory_path',dest,'--result_path',result]
    try:
        completed=subprocess.run(cmd,env=env,text=True,capture_output=True,timeout=180)
        (root/'evaluator.log').write_text(completed.stdout+completed.stderr);(root/'evaluator.exit').write_text(str(completed.returncode)+'\n')
        if completed.returncode==0:subprocess.run(['docker','cp',args.container+':'+result,str(root/'evaluation.json')],check=True)
    except Exception as exc:(root/'evaluator.error').write_text(f'{type(exc).__name__}: {exc}\n')
if __name__=='__main__':main()
