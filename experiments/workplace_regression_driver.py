"""Frozen H/R/P workplace evaluation driver; orchestration only, no task rules."""
import argparse
import json
import os
import subprocess
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agent.model_client import OpenAIResponsesClient
from adapters.tau2.inspectable_reactive import ScopedInspector
from adapters.workplace.browser_backend import BrowserBackend, CombinedBackend
from adapters.workplace.docker_backend import DockerWorkspaceBackend
from adapters.workplace.replies import RocketChatReplies
from adapters.workplace.table_processing import TableProcessingBackend
from experiments.controlled_recording import InferenceRecorder, BudgetLedger, BudgetExceeded, _atomic_json
from runtime.unified.redaction import redact
from tulga import TulgaAgent


class NoSpendingReservation:
    """Record usage without claiming an account-wide dollar cap."""
    def reserve(self, model, request_bytes, output_cap):
        return None


class ExperimentBudgetStop(BaseException):
    """Escape controller retry loops after a rejected experimental reservation."""


class StopOnBudget:
    def __init__(self, ledger): self.ledger = ledger
    def reserve(self, *args):
        try: return self.ledger.reserve(*args)
        except BudgetExceeded: raise ExperimentBudgetStop() from None
    def settle(self, response): self.ledger.settle(response)

def enforce_prompt_limit(prompt, limit, path, purpose):
    """Fail before provider submission; persist only size, never prompt content."""
    if type(limit) is not int or limit < 1:raise ValueError('positive prompt byte limit required')
    size=len(prompt.encode('utf-8'))
    if size>limit:
        row={'purpose':purpose,'prompt_bytes':size,'limit_bytes':limit,'status':'rejected_before_submission'}
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
        with os.fdopen(fd,'a') as f:f.write(json.dumps(row)+'\n')
        raise ValueError(f'inference prompt exceeds configured byte limit: {size} > {limit}')


