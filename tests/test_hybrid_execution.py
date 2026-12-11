"""Stage-A host-trusted execution only; no paid model or external environment."""

import ast
from dataclasses import replace
import json

import pytest

from tulga.adapters.python import TrustedPythonProcess
from tulga.core import (
    Call,
    Complete,
    Controller,
    Goal,
    Operation,
    OperationExecutor,
    OperationRegistry,
    Plan,
    ScriptInterpreter,
)
from tulga.contracts.frames import CallState, FrameStatus
from tulga.contracts.transitions import Fail, Transition
from tulga.contracts.values import thaw
from tulga.core.executor.execution_partition import (
    BUILTINS,
    dependencies,
    region_at,
    validate_python,
)
from tulga.core.executor.native_python import NativePythonExecutor


@pytest.fixture(scope="module")
def available_sandbox():
    from tulga.adapters.python import SandboxedPythonProcess

    response = SandboxedPythonProcess()("probe = 1", {}, ("probe",))
    return response


@pytest.fixture(params=["trusted", "filtered"], autouse=True)
def computation_transport(request, monkeypatch):
    """Run the same lifecycle/transfer regressions through both transports."""
    if request.param == "filtered":
        from tulga.adapters.python import SandboxedPythonProcess

        response = request.getfixturevalue("available_sandbox")
        if response.get("code") == "native_isolation_unavailable":
            pytest.skip("kernel sandbox unavailable; fail-closed tests run separately")
        assert response.get("outputs") == {"probe": 1}, response
        import sys

        monkeypatch.setattr(
            sys.modules[__name__],
            "backend",
            lambda **limits: NativePythonExecutor(SandboxedPythonProcess(**limits)),
        )


def backend(**limits):
    return NativePythonExecutor(TrustedPythonProcess(**limits), trusted_offline=True)


def controller(native=None):
    registry = OperationRegistry()
    calls = []

    def read(args, ident):
        calls.append((ident, args))
        return args["value"]

    registry.register(Operation("read", read, {"value": "json"}, "json"))
    registry.register(Operation("bad", lambda args, ident: 1 / 0, {}, "json"))

    class GoalMechanism:
        def advance(self, frame, state, event, information):
            return Transition(
                CallState(), Complete({"result": frame.program.inputs["song"]})
            )

    mechanisms = {
        Plan: ScriptInterpreter(native_python=native or backend()),
        Call: OperationExecutor(registry),
        Goal: GoalMechanism(),
    }
    return Controller(mechanisms), mechanisms, calls


def run(source, inputs=None, native=None):
    c, _, _ = controller(native)
    root = c.submit(Plan(source, inputs or {}), frame_id="root")
    c.run(100)
    assert c.frames[root].status == FrameStatus.COMPLETED, c.frames[root].error
    return thaw(c.frames[root].outputs["result"]), c


@pytest.mark.parametrize(
    ("source", "inputs", "outputs", "expected"),
    [
        (
            "value = sum(prices)\npositive = value > 0",
            {"prices": [1, 2, 3]},
            {"value": "int", "positive": "bool"},
            {"value": 6, "positive": True},
        ),
        (
            'value = f"{name.strip().upper()}:{len(name)}"',
            {"name": " Alice "},
            {"value": "str"},
            {"value": "ALICE:7"},
        ),
        (
            "value = [x * x for x in xs if x > 1]",
            {"xs": [1, 2, 3]},
            {"value": "list[int]"},
            {"value": [4, 9]},
        ),
        (
            "value = {x: len(x) for x in xs}",
            {"xs": ["ab", "c"]},
            {"value": "dict"},
            {"value": {"ab": 2, "c": 1}},
        ),
        (
            'value = sorted(xs, key=lambda x: x["name"])',
            {"xs": [{"name": "b"}, {"name": "a"}]},
            {"value": "list"},
            {"value": [{"name": "a"}, {"name": "b"}]},
        ),
        (
            "value = 0\nfor item in range(5):\n    value += item",
            {},
            {"value": "int"},
            {"value": 10},
        ),
        (
            "xs.sort()\nvalue = xs[0]",
            {"xs": [3, 1, 2]},
            {"xs": "list", "value": "int"},
            {"xs": [1, 2, 3], "value": 1},
        ),
        ("value = round(abs(-3.14159), 2)", {}, {"value": "number"}, {"value": 3.14}),
    ],
)
def test_native_computation(source, inputs, outputs, expected):
    result = backend().execute(source, inputs, outputs)
    assert isinstance(result, Complete), result
    assert thaw(result.outputs) == expected


