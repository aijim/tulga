from __future__ import annotations
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import Any, TypeAlias, Generic, TypeVar
from .values import *
from .frames import *


@dataclass(frozen=True)
class ChildCompleted:
    child_id: str
    outputs: FrozenMap = field(default_factory=FrozenMap)
    output_types: FrozenMap = field(default_factory=FrozenMap)
    output_refs: FrozenMap = field(default_factory=FrozenMap)
    output_metadata: FrozenMap = field(default_factory=FrozenMap)
    effects: tuple[FrozenMap, ...] = ()

    def __post_init__(self) -> None:
        if not self.child_id:
            raise ValueError("child_id is required")
        if not isinstance(self.outputs, FrozenMap):
            object.__setattr__(self, "outputs", FrozenMap(self.outputs))
        if not isinstance(self.output_types, FrozenMap):
            object.__setattr__(self, "output_types", FrozenMap(self.output_types))
        if not isinstance(self.output_refs, FrozenMap):
            object.__setattr__(self, "output_refs", FrozenMap(self.output_refs))
        if not isinstance(self.output_metadata, FrozenMap):
            object.__setattr__(self, "output_metadata", FrozenMap(self.output_metadata))
        object.__setattr__(
            self, "effects", tuple(FrozenMap(item) for item in self.effects)
        )


@dataclass(frozen=True)
class ChildFailed:
    child_id: str
    error: ExecutionError
    partial_outputs: FrozenMap = field(default_factory=FrozenMap)
    partial_output_refs: FrozenMap = field(default_factory=FrozenMap)
    partial_metadata: FrozenMap = field(default_factory=FrozenMap)
    failure_evidence: FrozenMap = field(default_factory=FrozenMap)


@dataclass(frozen=True)
class ExternalResult:
    execution_id: str
    result: Any = None
    error: ExecutionError | None = None


@dataclass(frozen=True)
class ExternalEvent:
    event_id: str
    event_type: str
    payload: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not self.event_id or not self.event_type:
            raise ValueError("event_id and event_type are required")
        if not isinstance(self.payload, FrozenMap):
            object.__setattr__(self, "payload", FrozenMap(self.payload))


ResumeEvent: TypeAlias = ChildCompleted | ChildFailed | ExternalResult | ExternalEvent

__all__ = [
    "ChildCompleted",
    "ChildFailed",
    "ExternalResult",
    "ExternalEvent",
    "ResumeEvent",
]
