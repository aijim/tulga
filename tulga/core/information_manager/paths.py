import json
from copy import deepcopy
from collections.abc import Mapping


def path_error(value, index):
    """Bounded structural feedback, without requested keys or stored values."""
    if isinstance(value, Mapping):
        keys = [
            key
            for key in value
            if isinstance(key, str) and key.isidentifier() and len(key) <= 64
        ]
        detail = "object fields " + json.dumps(keys[:16])
        if len(value) > len(keys[:16]):
            detail += " (other fields omitted)"
        detail += "; select an existing field with a string"
    elif isinstance(value, (list, tuple)):
        detail = f"list length {len(value)}; select a valid integer index"
    else:
        detail = f"cannot select a field or index from {type(value).__name__}"
    return f"field not found at path segment {index}: {detail}"


def get_path(value, path):
    if not isinstance(path, list):
        raise ValueError("path must be an array")
    for index, part in enumerate(path):
        if isinstance(value, dict) and isinstance(part, str) and part in value:
            value = value[part]
        elif isinstance(value, list) and type(part) is int and 0 <= part < len(value):
            value = value[part]
        else:
            raise ValueError(path_error(value, index))
    return deepcopy(value)


class ReferenceError(ValueError):
    pass


def project_path(value, path):
    """Project a value using the same field/index rules as binding references."""
    if not isinstance(path, list):
        raise ReferenceError("path must be a list")
    for part in path:
        if isinstance(value, dict) and isinstance(part, str) and part in value:
            value = value[part]
        elif isinstance(value, list) and type(part) is int and 0 <= part < len(value):
            value = value[part]
        else:
            raise ReferenceError(f"field or index does not exist: {part!r}")
    return deepcopy(value)


__all__ = ["path_error", "get_path", "ReferenceError", "project_path"]
