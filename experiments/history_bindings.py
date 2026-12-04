"""Controlled H1-H3 full-history vs directly captured execution state pilot."""
import argparse,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from tau2.runner import build_environment,build_user,get_tasks,run_simulation
from tau2.orchestrator.orchestrator import Orchestrator
from adapters.tau2.execution_agent import ExecutionAgent
from experiments.tau2_pilot import metrics,PIN
from diagnostics.symbolic.serializers import provenance_references
from diagnostics.symbolic.pin import verify_benchmark_revision

class HistoryAgent(ExecutionAgent):
    def __init__(self,*args,condition,**kwargs):
        super().__init__(*args,mode='direct',**kwargs);self.condition=condition;self.counter=0
    def _prompt(self,state):
        messages=super()._prompt(state);data=json.loads(messages[1].content)
        # Same protocol and tools in every arm; bindings are captured irrespective of visibility.
        data['instructions']=data['instructions'].replace('The output binding is optional; when present the exact tool return is stored by the runtime. ', 'The runtime captures every tool return automatically. ')
        data['bindings']=[] if self.condition=='H1' else provenance_references(state.bindings.all())
        if self.condition=='H3':
            history=data['observed_interactions'];cut=max(0,len(history)-6)
            data['observed_interactions']=[m for i,m in enumerate(history) if i>=cut or m.get('role') in ('user','system')]
        messages[1].content=json.dumps(data,ensure_ascii=False);return messages
    def _plan(self,state):
        proposal,reply=super()._plan(state)
        if proposal and proposal.get('kind')=='tool':
            self.counter+=1;proposal['output_binding']={'id':f'auto_{self.counter}','name':'Output of '+str(proposal.get('name','tool')),'data_type':'json'}
        return proposal,reply

def identifier_values(value, key=''):
    if isinstance(value,dict):
        for k,v in value.items(): yield from identifier_values(v,k)
    elif isinstance(value,list):
        for v in value: yield from identifier_values(v,key)
    elif isinstance(value,str) and 'id' in key.lower():
        yield value

def identifier_capture(messages,actions):
    bound={a['tool_call_id']:a for a in actions if a.get('event')=='tool_result_bound' and a.get('resolution')=='resolved'}
    total=exact=0
    for m in messages:
        if getattr(m,'role',None)!='tool' or m.id not in bound: continue
        try: value=json.loads(m.content)
        except (ValueError,TypeError): continue
        count=len(list(identifier_values(value)));total+=count
        if bound[m.id].get('exact_value_preserved') is True:exact+=count
    return {'identifier_field_occurrences':total,'in_exactly_preserved_outputs':exact,'method':'id-named JSON fields and arrays; repeated values counted; not planner argument correctness'}

def run(task,condition,args):
    env=build_environment('retail');agent=HistoryAgent(tools=env.get_tools(),domain_policy=env.get_policy(),llm=args.model,condition=condition,llm_args={'temperature':0})
    user=build_user('user_simulator',env,task,llm=args.model,llm_args={'temperature':0})
    orch=Orchestrator(domain='retail',agent=agent,user=user,environment=env,task=task,max_steps=args.max_steps,max_errors=5,seed=42)
    start=time.monotonic();r=run_simulation(orch);m=metrics(r,agent.calls);reward=r.reward_info
    acts=agent.action_log;bound=[x for x in acts if x.get('event')=='tool_result_bound' and x.get('resolution')=='resolved']
    m.update({'reward_breakdown':reward.reward_breakdown if reward else None,'db_check':reward.db_check.model_dump(mode='json') if reward and reward.db_check else None,'nl_assertions':[x.model_dump(mode='json') for x in (reward.nl_assertions or [])] if reward else None,'planning_calls':len(agent.calls),'successful_tool_outputs_bound':len(bound),'exact_tool_outputs_preserved':sum(x.get('exact_value_preserved') is True for x in bound),'identifier_preservation':identifier_capture(r.messages or [],acts),'context_misses':'requires independent review'})
    return {'benchmark_commit':PIN,'condition':condition,'task_id':task.id,'model':args.model,'seed':42,'elapsed_seconds':time.monotonic()-start,'metrics':m,'calls':agent.calls,'action_log':acts,'errors':agent.errors,'simulation':r.model_dump(mode='json',exclude_none=True)}

def main():
    p=argparse.ArgumentParser();p.add_argument('--model',default='openai/gpt-4.1-mini');p.add_argument('--task-ids',nargs='+',default=['0','1','2','3','4']);p.add_argument('--conditions',nargs='+',default=['H1','H2','H3'],choices=['H1','H2','H3']);p.add_argument('--workers',type=int,default=3);p.add_argument('--max-steps',type=int,default=30);a=p.parse_args();verify_benchmark_revision();out=Path('results/history_bindings');out.mkdir(parents=True,exist_ok=True)
    def job(task,c):
        try:r=run(task,c,a)
        except Exception as e:r={'task_id':task.id,'condition':c,'error':f'{type(e).__name__}: {e}'}
        (out/f'{c}_{task.id}.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));return c,task.id,r.get('error')
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for f in as_completed([pool.submit(job,t,c) for c in a.conditions for t in get_tasks('retail',task_ids=a.task_ids)]):print('Completed',f.result(),flush=True)
if __name__=='__main__':main()
