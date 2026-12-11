"""Structural and Goal completion admission without execution."""

from __future__ import annotations
from collections.abc import Mapping
from tulga.contracts import *
from tulga.contracts.validation import validate_value


def validate_decision(decision, goal: Goal) -> None:
    if isinstance(decision, ExecuteProgram):
        if not isinstance(decision.program, (Call, Goal, Plan)):
            raise TypeError("ExecuteProgram must contain a valid Program")
        if not isinstance(decision.inputs, Mapping):
            raise TypeError("ExecuteProgram inputs must be a mapping")
        return
    if not isinstance(decision, FinishGoal):
        raise TypeError("unsupported Goal decision")
    if not isinstance(decision.outputs, Mapping):
        raise TypeError("FinishGoal outputs must be a mapping")
    if goal.output_contract.fields:
        if set(decision.outputs) != set(goal.output_contract.fields):
            raise ValueError("Goal outputs must match the declared fields")
        for name, data_type in goal.output_contract.fields.items():
            validate_value(data_type, thaw(decision.outputs[name]))
        return
    output_type = goal.output_contract.output_type.lower()
    if output_type not in {"json", "any"}:
        if set(decision.outputs) != {"result"}:
            raise ValueError("typed Goal output requires a result field")
        validate_value(output_type, thaw(decision.outputs["result"]))


def validate_completion(decision, goal: Goal, frame) -> None:
    if not isinstance(decision, FinishGoal):
        return
    required = goal.completion_contract.requirements.to_dict().get(
        "required_operations", []
    )
    if not isinstance(required, list) or any(
        not isinstance(item, str) for item in required
    ):
        raise ValueError(
            "completion_contract.required_operations must be a list of strings"
        )
    completed = set(getattr(frame, "completed_operations", ()))
    missing = [operation for operation in required if operation not in completed]
    if missing:
        raise ValueError("completion requirements not met: " + ", ".join(missing))
