import re

_VALUE_TYPES = {
    "str": str,
    "string": str,
    "int": int,
    "integer": int,
    "float": (int, float),
    "number": (int, float),
    "bool": bool,
    "boolean": bool,
    "dict": dict,
    "object": dict,
    "list": list,
    "entityref": str,
}


def validate_type(data_type):
    """Validate a declared type even when its value is an empty container."""
    if not isinstance(data_type, str):
        raise ValueError("data type must be a string")
    key = data_type.strip().lower()
    match = re.fullmatch(r"list\[(.+)\]", key)
    if match:
        return validate_type(match.group(1))
    if re.fullmatch(r"entityref\[[^\[\]]+\]", key):
        return True
    if key not in {*_VALUE_TYPES, "any", "json"}:
        raise ValueError(
            "unsupported data type: "
            + data_type
            + "; use str, int, number, bool, dict, list, json, entityref, or list[TYPE]"
        )
    return True


def value_schema(data_type, reference=None):
    """Render the same declared type accepted by concrete validation."""
    validate_type(data_type)
    key = data_type.strip().lower()
    if match := re.fullmatch(r"list\[(.+)\]", key):
        schema = {"type": "array", "items": value_schema(match.group(1), reference)}
    elif key in {"any", "json"}:
        schema = {}
    else:
        kind = str if key.startswith("entityref[") else _VALUE_TYPES[key]
        schema = {
            "type": {
                str: "string",
                int: "integer",
                (int, float): "number",
                bool: "boolean",
                dict: "object",
                list: "array",
            }[kind]
        }
    return reference(schema) if reference is not None else schema


def validate_value(data_type, value):
    validate_type(data_type)
    types = _VALUE_TYPES
    key = data_type.strip().lower()
    match = re.fullmatch(r"list\[(.+)\]", key)
    if match:
        if not isinstance(value, list):
            raise TypeError(f"expected {data_type}")
        for item in value:
            validate_value(match.group(1), item)
    elif key.startswith("entityref["):
        if not isinstance(value, str):
            raise TypeError(f"expected {data_type}")
    elif key in types and (
        not isinstance(value, types[key])
        or (key in {"int", "integer", "float", "number"} and isinstance(value, bool))
    ):
        raise TypeError(f"expected {data_type}")
    elif key not in types and key not in {"any", "json"}:
        raise ValueError(f"unsupported data type: {data_type}")
    return True


def validate_selection(selection, candidate_ids):
    if not isinstance(selection, list) or any(
        not isinstance(x, str) for x in selection
    ):
        raise ValueError("selected_binding_ids must be a list of strings")
    if len(selection) != len(set(selection)) or not set(selection) <= set(
        candidate_ids
    ):
        raise ValueError("selection contains duplicate or unknown IDs")
    return selection


class OperationPreparationError(ValueError):
    """An expected decision/preparation rejection; no proposed operation ran."""


def validate_arguments(inputs, arguments):
    """Validate concrete capability arguments before admission or execution."""
    # Invalid declared types are host configuration errors, not bad model data.
    for kind in inputs.values():
        validate_type(kind)
    for name in inputs:
        if name not in arguments:
            raise OperationPreparationError(
                f"arguments.{name}: required field is missing"
            )
    for name in arguments:
        if name not in inputs:
            raise OperationPreparationError(f"arguments.{name}: unexpected field")
    for name, kind in inputs.items():
        try:
            validate_value(kind, arguments[name])
        except TypeError as exc:
            raise OperationPreparationError(f"arguments.{name}: {exc}") from exc


class InferenceLimitError(ValueError):
    """A request was rejected before it reached the provider."""


__all__ = [
    "validate_type",
    "value_schema",
    "validate_value",
    "validate_selection",
    "OperationPreparationError",
    "InferenceLimitError",
]


DEFAULT_MAX_COLLECTION = 1000


class CollectionLimitError(ValueError):
    """A logical value cannot cross the configured publication boundary."""


def validate_collection(
    value, max_collection=DEFAULT_MAX_COLLECTION, *, location="value"
):
    """Bound each nested stored collection, independently of compute resources."""
    from collections.abc import Mapping

    if type(max_collection) is not int or max_collection < 1:
        raise ValueError("max_collection must be a positive integer")
    active = set()

    def check(part, path):
        if not isinstance(part, (Mapping, list, tuple)):
            return
        if len(part) > max_collection:
            raise CollectionLimitError(
                f"{path}: collection length {len(part)} exceeds max_collection {max_collection}"
            )
        if id(part) in active:
            raise CollectionLimitError(f"{path}: cyclic values cannot be published")
        active.add(id(part))
        children = part.items() if isinstance(part, Mapping) else enumerate(part)
        for key, child in children:
            check(child, f"{path}[{key!r}]")
        active.remove(id(part))

    check(value, location)
