"""Minimal, invocation-scoped mapping values shared by neural callers.

These values do not store information or grant access. The current reactive
mapper is the first consumer; semantic operations have not yet been migrated.
"""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class NeuralRequest:
    objective: str
    inputs: dict[str, Any]
    capabilities: tuple[dict[str, Any], ...]
    output_contract: str


@dataclass(frozen=True)
class ExposedReference:
    binding_id: str
    version: int
    data_ref: str | None
    artifact_ref: str | None


@dataclass(frozen=True)
class MappingContext:
    invocation_id: str
    references: tuple[ExposedReference, ...]
    capabilities: tuple[str, ...]
    output_contract: str
