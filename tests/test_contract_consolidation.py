"""Missing clause-level acceptance cases found by the six-contract audit."""

from dataclasses import replace
import json

import pytest

from tulga.core import (
    Call,
    Complete,
    CompletionContract,
    Controller,
    ExecuteProgram,
    FinishGoal,
    Goal,
    Operation,
    OperationExecutor,
    OperationRegistry,
    OutputContract,
    Plan,
    ScriptInterpreter,
    Transition,
)
from tulga.core.context_constructor import DefaultContextConstructor
from tulga import TulgaAgent


def controller(registry=None):
    return Controller(
        {
            Plan: ScriptInterpreter(),
            Call: OperationExecutor(registry or OperationRegistry()),
        }
    )


def run(script, registry=None, **options):
    runtime = controller(registry)
    root = runtime.submit(Plan(script, **options))
    runtime.run()
    return runtime, runtime.frames[root]


def sources():
    registry = OperationRegistry()
    for name, status in [("complete", "complete"), ("partial", "partial")]:
        registry.register(
            Operation(
                name,
                lambda args, ident: [1],
                output_metadata=lambda args, value, inputs, status=status: {
                    "coverage": [
                        {"path": [], "status": status, "scope": "query:records"}
                    ]
                },
            )
        )
    return registry


def test_equal_payload_alias_rebinds_identity_provenance_and_coverage():
    runtime, frame = run(
        "x = call('complete')\ny = call('partial')\nx = y\nreturn x", sources()
    )
    assert frame.status.value == "completed"
    assert frame.bindings["x"] == frame.bindings["y"]
    assert (
        runtime.data_store.entries[frame.bindings["x"]]["coverage"][0]["status"]
        == "partial"
    )
    snapshot = json.loads(json.dumps(runtime.snapshot()))
    restored = Controller.from_snapshot(snapshot)
    assert restored.frames[frame.id].bindings["x"] == frame.bindings["y"]


def test_equal_payload_derivation_cannot_retain_stale_complete_metadata():
    registry = OperationRegistry()
    registry.register(
        Operation(
            "text",
            lambda args, ident: "same",
            output_metadata=lambda *args: {
                "coverage": [
                    {"path": [], "status": "complete", "scope": "query:records"}
                ]
            },
        )
    )
    runtime, frame = run("x = call('text')\nx = concat_text(x, '')\nreturn x", registry)
    assert frame.status.value == "completed"
    entry = runtime.data_store.entries[frame.bindings["x"]]
    assert entry["value"] == "same" and entry["coverage"][0]["status"] == "unknown"
    assert entry["provenance"]["sources"]


@pytest.mark.parametrize(
    "statement", ["fields = goal('fields')\nreturn fields", "return goal('fields')"]
)
def test_named_child_metadata_is_composed_into_single_structured_plan_result(statement):
    class Fields:
        def advance(self, frame, state, event, information):
            return Transition(
                state,
                Complete(
                    {"rows": [1], "label": "x"},
                    {"rows": "list", "label": "str"},
                    output_metadata={
                        "rows": {
                            "coverage": [
                                {"path": [], "status": "partial", "scope": "query:rows"}
                            ]
                        }
                    },
                ),
            )

    runtime = Controller({Plan: ScriptInterpreter(), Goal: Fields()})
    root = runtime.submit(Plan(statement, output_contract=OutputContract("dict")))
    runtime.run()
    frame = runtime.frames[root]
    assert frame.outputs.to_dict() == {"result": {"rows": [1], "label": "x"}}
    entry = runtime.data_store.entries[frame.output_refs["result"]]
    assert entry["type"] == "dict"
    (partial,) = [
        annotation
        for annotation in entry["coverage"]
        if annotation["status"] == "partial"
    ]
    assert list(partial["path"]) == ["rows"] and partial["scope"] == "query:rows"
    (child,) = runtime.children(root)
    assert partial["sources"][0]["value_id"] == child.output_refs["rows"]
    assert (
        Controller.from_snapshot(json.loads(json.dumps(runtime.snapshot()))).snapshot()
        == runtime.snapshot()
    )


@pytest.mark.parametrize("prefix", ["", "seen = call('read')\n"])
def test_local_failure_retains_actual_statement_cursor_pending_work_and_declared_values(
    prefix,
):
    registry = OperationRegistry()
    registry.register(Operation("read", lambda args, ident: 1))
    runtime, frame = run(
        prefix + "saved = 3\nbroken = missing\nreturn saved",
        registry,
        recovery_bindings=("saved",),
    )
    assert frame.status.value == "failed"
    evidence = runtime._child_failed(frame).failure_evidence.to_dict()
    assert evidence["remaining_work"]["failed_statement"] == "broken = missing"
    assert evidence["remaining_work"]["blocks"][-1]["remaining"] == ["return saved"]
    assert runtime._child_failed(frame).partial_outputs.to_dict() == {"saved": 3}
    assert (
        evidence["program_ref"] == frame.program_id and evidence["executable"] is False
    )


