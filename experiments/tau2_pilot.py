"""Paired retail pilot using the pinned τ² environment, user and evaluator."""
import argparse
import json
import time
import subprocess
import tau2
from pathlib import Path
from collections import Counter
from tau2.agent.llm_agent import LLMAgent
from tau2.data_model.message import AssistantMessage, ToolMessage, UserMessage
from tau2.orchestrator.orchestrator import Orchestrator
from tau2.runner import build_environment, build_user, get_tasks, run_simulation
from adapters.tau2.agents import ResearchAgent

PIN = 'eb922f20204e3ed2e639699c87c6844f294d48e2'

def metrics(result, calls=None):
    messages = result.messages or []
    agent_messages = [m for m in messages if isinstance(m, AssistantMessage)]
    generated = agent_messages[1:] if agent_messages and agent_messages[0].usage is None and agent_messages[0].cost in (None, 0.0) else agent_messages
    observed_calls = calls if calls is not None else [{'usage': m.usage, 'cost': m.cost, 'kind': 'decision'} for m in generated]
    usage = [c.get('usage') or {} for c in observed_calls]
    user_messages = [m for m in messages if isinstance(m, UserMessage)]
    user_usage_known = all(m.usage is not None for m in user_messages)
    tokens_known = all(c.get('usage') is not None for c in observed_calls)
    costs_known = all(c.get('cost') is not None for c in observed_calls)
    tool_calls = [t for m in agent_messages for t in (m.tool_calls or [])]
    # Repeated calls are a diagnostic, not necessarily redundant (world state can change).
    signatures = [json.dumps({'name': t.name, 'arguments': t.arguments}, sort_keys=True, default=str) for t in tool_calls]
    duplicates = sum(n - 1 for n in Counter(signatures).values() if n > 1)
    return {'official_reward': result.reward_info.reward if result.reward_info else None,
            'agent_calls': len(observed_calls), 'user_calls': len(user_messages) if user_usage_known else None,
            'user_input_tokens': sum(m.usage.get('prompt_tokens', 0) for m in user_messages) if user_usage_known else None,
            'user_output_tokens': sum(m.usage.get('completion_tokens', 0) for m in user_messages) if user_usage_known else None, 'input_tokens': sum(u.get('prompt_tokens', 0) for u in usage) if tokens_known else None,
            'output_tokens': sum(u.get('completion_tokens', 0) for u in usage) if tokens_known else None,
            'agent_cost': sum(c['cost'] for c in observed_calls) if costs_known else None,
            'user_cost': result.user_cost, 'latency_seconds': result.duration,
            'invalid_tool_results': sum(isinstance(m, ToolMessage) and m.requestor == 'assistant' and m.error for m in messages),
            'repeated_tool_calls': duplicates, 'binding_correctness': None, 'context_misses': None}

def run_one(task, mode, args):
    env = build_environment('retail')
    if mode == 'official':
        agent = LLMAgent(tools=env.get_tools(), domain_policy=env.get_policy(), llm=args.agent_model, llm_args={'temperature': 0})
    else:
        agent = ResearchAgent(tools=env.get_tools(), domain_policy=env.get_policy(), llm=args.agent_model, mode=mode, llm_args={'temperature': 0})
    user = build_user('user_simulator', env, task, llm=args.user_model, llm_args={'temperature': 0})
    orchestrator = Orchestrator(domain='retail', agent=agent, user=user, environment=env, task=task, max_steps=args.max_steps, max_errors=args.max_errors, seed=args.seed)
    result = run_simulation(orchestrator)
    return {'benchmark_commit': PIN, 'architecture': mode, 'task_id': task.id, 'seed': args.seed,
            'agent_model': args.agent_model, 'user_model': args.user_model,
            'metrics': metrics(result, getattr(agent, 'calls', None)),
            'auxiliary_calls': getattr(agent, 'calls', []), 'state_snapshots': getattr(agent, 'state_snapshots', []),
            'simulation': result.model_dump(mode='json', exclude_none=True)}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--agent-model', default='openai/gpt-4.1-mini')
    p.add_argument('--user-model', default='openai/gpt-4.1-mini')
    p.add_argument('--modes', nargs='+', choices=['official', 'history', 'summary', 'ordinary', 'semantic'], default=['official'])
    p.add_argument('--task-ids', nargs='+', default=['0', '1', '2', '3', '4'])
    p.add_argument('--max-steps', type=int, default=30)
    p.add_argument('--max-errors', type=int, default=5)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--output', type=Path, default=Path('results/tau2_pilot'))
    args = p.parse_args()
    root = Path(tau2.__file__).resolve().parents[2]
    try:
        revision = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError('Cannot verify the installed tau2 checkout commit; install the pinned editable checkout') from exc
    if revision != PIN:
        raise RuntimeError(f'Installed tau2 commit {revision} differs from required {PIN}')
    args.output.mkdir(parents=True, exist_ok=True)
    tasks = get_tasks('retail', task_ids=args.task_ids)
    for mode in args.modes:
        for task in tasks:
            path = args.output / f'{mode}_{task.id}.json'
            print(f'Running {mode} task {task.id}', flush=True)
            start = time.monotonic()
            try:
                record = run_one(task, mode, args)
            except Exception as exc:
                record = {'benchmark_commit': PIN, 'architecture': mode, 'task_id': task.id, 'error': f'{type(exc).__name__}: {exc}', 'elapsed_seconds': time.monotonic() - start}
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps({'task': task.id, 'mode': mode, 'metrics': record.get('metrics'), 'error': record.get('error')}), flush=True)

if __name__ == '__main__':
    main()