def test_disabled_by_default_and_explicit_host_opt_in():
    with pytest.raises(ValueError, match="trusted_offline"):
        NativePythonExecutor(TrustedPythonProcess())
    with pytest.raises(ValueError):
        ScriptInterpreter().validate("x = len(xs)\nreturn x")
    # Same restricted interpreter remains the default, with no worker imports.
    assert ScriptInterpreter().native_python is None


def test_scoped_publication_types_provenance_and_conservative_coverage():
    value, c = run(
        'selected = [x for x in songs if x["year"] == 2020]\ncount = len(selected)\nreturn count',
        {"songs": [{"id": 1, "year": 2019}, {"id": 2, "year": 2020}]},
    )
    assert value == 1
    frame = c.frames["root"]
    assert "x" not in frame.bindings
    stored = c.data_store.entries[frame.bindings["count"]]
    assert stored["type"] == "int"
    assert stored["coverage"][0]["status"] == "unknown"
    computation = stored["provenance"]["computation"]
    assert computation["inputs"]["songs"] == frame.bindings["songs"]
    assert computation["usage"]["wall_seconds"] >= 0
    assert len(computation["source_sha256"]) == 64
    assert any(
        e.get("decision", {}).get("kind") == "native_committed"
        for e in c.execution_trace
    )


def test_mutable_inputs_are_detached_and_rebinding_creates_new_value():
    c, _, _ = controller()
    c.submit(Plan("items.append(3)\nreturn items", {"items": [1, 2]}), frame_id="root")
    original = c.frames["root"].bindings["items"]
    c.run(20)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.COMPLETED, frame.error
    assert thaw(c.data_store.value(original)) == [1, 2]
    assert frame.bindings["items"] != original
    assert thaw(frame.outputs["result"]) == [1, 2, 3]


@pytest.mark.parametrize(
    "source",
    [
        "first = 1\nsecond = 1 / 0\nreturn first",
        "first = 1\nsecond = range(5)\nreturn first",
        "first = 1\nsecond = 1e309\nreturn first",
        "items.append(9)\nsecond = 1 / 0\nreturn items",
    ],
)
def test_region_failures_publish_no_partial_outputs(source):
    c, _, _ = controller()
    c.submit(
        Plan(source, {"items": [1]}, recovery_bindings=("first", "items")),
        frame_id="root",
    )
    before = dict(c.frames["root"].bindings)
    c.run(20)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert dict(frame.bindings) == before
    assert frame.error.code.startswith("native_")
    assert "first" not in frame.partial_output_refs
    assert thaw(c.data_store.value(before["items"])) == [1]
    frozen = c.snapshot()
    c.run(10)
    assert c.snapshot() == frozen


def test_validated_all_outputs_before_any_information_publication():
    result = backend().execute('a = 1\nb = "wrong"', {}, {"a": "int", "b": "bool"})
    assert isinstance(result, Fail)
    assert result.error.code == "native_validation_error"


def test_input_identity_change_rejected_before_worker_runs():
    c, _, _ = controller()
    c.submit(Plan("count = len(items)\nreturn count", {"items": [1]}), frame_id="root")
    c.step()  # prepared boundary
    frame = c.frames["root"]
    new_identity = c.data_store.add([1, 2], {"test": "changed input"})
    c.frames["root"] = replace(frame, bindings={"items": new_identity})
    c.step()
    assert c.frames["root"].error.code == "native_input_version_changed"
    assert "count" not in c.frames["root"].bindings


