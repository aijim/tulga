"""Invalid proposals are bounded, side-effect-free rejections, not executions."""

import json
from copy import deepcopy
import pytest
from tulga import TulgaAgent
from tulga.contracts import ExecuteProgram, FinishGoal, Plan
from tulga.contracts.models import ModelResponse, IncompleteModelResponse
from tulga.core import Operation, OperationRegistry


class Responses:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.contexts = []

    def complete(self, prompt):
        context = json.loads(prompt)
        self.contexts.append(context)
        response = next(self.responses)
        return response(context) if callable(response) else response

    def complete_tools(self, prompt, tools):
        return self.complete(prompt)


def final(mode, text="done"):
    return ModelResponse(
        text if mode == "native" else json.dumps({"kind": "respond", "text": text})
    )


def proposal(mode, arguments, name="read"):
    return (
        ModelResponse("", tool_calls=[{"name": name, "arguments": arguments}])
        if mode == "native"
        else ModelResponse(
            json.dumps({"kind": "tool", "name": name, "arguments": arguments})
        )
    )


def registry(calls):
    operations = OperationRegistry()
    operations.register(
        Operation(
            "read",
            lambda args, ident: calls.append(args) or args["n"],
            {"n": "int"},
            "int",
        )
    )
    return operations


BAD_JSON = [
    "{broken",
    "ordinary prose",
    "```json\n{}\n```",
    "[]",
    '[{"kind":"respond","text":"a"},{"kind":"respond","text":"b"}]',
    "{}",
    '{"text":"done"}',
    '{"kind":"unknown"}',
    '{"kind":"tool","name":"read"}',
    '{"kind":"respond"}',
    '{"kind":"tool","name":[],"arguments":{}}',
    '{"kind":"tool","name":"read","arguments":[]}',
    '{"kind":"respond","text":"a","extra":"second decision"}',
]
BAD_JSON.extend(
    [
        "[" * 10000 + "0" + "]" * 10000,
        '{"kind":"tool","name":"read","arguments":{"n":NaN}}',
    ]
)
BAD_NATIVE = [
    ModelResponse("", tool_calls=[{"name": "read", "arguments": "{broken"}]),
    ModelResponse(
        "",
        tool_calls=[
            {"name": "read", "arguments": {}},
            {"name": "read", "arguments": {}},
        ],
    ),
    ModelResponse("", tool_calls=[{"name": "read"}]),
    ModelResponse("", tool_calls=[7]),
    ModelResponse("", tool_calls={"name": "read"}),
    ModelResponse("", tool_calls=[{"name": "read", "arguments": []}]),
    ModelResponse(""),
]

BAD_NATIVE.extend(
    [
        ModelResponse("", tool_calls=[{"name": "read", "arguments": {7: 1}}]),
        ModelResponse(
            "",
            tool_calls=[{"name": "read", "arguments": "[" * 10000 + "0" + "]" * 10000}],
        ),
    ]
)


@pytest.mark.parametrize(
    "mode,bad",
    [("json", ModelResponse(v)) for v in BAD_JSON]
    + [("native", v) for v in BAD_NATIVE],
)
def test_malformed_proposal_can_be_followed_by_a_valid_decision(mode, bad):
    calls = []
    model = Responses([bad, final(mode)])
    agent = TulgaAgent(model, registry(calls), reactive_interface=mode)
    root = agent.submit("Work", inputs={"committed": 7}, budget=3)
    before = deepcopy(agent._controller.data_store.snapshot())
    agent.advance(max_steps=1)
    frame = agent._controller.frames[root]
    assert frame.status.value == "ready" and frame.execution_state.decision_count == 1
    assert not agent._controller.children(root) and not calls and not frame.outputs
    assert agent._controller.data_store.snapshot() == before
    assert frame.execution_state.preparation_error
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    assert model.contexts[1]["preparation_feedback"]["records"]
    assert agent._controller.data_store.value(frame.bindings["committed"]) == 7


@pytest.mark.parametrize("mode", ["json", "native"])
@pytest.mark.parametrize(
    "name,args",
    [
        ("missing", {"n": 1}),
        ("read", {}),
        ("read", {"n": "wrong"}),
        ("read", {"n": 1, "extra": 2}),
        ("read", {"n": "$missing"}),
        ("read", {"n": "$record.missing"}),
    ],
)
def test_capability_argument_and_reference_errors_reject_before_spawn(mode, name, args):
    calls = []
    model = Responses([proposal(mode, args, name), final(mode)])
    agent = TulgaAgent(model, registry(calls), reactive_interface=mode)
    root = agent.submit("Work", inputs={"record": {"n": 7}}, budget=3)
    agent.advance(max_steps=1)
    assert agent.inspect(root)["status"] == "ready" and not calls
    assert not agent._controller.children(root)
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    assert model.contexts[1]["execution_state"]["preparation_error"]


@pytest.mark.parametrize("mode", ["json", "native"])
def test_repeated_rejections_exhaust_existing_budget(mode):
    calls = []
    model = Responses([proposal(mode, {}, "missing")] * 3)
    agent = TulgaAgent(model, registry(calls), reactive_interface=mode)
    root = agent.submit("Work", budget=3)
    agent.advance()
    assert agent.inspect(root)["error"].code == "decision_budget_exhausted"
    assert (
        len(model.contexts) == 3 and not calls and not agent._controller.children(root)
    )
    assert (
        model.contexts[2]["preparation_feedback"]["records"][0]["occurrence_count"] == 2
    )