@pytest.mark.parametrize(
    "expression,value",
    [
        ("False and missing", False),
        ("True or missing", True),
        ("0 and missing", 0),
        ("[] or [1]", [1]),
    ],
)
def test_boolean_control_short_circuits_and_preserves_operand_types(expression, value):
    _, frame = run("return " + expression)
    assert frame.status.value == "completed"
    assert frame.outputs.to_dict()["result"] == value
    assert type(frame.outputs.to_dict()["result"]) is type(value)


@pytest.mark.parametrize(
    "suffix,message",
    [
        ("if call('check'):\n    return 1", "complete expression"),
        ("for item in []:\n    pass\nelse:\n    return 7", "for.else"),
        ("return call('check', 1)", "one literal"),
        ("return goal('child', unsupported=1)", "only inputs and output_type"),
        ("return json_encode(1, 2)", "argument structure"),
        ("x = {**data}\nreturn x", "dictionary unpacking"),
        ("a = b = 1\nreturn a", "single-name assignment"),
    ],
)
def test_unsupported_script_structures_reject_at_admission_before_any_effect(
    suffix, message
):
    calls = []
    registry = OperationRegistry()
    registry.register(Operation("write", lambda args, ident: calls.append("write")))
    registry.register(
        Operation("check", lambda args, ident: calls.append("check") or False)
    )
    _, frame = run("call('write')\n" + suffix, registry, inputs={"data": {}})
    assert frame.status.value == "failed" and message in frame.error.message
    assert calls == []


@pytest.mark.parametrize("expression", ["1 / 0", "1 % 0"])
def test_arithmetic_errors_are_terminal_structured_failures_with_persistent_evidence(
    expression,
):
    runtime, frame = run("saved = 1\nreturn " + expression)
    assert frame.status.value == "failed" and frame.error.code == "script_error"
    evidence = runtime._child_failed(frame).failure_evidence.to_dict()
    assert evidence["remaining_work"]["failed_statement"] == "return " + expression
    assert any(event["kind"] == "failed" for event in runtime.execution_trace)


@pytest.mark.parametrize(
    "requirements",
    [
        {"unsupported_condition": True},
        {"required_operations": "read"},
        {"required_operations": [False]},
        {"required_operations": [""]},
    ],
)
def test_unsupported_or_malformed_completion_contracts_reject_at_admission(
    requirements,
):
    with pytest.raises(ValueError, match="completion_contract"):
        CompletionContract(requirements)


def test_plan_named_fields_are_rejected_before_dispatch_with_precise_contract_error():
    calls = []
    registry = OperationRegistry()
    registry.register(Operation("write", lambda args, ident: calls.append(1)))
    with pytest.raises(
        ValueError, match=r"Plan.output_contract.fields: named fields are unsupported"
    ):
        run(
            "call('write')\nreturn {'value': 1}",
            registry,
            output_contract=OutputContract("dict", {"value": "int"}),
        )
    assert not calls


@pytest.mark.parametrize(
    "script",
    ["return call('required')", "seen = call('required')\ncall('fail')\nreturn seen"],
)
def test_completion_counts_successful_calls_including_failed_plan_prefixes(script):
    registry = OperationRegistry()
    registry.register(Operation("required", lambda args, ident: 1))

    def fail(args, ident):
        raise ValueError("failed suffix")

    registry.register(Operation("fail", fail))

    class Model:
        def decide(self, context):
            if not context["execution_records"]:
                return ExecuteProgram(Plan(script))
            assert "required" in context["completed_operations"]
            assert "fail" not in context["completed_operations"]
            return FinishGoal({})

    agent = TulgaAgent(Model(), registry)
    root = agent.submit(
        "Complete nested work",
        completion_contract={"required_operations": ["required"]},
    )
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"


def test_failed_call_and_unrelated_root_do_not_satisfy_completion():
    registry = OperationRegistry()
    registry.register(Operation("required", lambda args, ident: 1))

    class Model:
        def decide(self, context):
            return FinishGoal({})

    agent = TulgaAgent(Model(), registry)
    other = agent.execute("Unrelated", "return call('required')")
    agent.advance()
    root = agent.submit(
        "Still unmet",
        budget=2,
        completion_contract={"required_operations": ["required"]},
    )
    agent.advance()
    assert agent.inspect(other)["status"] == "completed"
    assert agent.inspect(root)["status"] == "failed"


