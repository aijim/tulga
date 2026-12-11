"""Logical publication limits across the existing runtime boundaries."""

import pytest
from tulga import TulgaAgent
from tulga.core import (
    Call,
    Controller,
    Goal,
    Plan,
    Operation,
    OperationExecutor,
    OperationRegistry,
)
from tulga.contracts import Complete, FinishGoal, Transition
from tulga.contracts.frames import CallState, FrameStatus
from tulga.contracts.validation import CollectionLimitError
from tulga.core.information_manager import DataStore
from tulga.contracts.values import thaw


def test_datastore_recursive_limit_rejects_before_allocating_identity():
    store = DataStore(max_collection=3)
    old = store.add({"items": [1, 2, 3]}, {"test": True})
    before = store.snapshot()
    for value in ({"items": [0] * 4}, [{"a": 1, "b": 2, "c": 3, "d": 4}]):
        with pytest.raises(CollectionLimitError, match="max_collection 3"):
            store.add(value, {"test": True})
        assert store.snapshot() == before
    assert thaw(store.value(old)) == {"items": [1, 2, 3]}


def test_input_preflight_is_atomic_before_any_persistent_input():
    c = Controller(max_collection=3)
    before = c.snapshot()
    with pytest.raises(CollectionLimitError, match="input oversized"):
        c.submit(Plan("return 1", {"valid": 1, "oversized": [0] * 4}))
    assert c.snapshot() == before


def test_all_outputs_and_updates_validate_before_any_publication():
    from tulga.contracts import InformationUpdate

    class Mechanism:
        def advance(self, frame, state, event, information):
            return Transition(
                state,
                Complete({"good": 1, "bad": [0] * 4}),
                (InformationUpdate("should_not_commit", {"value": 2}),),
            )

    c = Controller({Plan: Mechanism()}, max_collection=3)
    c.submit(Plan("return 1"), frame_id="root")
    c.run(2)
    frame = c.frames["root"]
    assert frame.status == FrameStatus.FAILED
    assert frame.error.code == "collection_limit_exceeded"
    assert not frame.output_refs and not frame.bindings
    assert all(entry["value"] not in (1, 2) for entry in c.data_store.entries.values())
    assert any(event["kind"] == "publication_rejected" for event in c.execution_trace)
    # Failure evidence remains inspectable and does not become a successful output.
    restored = Controller.from_snapshot(c.snapshot(), {Plan: Mechanism()})
    assert restored.frames["root"].status == FrameStatus.FAILED


def test_standalone_goal_output_cannot_bypass_shared_limit():
    class Model:
        def decide(self, context):
            return FinishGoal({"result": [0] * 1001})

    agent = TulgaAgent(Model(), OperationRegistry())
    task = agent.submit("Return a value", budget=1)
    agent.advance()
    assert agent.inspect(task)["status"] == "failed"
    assert agent.inspect(task)["error"].code == "collection_limit_exceeded"
    assert not agent.outputs(task)


@pytest.mark.parametrize(
    "confirmed,expected_retry",
    [(True, "mutation_already_applied"), (False, "mutation_outcome_unresolved")],
)
def test_oversized_call_receipt_keeps_effect_and_retry_evidence(
    confirmed, expected_retry
):
    calls = []

    def mutate(args, identity):
        calls.append(identity)
        return [0] * 1001

    registry = OperationRegistry()
    registry.register(
        Operation(
            "mutate",
            mutate,
            {},
            "json",
            mutation_identity=lambda args: {"scope": "resource", "key": "change"},
            confirmed_effects=(
                (lambda args, result: ({"changed": True},)) if confirmed else None
            ),
        )
    )
    c = Controller({Call: OperationExecutor(registry)})
    c.submit(Call("mutate", {}), frame_id="first")
    c.run(3)
    assert len(calls) == 1
    assert c.frames["first"].status == FrameStatus.FAILED
    assert c.frames["first"].error.code == "collection_limit_exceeded"
    assert c.frames["first"].error.effect_status == (
        "confirmed" if confirmed else "unknown"
    )
    assert not c.frames["first"].output_refs
    attempts = [
        entry["value"]
        for entry in c.data_store.entries.values()
        if entry["provenance"].get("execution_evidence") == "mutation_attempt"
    ]
    assert len(attempts) == 1
    assert attempts[0]["status"] == ("confirmed" if confirmed else "unknown")
    rejection = next(
        event for event in c.execution_trace if event["kind"] == "publication_rejected"
    )
    assert bool(rejection["effects"]) == confirmed
    restored = Controller.from_snapshot(
        c.snapshot(), {Call: OperationExecutor(registry)}
    )
    restored.submit(Call("mutate", {}), frame_id="second")
    restored.run(3)
    assert len(calls) == 1
    assert restored.frames["second"].error.code == expected_retry


def test_unpublishable_mutation_identity_rejects_before_dispatch():
    calls = []
    registry = OperationRegistry()
    registry.register(
        Operation(
            "mutate",
            lambda args, identity: calls.append(identity),
            {},
            "json",
            mutation_identity=lambda args: {
                "scope": "resource",
                "key": list(range(1001)),
            },
        )
    )
    c = Controller({Call: OperationExecutor(registry)})
    root = c.submit(Call("mutate", {}))
    c.run(2)
    assert calls == []
    assert c.frames[root].error.code == "collection_limit_exceeded"
    assert c.frames[root].error.effect_status == "none"


def test_publication_policy_persists_and_old_bounded_snapshots_still_restore():
    c = Controller(max_collection=3)
    c.submit(Plan("return 1", {"values": [1, 2, 3]}), frame_id="root")
    snapshot = c.snapshot()
    restored = Controller.from_snapshot(snapshot)
    assert restored.data_store.max_collection == 3
    assert restored.snapshot() == snapshot
    ref = snapshot["frames"]["root"]["input_refs"]["values"]
    snapshot["data_store"][ref]["value"] = [1, 2, 3, 4]
    with pytest.raises(CollectionLimitError, match="snapshot value"):
        Controller.from_snapshot(snapshot)
    legacy = c.snapshot()
    del legacy["limits"]["max_collection"]
    assert Controller.from_snapshot(legacy).data_store.max_collection == 1000