class RecordedClient(OpenAIResponsesClient):
    def __init__(self, recorder, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.recorder = recorder
        original = self._client.responses.create
        def bounded_create(**body):
            body['max_output_tokens'] = 16384
            return original(**body)
        self._client.responses.create = bounded_create

    def complete(self, prompt):
        try:
            parsed = json.loads(prompt)
        except (TypeError, ValueError):
            parsed = {}
        purpose = ('procedural_plan' if 'skills' in parsed or 'native_actions' in parsed
                   else 'semantic_interpretation' if 'observation' in parsed and 'requirement' in parsed
                   else 'agent_decision')
        configured_limit=os.getenv('TULGA_MAX_PROMPT_BYTES')
        if configured_limit is not None:
            enforce_prompt_limit(prompt,int(configured_limit),self.recorder.path.parent/'guard_rejections.jsonl',purpose)
        request = {'model': self.model, 'reasoning_effort': self.reasoning_effort,
                   'prompt': prompt, 'max_output_tokens': 16384}
        entry, started = self.recorder.start(self.model, purpose, request, 16384, self.reasoning_effort)
        try:
            reply = super().complete(prompt)
        except Exception as exc:
            self.recorder.finish(entry, started, error=exc)
            raise
        self.recorder.finish(entry, started, {'text': reply.text, 'usage': (reply.raw or {}).get('usage'),
                                              'provider_response': reply.raw})
        return reply


class EvidenceDocker(DockerWorkspaceBackend):
    """Save the input/output of requested artifact edits before the image exits."""
    def __init__(self, container, output):
        fixture = 'theagentcompany'
        super().__init__(container, owncloud_credentials=(fixture, fixture))
        self.output = Path(output)
        self.edits = []

    def execute(self, name, arguments, execution_id):
        if name not in ('remove_pdf_pages', 'modify_workbook'):
            return super().execute(name, arguments, execution_id)
        args = self.validate(name, arguments)
        dest = self.output/'artifact_evidence'/execution_id
        dest.mkdir(parents=True, exist_ok=False)
        os.chmod(dest, 0o700)
        before = subprocess.run(['docker', 'cp', self.container + ':' + args['path'], str(dest/'source')], capture_output=True, timeout=45)
        record = {'action': name, 'execution_id': execution_id, 'source_copied': before.returncode == 0,
                  'source_path': args['path'], 'output_path': args['output_path']}
        try:
            result = super().execute(name, arguments, execution_id)
            after = subprocess.run(['docker', 'cp', self.container + ':' + args['path'], str(dest/'source_after')], capture_output=True, timeout=45)
            output = subprocess.run(['docker', 'cp', self.container + ':' + args['output_path'], str(dest/'output')], capture_output=True, timeout=45)
            record.update(source_after_copied=after.returncode == 0, output_copied=output.returncode == 0)
            return result
        finally:
            self.edits.append(record)


def _host_login(service):
    fixture = 'theagentcompany'
    args = {'url': 'http://the-agent-company.com:3000/api/v1/login', 'method': 'POST',
            'headers': json.dumps({'Content-Type': 'application/json'}),
            'body': json.dumps({'user': fixture, 'password': fixture})}
    value = service.execute('service_request', args, 'host-auth')['value']
    payload = json.loads(value['body'])
    if value['status_code'] != 200 or payload.get('status') != 'success':
        raise PermissionError('workplace authentication unavailable')
    auth = payload['data']
    return {'X-Auth-Token': auth['authToken'], 'X-User-Id': auth['userId']}


def _history(client, agent, goal, headers, deadline, max_calls, partial_path=None):
    """Conventional history loop; runtime is only an authorized capability bridge."""
    c = agent._controller
    runtime = c.runtime
    root = runtime.create_task(goal, ['Use only authorized workplace capabilities; do not access evaluator or grading files.'], task_id='history')
    c._state().setdefault('skill_sessions', {})[root] = {'headers': json.dumps(headers), 'allowed_people': None}
    c._state().setdefault('skill_contacts', {})[root] = {}
    history = [{'role': 'user', 'content': goal}]
    actions = []
    errors = []
    for index in range(max_calls):
        if partial_path:
            _atomic_json(partial_path, redact({'status':'running', 'history':history, 'actions':actions, 'errors':errors}))
        if time.monotonic() >= deadline:
            return {'status': 'blocked', 'reason': 'deadline', 'history': history, 'actions': actions, 'errors': errors}
        contracts = [{'name': a.name, 'inputs': a.inputs, 'description': a.description,
                      'execution_type': a.execution_type} for a in runtime.registry.actions.values()]
        prompt = {'instruction': 'Follow the user task and constraints. Return JSON {"kind":"tool","name":"...","arguments":{...}} or {"kind":"respond","text":"..."}. Do not access evaluation files or invent observations. Binding IDs in tool results identify available scoped data.',
                  'goal': goal, 'constraints': ['Use only authorized workplace capabilities; do not access evaluator or grading files.'],
                  'available_actions': contracts, 'history': history}
        reply = client.complete(json.dumps(prompt, ensure_ascii=False, default=str))
        try:
            text = reply.text.strip()
            if text.startswith('```'):
                text = text.split('\n', 1)[1].rsplit('```', 1)[0]
            decision = json.loads(text)
            history.append({'role': 'assistant', 'decision': decision})
            if decision.get('kind') == 'respond' and isinstance(decision.get('text'), str):
                return {'status': 'completed', 'history': history, 'actions': actions, 'errors': errors}
            name = decision.get('name'); args = decision.get('arguments')
            if decision.get('kind') != 'tool' or name not in runtime.registry.actions or not isinstance(args, dict):
                raise ValueError('invalid registered action decision')
            c._activate(root)
            bid = root + ':result_' + str(index)
            runtime.create_binding(root, {'id': bid, 'name': 'Result of ' + name, 'data_type': 'json'})
            result = runtime.execute_action(root, name, args, bid, idempotency_key='history:' + str(index))
            eid = result.get('message_id') if isinstance(result, dict) else None
            if eid and eid in c._state()['pending']:
                pending = c._state()['pending'][eid]
                while time.monotonic() < deadline:
                    polled = c.backend.poll_pending(eid, pending)
                    if polled.get('status') != 'waiting':
                        result = polled
                        pending['status'] = 'completed' if polled.get('status') == 'completed' else 'failed'
                        break
                    time.sleep(2)
                else:
                    result = {'status': 'failed', 'error': 'execution deadline while waiting'}
            actions.append({'name': name, 'arguments': args, 'result': result, 'binding_id': bid})
            history.append({'role': 'tool', 'name': name, 'binding_id': bid, 'result': result})
            if partial_path:
                _atomic_json(partial_path, redact({'status':'running', 'history':history, 'actions':actions, 'errors':errors}))
        except Exception as exc:
            error = redact(f'{type(exc).__name__}: {exc}')
            errors.append(error); history.append({'role': 'tool', 'error': error})
    return {'status': 'blocked', 'reason': 'model call budget exhausted', 'history': history, 'actions': actions, 'errors': errors}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--container', required=True); p.add_argument('--task', required=True)
    p.add_argument('--condition', choices=('H', 'R', 'P'), required=True)
    p.add_argument('--output', required=True); p.add_argument('--budget', type=int, default=18)
    p.add_argument('--seconds', type=int, default=330)
    args = p.parse_args(); root = Path(args.output); root.mkdir(parents=True, exist_ok=True); os.chmod(root, 0o700)
    target = root/'trajectory.json'
    if target.exists() or (root/'inferences.json').exists():
        raise ValueError('refusing to overwrite run')
    batch = os.getenv('TULGA_EXPERIMENT_BATCH_USD')
    run = os.getenv('TULGA_EXPERIMENT_RUN_USD')
    ledger_path = os.getenv('TULGA_EXPERIMENT_LEDGER')
    if any((batch, run, ledger_path)) and not all((batch, run, ledger_path)):
        raise ValueError('all experimental budget settings are required')
    reservation = StopOnBudget(BudgetLedger(ledger_path, batch, run, args.task + ':' + args.condition)) if batch else NoSpendingReservation()
    recorder = InferenceRecorder(root/'inferences.json', reservation, args.task, args.condition)
    client = RecordedClient(recorder, os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1'),
                            'gpt-6.2-sol', os.environ['OPENAI_API_KEY'], reasoning_effort='medium', timeout=120)
    started = time.monotonic(); service = EvidenceDocker(args.container, root); browser = None; agent = None
    record = {'task': args.task, 'condition': args.condition, 'model': 'gpt-6.2-sol', 'reasoning_effort': 'medium',
              'agent_call_budget': args.budget, 'deadline_seconds': args.seconds,
              'host_setup': ['task environment initialization', 'benchmark service authentication']}
    try:
        goal = subprocess.check_output(['docker', 'exec', args.container, 'cat', '/instruction/task.md'], text=True)
        headers = _host_login(service)
        browser = BrowserBackend()
        backend = CombinedBackend(service, browser, RocketChatReplies(service), TableProcessingBackend(), ScopedInspector())
        agent = TulgaAgent(client, backend, artifact_root=root/'artifacts', artifact_threshold=1,
                           session_headers=headers, timeout_seconds=90)
        registry = agent._controller.runtime.registry.actions
        record['capability_contracts'] = [{'name': a.name, 'inputs': a.inputs, 'description': a.description,
                                           'execution_type': a.execution_type} for a in registry.values()]
        record['instruction'] = goal
        deadline = time.monotonic() + args.seconds
        if args.condition == 'H':
            record['outcome'] = _history(client, agent, goal, headers, deadline, args.budget, root/'partial_trajectory.json')
            record['history'] = record['outcome']['history']
            record['actions'] = record['outcome']['actions']
        else:
            mode = 'reactive' if args.condition == 'R' else 'autonomous'
            task = agent.submit(goal, execution_mode=mode, task_id='workplace', budget=args.budget,
                                constraints=['Use only authorized workplace capabilities; do not access evaluator or grading files.'])
            deadline_at = (datetime.now(timezone.utc) + timedelta(seconds=max(0, deadline - time.monotonic()))).isoformat()
            state = {'deadline_reached': time.monotonic() >= deadline}
            while time.monotonic() < deadline:
                state = agent.advance(max_steps=60, deadline_at=deadline_at, snapshot=root/'snapshot.json')
                frame = agent._controller.runtime.frames[task]
                if frame.status in ('completed', 'blocked', 'cancelled') or state.get('deadline_reached'):
                    break
                if state.get('pending_actions') or state.get('waiting'):
                    time.sleep(2)
                else:
                    break
            record['outcome'] = {'status': agent._controller.runtime.frames[task].status, 'advance': state}
        record['runtime_snapshot'] = agent._controller.runtime.snapshot()
    except ExperimentBudgetStop:
        record['outcome'] = {'status': 'budget_stopped', 'reason': 'reservation rejected before inference'}
        if agent: record['runtime_snapshot'] = agent._controller.runtime.snapshot()
    except Exception as exc:
        record['error_type'] = type(exc).__name__; record['error'] = redact(str(exc)); record['traceback'] = redact(traceback.format_exc())
        if agent:
            record['runtime_snapshot'] = agent._controller.runtime.snapshot()
    finally:
        record['elapsed_seconds'] = time.monotonic() - started
        record['artifact_edit_evidence'] = service.edits
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(redact(record), f, ensure_ascii=False, indent=2, default=str)
        if browser:
            browser.close()
    print('condition', args.condition, 'status', record.get('outcome', {}).get('status'), 'error', record.get('error_type'), flush=True)


if __name__ == '__main__':
    main()
