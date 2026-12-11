"""Cross-boundary regressions for the 2026-12-11 static review; no inference."""

import ast
import pytest
from tulga.adapters.python import SandboxedPythonProcess, TrustedPythonProcess
from tulga.core import Controller, Plan, ScriptInterpreter
from tulga.contracts.frames import FrameStatus
from tulga.contracts.values import thaw
from tulga.core.executor.execution_partition import region_at, validate_python
from tulga.core.executor.native_python import NativePythonExecutor


@pytest.fixture(params=["trusted", "filtered"])
def native(request):
    if request.param == "trusted":
        return NativePythonExecutor(TrustedPythonProcess(), trusted_offline=True)
    transport = SandboxedPythonProcess()
    response = transport("probe = 1", {}, ("probe",))
    if response.get("code") == "native_isolation_unavailable":
        pytest.skip("filtered worker unavailable; never fall back to trusted execution")
    assert response.get("outputs") == {"probe": 1}, response
    return NativePythonExecutor(transport)


def run(source, native, inputs=None, **limits):
    interpreter = ScriptInterpreter(native_python=native, **limits)
    interpreter.validate(source)
    c = Controller({Plan: interpreter})
    c.submit(Plan(source, inputs or {}), frame_id="root")
    c.run(100)
    assert c.frames["root"].status == FrameStatus.COMPLETED, c.frames["root"].error
    return c, thaw(c.frames["root"].outputs["result"])


@pytest.mark.parametrize(
    "source,expected",
    [
        ("x = 1\npair = (2, 3)\nx += 1\nreturn x", 2),
        ("x = 1\nx += 1\nreturn x", 2),
        ("xs = [1]\npair = (2, 3)\nxs += [2]\nreturn xs", [1, 2]),
        ("xs = [1]\nother = xs\npair = (2, 3)\nxs += [2]\nreturn other", [1]),
    ],
)
def test_admitted_augassign_has_execution_path(source, expected, native):
    _, actual = run(source, native)
    assert actual == expected


def test_augassign_does_not_expand_managed_only_admission():
    with pytest.raises(ValueError, match="AugAssign"):
        ScriptInterpreter().validate("x = 1\nx += 1\nreturn x")


@pytest.mark.parametrize(
    "expression",
    [
        "items.append(3)",
        "len(items.append(3))",
        "items.sort()",
        "items.reverse()",
        "sorted(items, key=lambda x: items.append(x))",
    ],
)
def test_mutation_in_assignment_rejected_before_any_execution(expression, native):
    source = 'receipt = call("unregistered")\nresult = ' + expression + "\nreturn items"
    with pytest.raises(ValueError, match="mutating methods must be standalone"):
        ScriptInterpreter(native_python=native).validate(source)
    with pytest.raises(ValueError, match="mutating methods must be standalone"):
        validate_python("result = " + expression)


def test_region_ast_budget_is_enforced_on_combined_source(native):
    statements = [f"x{index} = {index}" for index in range(150)]
    source = "\n".join(statements) + "\nreturn x149"
    with pytest.raises(ValueError, match="AST size"):
        ScriptInterpreter(native_python=native).validate(source)
    offset = 0
    regions = []
    while offset < len(statements):
        region = region_at(statements, offset)
        assert region is not None
        validate_python(region.source)
        assert len(list(ast.walk(ast.parse(region.source)))) <= 500
        regions.append(region)
        offset += region.length
    assert len(regions) == 2
    c, result = run(source, native, max_ast_nodes=1000)
    assert result == 149
    assert (
        sum(
            event.get("decision", {}).get("kind") == "native_committed"
            for event in c.execution_trace
        )
        == 2
    )


@pytest.mark.parametrize(
    "source",
    [
        "return sum(items)",
        "total = sum(items)\nreturn total",
        "pair = (2, 3)\ntotal = sum(items)\nreturn total",
    ],
)
def test_region_and_expression_outputs_keep_computation_provenance(source, native):
    c, value = run(source, native, {"items": [1, 2, 3]})
    assert value == 6
    frame = c.frames["root"]
    entry = c.data_store.entries[frame.output_refs["result"]]
    computation = entry["provenance"]["computation"]
    assert computation["backend"] == (
        native.isolation_profile or "trusted-offline-cpython"
    )
    assert len(computation["source_sha256"]) == 64
    assert computation["inputs"]["items"] == frame.input_refs["items"]
    assert computation["usage"]["wall_seconds"] >= 0
    assert all(claim["status"] == "unknown" for claim in entry["coverage"])


