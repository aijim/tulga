from __future__ import annotations
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import Any, TypeAlias, Generic, TypeVar
from .values import *


@dataclass(frozen=True)
class OutputContract:
    """Declared output shape for a Goal or Plan."""

    output_type: str = "json"
    fields: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not isinstance(self.output_type, str) or not self.output_type:
            raise ValueError("output_type must be a nonempty string")
        if not isinstance(self.fields, FrozenMap):
            object.__setattr__(self, "fields", FrozenMap(self.fields))


@dataclass(frozen=True)
class CompletionContract:
    """Conditions that must hold before a Goal may terminate."""

    requirements: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not isinstance(self.requirements, FrozenMap):
            object.__setattr__(self, "requirements", FrozenMap(self.requirements))
        if set(self.requirements) - {"required_operations"}:
            raise ValueError(
                "completion_contract: unsupported condition; supported: required_operations"
            )
        required = self.requirements.to_dict().get("required_operations", [])
        if not isinstance(required, list) or any(
            not isinstance(name, str) or not name.strip() for name in required
        ):
            raise ValueError(
                "completion_contract.required_operations: expected a list of nonempty operation names"
            )


Argument: TypeAlias = Any


@dataclass(frozen=True)
class Call:
    operation: str
    arguments: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not isinstance(self.operation, str) or not self.operation:
            raise ValueError("operation must be a nonempty string")
        if not isinstance(self.arguments, FrozenMap):
            object.__setattr__(self, "arguments", FrozenMap(self.arguments))


@dataclass(frozen=True)
class Goal:
    instruction: str
    inputs: FrozenMap = field(default_factory=FrozenMap)
    output_contract: OutputContract = field(default_factory=OutputContract)
    constraints: tuple[str, ...] = ()
    completion_contract: CompletionContract = field(default_factory=CompletionContract)

    def __post_init__(self) -> None:
        if not isinstance(self.instruction, str) or not self.instruction.strip():
            raise ValueError("instruction must be a nonempty string")
        if not isinstance(self.inputs, FrozenMap):
            object.__setattr__(self, "inputs", FrozenMap(self.inputs))
        if not isinstance(self.output_contract, OutputContract):
            raise TypeError("output_contract must be an OutputContract")
        if any(
            not isinstance(item, str) or not item.strip() for item in self.constraints
        ):
            raise ValueError("Goal constraints must be nonempty strings")
        if not isinstance(self.completion_contract, CompletionContract):
            object.__setattr__(
                self,
                "completion_contract",
                CompletionContract(self.completion_contract),
            )


@dataclass(frozen=True)
class Plan:
    script: str
    inputs: FrozenMap = field(default_factory=FrozenMap)
    output_contract: OutputContract = field(default_factory=OutputContract)
    objective: str = ""
    recovery_bindings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.script, str) or not self.script.strip():
            raise ValueError("script must be a nonempty string")
        if not isinstance(self.inputs, FrozenMap):
            object.__setattr__(self, "inputs", FrozenMap(self.inputs))
        if not isinstance(self.output_contract, OutputContract):
            raise TypeError("output_contract must be an OutputContract")
        if self.output_contract.fields:
            raise ValueError(
                "Plan.output_contract.fields: named fields are unsupported; Plans return one result (which may be an object or collection); use output_type for its type"
            )
        bindings = self.recovery_bindings
        if not isinstance(bindings, (tuple, list)) or any(
            not isinstance(name, str) or not name for name in bindings
        ):
            raise ValueError("recovery bindings must be a sequence of local names")
        object.__setattr__(self, "recovery_bindings", tuple(bindings))


Program: TypeAlias = Call | Goal | Plan

__all__ = [
    "OutputContract",
    "CompletionContract",
    "Argument",
    "Call",
    "Goal",
    "Plan",
    "Program",
]
