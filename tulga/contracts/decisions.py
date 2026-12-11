from __future__ import annotations
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import Any, TypeAlias, Generic, TypeVar
from .values import *
from .programs import *


@dataclass(frozen=True)
class ExecuteProgram:
    program: Program
    inputs: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not isinstance(self.inputs, FrozenMap):
            object.__setattr__(self, "inputs", FrozenMap(self.inputs))


@dataclass(frozen=True)
class FinishGoal:
    outputs: FrozenMap

    def __post_init__(self) -> None:
        if not isinstance(self.outputs, FrozenMap):
            object.__setattr__(self, "outputs", FrozenMap(self.outputs))


__all__ = ["ExecuteProgram", "FinishGoal"]
