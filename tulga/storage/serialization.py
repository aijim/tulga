from __future__ import annotations
from dataclasses import replace
from typing import Any
from tulga.contracts import *


def _program_dict(program: Program) -> dict[str, Any]:
    if isinstance(program, Call):
        return {
            "type": "call",
            "operation": program.operation,
            "arguments": as_dict(program.arguments),
        }
    if isinstance(program, Goal):
        return {
            "type": "goal",
            "instruction": program.instruction,
            "inputs": as_dict(program.inputs),
            "output_contract": as_dict(program.output_contract),
            "constraints": list(program.constraints),
            "completion_contract": as_dict(program.completion_contract),
        }
    if isinstance(program, Plan):
        return {
            "type": "plan",
            "script": program.script,
            "inputs": as_dict(program.inputs),
            "output_contract": as_dict(program.output_contract),
            "objective": program.objective,
            "recovery_bindings": list(program.recovery_bindings),
        }
    raise TypeError("unknown Program type")


def _output_contract(data):
    contract = data or {}
    return OutputContract(
        contract.get("output_type", "json"), contract.get("fields", {})
    )


def _program_from_dict(data):
    kind = data.get("type")
    if kind == "call":
        return Call(data["operation"], data.get("arguments", {}))
    if kind == "goal":
        from tulga.contracts.programs import CompletionContract

        requirements = data.get("completion_contract", {})
        while set(requirements) == {"requirements"} and isinstance(
            requirements["requirements"], dict
        ):
            requirements = requirements["requirements"]
        return Goal(
            data["instruction"],
            data.get("inputs", {}),
            _output_contract(data.get("output_contract")),
            tuple(data.get("constraints", ())),
            CompletionContract(requirements),
        )
    if kind == "plan":
        return Plan(
            data["script"],
            data.get("inputs", {}),
            _output_contract(data.get("output_contract")),
            data.get("objective", ""),
            tuple(data.get("recovery_bindings", ())),
        )
    raise ValueError("unknown Program type in snapshot")


def _state_dict(state):
    return {"type": type(state).__name__, **as_dict(state)}


def _state_from_dict(data):
    kind = data.pop("type", None)
    if kind == "CallState":
        return CallState(**data)
    if kind == "GoalState":
        return GoalState(**data)
    if kind == "PlanState":
        return PlanState(**data)
    raise ValueError("unknown execution state in snapshot")


def _frame_dict(frame):
    result = as_dict(frame)
    result["status"] = frame.status.value
    result["execution_state"] = _state_dict(frame.execution_state)
    return result


def _frame_from_dict(data):
    data = dict(data)
    data["status"] = FrameStatus(data["status"])
    state = dict(data["execution_state"])
    data["execution_state"] = _state_from_dict(state)
    if data.get("wait_condition"):
        data["wait_condition"] = WaitCondition(
            data["wait_condition"]["kind"], data["wait_condition"].get("details", {})
        )
    if data.get("error"):
        data["error"] = ExecutionError(**data["error"])
    if data.get("budget"):
        data["budget"] = BudgetState(**data["budget"])
    return Frame(**data)


def _resume_event_dict(event):
    if isinstance(event, (ChildCompleted, ChildFailed)):
        return {"type": type(event).__name__, "child_id": event.child_id}
    result = as_dict(event)
    result["type"] = type(event).__name__
    return result


def _resume_event_from_dict(data):
    from tulga.contracts.events import (
        ChildCompleted,
        ChildFailed,
        ExternalEvent,
        ExternalResult,
    )

    data = dict(data)
    kind = data.pop("type", None)
    if kind == "ChildCompleted":
        return ChildCompleted(**data)
    if kind == "ChildFailed":
        if data.get("error"):
            data["error"] = ExecutionError(**data["error"])
        return ChildFailed(**data)
    if kind == "ExternalResult":
        if data.get("error"):
            data["error"] = ExecutionError(**data["error"])
        return ExternalResult(**data)
    if kind == "ExternalEvent":
        return ExternalEvent(**data)
    raise ValueError("unknown resume event in snapshot")
