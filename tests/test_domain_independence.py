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
    result, _, structured_meta = resolve_child(structured, info, backend.lower_operation)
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