def test_multiple_executed_expressions_and_skipped_branches(native):
    c, value = run(
        "return [json_encode(sum(items)), json_encode(len(items))]",
        native,
        {"items": [1, 2, 3]},
    )
    assert value == ["6", "3"]
    frame = c.frames["root"]
    entry = c.data_store.entries[frame.output_refs["result"]]
    facts = entry["provenance"]["computations"]
    assert len(facts) == 2
    assert len({fact["source_sha256"] for fact in facts}) == 2
    c, value = run("return False and len(missing)", native)
    assert value is False
    entry = c.data_store.entries[c.frames["root"].output_refs["result"]]
    assert "computation" not in entry["provenance"]
    assert "computations" not in entry["provenance"]


@pytest.mark.parametrize(
    "source,expected",
    [
        ("a = [1]\nb = a\na.append(3)\nreturn [a, b]", [[1, 3], [1]]),
        ("a = [1]\nb = [a]\na.append(3)\nreturn b", [[1]]),
        (
            'a = [1]\nb = a\nc = {"nested": [a, b]}\na.append(2)\nb.append(3)\na.append(4)\nreturn [a, b, c]',
            [[1, 2, 4], [1, 3], {"nested": [[1], [1]]}],
        ),
        ("a = [1]\nb = [a]\na += [2]\nreturn [a, b]", [[1, 2], [[1]]]),
        ("a = [1, 2]\nb = [a]\na *= 2\nreturn [a, b]", [[1, 2, 1, 2], [[1, 2]]]),
        (
            'a = [2, 1, 3]\nb = {"original": a}\na.reverse()\na.sort(reverse=True)\nreturn [a, b]',
            [[3, 2, 1], {"original": [2, 1, 3]}],
        ),
        (
            'outer = {"values": [1]}\ninner = outer["values"]\ninner.append(2)\nreturn [inner, outer]',
            [[1, 2], {"values": [1]}],
        ),
    ],
)
def test_copy_on_write_is_independent_of_region_boundaries(source, expected, native):
    statements = source.splitlines()
    for variant in (
        source,
        "\npass\n".join(statements),
        "unused_tuple = (0, 1)\n" + source,
    ):
        _, result = run(variant, native)
        assert result == expected


@pytest.mark.parametrize(
    "method",
    ["append(1, 2)", "append(value=1)", "reverse(1)", "sort(1)", "sort(unknown=True)"],
)
def test_mutation_normalization_does_not_loosen_method_contracts(method, native):
    with pytest.raises(ValueError, match="argument structure"):
        ScriptInterpreter(native_python=native).validate(
            "items = []\nitems." + method + "\nreturn items"
        )


def test_normalized_ast_also_fits_worker_budget(native):
    statements = ["xs.append(1)"] * 60
    offset = 0
    regions = []
    while offset < len(statements):
        region = region_at(statements, offset)
        assert region is not None
        from tulga.core.executor.execution_partition import prepare_python

        assert len(list(ast.walk(prepare_python(region.source)))) <= 500
        offset += region.length
        regions.append(region)
    assert len(regions) > 1


@pytest.mark.parametrize(
    "source",
    [
        "return [0] * 4",
        'return {"outer": [0] * 4}',
        'return [{"a": 1, "b": 2, "c": 3, "d": 4}]',
    ],
)
@pytest.mark.parametrize("hybrid", [False, True])
def test_recursive_publication_constraints_are_backend_independent(
    source, hybrid, native
):
    interpreter = ScriptInterpreter(
        max_collection=3, native_python=native if hybrid else None
    )
    c = Controller({Plan: interpreter})
    c.submit(Plan(source), frame_id="root")
    c.run(30)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert frame.error.code == "collection_limit_exceeded"
    assert not frame.output_refs


