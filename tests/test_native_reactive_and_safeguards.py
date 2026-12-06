import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import pytest

from tulga.agent.inference_safeguards import GuardedClient, InferenceLimitError
from tulga.agent.model_client import ModelResponse, OpenAIResponsesClient
from tests.test_flat_reactive import Echo
from tulga import TulgaAgent


class NativeClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def complete_tools(self, prompt, tools):
        self.requests.append((json.loads(prompt), tools))
        return next(self.responses)


def test_native_calls_go_through_existing_execution_and_resolve_reference():
    backend = Echo()
    client = NativeClient([
        ModelResponse('', tool_calls=[{'name': 'echo', 'arguments': json.dumps({'value': {'$ref': {'binding': 'task:input', 'path': []}}})}]),
        ModelResponse('done'),
    ])
    with TemporaryDirectory() as directory:
        agent = TulgaAgent(client, backend, artifact_root=directory, reactive_interface='native')
        task = agent.submit('echo', task_id='task', inputs={'input': 'exact'})
        agent.advance()
        assert agent.inspect(task)['status'] == 'completed'
        assert backend.calls == [{'value': 'exact'}]
        assert agent.outputs(task)[0]['value'] == 'done'
        assert agent.evidence(task)['receipts']
        assert client.requests[0][1][0]['type'] == 'function'
        assert 'Return only JSON' not in client.requests[0][0]['instruction']
        records = [json.loads(x) for x in Path(agent._model.path).read_text().splitlines()]
        assert [r['status'] for r in records] == ['submitted', 'completed', 'submitted', 'completed']


def test_native_invalid_or_multiple_calls_never_execute():
    client = NativeClient([ModelResponse('', tool_calls=[{'name': 'echo', 'arguments': '{}'}, {'name': 'echo', 'arguments': '{}'}])])
    backend = Echo()
    agent = TulgaAgent(client, backend, reactive_interface='native')
    task = agent.submit('echo', budget=1)
    agent.advance()
    assert agent.inspect(task)['status'] == 'blocked'
    assert not backend.calls


def test_oversize_guard_rejects_before_call_and_records_without_payload():
    client = MagicMock()
    with TemporaryDirectory() as directory:
        guarded = GuardedClient(client, limits={'reactive': 100}, record_dir=directory)
        with pytest.raises(InferenceLimitError, match='bytes; limit'):
            guarded.complete(json.dumps({'available_actions': [], 'goal': 'secret' * 100}))
        client.complete.assert_not_called()
        data = json.loads(guarded.path.read_text())
        assert data['status'] == 'rejected_before_submission'
        assert 'secret' not in guarded.path.read_text()
        assert guarded.path.stat().st_mode & 0o777 == 0o600


def test_reactive_limit_blocks_after_first_rejection():
    client = MagicMock()
    with TemporaryDirectory() as directory:
        agent = TulgaAgent(client, Echo(), inference_limits={'reactive': 100}, inference_record_dir=directory)
        task = agent.submit('A' * 500, budget=10)
        agent.advance()
        assert agent.inspect(task)['status'] == 'blocked'
        assert agent.inspect(task)['model_calls'] == 0
        assert agent.inspect(task)['remaining_calls'] == 10
        client.complete.assert_not_called()


def test_response_api_native_transport():
    sdk = MagicMock()
    sdk.responses.create.return_value.model_dump.return_value = {'status': 'completed', 'output': [{'type': 'function_call', 'call_id': 'c1', 'name': 'echo', 'arguments': '{"value":"x"}'}], 'usage': {'input_tokens': 4, 'output_tokens': 3}}
    with patch('tulga.agent.model_client.OpenAI', return_value=sdk):
        result = OpenAIResponsesClient('https://example.test', 'm').complete_tools('prompt', [{'type': 'function', 'name': 'echo'}])
    assert result.tool_calls[0]['name'] == 'echo'
    assert sdk.responses.create.call_args.kwargs['parallel_tool_calls'] is False
    assert result.input_tokens == 4