def test_restore_prepared_and_committed_boundaries_without_duplicate_commit():
    c, mechanisms, _ = controller()
    c.submit(
        Plan("count = len(items)\nreturn count", {"items": [1, 2]}), frame_id="root"
    )
    c.step()
    before = json.loads(json.dumps(c.snapshot()))
    assert before["frames"]["root"]["execution_state"]["control_stack"][0][
        "native_region"
    ]
    restored = Controller.from_snapshot(before, mechanisms)
    restored.step()
    after = restored.snapshot()
    identity = restored.frames["root"].bindings["count"]
    restored = Controller.from_snapshot(json.loads(json.dumps(after)), mechanisms)
    restored.run(20)
    assert restored.frames["root"].outputs["result"] == 2
    assert restored.frames["root"].bindings["count"] == identity
    # Replaying a pre-commit snapshot reevaluates only pure computation.
    interrupted = Controller.from_snapshot(before, mechanisms)
    interrupted.run(20)
    assert interrupted.frames["root"].outputs["result"] == 2


def test_restore_pending_native_region_without_backend_fails_explicitly():
    c, _, _ = controller()
    c.submit(Plan("n = len(items)\nreturn n", {"items": []}), frame_id="root")
    c.step()
    restored = Controller.from_snapshot(c.snapshot(), {Plan: ScriptInterpreter()})
    restored.run(10)
    assert restored.frames["root"].status == FrameStatus.FAILED
    assert (
        "requires the same trusted-offline backend"
        in restored.frames["root"].error.message
    )


def test_mixed_calls_goals_loops_and_early_return_share_hierarchy():
    source = """
songs = call("read", value=records)
selected = [song for song in songs if song["year"] == 2020]
selected.sort(key=lambda song: song["name"])
for song in selected:
    suitable = goal("Inspect song", inputs={"song": song}, output_type="dict")
    if len(suitable["name"]) > 0:
        result = call("read", value=suitable)
        return result
return None
"""
    c, _, calls = controller()
    c.submit(
        Plan(
            source,
            {
                "records": [
                    {"name": "z", "year": 2019},
                    {"name": "b", "year": 2020},
                    {"name": "a", "year": 2020},
                ]
            },
        ),
        frame_id="root",
    )
    c.run(100)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.COMPLETED, frame.error
    assert frame.outputs["result"]["name"] == "a"
    children = c.children("root")
    assert len(children) == 3  # read, Goal, read; early return skips the rest
    assert len(calls) == 2
    assert len({identity for identity, _ in calls}) == 2


def test_nested_plan_uses_registered_plan_mechanism():
    value, c = run(
        'result = plan("n = len(xs)\\nreturn n", inputs={"xs": xs}, output_type="int")\nreturn result',
        {"xs": [1, 2]},
    )
    assert value == 2
    assert len(c.children("root")) == 1


def test_completed_computation_survives_child_failure_as_declared_recovery_only():
    c, _, _ = controller()
    c.submit(
        Plan(
            'n = len(xs)\nbad = call("bad")\nreturn n',
            {"xs": [1]},
            recovery_bindings=("n",),
        ),
        frame_id="root",
    )
    c.run(30)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert c.data_store.value(frame.bindings["n"]) == 1
    assert "bad" not in frame.bindings
    assert "n" in frame.partial_output_refs
    assert frame.error.execution_ref is not None


@pytest.mark.parametrize(
    "source",
    [
        "import os\nx = 1",
        'x = open("/etc/passwd")',
        'x = __import__("socket")',
        'x = eval("1")',
        'x = getattr(value, "sort")()',
        "x = value.__class__",
        "x = (lambda: 1)()",
        "x = fn()",
        'x = call("external")',
        'x = goal("external")',
        'x = plan("return 1")',
        "alias = call",
        "x = globals()",
        "len = 7",
    ],
)
def test_unavailable_capabilities_rejected_by_admission(source):
    result = backend().execute(source, {}, {"x": "json"})
    assert isinstance(result, Fail)
    assert result.error.code == "native_validation_error"