@pytest.mark.parametrize("hide_real", [False, True])
def test_completion_enforcement_uses_execution_facts_not_context_claims(hide_real):
    registry = OperationRegistry()
    registry.register(Operation("required", lambda args, ident: 1))

    class Constructor(DefaultContextConstructor):
        def build(self, frame, information, event):
            context = super().build(frame, information, event)
            context["completed_operations"] = [] if hide_real else ["required"]
            context["execution_records"] = (
                [] if hide_real else [{"operation": "required", "status": "succeeded"}]
            )
            return context

    class Model:
        calls = 0

        def decide(self, context):
            self.calls += 1
            if hide_real and self.calls == 1:
                return ExecuteProgram(Plan("return call('required')"))
            return FinishGoal({})

    agent = TulgaAgent(Model(), registry, context_constructor=Constructor())
    root = agent.submit(
        "Enforce actual condition",
        budget=3,
        completion_contract={"required_operations": ["required"]},
    )
    agent.advance()
    assert agent.inspect(root)["status"] == ("completed" if hide_real else "failed")


@pytest.mark.parametrize("fail_assignment,expected", [(True, 1), (False, 2)])
def test_carry_commits_successful_assignments_without_iteration_rollback(
    fail_assignment, expected
):
    registry = OperationRegistry()

    def value(args, ident):
        if fail_assignment and args["item"] == 2:
            raise ValueError("failed assignment")
        return args["item"]

    registry.register(Operation("value", value, {"item": "int"}))

    def fail(args, ident):
        raise ValueError("later operation")

    registry.register(Operation("fail", fail))
    runtime, frame = run(
        "carry = 0\nfor item in [1, 2]:\n    carry = call('value', item=item)\n    if item == 2:\n        call('fail')\nreturn carry",
        registry,
        recovery_bindings=("carry",),
    )
    assert frame.status.value == "failed"
    assert runtime._child_failed(frame).partial_outputs.to_dict() == {"carry": expected}


def test_loop_selected_values_retain_source_identity_index_and_coverage():
    registry = OperationRegistry()
    registry.register(
        Operation(
            "source",
            lambda args, ident: [{"id": 1}, {"id": 2}],
            output_metadata=lambda *args: {
                "coverage": [{"path": [], "status": "partial", "scope": "query:rows"}]
            },
        )
    )
    registry.register(
        Operation("consume", lambda args, ident: args["row"]["id"], {"row": "dict"})
    )
    runtime, frame = run(
        "rows = call('source')\nfor row in rows:\n    seen = call('consume', row=row)\nreturn seen",
        registry,
    )
    source, *consumers = runtime.children(frame.id)
    assert frame.status.value == "completed"
    for index, child in enumerate(consumers):
        entry = runtime.data_store.entries[child.input_refs["row"]]
        assert entry["provenance"]["sources"] == (
            {"value_id": source.output_refs["result"], "path": (index,)},
        )
        assert entry["coverage"][0]["status"] == "partial"


@pytest.mark.parametrize(
    "expression,value",
    [("False and rows[missing]", False), ("True or rows[1 / 0]", True)],
)
def test_metadata_inspection_cannot_evaluate_a_skipped_boolean_branch(
    expression, value
):
    _, frame = run("return " + expression, inputs={"rows": [1]})
    assert frame.status.value == "completed" and frame.outputs["result"] is value


def test_native_plan_schema_does_not_advertise_unsupported_frame_field_contracts():
    from types import SimpleNamespace
    from jsonschema import Draft202012Validator
    from tulga.adapters.appworld.backend import AppWorldBackend

    backend = AppWorldBackend(
        SimpleNamespace(
            task=SimpleNamespace(api_docs=SimpleNamespace(function_calling=lambda: []))
        )
    )
    schema = Draft202012Validator(backend.native_parameters("execute_plan"))
    good = {"script": 'return {"rows": [1], "label": "x"}'}
    assert schema.is_valid(good)
    bad = {**good, "output_contract": {"fields": {"rows": "list"}}}
    assert not schema.is_valid(bad)


