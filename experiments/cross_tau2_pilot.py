"""Predeclared single-task τ² paired smoke. No hidden task material in prompts."""
import argparse,json,os,time,traceback
from pathlib import Path
from loguru import logger
from tau2.runner import build_environment,build_user,get_tasks,run_simulation
from tau2.orchestrator.orchestrator import Orchestrator
from tau2.agent.llm_agent import LLMAgent
import tau2.agent.llm_agent as official_module
from adapters.tau2.agents import ResearchAgent
from adapters.tau2.v01_reactive import TulgaReactiveTauAgent
from agent.model_client import OpenAIResponsesClient
from runtime.unified.redaction import redact


def main():
 p=argparse.ArgumentParser();p.add_argument('--domain',required=True,choices=['retail','airline','telecom']);p.add_argument('--task',required=True);p.add_argument('--condition',required=True,choices=['B0','B1','T1']);p.add_argument('--output',required=True);args=p.parse_args();path=Path(args.output)
 if path.exists():raise ValueError('refusing to overwrite a run')
 path.parent.mkdir(parents=True,exist_ok=True);logger.remove();started=time.monotonic();calls=[];agent=None;orch=None
 record={'benchmark':'tau2','benchmark_commit':'eb922f20204e3ed2e639699c87c6844f294d48e2','tulga_commit':os.getenv('TULGA_EXECUTABLE_COMMIT','c840ef5'),'domain':args.domain,'task':args.task,'condition':args.condition,'agent_model':'gpt-6.2-sol','agent_effort':'medium','user_model':'openai/gpt-4.1-mini','seed':42,'max_steps':30,'max_errors':5,'costs':'provider-reported when present; missing values remain unknown'}
 try:
  env=build_environment(args.domain);task=get_tasks(args.domain,task_ids=[args.task])[0]
  model='openai/responses/gpt-6.2-sol';model_args={'extra_body':{'reasoning':{'effort':'medium'}}}
  if args.condition=='B0':
   original=official_module.generate
   def tracked(*a,**kw):
    start=time.monotonic()
    try:
     result=original(*a,**kw);calls.append({'usage':result.usage,'cost':result.cost,'latency_seconds':time.monotonic()-start,'prompt':[m.model_dump(mode='json',exclude_none=True) for m in kw.get('messages',[])],'tools':[t.openai_schema for t in kw.get('tools',[]) or []],'output':result.model_dump(mode='json',exclude_none=True)});return result
    except Exception as e:calls.append({'error':str(e),'latency_seconds':time.monotonic()-start});raise
   official_module.generate=tracked;agent=LLMAgent(tools=env.get_tools(),domain_policy=env.get_policy(),llm=model,llm_args=model_args)
  elif args.condition=='B1':agent=ResearchAgent(env.get_tools(),env.get_policy(),model,mode='history',llm_args=model_args);calls=agent.calls
  else:
   client=OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium');agent=TulgaReactiveTauAgent(env.get_tools(),env.get_policy(),client,budget=30);calls=agent.calls
  user=build_user('user_simulator',env,task,llm='openai/gpt-4.1-mini',llm_args={'temperature':0})
  orch=Orchestrator(domain=args.domain,agent=agent,user=user,environment=env,task=task,max_steps=30,max_errors=5,seed=42)
  result=run_simulation(orch);reward=result.reward_info
  record.update(official_reward=reward.reward if reward else None,termination=str(result.termination_reason),duration_seconds=result.duration,simulation=result.model_dump(mode='json',exclude_none=True))
  if args.condition=='T1' and orch.agent_state:record['runtime_snapshot']=orch.agent_state.agent._controller.runtime.snapshot()
 except Exception as exc:record.update(error=f'{type(exc).__name__}: {exc}',traceback=traceback.format_exc())
 record.update(calls=calls,agent_errors=getattr(agent,'errors',[]),elapsed_seconds=time.monotonic()-started)
 path.write_text(json.dumps(redact(record),ensure_ascii=False,indent=2,default=str));os.chmod(path,0o600)
 print(args.domain,args.condition,'reward',record.get('official_reward'),'error',bool(record.get('error')),'agent_calls',len(calls),flush=True)
if __name__=='__main__':main()