@pytest.mark.parametrize("mode", ["json", "native"])
def test_explicit_completion_requires_successful_calls(mode):
    calls = []
    model = Responses([final(mode), proposal(mode, {"n": 7}), final(mode)])
    agent = TulgaAgent(model, registry(calls), reactive_interface=mode)
    root = agent.submit(
        "Work", budget=4, completion_contract={"required_operations": ["read"]}
    )
    agent.advance(max_steps=1)
    assert agent.inspect(root)["status"] == "ready" and not calls
    agent.advance()
    assert agent.inspect(root)["status"] == "completed" and calls == [{"n": 7}]
    assert (
        "completion requirements not met"
        in model.contexts[1]["execution_state"]["preparation_error"]
    )


@pytest.mark.parametrize("mode", ["json", "native"])
def test_completed_child_information_survives_rejection_and_snapshot(tmp_path, mode):
    calls = []
    model = Responses(
        [proposal(mode, {"n": 7}), proposal(mode, {}, "missing"), final(mode)]
    )
    ops = registry(calls)
    agent = TulgaAgent(model, ops, reactive_interface=mode)
    root = agent.submit("Work", budget=5)
    agent.advance(max_steps=3)
    assert agent.inspect(root)["status"] == "ready" and calls == [{"n": 7}]
    binding = next(iter(model.contexts[1]["information"]))
    before = agent._controller.data_store.snapshot()
    assert model.contexts[1]["execution_records"][0]["output"]["result"] == 7
    path = tmp_path / "resume.json"
    agent.save(path)
    resumed_model = Responses([final(mode)])
    resumed = TulgaAgent.resume(path, resumed_model, ops, reactive_interface=mode)
    resumed.advance()
    assert resumed.inspect(root)["status"] == "completed" and calls == [{"n": 7}]
    assert (
        resumed._controller.data_store.value(
            resumed._controller.frames[root].bindings[binding]
        )
        == 7
    )
    for key, value in before.items():
        assert resumed._controller.data_store.snapshot()[key] == value
    assert resumed_model.contexts[0]["preparation_feedback"]["records"]


@pytest.mark.parametrize(
    "error",
    [
        ValueError("provider"),
        TypeError("provider"),
        KeyError("provider"),
        RuntimeError("provider"),
        IncompleteModelResponse("incomplete", {}),
    ],
)
def test_provider_and_internal_exceptions_are_not_rejections(error):
    def fail(context):
        raise error

    model = Responses([fail])
    agent = TulgaAgent(model, registry([]))
    root = agent.submit("Work", budget=2)
    with pytest.raises(type(error)):
        agent.advance()
    assert not any(
        e.get("decision", {}).get("kind") == "rejected"
        for e in agent._controller.execution_trace
    )


@pytest.mark.parametrize("boundary", ["context", "mapper", "lowering"])
def test_internal_boundary_value_errors_surface(boundary):
    def broken(*args):
        raise ValueError("internal defect")

    class Backend:
        def list_capabilities(self):
            return [{"name": "read", "inputs": {"n": "int"}}]

        lower_operation = staticmethod(broken)

    options = {}
    tools = registry([])
    if boundary == "context":

        class Context:
            build = staticmethod(broken)

        options["context_constructor"] = Context()
    if boundary == "mapper":
        options["decision_mapper"] = broken
    if boundary == "lowering":
        tools = Backend()
    agent = TulgaAgent(Responses([proposal("json", {"n": 7})]), tools, **options)
    root = agent.submit("Work", budget=2)
    with pytest.raises(ValueError, match="internal defect"):
        agent.advance()
    assert not agent._controller.children(root)


def test_invalid_trusted_plan_is_rejected_without_execution():
    class Model:
        contexts = []

        def decide(self, context):
            self.contexts.append(context)
            return (
                ExecuteProgram(Plan("import os\nreturn 1"))
                if len(self.contexts) == 1
                else FinishGoal({"result": 7})
            )

    model = Model()
    agent = TulgaAgent(model, registry([]))
    root = agent.submit("Work", budget=3)
    agent.advance(max_steps=1)
    assert agent.inspect(root)["status"] == "ready" and not agent._controller.children(
        root
    )
    agent.advance()
    assert agent.outputs(root) == {"result": 7}
    assert "unsupported" in model.contexts[1]["execution_state"]["preparation_error"]


def test_deep_response_diagnostics_are_omitted_safely(tmp_path):
    secret = "test-sensitive-value-do-not-record"
    response = ModelResponse(
        "[" * 10000 + json.dumps({"password": secret}) + "]" * 10000
    )
    agent = TulgaAgent(
        Responses([response]), registry([]), inference_record_dir=tmp_path
    )
    root = agent.submit("Work", budget=2)
    agent.advance(max_steps=1)
    rows = [json.loads(line) for line in agent.model.path.read_text().splitlines()]
    omitted = [row for row in rows if row.get("diagnostic_omitted")]
    assert omitted and all(
        not row["_record_evidence"]["exact_replay"] for row in omitted
    )
    assert secret not in agent.model.path.read_text()
    assert agent.inspect(root)["status"] == "ready"


def test_provider_recursion_error_remains_a_provider_failure():
    def fail(context):
        raise RecursionError("provider implementation defect")

    agent = TulgaAgent(Responses([fail]), registry([]))
    root = agent.submit("Work", budget=2)
    with pytest.raises(RecursionError, match="provider implementation defect"):
        agent.advance()
    assert not any(
        e.get("decision", {}).get("kind") == "rejected"
        for e in agent._controller.execution_trace
    )
