from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class Operation:
    name: str
    function: Callable[[dict[str, Any], str], Any]
    inputs: dict[str, str] = field(default_factory=dict)
    output_type: str = "json"
    description: str = ""
    reply_event_type: str | None = None
    confirms_result: Callable[[Any], bool] | None = None
    confirmed_effects: (
        Callable[[dict[str, Any], Any], tuple[dict[str, Any], ...]] | None
    ) = None
    output_metadata: Callable[[dict[str, Any], Any, dict], dict] | None = None
    mutation_identity: Callable[[dict[str, Any]], dict] | None = None
    verify_mutation: Callable[[dict[str, Any], dict, tuple[dict, ...]], dict] | None = (
        None
    )
    execution_type: str = "unknown"


__all__ = ["Operation"]