def test_native_continuation_restores_and_preserves_interface():
    with TemporaryDirectory() as directory:
        first = NativeClient([ModelResponse('What should I do next?')])
        agent = TulgaAgent(first, Echo(), artifact_root=directory, reactive_interface='native')
        task = agent.submit('ask', task_id='task', conversational=True)
        agent.advance()
        snapshot = Path(directory) / 'snapshot.json'
        agent.save(snapshot)
        second = NativeClient([ModelResponse('', tool_calls=[{'name': 'echo', 'arguments': '{"value":"second"}'}]), ModelResponse('done')])
        backend = Echo()
        restored = TulgaAgent.resume(snapshot, second, backend)
        restored.continue_task(task, 'Use second')
        restored.advance()
        assert backend.calls == [{'value': 'second'}]
        assert restored.inspect(task)['status'] == 'active'
        assert 'Use second' in json.dumps(second.requests[0][0])


def test_native_unknown_action_cannot_bypass_registry():
    client = NativeClient([ModelResponse('', tool_calls=[{'name': 'unregistered', 'arguments': '{}'}])])
    backend = Echo()
    agent = TulgaAgent(client, backend, reactive_interface='native')
    task = agent.submit('try', budget=1)
    agent.advance()
    assert agent.inspect(task)['status'] == 'blocked'
    assert backend.calls == []


def test_guard_limits_planning_and_semantic_and_records_completed_usage():
    client = MagicMock()
    client.complete.return_value = ModelResponse('ok', 4, 2, raw={'usage': {'input_tokens': 4, 'output_tokens': 2}})
    with TemporaryDirectory() as directory:
        guarded = GuardedClient(client, limits={'planning': 200, 'semantic': 200}, record_dir=directory)
        for request in ({'skills': [], 'user_task': 'x' * 300}, {'observation': 'x' * 300}):
            with pytest.raises(InferenceLimitError):
                guarded.complete(json.dumps(request))
        assert client.complete.call_count == 0
        guarded.complete('small')
        records = [json.loads(x) for x in guarded.path.read_text().splitlines()]
        assert [r['purpose'] for r in records[:2]] == ['planning', 'semantic']
        assert records[-1]['usage']['input_tokens'] == 4


def test_semantic_guard_stops_configured_procedure_without_spending_call():
    client = MagicMock()
    with TemporaryDirectory() as directory:
        agent = TulgaAgent(client, Echo(), inference_limits={'semantic': 300}, inference_record_dir=directory)
        plan = {'steps': [{'id': 'interpret', 'skill': 'interpret_information', 'goal': 'interpret', 'inputs': {'observations': ['x' * 1000], 'requirement': 'interpret', 'expected_type': 'str'}, 'output': 'answer'}]}
        task = agent.execute('interpret', plan, task_id='procedure', budget=5)
        agent.advance()
        assert agent.inspect(task)['status'] == 'blocked'
        assert agent._controller.skill_runner.state['budgets'][task] == {'remaining': 5, 'calls': 0}
        client.complete.assert_not_called()


def test_journal_redacts_sensitive_nested_request_and_response_fields():
    client = MagicMock()
    client.complete.return_value = ModelResponse(json.dumps({'cookie': 'sensitive-cookie', 'value': 'ok'}))
    with TemporaryDirectory() as directory:
        guarded = GuardedClient(client, record_dir=directory)
        guarded.complete(json.dumps({'headers': {'cookie': 'private-cookie'}, 'goal': 'hello'}))
        records = guarded.path.read_text()
        assert 'private-cookie' not in records
        assert 'sensitive-cookie' not in records
        assert 'hello' in records


def test_incomplete_provider_result_and_usage_are_recorded():
    sdk = MagicMock()
    sdk.responses.create.return_value.model_dump.return_value = {
        'status': 'incomplete', 'output': [], 'usage': {'input_tokens': 12, 'output_tokens': 3}
    }
    with TemporaryDirectory() as directory, patch('tulga.agent.model_client.OpenAI', return_value=sdk):
        guarded = GuardedClient(OpenAIResponsesClient('https://example.test', 'm'), record_dir=directory)
        with pytest.raises(ValueError, match='incomplete response'):
            guarded.complete('hello')
        rows = [json.loads(x) for x in guarded.path.read_text().splitlines()]
        assert rows[-1]['status'] == 'failed'
        assert rows[-1]['usage']['input_tokens'] == 12
        assert rows[-1]['provider_response']['status'] == 'incomplete'
