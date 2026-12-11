from __future__ import annotations
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import Any, TypeAlias, Generic, TypeVar
from .values import *
from .programs import *
from .frames import *


@dataclass(frozen=True)
class InformationUpdate:
    kind: str
    data: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not self.kind:
            raise ValueError("information update kind is required")
        if not isinstance(self.data, FrozenMap):
            object.__setattr__(self, "data", FrozenMap(self.data))


@dataclass(frozen=True)
class Spawn:
    program: Program
    inputs: FrozenMap = field(default_factory=FrozenMap)
    input_refs: FrozenMap = field(default_factory=FrozenMap)
    input_metadata: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not isinstance(self.inputs, FrozenMap):
            object.__setattr__(self, "inputs", FrozenMap(self.inputs))
        if not isinstance(self.input_refs, FrozenMap):
            object.__setattr__(self, "input_refs", FrozenMap(self.input_refs))
        if not isinstance(self.input_metadata, FrozenMap):
            object.__setattr__(self, "input_metadata", FrozenMap(self.input_metadata))


@dataclass(frozen=True)
class Complete:
    outputs: FrozenMap = field(default_factory=FrozenMap)
    output_types: FrozenMap = field(default_factory=FrozenMap)
    effects: tuple[FrozenMap, ...] = ()
    output_metadata: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not isinstance(self.outputs, FrozenMap):
            object.__setattr__(self, "outputs", FrozenMap(self.outputs))
        if not isinstance(self.output_types, FrozenMap):
            object.__setattr__(self, "output_types", FrozenMap(self.output_types))
        object.__setattr__(
            self, "effects", tuple(FrozenMap(item) for item in self.effects)
        )
        if not isinstance(self.output_metadata, FrozenMap):
            object.__setattr__(self, "output_metadata", FrozenMap(self.output_metadata))


@dataclass(frozen=True)
class Wait:
    condition: WaitCondition


@dataclass(frozen=True)
class Fail:
    error: ExecutionError
    partial_outputs: FrozenMap = field(default_factory=FrozenMap)
    execution_ref: str | None = None
    recovery_bindings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.partial_outputs, FrozenMap):
            object.__setattr__(self, "partial_outputs", FrozenMap(self.partial_outputs))


@dataclass(frozen=True)
class Continue:
    pass


Outcome: TypeAlias = Spawn | Complete | Wait | Fail | Continue


@dataclass(frozen=True)
class Transition:
    next_state: ExecutionState
    outcome: Outcome
    updates: tuple[InformationUpdate, ...] = ()
    decision: FrozenMap | None = None


__all__ = [
    "InformationUpdate",
    "Spawn",
    "Complete",
    "Wait",
    "Fail",
    "Continue",
    "Outcome",
    "Transition",
]