@pytest.mark.parametrize(
    "operations",
    [
        [{"op": "pluck", "path": ["id"]}],
        [{"op": "unique", "path": ["id"]}],
        [{"op": "filter", "path": ["id"], "comparison": "gt", "value": 1}],
        [{"op": "sort", "path": ["id"], "order": "descending"}],
        [{"op": "take", "count": 1}],
        [{"op": "select", "fields": ["id"]}],
        [{"op": "count"}],
        [{"op": "union", "other": 0, "path": ["id"]}],
        [{"op": "intersection", "other": 0, "path": ["id"]}],
        [{"op": "difference", "other": 0, "path": ["id"]}],
        [
            {"op": "filter", "path": ["id"], "comparison": "gt", "value": 1},
            {"op": "count"},
        ],
    ],
)
def test_reviewed_collection_rules_preserve_partial_and_relevant_other_source_coverage(
    operations,
):
    from types import SimpleNamespace
    from tulga.adapters.appworld.backend import AppWorldBackend
    from tulga.core import registry_from_backend

    backend = AppWorldBackend(
        SimpleNamespace(
            task=SimpleNamespace(api_docs=SimpleNamespace(function_calling=lambda: []))
        )
    )
    registry = registry_from_backend(backend)
    registry.register(
        Operation(
            "rows",
            lambda args, ident: [{"id": 1}, {"id": 2}],
            output_metadata=lambda *args: {
                "coverage": [{"path": [], "status": "partial", "scope": "query:left"}]
            },
        )
    )
    registry.register(
        Operation(
            "other",
            lambda args, ident: [{"id": 2}, {"id": 3}],
            output_metadata=lambda *args: {
                "coverage": [{"path": [], "status": "unknown", "scope": "query:right"}]
            },
        )
    )
    runtime, frame = run(
        "left = call('rows')\nright = call('other')\nreturn call('transform_collection', data=left, others=[right], operations=operations)",
        registry,
        inputs={"operations": operations},
    )
    assert frame.status.value == "completed"
    entry = runtime.data_store.entries[frame.output_refs["result"]]
    coverage = entry["coverage"]
    assert any(
        item["status"] == "partial" and item["scope"] == "query:left"
        for item in coverage
    )
    if operations[0]["op"] in {"union", "intersection", "difference"}:
        assert any(
            item["status"] == "unknown" and item["scope"] == "query:right"
            for item in coverage
        )
    assert not any(item["status"] == "complete" for item in coverage)


@pytest.mark.parametrize(
    "outputs,valid",
    [
        ({"answer": 7, "items": ["a"]}, True),
        ({"answer": "wrong", "items": ["a"]}, False),
        ({"answer": 7}, False),
    ],
)
def test_goal_named_fields_remain_supported_and_type_checked(outputs, valid):
    class Model:
        def decide(self, context):
            return FinishGoal(outputs)

    agent = TulgaAgent(Model(), OperationRegistry())
    root = agent._controller.submit(
        Goal(
            "Named result",
            output_contract=OutputContract(
                fields={"answer": "int", "items": "list[str]"}
            ),
        )
    )
    agent.advance(max_steps=1)
    assert agent.inspect(root)["status"] == ("completed" if valid else "ready")
    if not valid:
        assert agent._controller.frames[root].execution_state.preparation_error
        assert not agent.outputs(root)
    if valid:
        assert agent.outputs(root) == outputs


def test_invalid_typed_result_remains_failed_receipt_without_successful_binding():
    registry = OperationRegistry()
    registry.register(
        Operation("bad", lambda args, ident: "wrong type", output_type="int")
    )
    runtime, frame = run("return call('bad')", registry)
    (child,) = runtime.children(frame.id)
    assert child.status.value == frame.status.value == "failed"
    assert (
        not child.output_refs
        and not child.partial_output_refs
        and not frame.partial_output_refs
    )
    event = next(
        event
        for event in runtime.execution_trace
        if event["frame_id"] == child.id and event["kind"] == "failed"
    )
    receipt = event["partial_outputs"]["__operation_receipt"]
    assert runtime.data_store.value(receipt) == "wrong type"
    assert child.error.code == "operation_execution_failed"


def test_failed_required_call_does_not_satisfy_subtree_completion():
    registry = OperationRegistry()

    def fail(args, ident):
        raise ValueError("required operation failed")

    registry.register(Operation("required", fail))

    class Model:
        def decide(self, context):
            if not context["execution_records"]:
                return ExecuteProgram(Plan("return call('required')"))
            return FinishGoal({})

    agent = TulgaAgent(Model(), registry)
    root = agent.submit(
        "Unmet condition",
        budget=3,
        completion_contract={"required_operations": ["required"]},
    )
    agent.advance()
    assert agent.inspect(root)["status"] == "failed"
    assert agent.inspect(root)["error"].code == "decision_budget_exhausted"
    assert any(
        "completion requirements not met" in e.get("decision", {}).get("error", "")
        for e in agent._controller.execution_trace
    )


def test_mandatory_native_catalog_over_limit_fails_without_provider_request():
    class Model:
        calls = 0

        def complete_tools(self, prompt, tools):
            self.calls += 1
            raise AssertionError("oversized catalog must not reach provider")

    registry = OperationRegistry()
    registry.register(
        Operation(
            "read", lambda args, ident: 1, description="mandatory contract " * 2000
        )
    )
    model = Model()
    agent = TulgaAgent(
        model,
        registry,
        reactive_interface="native",
        inference_limits={"reactive": 10000},
    )
    root = agent.submit("Read")
    agent.advance()
    assert (
        model.calls == 0
        and agent.inspect(root)["error"].code == "context_limit_exceeded"
    )
    assert registry.operations["read"].description == "mandatory contract " * 2000
