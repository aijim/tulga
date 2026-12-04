"""Compare existing replacement-state agent with direct binding ablations on τ² retail."""
import argparse
import json
import subprocess
import time
from pathlib import Path
import tau2
from tau2.orchestrator.orchestrator import Orchestrator
from tau2.runner import build_environment, build_user, get_tasks, run_simulation
from adapters.tau2.agents import ResearchAgent
from adapters.tau2.execution_agent import ExecutionAgent
from experiments.tau2_pilot import PIN, metrics

class BudgetedOrchestrator(Orchestrator):
    """Charge each internal computation against the same 30-step simulator budget."""
    def step(self):
        before = getattr(self.agent, 'internal_count', 0)
        if hasattr(self.agent, 'internal_quota'):
            self.agent.internal_quota = max(0, self.max_steps - self.step_count - 1)
        super().step()
        self.step_count += getattr(self.agent, 'internal_count', 0) - before

MODES = {'B1': 'replacement', 'B2': 'direct', 'B3': 'references', 'B4': 'operations'}

def count_references(value):
    if isinstance(value, dict):
        if set(value) == {'$ref'}:
            return 1
        return sum(count_references(v) for v in value.values())
    if isinstance(value, list):
        return sum(count_references(v) for v in value)
    return 0

def run_one(task, mode, args):
    env = build_environment('retail')
    name = MODES[mode]
    if name == 'replacement':
        agent = ResearchAgent(tools=env.get_tools(), domain_policy=env.get_policy(), llm=args.agent_model, mode='semantic', llm_args={'temperature': 0})
    else:
        agent = ExecutionAgent(tools=env.get_tools(), domain_policy=env.get_policy(), llm=args.agent_model, mode=name, llm_args={'temperature': 0})
    user = build_user('user_simulator', env, task, llm=args.user_model, llm_args={'temperature': 0})
    orch = BudgetedOrchestrator(domain='retail', agent=agent, user=user, environment=env, task=task, max_steps=args.max_steps, max_errors=args.max_errors, seed=args.seed)
    result = run_simulation(orch)
    m = metrics(result, agent.calls)
    call_types = [c['kind'] for c in agent.calls]
    state = getattr(orch, 'agent_state', None)
    bindings = state.bindings.all() if isinstance(agent, ExecutionAgent) and state is not None else None
    actions = getattr(agent, 'action_log', [])
    bound = [a for a in actions if a.get('event') == 'tool_result_bound' and a.get('resolution') == 'resolved']
    proposed = [a for a in actions if a.get('event') == 'tool_proposed']
    outcome_by_id = {m.id: m for m in (result.messages or []) if getattr(m, 'role', None) == 'tool'}
    reference_calls = [a for a in proposed if count_references(a['original_arguments'])]
    literal_calls = [a for a in proposed if not count_references(a['original_arguments'])]
    errors = getattr(agent, 'errors', [])
    reward = result.reward_info
    m.update({'reward_breakdown': reward.reward_breakdown if reward else None, 'db_check': reward.db_check.model_dump(mode='json') if reward and reward.db_check else None,
              'nl_assertions': [a.model_dump(mode='json') for a in (reward.nl_assertions or [])] if reward else None,
              'state_update_calls': call_types.count('state_update'), 'planning_calls': call_types.count('decision'),
              'internal_operations': getattr(agent, 'internal_count', 0), 'execution_steps_including_internal': orch.step_count,
              'reference_resolution_failures': sum(e.get('kind') == 'reference_resolution_error' for e in errors) if isinstance(agent, ExecutionAgent) else None,
              'action_validation_errors': sum(e.get('kind') == 'action_validation_error' for e in errors) if isinstance(agent, ExecutionAgent) else None,
              'native_tool_calls': len(proposed) if isinstance(agent, ExecutionAgent) else None,
              'declared_output_bindings': sum(a.get('output_binding') is not None for a in proposed) if isinstance(agent, ExecutionAgent) else None,
              'reference_arguments': sum(count_references(a['original_arguments']) for a in proposed) if isinstance(agent, ExecutionAgent) else None,
              'reference_calls_with_tool_error': sum(bool(outcome_by_id[a['tool_call_id']].error) for a in reference_calls if a['tool_call_id'] in outcome_by_id) if isinstance(agent, ExecutionAgent) else None,
              'literal_calls_with_tool_error': sum(bool(outcome_by_id[a['tool_call_id']].error) for a in literal_calls if a['tool_call_id'] in outcome_by_id) if isinstance(agent, ExecutionAgent) else None,
              'successful_tool_outputs_bound': len(bound) if isinstance(agent, ExecutionAgent) else None,
              'exact_tool_outputs_preserved': sum(a.get('exact_value_preserved') is True for a in bound) if isinstance(agent, ExecutionAgent) else None,
              'incorrect_literal_arguments': None, 'incorrect_reference_selection': None})
    return {'benchmark_commit': PIN, 'condition': mode, 'architecture': name, 'task_id': task.id, 'seed': args.seed,
            'agent_model': args.agent_model, 'user_model': args.user_model, 'max_steps': args.max_steps, 'max_errors': args.max_errors,
            'metrics': m, 'calls': agent.calls, 'action_log': actions, 'internal_log': getattr(agent, 'internal_log', []),
            'errors': errors, 'binding_snapshots': getattr(agent, 'snapshots', getattr(agent, 'state_snapshots', [])),
            'final_bindings': bindings, 'simulation': result.model_dump(mode='json', exclude_none=True)}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--conditions', nargs='+', choices=list(MODES), default=list(MODES))
    p.add_argument('--task-ids', nargs='+', default=['0', '1', '2', '3', '4'])
    p.add_argument('--agent-model', default='openai/gpt-4.1-mini')
    p.add_argument('--user-model', default='openai/gpt-4.1-mini')
    p.add_argument('--max-steps', type=int, default=30)
    p.add_argument('--max-errors', type=int, default=5)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--output', type=Path, default=Path('results/execution_binding_pilot'))
    args = p.parse_args()
    root = Path(tau2.__file__).resolve().parents[2]
    revision = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True, stderr=subprocess.DEVNULL).strip()
    if revision != PIN: raise RuntimeError(f'installed τ² commit {revision} does not match {PIN}')
    args.output.mkdir(parents=True, exist_ok=True)
    tasks = get_tasks('retail', task_ids=args.task_ids)
    for condition in args.conditions:
        for task in tasks:
            print(f'Running {condition} task {task.id}', flush=True)
            path = args.output / f'{condition}_{task.id}.json'
            start = time.monotonic()
            try:
                result = run_one(task, condition, args)
            except Exception as exc:
                result = {'condition': condition, 'task_id': task.id, 'error': f'{type(exc).__name__}: {exc}', 'elapsed_seconds': time.monotonic() - start}
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps({'condition': condition, 'task_id': task.id, 'metrics': result.get('metrics'), 'error': result.get('error')}), flush=True)
if __name__ == '__main__': main()