def test_native_temporary_may_exceed_publication_limit(native):
    from tulga.contracts.transitions import Complete

    result = native.execute(
        "temporary = list(range(2000))\ntotal = sum(temporary)",
        {},
        {"total": "int"},
        max_collection=3,
    )
    assert isinstance(result, Complete), result
    assert result.outputs["total"] == 1999000
    for source in (
        "return sum(list(range(2000)))",
        "total = sum(list(range(2000)))\nreturn total",
    ):
        _, value = run(source, native, max_collection=3)
        assert value == 1999000


def test_oversized_native_outputs_reject_atomically_and_preserve_recovery(native):
    c = Controller({Plan: ScriptInterpreter(max_collection=3, native_python=native)})
    c.submit(
        Plan(
            "safe = 7\noversized = list(range(4))\nreturn safe",
            {"safe": 9},
            recovery_bindings=("safe",),
        ),
        frame_id="root",
    )
    before = dict(c.frames["root"].bindings)
    c.run(30)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert frame.error.code == "collection_limit_exceeded"
    assert dict(frame.bindings) == before
    assert frame.partial_output_refs["safe"] == before["safe"]
    assert not frame.output_refs


def test_failed_managed_assignment_keeps_last_successful_recovery_value():
    c = Controller({Plan: ScriptInterpreter(max_collection=3)})
    c.submit(
        Plan("saved = 7\nsaved = [0] * 4\nreturn saved", recovery_bindings=("saved",)),
        frame_id="root",
    )
    c.run(30)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert frame.error.code == "collection_limit_exceeded"
    assert c.data_store.value(frame.partial_output_refs["saved"]) == 7


@pytest.mark.parametrize("boundary", [1, 2])
def test_copy_on_write_restore_preserves_old_values_and_provenance(boundary, native):
    interpreter = ScriptInterpreter(native_python=native)
    c = Controller({Plan: interpreter})
    c.submit(Plan("b = [a]\na.append(3)\nreturn [a, b]", {"a": [1]}), frame_id="root")
    original = c.frames["root"].input_refs["a"]
    for _ in range(boundary):
        c.step()
    restored = Controller.from_snapshot(c.snapshot(), {Plan: interpreter})
    restored.run(30)
    frame = restored.frames["root"]
    assert frame.status == FrameStatus.COMPLETED
    assert thaw(frame.outputs["result"]) == [[1, 3], [[1]]]
    assert thaw(restored.data_store.value(original)) == [1]
    assert frame.bindings["a"] != original
    computation = restored.data_store.entries[frame.bindings["a"]]["provenance"][
        "computation"
    ]
    assert computation["binding_semantics"] == "copy_on_write"
    assert computation["inputs"]["a"] == original
    assert (
        sum(
            event.get("decision", {}).get("kind") == "native_committed"
            for event in restored.execution_trace
        )
        == 1
    )


def test_copy_on_write_survives_failed_child_as_declared_recovery(native):
    from tulga.core import Call, Operation, OperationExecutor, OperationRegistry

    registry = OperationRegistry()
    registry.register(Operation("bad", lambda args, identity: 1 / 0, {}, "json"))
    mechanisms = {
        Plan: ScriptInterpreter(native_python=native),
        Call: OperationExecutor(registry),
    }
    c = Controller(mechanisms)
    c.submit(
        Plan(
            'b = [a]\na.append(3)\nfailed = call("bad")\nreturn a',
            {"a": [1]},
            recovery_bindings=("a", "b"),
        ),
        frame_id="root",
    )
    original = c.frames["root"].input_refs["a"]
    c.run(40)
    restored = Controller.from_snapshot(c.snapshot(), mechanisms)
    frame = restored.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert thaw(restored.data_store.value(frame.partial_output_refs["a"])) == [1, 3]
    assert thaw(restored.data_store.value(frame.partial_output_refs["b"])) == [[1]]
    assert thaw(restored.data_store.value(original)) == [1]
    assert set(frame.partial_output_refs) == {"a", "b"}


