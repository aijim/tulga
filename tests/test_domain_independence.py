"""Generic values remain generic; application serialization belongs to adapters."""

import ast
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from tulga import TulgaAgent
from tulga.contracts import Call, ExecuteProgram, FinishGoal, FrozenMap, Goal
from tulga.contracts.models import ModelResponse
from tulga.contracts.validation import OperationPreparationError
from tulga.core import Controller, Operation, OperationRegistry
from tulga.core.context_constructor import DefaultContextConstructor
from tulga.core.response_grounding.parser import normalize_response
from tulga.core.response_grounding.preparation import resolve_child
from tulga.adapters.appworld.backend import AppWorldBackend
from tulga.adapters.appworld.context import AppWorldContextConstructor


def world():
    return SimpleNamespace(
        task=SimpleNamespace(api_docs=SimpleNamespace(function_calling=lambda: []))
    )


def test_generic_parser_does_not_infer_decisions_from_application_wrapper_names():
    with pytest.raises(OperationPreparationError, match="decision.kind"):
        normalize_response({"name": "save", "arguments_json": "{}"})
    value = normalize_response(
        {
            "kind": "tool",
            "name": "save",
            "arguments": {"arguments_json": '{"x":"$missing"}'},
        }
    )
    assert value["arguments"]["arguments_json"] == '{"x":"$missing"}'


def test_generic_string_arguments_are_not_decoded_or_resolved_internally():
    received = []
    ops = OperationRegistry()
    text = '{"access_token":"$unknown", "n":7}'
    ops.register(
        Operation(
            "store",
            lambda args, ident: received.append(args) or args,
            {"arguments_json": "str", "document": "str"},
            "dict",
        )
    )

    class Model:
        def decide(self, context):
            return (
                ExecuteProgram(
                    Call("store", {"arguments_json": text, "document": text})
                )
                if not context["execution_records"]
                else FinishGoal({})
            )

    a = TulgaAgent(Model(), ops)
    root = a.submit("Store literal text", budget=3)
    a.advance()
    assert a.inspect(root)["status"] == "completed"
    assert received == [{"arguments_json": text, "document": text}]


def test_appworld_resolves_exact_values_before_its_serialization_and_retains_metadata():
    runtime = Controller()
    root = runtime.submit(Goal("Use evidence", inputs={"record": {"n": 7}}))
    info = runtime._information_view(root)
    before = runtime.snapshot()
    backend = AppWorldBackend(world())
    backend.docs["service__read"] = {
        "description": "",
        "schema": {
            "type": "object",
            "properties": {"n": {"type": "integer"}},
            "required": ["n"],
            "additionalProperties": False,
        },
    }
    selected = ExecuteProgram(
        Call("service__read", {"arguments_json": '{"n":"$record.n"}'})
    )
    call, refs, meta = resolve_child(selected, info, backend.lower_operation)
    assert json.loads(call.arguments["arguments_json"]) == {"n": 7}
    assert (
        meta["arguments_json"]["provenance"]["sources"][0]["value_id"]
        == info.refs["record"]
    )
    assert tuple(meta["arguments_json"]["provenance"]["sources"][0]["path"]) == ("n",)
    assert runtime.snapshot() == before and refs == {}
    # Structured payload at the adapter boundary uses the same authorized source.
    structured = ExecuteProgram(
        Call("service__read", {"arguments_json": {"n": "$record.n"}})
    )
    result, _, structured_meta = resolve_child(
        structured, info, backend.lower_operation
    )
    assert json.loads(result.arguments["arguments_json"]) == {"n": 7}
    assert structured_meta == meta


def test_appworld_schema_failure_is_preparation_rejection_without_dispatch():
    runtime = Controller()
    root = runtime.submit(Goal("Use evidence"))
    backend = AppWorldBackend(world())
    backend.docs["service__read"] = {
        "description": "",
        "schema": {
            "type": "object",
            "properties": {"n": {"type": "integer"}},
            "required": ["n"],
        },
    }
    with pytest.raises(OperationPreparationError, match="not of type"):
        resolve_child(
            ExecuteProgram(Call("service__read", {"arguments_json": '{"n":"wrong"}'})),
            runtime._information_view(root),
            backend.lower_operation,
        )
    assert not runtime.children(root)


def test_only_appworld_context_decodes_application_receipt_arguments():
    text = '{"n":7}'
    calls = [
        FrozenMap(
            {
                "operation": "service__read",
                "arguments": {"arguments_json": text},
                "status": "succeeded",
            }
        )
    ]
    generic = DefaultContextConstructor._execution_summary(calls)
    assert generic[0]["arguments"] == {"arguments_json": text}
    app = AppWorldContextConstructor._execution_summary(calls)
    assert app[0]["arguments"] == {"n": 7}