@pytest.mark.parametrize(
    "source",
    [
        "alias = call\nreturn alias",
        'x = [call("read") for item in items]\nreturn x',
        "return items.append(1)",
        "if items.sort():\n    return 1\nreturn 0",
    ],
)
def test_hybrid_rejects_indirect_managed_invocations_and_hidden_mutations(source):
    with pytest.raises(ValueError):
        ScriptInterpreter(native_python=backend()).validate(source)


def test_process_time_memory_input_and_output_limits():
    timeout = backend(timeout=0.08).execute(
        "x = sum(range(1000000000))", {}, {"x": "int"}
    )
    assert isinstance(timeout, Fail)
    assert timeout.error.code == "native_timeout"
    memory = backend(memory_bytes=64 * 1024 * 1024).execute(
        "x = [0] * 100000000", {}, {"x": "list"}
    )
    assert isinstance(memory, Fail)
    assert memory.error.code == "native_memory_limit"
    output = backend(max_output_bytes=512).execute('x = "a" * 10000', {}, {"x": "str"})
    assert isinstance(output, Fail)
    assert output.error.code == "native_output_limit"
    incoming = backend(max_input_bytes=512).execute(
        "x = len(items)", {"items": "a" * 1000}, {"x": "int"}
    )
    assert isinstance(incoming, Fail)
    assert incoming.error.code == "native_input_limit"


def test_timeout_does_not_commit_earlier_region_assignments():
    c, _, _ = controller(backend(timeout=0.08))
    c.submit(
        Plan("done = 1\nvalue = sum(range(1000000000))\nreturn done"), frame_id="root"
    )
    c.run(10)
    assert c.frames["root"].error.code == "native_timeout"
    assert not c.frames["root"].bindings


def test_metadata_does_not_execute_skipped_native_expression():
    value, _ = run("return False and len(missing)")
    assert value is False


def test_partition_does_not_export_comprehension_or_lambda_locals():
    region = region_at(
        [
            'selected = [s for s in songs if s["year"] == 2020]',
            'selected.sort(key=lambda s: s["name"])',
            "return selected",
        ],
        0,
    )
    assert region.inputs == ("songs",)
    assert region.outputs == ("selected",)
    assert region.length == 2


def test_conditional_missing_read_keeps_python_short_circuit():
    value, _ = run("x = False and len(missing)\nreturn x")
    assert value is False
    value, _ = run("return 7 if True else len(missing)")
    assert value == 7
    c, _, _ = controller()
    c.submit(Plan("x = len(missing)\nreturn x"), frame_id="root")
    c.run(10)
    assert c.frames["root"].error.code == "native_python_error"
    assert not c.frames["root"].bindings


def test_absent_input_becoming_present_invalidates_prepared_region():
    c, _, _ = controller()
    c.submit(Plan("x = False and len(missing)\nreturn x"), frame_id="root")
    c.step()
    identity = c.data_store.add([], {"test": "new binding"})
    c.frames["root"] = replace(c.frames["root"], bindings={"missing": identity})
    c.step()
    assert c.frames["root"].error.code == "native_input_version_changed"


def test_native_expressions_record_source_dependencies_and_resource_usage():
    value, c = run(
        "if len(items) == 2:\n    return sum(items)\nreturn 0", {"items": [1, 2]}
    )
    assert value == 3
    events = [
        event["decision"]
        for event in c.execution_trace
        if event.get("decision", {}).get("kind") == "native_expression_execution"
    ]
    assert events
    computation = events[-1]["computations"][-1]
    assert computation["inputs"]["items"] == c.frames["root"].bindings["items"]
    assert (
        computation["metadata"]["provenance"]["computation"]["usage"]["wall_seconds"]
        >= 0
    )


def test_hybrid_rejects_shadowed_python_or_managed_function_names():
    for source in ["len = 7\nreturn len", "call = 7\nreturn call"]:
        with pytest.raises(ValueError, match="reserved"):
            ScriptInterpreter(native_python=backend()).validate(source)
    c, _, _ = controller()
    c.submit(Plan("return len(xs)", {"xs": [], "len": 7}), frame_id="root")
    c.run(10)
    assert c.frames["root"].error.code == "script_error"
    assert "cannot shadow" in c.frames["root"].error.message