@pytest.mark.parametrize(
    "source",
    [
        "a = [1]\nb = [a]\na = a + [2]\nreturn [a, b]",
        "a = [1]\nb = [a]\na = append(a, 2)\nreturn [a, b]",
    ],
)
def test_managed_and_native_value_replacement_agree(source, native):
    outputs = []
    for backend in (None, native):
        c = Controller({Plan: ScriptInterpreter(native_python=backend)})
        root = c.submit(Plan(source))
        c.run(40)
        assert c.frames[root].status == FrameStatus.COMPLETED
        outputs.append(thaw(c.frames[root].outputs["result"]))
    assert outputs == [[[1, 2], [[1]]]] * 2


@pytest.mark.parametrize("receiver", ["abc", {"a": 1}])
def test_copy_on_write_does_not_coerce_nonlist_receivers(receiver, native):
    c = Controller({Plan: ScriptInterpreter(native_python=native)})
    c.submit(
        Plan("items.reverse()\nreturn items", {"items": receiver}), frame_id="root"
    )
    original = c.frames["root"].input_refs["items"]
    c.run(20)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert "list receiver" in frame.error.message
    assert frame.bindings["items"] == original
    assert thaw(c.data_store.value(original)) == receiver


@pytest.mark.parametrize("separator,expected_recovery", [("", 0), ("pass\n", 1)])
def test_failed_region_is_atomic_and_recovery_uses_last_commit(
    separator, expected_recovery, native
):
    c = Controller({Plan: ScriptInterpreter(native_python=native)})
    source = "a = 1\n" + separator + "failure = 1 / 0\nreturn a"
    c.submit(Plan(source, {"a": 0}, recovery_bindings=("a",)), frame_id="root")
    c.run(30)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert not frame.output_refs
    assert "failure" not in frame.bindings
    assert thaw(c.data_store.value(frame.partial_output_refs["a"])) == expected_recovery
    failure = next(
        event for event in reversed(c.execution_trace) if event["kind"] == "failed"
    )
    evidence = c.data_store.value(failure["partial_outputs"]["__failure_evidence"])
    region = evidence["failed_region"]
    assert len(region["source_sha256"]) == 64
    assert region["committed_bindings"]["a"] == frame.partial_output_refs["a"]
    assert "1 / 0" in evidence["remaining_work"]["failed_statement"]
    snapshot = c.snapshot()
    c.run(10)
    assert c.snapshot() == snapshot


def test_native_failure_does_not_undo_completed_external_effect(native):
    from tulga.core import Call, Operation, OperationExecutor, OperationRegistry

    effects = []
    registry = OperationRegistry()

    def effect(args, identity):
        effects.append(identity)
        return "confirmed"

    registry.register(
        Operation(
            "effect",
            effect,
            {},
            "str",
            confirmed_effects=lambda args, result: ({"changed": True},),
        )
    )
    c = Controller(
        {
            Plan: ScriptInterpreter(native_python=native),
            Call: OperationExecutor(registry),
        }
    )
    c.submit(
        Plan(
            'receipt = call("effect")\na = 1\nfailure = 1 / 0\nreturn a',
            {"a": 0},
            recovery_bindings=("receipt", "a"),
        ),
        frame_id="root",
    )
    c.run(40)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert len(effects) == 1
    assert c.data_store.value(frame.partial_output_refs["receipt"]) == "confirmed"
    assert c.data_store.value(frame.partial_output_refs["a"]) == 0
    child = c.children("root")[0]
    assert child.status == FrameStatus.COMPLETED
    assert any(
        event["kind"] == "completed" and event.get("effects")
        for event in c.execution_trace
    )


def test_publication_resource_failure_may_depend_on_region_boundaries(native):
    results = []
    for separator in ("", "pass\n"):
        source = (
            "temporary = list(range(4))\n"
            + separator
            + "total = len(temporary)\ntemporary = []\nreturn total"
        )
        c = Controller(
            {Plan: ScriptInterpreter(native_python=native, max_collection=3)}
        )
        root = c.submit(Plan(source))
        c.run(40)
        frame = c.frames[root]
        results.append(
            (
                frame.status,
                frame.outputs.get("result"),
                frame.error.code if frame.error else None,
            )
        )
    assert results == [
        (FrameStatus.COMPLETED, 4, None),
        (FrameStatus.FAILED, None, "collection_limit_exceeded"),
    ]
