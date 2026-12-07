import json
from tempfile import TemporaryDirectory

import pytest

from adapters.appworld.backend import AppWorldBackend
from adapters.appworld.completion import finalize_appworld_submission
from adapters.workplace.browser_backend import CombinedBackend
from agent.model_client import ModelResponse
from tulga import TulgaAgent


class World:
    def __init__(self, outcome='success'):
        self.done = False
        self.outcome = outcome
        self.calls = []
        docs = [{'function': {'name': 'supervisor__complete_task', 'description': 'submit',
            'parameters': {'type': 'object', 'properties': {'status': {'type': 'string'}},
                           'additionalProperties': False}}}]
        self.task = type('Task', (), {'api_docs': type('Docs', (), {'function_calling': lambda self: docs})()})()

    def execute(self, code):
        self.calls.append(code)
        if self.outcome == 'error':
            return 'Execution failed. Traceback:\nfailed submission'
        self.done = self.outcome == 'success'
        return '{"message":"submitted"}'

    def task_completed(self):
        return self.done


class Model:
    def __init__(self, status):
        self.calls = 0
        self.status = status

    def complete(self, prompt):
        self.calls += 1
        return ModelResponse(json.dumps({'kind': 'tool', 'name': 'supervisor__complete_task',
            'arguments': {'arguments_json': json.dumps({'status': self.status})}}))


@pytest.mark.parametrize('reported_status', ['success', 'fail'])
def test_confirmed_submission_finishes_locally_once_without_claiming_success(reported_status):
    world = World(); model = Model(reported_status); backend = AppWorldBackend(world)
    with TemporaryDirectory() as directory:
        agent = TulgaAgent(model, CombinedBackend(backend), artifact_root=directory,
                           reactive_output_mapper=backend.map_reactive_output)
        task = agent.submit('submit', task_id='task', budget=5)
        agent.advance(max_steps=1)
        assert finalize_appworld_submission(agent, backend, task)
        assert agent.inspect(task)['status'] == 'completed'
        assert agent._controller.runtime.agent_state['__flat_reactive__'][task]['terminal_source'] == 'appworld_submission'
        agent.advance(max_steps=5)
        assert model.calls == len(world.calls) == 1
        assert agent.outputs(task)[0]['value']['status'] == 'completed'


@pytest.mark.parametrize('outcome', ['error', 'not_terminal'])
def test_failed_or_unconfirmed_submission_does_not_complete(outcome):
    world = World(outcome); backend = AppWorldBackend(world)
    with TemporaryDirectory() as directory:
        agent = TulgaAgent(Model('success'), CombinedBackend(backend), artifact_root=directory,
                           reactive_output_mapper=backend.map_reactive_output)
        task = agent.submit('submit', task_id='task', budget=2)
        agent.advance(max_steps=1)
        assert not finalize_appworld_submission(agent, backend, task)
        assert agent.inspect(task)['status'] == 'active'


def test_completion_contract_is_not_bypassed():
    world = World(); backend = AppWorldBackend(world)
    with TemporaryDirectory() as directory:
        agent = TulgaAgent(Model('success'), CombinedBackend(backend), artifact_root=directory,
                           reactive_output_mapper=backend.map_reactive_output)
        task = agent.submit('submit', task_id='task', budget=2, semantic_verification=True)
        agent.advance(max_steps=1)
        with pytest.raises(ValueError, match='plain terminal task'):
            finalize_appworld_submission(agent, backend, task)
        assert agent.inspect(task)['status'] == 'active'
