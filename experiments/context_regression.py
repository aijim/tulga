"""A1.1 Sol development-task regression under the official τ² orchestrator."""
import argparse,json,os,time
from pathlib import Path
from tau2.runner import build_environment,build_user,get_tasks,run_simulation
from tau2.orchestrator.orchestrator import Orchestrator
from adapters.tau2.context_agent import ContextTauAgent
from adapters.tau2.hybrid_agent import HybridTauAgent
from agent.model_client import OpenAIResponsesClient
from diagnostics.symbolic.pin import verify_benchmark_revision
from experiments.tau2_pilot import metrics,PIN

def main():
 p=argparse.ArgumentParser();p.add_argument('--task-id',required=True);p.add_argument('--architecture',choices=['A1.1','A2'],default='A1.1');a=p.parse_args();verify_benchmark_revision();path=Path('results/context_regression' if a.architecture=='A1.1' else 'results/hybrid_regression')/(a.task_id+'.json');path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists():raise ValueError('refusing to overwrite')
 env=build_environment('retail');task=get_tasks('retail',task_ids=[a.task_id])[0];client=OpenAIResponsesClient(os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),'gpt-6.2-sol',os.environ['OPENAI_API_KEY'],reasoning_effort='medium');agent=(ContextTauAgent if a.architecture=='A1.1' else HybridTauAgent)(env.get_tools(),env.get_policy(),client);user=build_user('user_simulator',env,task,llm='openai/gpt-4.1-mini',llm_args={'temperature':0});orch=Orchestrator(domain='retail',agent=agent,user=user,environment=env,task=task,max_steps=30,max_errors=5,seed=42)
 start=time.monotonic();record={'architecture':a.architecture,'task_id':a.task_id,'model':'gpt-6.2-sol','reasoning_effort':'medium','benchmark_commit':PIN}
 try:
  result=run_simulation(orch);reward=result.reward_info;record.update(metrics=metrics(result,agent.calls),reward_breakdown=reward.reward_breakdown if reward else None,db_check=reward.db_check.model_dump(mode='json') if reward and reward.db_check else None,simulation=result.model_dump(mode='json',exclude_none=True),runtime_snapshot=orch.agent_state.runtime.snapshot() if orch.agent_state else None)
 except Exception as exc:record['error']=f'{type(exc).__name__}: {exc}'
 record.update(calls=agent.calls,errors=agent.errors,skill_calls=getattr(agent,'skill_calls',[]),elapsed_seconds=time.monotonic()-start);path.write_text(json.dumps(record,indent=2,ensure_ascii=False,default=str));print(a.task_id,record.get('error'),record.get('metrics',{}).get('official_reward'))
if __name__=='__main__':main()
