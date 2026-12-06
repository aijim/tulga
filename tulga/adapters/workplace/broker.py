"""Workplace capability bridge using the unified runtime's delegated execution.

The backend is responsible for the environment; the broker owns no agent state.
This is an integration prototype, not a production isolation boundary.
"""
import json
from copy import deepcopy
from tulga.runtime.unified.skills import SkillExecutor

class WorkplaceBroker:
    def __init__(self, runtime, backend):
        self.runtime = runtime
        self.backend = backend
        self.executor = SkillExecutor(runtime, None)
        self.trace = runtime.agent_state.setdefault('__workplace_broker__', [])

    def list_capabilities(self):
        return deepcopy(self.backend.list_capabilities())

    def submit(self, frame_id, name, arguments):
        schemas = {c['name']: c for c in self.list_capabilities()}
        if name not in schemas:
            raise ValueError('unknown workplace capability')
        request = self.executor.delegate(frame_id, name, arguments,
                                         lambda args: self.backend.validate(name, args))
        self.trace.append({'event': 'submitted', 'execution_id': request['id'],
                           'frame': frame_id, 'capability': name, 'arguments': deepcopy(request['arguments'])})
        try:
            result = self.backend.execute(name, request['arguments'], request['id'])
        except Exception as exc:
            result = {'status': 'failed', 'error': f'{type(exc).__name__}: {exc}'}
        if result.get('status') == 'waiting':
            return {'status': 'waiting', 'request': request}
        self.deliver(request['id'], result)
        return {'status': result.get('status'), 'request': request}

    def deliver(self, execution_id, result):
        status = result.get('status')
        if status not in ('completed', 'failed'):
            raise ValueError('invalid action result status')
        content = json.dumps(result.get('value') if status == 'completed' else result.get('error'),
                             ensure_ascii=False, sort_keys=True)
        applied = self.executor.receive_delegated(execution_id, content, error=status == 'failed')
        if applied:
            self.trace.append({'event': 'result', 'execution_id': execution_id,
                               'status': status, 'observation_id': 'result:' + execution_id})
        return applied

    def poll(self, execution_id):
        result = self.backend.poll(execution_id)
        if result.get('status') != 'waiting':
            self.deliver(execution_id, result)
        return result
