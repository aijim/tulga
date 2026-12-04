"""One-task orchestrator smoke for the skill-runtime continuation adapter."""
import argparse,json,os,time
from pathlib import Path
from tau2.runner import build_environment,build_user,get_tasks,run_simulation
from tau2.orchestrator.orchestrator import Orchestrator
from adapters.tau2.skill_agent import SkillTauAgent
from agent.model_client import OpenAIResponsesClient
from diagnostics.symbolic.pin import verify_benchmark_revision
from experiments.tau2_pilot import metrics,PIN

def main():
 p=argparse.ArgumentParser();p.add_argument('--model',default='gpt-4.1-mini');p.add_argument('--effort');p.add_argument('--task-id',default='0');p.add_argument('--output',type=Path,required=True);a=p.parse_args();verify_benchmark_revision();a.output.mkdir(parents=True,exist_ok=False)
 env=build_environment('retail');task=get_tasks('retail',task_ids=[a.task_id])[0];client=OpenAIResponsesClient(os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),a.model,os.environ['OPENAI_API_KEY'],reasoning_effort=a.effort);agent=SkillTauAgent(env.get_tools(),env.get_policy(),client)
 user=build_user('user_simulator',env,task,llm='openai/gpt-4.1-mini',llm_args={'temperature':0});orch=Orchestrator(domain='retail',agent=agent,user=user,environment=env,task=task,max_steps=30,max_errors=5,seed=42);start=time.monotonic()
 try:
  result=run_simulation(orch);reward=result.reward_info
  record={'benchmark_commit':PIN,'model':a.model,'effort':a.effort,'task_id':a.task_id,'metrics':metrics(result,agent.calls),'reward_breakdown':reward.reward_breakdown if reward else None,'db_check':reward.db_check.model_dump(mode='json') if reward and reward.db_check else None,'nl_assertions':[x.model_dump(mode='json') for x in (reward.nl_assertions or [])] if reward else None,'calls':agent.calls,'errors':agent.errors,'runtime_snapshot':orch.agent_state.runtime.snapshot() if orch.agent_state else None,'simulation':result.model_dump(mode='json',exclude_none=True),'elapsed':time.monotonic()-start}
 except Exception as exc:record={'benchmark_commit':PIN,'model':a.model,'task_id':a.task_id,'error':f'{type(exc).__name__}: {exc}','calls':agent.calls,'agent_errors':agent.errors}
 (a.output/'run.json').write_text(json.dumps(record,indent=2,ensure_ascii=False,default=str));print(json.dumps({'model':a.model,'error':record.get('error'),'metrics':record.get('metrics'),'agent_errors':record.get('errors')}))
if __name__=='__main__':main()
