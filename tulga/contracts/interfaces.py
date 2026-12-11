from __future__ import annotations
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import Any, TypeAlias, Generic, TypeVar
from typing import Protocol


class ContextConstructor(Protocol):
    def build(self, frame, information, resume_event): ...


class LLMInterface(Protocol):
    def decide(self, context): ...


class ResponseGrounding(Protocol):
    def ground(self, response, goal, context): ...


__all__ = ["ContextConstructor", "LLMInterface", "ResponseGrounding"]
