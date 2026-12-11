"""Offline corrections from the final-prompt audit; no provider or external APIs."""

import ast
from copy import deepcopy
import json

import pytest

from tulga.contracts import Call, Plan, thaw
from tulga.core import (
    Controller,
    Operation,
    OperationExecutor,
    OperationRegistry,
    ScriptInterpreter,
)
from tulga.core.executor.native_python import NativePythonExecutor
from tulga.adapters.python import SandboxedPythonProcess
from tulga.storage.redaction import redact, diagnostic_record
from tulga.storage.inference import GuardedClient
from tulga.contracts.models import ModelResponse
from tulga.core.information_manager import InformationView


@pytest.mark.parametrize(
    "field",
    [
        "token",
        "venmo_password",
        "phone_token",
        "file-system-access-token",
        "SESSION_TOKEN",
        "x-auth-token",
        "proxy-authorization",
        "set-cookie",
    ],
)
def test_credential_aliases_and_copies_are_masked_without_mutating_input(field):
    value = "short7"
    payload = {
        "inputs": {field: value},
        "arguments_json": json.dumps({"nested": [{field: value}]}),
        "diagnostic": "credential was " + value,
    }
    original = deepcopy(payload)
    safe = redact(payload)
    assert payload == original
    assert value not in json.dumps(safe)
    assert safe["inputs"][field] == "[REDACTED]"
    assert json.loads(safe["arguments_json"])["nested"][0][field] == "[REDACTED]"


@pytest.mark.parametrize(
    "source",
    [
        'token = "short7"\nreturn token',
        'venmo_password: str = "short7"\nreturn venmo_password',
        'data = {"phone_token": "short7", "safe": "ok"}\nreturn data',
        'token = "ab" + "cd"\nreturn token',
        'token = f"prefix-{item}-suffix"\nreturn token',
        'data = json_encode({"venmo_password": "a\\"b\\\\c"})\nreturn data',
    ],
)
def test_alias_literal_redaction_preserves_valid_python(source):
    original = ast.parse(source)
    safe = redact({"script": source})["script"]
    ast.parse(safe)
    assert "[REDACTED]" in safe
    assert ast.dump(ast.parse(safe)) != ast.dump(original)
    assert (
        diagnostic_record({"script": source})["_record_evidence"]["exact_replay"]
        is False
    )


def test_alias_reference_keys_and_noncredential_fields_remain_intact():
    source = 'token = login["value"]["parsed_output"]["access_token"]\nreturn token'
    assert redact({"script": source}) == {"script": source}
    ordinary = {
        "token_count": 5,
        "max_output_tokens": 4096,
        "password_policy": "strict",
        "tokenizer": "example",
        "information": {"type": "token"},
    }
    assert redact(ordinary) == ordinary


def test_known_environment_alias_is_masked_even_in_unlabelled_diagnostics(monkeypatch):
    secret = "synthetic-environment-session-token"
    monkeypatch.setenv("SESSION_TOKEN", secret)
    assert secret not in json.dumps(redact({"diagnostic": "received " + secret}))


def test_invalid_sensitive_source_is_omitted_and_replay_is_marked():
    record = diagnostic_record({"script": 'venmo_password = "short7"\nif:'})
    assert "short7" not in json.dumps(record)
    assert "source omitted" in record["script"]
    assert record["_record_evidence"]["exact_replay"] is False


def test_alias_redaction_never_changes_provider_arguments_or_private_replay(tmp_path):
    arguments = json.dumps(
        {"inputs": {"token": "short7", "venmo_password": "synthetic-alias-secret"}}
    )
    prompt = " " + arguments + "\n"

    class Model:
        def complete_tools(self, received, tools):
            assert received == prompt
            return ModelResponse(
                "", tool_calls=[{"name": "execute_plan", "arguments": arguments}]
            )

    client = GuardedClient(
        Model(),
        record_dir=tmp_path / "diagnostic",
        replay_record_dir=tmp_path / "private",
    )
    response = client.complete_tools(prompt, [])
    assert response.tool_calls[0]["arguments"] == arguments
    private = [json.loads(line) for line in client.replay_path.read_text().splitlines()]
    assert private[0]["request"]["prompt"] == prompt
    assert private[1]["tool_calls"][0]["arguments"] == arguments
    assert "short7" not in client.path.read_text()
    assert "synthetic-alias-secret" not in client.path.read_text()
    assert client.replay_path.stat().st_mode & 0o777 == 0o600


def test_documented_plan_reference_paths_preserve_real_application_value_fields():
    view = InformationView(
        {"saved": {}, "nested": {}},
        {"saved": {"feed": [7]}, "nested": {"value": {"feed": [8]}}},
    )
    assert thaw(view.resolve("$saved.feed")) == [7]
    with pytest.raises(ValueError, match="field not found"):
        view.resolve("$saved.value.feed")
    assert thaw(view.resolve("$nested.value.feed")) == [8]


def hybrid():
    return ScriptInterpreter(
        native_python=NativePythonExecutor(SandboxedPythonProcess())
    )


@pytest.mark.parametrize(
    "expression",
    [
        "range(3)",
        "enumerate([1,2])",
        "zip([1],[2])",
        "reversed([1,2])",
        '{"n":1}.keys()',
        '{"n":1}.items()',
        '{"n":1}.values()',
    ],
)
@pytest.mark.parametrize(
    "statement",
    ["for item in {expression}:\n    pass\nreturn 0", "return {expression}"],
)
def test_known_iterator_transfers_reject_before_successful_effect_prefix(
    expression, statement
):
    script = 'value = call("effect")\n' + statement.format(expression=expression)
    with pytest.raises(
        ValueError,
        match=r"line 2: (for iterable|return value).*non-JSON.*bounded JSON list",
    ):
        hybrid().validate(script)
    calls = []
    registry = OperationRegistry()
    registry.register(
        Operation("effect", lambda args, identity: calls.append(identity), {}, "json")
    )
    controller = Controller({Plan: hybrid(), Call: OperationExecutor(registry)})
    root = controller.submit(Plan(script))
    controller.run(20)
    assert controller.frames[root].status == "failed"
    assert calls == []
    assert len(controller.frames) == 1


@pytest.mark.parametrize(
    "script,expected",
    [
        ("total=0\nfor i in list(range(3)):\n    total=total+i\nreturn total", 3),
        ("return [i for i in range(3)]", [0, 1, 2]),
        ("return sum(range(3))", 3),
        ("values = range(3)\nvalues = list(values)\nreturn values", [0, 1, 2]),
        ("return [list(row) for row in enumerate([7,8])]", [[0, 7], [1, 8]]),
    ],
)
def test_iterators_consumed_inside_native_computation_still_work(script, expected):
    mechanism = hybrid()
    mechanism.validate(script)
    controller = Controller({Plan: mechanism})
    root = controller.submit(Plan(script))
    controller.run(50)
    assert controller.frames[root].status == "completed", controller.frames[root].error
    assert thaw(controller.frames[root].outputs["result"]) == expected