def test_generic_runtime_has_no_application_argument_encoding_dependency():
    root = Path(__file__).resolve().parents[1]
    for folder in ("tulga/core/response_grounding", "tulga/core/controller"):
        for path in (root / folder).glob("*.py"):
            source = path.read_text()
            assert "arguments_json" not in source
            assert "compact_json_argument_names" not in source
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.ImportFrom):
                    assert not (node.module or "").startswith("tulga.adapters.appworld")


def test_unexpected_reference_resolver_exceptions_are_not_model_rejections(monkeypatch):
    from tulga.core.information_manager import InformationView

    def broken(*args, **kwargs):
        raise ValueError("resolver defect")

    monkeypatch.setattr(InformationView, "resolve", broken)
    ops = OperationRegistry()
    ops.register(Operation("read", lambda args, ident: 7, {"n": "int"}))

    class Model:
        def decide(self, context):
            return ExecuteProgram(Call("read", {"n": "$record.n"}))

    agent = TulgaAgent(Model(), ops)
    root = agent.submit("Read", inputs={"record": {"n": 7}}, budget=3)
    with pytest.raises(ValueError, match="resolver defect"):
        agent.advance()
    assert not any(
        e.get("decision", {}).get("kind") == "rejected"
        for e in agent._controller.execution_trace
    )


@pytest.mark.parametrize("mode", ["json", "native"])
def test_generic_context_is_domain_independent_and_constraints_are_external(mode):
    from tulga.core.context_constructor.renderer import render_model_input

    runtime = Controller()
    root = runtime.submit(
        Goal(
            "Read a sensor",
            inputs={"sensor": {"n": 7}},
            constraints=("Do not move the sensor.",),
        )
    )
    view = runtime.frame_view(runtime.frames[root])
    info = runtime._information_view(root)
    context = DefaultContextConstructor().build(view, info, None)
    rendered = render_model_input(context, [], interface=mode)
    text = json.dumps(rendered)
    for excluded in [
        "AppWorld",
        "arguments_json",
        "supervisor__complete_task",
        "ranking across",
        "eligibility condition",
        "fuzzy search",
        "full membership",
    ]:
        assert excluded not in text
    assert rendered["constraints"] == ["Do not move the sensor."]
    assert (
        "coverage" not in rendered["decision_protocol"]["policy"]
    )  # No goal-relative completeness claim.


def test_appworld_guidance_uses_existing_application_boundaries():
    from tulga.adapters.appworld.context import APPWORLD_TASK_GUIDANCE

    runtime = Controller()
    root = runtime.submit(Goal("Application task", constraints=APPWORLD_TASK_GUIDANCE))
    view = runtime.frame_view(runtime.frames[root])
    info = runtime._information_view(root)
    generic = DefaultContextConstructor().build(view, info, None)
    assert "ranking across" in " ".join(generic["constraints"])  # supplied by host
    app = AppWorldContextConstructor(world()).build(view, info, None)
    assert "arguments_json" in " ".join(app["constraints"])
    # AppWorld's default interface contract is not an implicit benchmark policy.
    plain = runtime.submit(Goal("Application task"))
    plain_context = AppWorldContextConstructor(world()).build(
        runtime.frame_view(runtime.frames[plain]),
        runtime._information_view(plain),
        None,
    )
    assert "ranking across" not in " ".join(plain_context["constraints"])


def test_preparation_projection_preserves_argument_locations():
    message = "arguments.number: expected int"
    feedback = DefaultContextConstructor._preparation_feedback(
        [
            {
                "frame_id": "root",
                "kind": "decision",
                "decision": {"kind": "rejected", "error": message},
            },
            {
                "frame_id": "root",
                "kind": "decision",
                "decision": {"kind": "rejected", "error": message},
            },
        ],
        "root",
    )
    assert feedback["records"][0]["argument_path"] == "arguments.number"
    assert feedback["records"][0]["occurrence_count"] == 2