def test_pure_loop_keeps_managed_cursor_with_native_body_expressions():
    value, c = run(
        "total = 0\nfor item in items:\n    total = total + len(item)\nreturn total",
        {"items": ["a", "bc"]},
    )
    assert value == 3
    assert c.frames["root"].bindings["item"]


def test_native_input_scope_does_not_discover_parent_values():
    c, _, _ = controller()
    c.submit(
        Plan(
            'value = plan("n = len(secret)\\nreturn n")\nreturn value',
            {"secret": [1, 2]},
        ),
        frame_id="root",
    )
    c.run(30)
    assert c.frames["root"].status == FrameStatus.FAILED
    child = c.children("root")[0]
    assert "secret" not in child.bindings
    assert child.error.code == "native_python_error"


def test_native_backend_cannot_receive_non_json_persistent_objects():
    result = backend().execute(
        "value = len(data)", {"data": iter([1])}, {"value": "int"}
    )
    assert isinstance(result, Fail)
    assert result.error.code == "native_validation_error"


def test_unbounded_while_and_dynamic_import_are_not_admitted():
    for source in ["while True:\n    pass", 'x = __import__("os").getenv("HOME")']:
        result = backend().execute(source, {}, {"x": "json"})
        assert isinstance(result, Fail)
        assert result.error.code == "native_validation_error"


@pytest.mark.parametrize(
    "source", ["x = (1, 2)", 'x = {1: "value"}', "x = range(3)", "x = 1e309"]
)
def test_worker_rejects_lossy_json_coercion_before_transfer(source):
    result = backend().execute(source, {}, {"x": "json"})
    assert isinstance(result, Fail)
    assert "JSON" in result.error.message or "finite" in result.error.message


def test_facade_restoration_uses_injected_existing_plan_mechanism(tmp_path):
    from tulga import TulgaAgent
    from tulga.contracts import ExecuteProgram, FinishGoal

    class RecordedModel:
        def decide(self, context):
            return (
                FinishGoal({"result": 3})
                if context["execution_records"]
                else ExecuteProgram(
                    Plan("n = len(items)\nreturn n", {"items": [1, 2, 3]})
                )
            )

    registry = OperationRegistry()
    interpreter = ScriptInterpreter(native_python=backend())
    agent = TulgaAgent(RecordedModel(), registry, plan_executor=interpreter)
    root = agent.submit("Count", task_id="root")
    agent.advance(max_steps=2)
    snapshot = tmp_path / "agent.json"
    agent.save(snapshot)
    restored = TulgaAgent.resume(
        snapshot, RecordedModel(), registry, plan_executor=interpreter
    )
    restored.advance(max_steps=30)
    assert restored.outputs(root) == {"result": 3}


def test_same_local_names_in_independent_frames_never_share_worker_state():
    c, _, _ = controller()
    c.submit(Plan("count = len(items)\nreturn count", {"items": [1]}), frame_id="first")
    c.submit(
        Plan("count = len(items)\nreturn count", {"items": [1, 2, 3]}),
        frame_id="second",
    )
    c.run(40)
    assert c.frames["first"].outputs["result"] == 1
    assert c.frames["second"].outputs["result"] == 3
    assert c.frames["first"].bindings["count"] != c.frames["second"].bindings["count"]


def test_native_region_preserves_successful_managed_prefix_on_failure():
    c, _, calls = controller()
    c.submit(
        Plan(
            'prior = call("read", value=5)\ncomputed = len(xs)\nbad = 1 / 0\nreturn computed',
            {"xs": [1]},
            recovery_bindings=("prior", "computed"),
        ),
        frame_id="root",
    )
    c.run(40)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert c.data_store.value(frame.bindings["prior"]) == 5
    assert "computed" not in frame.bindings
    assert set(frame.partial_output_refs) == {"prior"}
    assert len(calls) == 1
