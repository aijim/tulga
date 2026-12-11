from __future__ import annotations
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import Any, TypeAlias, Generic, TypeVar


class FrozenMap(Mapping[str, Any]):
    """Small JSON-shaped immutable mapping used by immutable contracts."""

    __slots__ = ("_items", "_data", "_hash")

    def __init__(self, value: Mapping[str, Any] | None = None):
        value = {} if value is None else value
        if not isinstance(value, Mapping):
            raise TypeError("expected a mapping")
        items = tuple((key, freeze(item)) for key, item in value.items())
        if any(not isinstance(key, str) for key, _ in items):
            raise TypeError("contract mapping keys must be strings")
        self._items = items
        self._data = dict(items)
        self._hash = hash(items)

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __repr__(self) -> str:
        return f"FrozenMap({dict(self._items)!r})"

    def __hash__(self) -> int:
        return self._hash

    def to_dict(self) -> dict[str, Any]:
        return {key: thaw(value) for key, value in self._items}


def freeze(value: Any) -> Any:
    """Recursively freeze the JSON-like values used in Program contracts."""

    if isinstance(value, FrozenMap):
        return value
    if isinstance(value, Mapping):
        return FrozenMap(value)
    if isinstance(value, list):
        return tuple(freeze(item) for item in value)
    if isinstance(value, tuple):
        return tuple(freeze(item) for item in value)
    if isinstance(value, set):
        return frozenset(freeze(item) for item in value)
    return value


def thaw(value: Any) -> Any:
    """Return a detached ordinary-Python representation for serialization."""

    if isinstance(value, FrozenMap):
        return value.to_dict()
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    if isinstance(value, frozenset):
        return [thaw(item) for item in value]
    return value


def as_dict(value: Any) -> Any:
    """Serialize contract instances into JSON-shaped data."""

    if isinstance(value, Enum):
        return value.value
    if isinstance(value, FrozenMap):
        return value.to_dict()
    if isinstance(value, (tuple, list, frozenset)):
        return [as_dict(item) for item in value]
    if is_dataclass(value):
        return {item.name: as_dict(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, Mapping):
        return {key: as_dict(item) for key, item in value.items()}
    return value


__all__ = ["FrozenMap", "freeze", "thaw", "as_dict"]
