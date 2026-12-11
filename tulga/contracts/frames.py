from __future__ import annotations
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import Any, TypeAlias, Generic, TypeVar
from .values import *
from .programs import *


class FrameStatus(str, Enum):
    READY = "ready"
    RUNNING = "running"
    WAITING = "waiting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


_LEGAL_TRANSITIONS = {
    FrameStatus.READY: {FrameStatus.RUNNING, FrameStatus.CANCELLED},
    FrameStatus.RUNNING: {
        FrameStatus.READY,
        FrameStatus.WAITING,
        FrameStatus.COMPLETED,
        FrameStatus.FAILED,
        FrameStatus.CANCELLED,
    },
    FrameStatus.WAITING: {FrameStatus.READY, FrameStatus.CANCELLED},
    FrameStatus.COMPLETED: set(),
    FrameStatus.FAILED: set(),
    FrameStatus.CANCELLED: set(),
}


def validate_transition(current: FrameStatus, next_status: FrameStatus) -> None:
    if next_status not in _LEGAL_TRANSITIONS[current]:
        raise ValueError(
            f"illegal frame transition: {current.value} -> {next_status.value}"
        )


@dataclass(frozen=True)
class CallState:
    invocation_id: str | None = None
    attempt: int = 0


@dataclass(frozen=True)
class GoalState:
    decision_count: int = 0
    last_outcome_ref: str | None = None
    preparation_error: str | None = None


@dataclass(frozen=True)
class PlanState:
    program_counter: int = 0
    control_stack: tuple[FrozenMap, ...] = ()
    pending_assignment: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "control_stack",
            tuple(
                item if isinstance(item, FrozenMap) else FrozenMap(item)
                for item in self.control_stack
            ),
        )


ExecutionState: TypeAlias = CallState | GoalState | PlanState


@dataclass(frozen=True)
class BudgetState:
    decisions: int | None = None
    invocations: int | None = None
    frames: int | None = None
    steps: int | None = None

    def __post_init__(self):
        if self.decisions is not None and (
            type(self.decisions) is not int or self.decisions < 0
        ):
            raise ValueError("decision budget must be a nonnegative integer")
        for name in ("invocations", "frames", "steps"):
            if getattr(self, name) is not None:
                raise ValueError(
                    f"per-frame {name} budget is unsupported; configure declared controller/interpreter/application limits"
                )


@dataclass(frozen=True)
class ExecutionError:
    code: str
    message: str
    effect_status: str = "unknown"
    failed_program_ref: str | None = None
    partial_output_refs: tuple[str, ...] = ()
    execution_ref: str | None = None


@dataclass(frozen=True)
class WaitCondition:
    kind: str
    details: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not self.kind:
            raise ValueError("wait condition kind is required")
        if not isinstance(self.details, FrozenMap):
            object.__setattr__(self, "details", FrozenMap(self.details))


@dataclass(frozen=True)
class Frame:
    id: str
    parent_id: str | None
    program_id: str
    status: FrameStatus = FrameStatus.READY
    inputs: FrozenMap = field(default_factory=FrozenMap)
    outputs: FrozenMap = field(default_factory=FrozenMap)
    scope_id: str = ""
    constraints: tuple[Any, ...] = ()
    execution_state: ExecutionState = field(default_factory=CallState)
    wait_condition: WaitCondition | None = None
    budget: BudgetState = field(default_factory=BudgetState)
    error: ExecutionError | None = None
    execution_records: tuple[FrozenMap, ...] = ()
    output_types: FrozenMap = field(default_factory=FrozenMap)
    bindings: FrozenMap = field(default_factory=FrozenMap)
    output_refs: FrozenMap = field(default_factory=FrozenMap)
    input_refs: FrozenMap = field(default_factory=FrozenMap)
    partial_output_refs: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not self.id or not self.program_id:
            raise ValueError("frame id and program_id are required")
        if not self.scope_id:
            object.__setattr__(self, "scope_id", self.id)
        for name in (
            "inputs",
            "outputs",
            "output_types",
            "bindings",
            "output_refs",
            "input_refs",
            "partial_output_refs",
        ):
            value = getattr(self, name)
            if not isinstance(value, FrozenMap):
                object.__setattr__(self, name, FrozenMap(value))
        object.__setattr__(
            self, "constraints", tuple(freeze(x) for x in self.constraints)
        )
        object.__setattr__(
            self,
            "execution_records",
            tuple(
                item if isinstance(item, FrozenMap) else FrozenMap(item)
                for item in self.execution_records
            ),
        )


@dataclass(frozen=True)
class FrameView:
    frame: Frame
    program: Program
    ancestors: tuple[FrozenMap, ...] = ()
    completed_plan_calls: FrozenMap = FrozenMap()
    completed_operations: tuple[str, ...] = ()


T = TypeVar("T")


@dataclass(frozen=True)
class StepResult(Generic[T]):
    frame_id: str | None
    outcome: T | None = None
    status: str = "idle"


__all__ = [
    "FrameStatus",
    "validate_transition",
    "CallState",
    "GoalState",
    "PlanState",
    "ExecutionState",
    "BudgetState",
    "ExecutionError",
    "WaitCondition",
    "Frame",
    "FrameView",
    "StepResult",
]
