"""Context-only rejection evidence; no provider calls or execution changes."""

from copy import deepcopy
import json
from types import SimpleNamespace

from tulga.contracts import FrozenMap, Goal, GoalState
from tulga.core.context_constructor import DefaultContextConstructor
from tulga.core.information_manager import InformationView


def event(message, frame="root"):
    return {
        "frame_id": frame,
        "kind": "decision",
        "decision": {"kind": "rejected", "error": message},
    }


def test_projection_retains_alternating_errors_counts_and_distinct_references():
    iterator = "execute_plan rejected before execution: script: line 3: non-JSON iterator/view; use list(range(...))"
    left = "execute_plan rejected before execution: inputs.token: binding $left: field not found at path segment 0"
    right = "execute_plan rejected before execution: inputs.token: binding $right: field not found at path segment 0"
    trace = [
        event(iterator),
        event(left),
        event(iterator),
        event(right),
        event(left),
        {"frame_id": "root", "kind": "decision", "decision": {"kind": "invoke"}},
        event("sibling secret", frame="sibling"),
    ]
    before = deepcopy(trace)
    frame = SimpleNamespace(
        id="root",
        program=Goal("work"),
        inputs=FrozenMap(),
        execution_state=GoalState(),
        execution_records=(),
        budget=None,
    )
    constructor = DefaultContextConstructor().with_execution_history(
        lambda: {"execution_trace": trace}
    )
    context = constructor.build(frame, InformationView(), None)
    feedback = context["preparation_feedback"]
    records = {row["message"]: row for row in feedback["records"]}
    assert set(records) == {iterator, left, right}
    assert (
        records[iterator]["occurrence_count"] == records[left]["occurrence_count"] == 2
    )
    assert (records[left]["first_seen"], records[left]["last_seen"]) == (2, 5)
    assert records[left]["argument_path"] == "inputs.token"
    assert "resolved" not in records[left]
    assert context["constraints"] == []
    assert trace == before


def test_projection_is_bounded_and_long_distinct_evidence_is_not_merged():
    common = "x" * 2000
    trace = [event(common + str(i)) for i in range(100)]
    feedback = DefaultContextConstructor._preparation_feedback(trace, "root")
    assert len(json.dumps(feedback, ensure_ascii=False).encode()) <= 8192
    assert len(feedback["records"]) <= 16
    assert feedback["distinct_total"] == 100
    assert feedback["omitted_distinct"] == 100 - len(feedback["records"])
    assert len({r["message_sha256"] for r in feedback["records"]}) == len(
        feedback["records"]
    )
    assert all(r["message_omitted"] for r in feedback["records"])
    assert all(r["inspect"]["access"] == "host_trace" for r in feedback["records"])
    repeated = DefaultContextConstructor._preparation_feedback(
        [event("same")] * 10000, "root"
    )
    assert len(repeated["records"]) == 1
    assert repeated["records"][0]["occurrence_count"] == 10000


def test_empty_or_other_scope_feedback_adds_no_context_field():
    assert (
        DefaultContextConstructor._preparation_feedback(
            [event("other", "sibling")], "root"
        )
        is None
    )