def test_non_appworld_sensor_application_uses_exact_references_after_rejection():
    received = []
    operations = OperationRegistry()
    operations.register(
        Operation("observe", lambda args, ident: {"temperature": 21}, {}, "dict")
    )
    operations.register(
        Operation(
            "record",
            lambda args, ident: received.append(args["temperature"])
            or args["temperature"],
            {"temperature": "int"},
            "int",
        )
    )

    class Model:
        def complete(self, prompt):
            context = json.loads(prompt)
            count = context["execution_state"]["decision_count"]
            assert "AppWorld" not in prompt and "arguments_json" not in prompt
            if count == 0:
                response = {"kind": "tool", "name": "observe", "arguments": {}}
            elif count == 1:
                return ModelResponse("bad JSON")
            elif count == 2:
                binding = next(iter(context["information"]))
                response = {
                    "kind": "tool",
                    "name": "record",
                    "arguments": {"temperature": f"${binding}.temperature"},
                }
            else:
                response = {"kind": "respond", "text": "recorded"}
            return ModelResponse(json.dumps(response))

    agent = TulgaAgent(Model(), operations)
    root = agent.submit("Record sensor temperature", budget=5)
    agent.advance()
    assert agent.inspect(root)["status"] == "completed" and received == [21]


@pytest.mark.parametrize("mode", ["json", "native"])
def test_invalid_appworld_plan_is_rejected_in_both_response_modes(mode):
    class Client:
        contexts = []

        def complete(self, prompt):
            context = json.loads(prompt)
            self.contexts.append(context)
            if len(self.contexts) == 1:
                args = {"script": "while True:\n    pass\nreturn None"}
                return (
                    ModelResponse(
                        "", tool_calls=[{"name": "execute_plan", "arguments": args}]
                    )
                    if mode == "native"
                    else ModelResponse(
                        json.dumps(
                            {"kind": "tool", "name": "execute_plan", "arguments": args}
                        )
                    )
                )
            return ModelResponse(
                "done" if mode == "native" else '{"kind":"respond","text":"done"}'
            )

        def complete_tools(self, prompt, tools):
            return self.complete(prompt)

    client = Client()
    backend = AppWorldBackend(world())
    agent = TulgaAgent(client, backend, reactive_interface=mode)
    root = agent.submit("Work", budget=3)
    agent.advance(max_steps=1)
    assert agent.inspect(root)["status"] == "ready" and not agent._controller.children(
        root
    )
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    assert "unsupported" in client.contexts[1]["execution_state"]["preparation_error"]


@pytest.mark.parametrize("mode", ["json", "native"])
def test_appworld_explicit_completion_remains_application_owned(mode):
    class World:
        completed = False
        calls = 0
        task = SimpleNamespace(
            api_docs=SimpleNamespace(
                function_calling=lambda: [
                    {
                        "function": {
                            "name": "supervisor__complete_task",
                            "description": "Complete task",
                            "parameters": {
                                "type": "object",
                                "properties": {},
                                "additionalProperties": False,
                            },
                        }
                    }
                ]
            )
        )

        def execute(self, code):
            self.calls += 1
            self.completed = True
            return "{}"

        def task_completed(self):
            return self.completed

    class Client:
        contexts = []

        def complete(self, prompt):
            context = json.loads(prompt)
            self.contexts.append(context)
            if len(self.contexts) == 2:
                args = {"arguments_json": "{}"}
                return (
                    ModelResponse(
                        "",
                        tool_calls=[
                            {"name": "supervisor__complete_task", "arguments": args}
                        ],
                    )
                    if mode == "native"
                    else ModelResponse(
                        json.dumps(
                            {
                                "kind": "tool",
                                "name": "supervisor__complete_task",
                                "arguments": args,
                            }
                        )
                    )
                )
            return ModelResponse(
                "done" if mode == "native" else '{"kind":"respond","text":"done"}'
            )

        def complete_tools(self, prompt, tools):
            return self.complete(prompt)

    w = World()
    backend = AppWorldBackend(w)
    client = Client()
    agent = TulgaAgent(
        client,
        backend,
        reactive_interface=mode,
        decision_mapper=backend.map_reactive_output,
    )
    root = agent.submit(
        "Complete",
        budget=4,
        completion_contract={"required_operations": ["supervisor__complete_task"]},
    )
    agent.advance(max_steps=1)
    assert agent.inspect(root)["status"] == "ready" and w.calls == 0
    agent.advance()
    assert agent.inspect(root)["status"] == "completed" and w.calls == 1
    assert "still active" in client.contexts[1]["execution_state"]["preparation_error"]


def test_resolved_appworld_payload_size_error_is_a_rejection():
    runtime = Controller()
    root = runtime.submit(Goal("Use evidence", inputs={"text": "x" * 33000}))
    backend = AppWorldBackend(world())
    backend.docs["service__read"] = {
        "description": "",
        "schema": {"type": "object", "properties": {"text": {"type": "string"}}},
    }
    with pytest.raises(OperationPreparationError, match="bounded JSON object string"):
        resolve_child(
            ExecuteProgram(
                Call("service__read", {"arguments_json": '{"text":"$text"}'})
            ),
            runtime._information_view(root),
            backend.lower_operation,
        )
    assert not runtime.children(root)
