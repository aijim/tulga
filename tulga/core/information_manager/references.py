from dataclasses import dataclass, field
import json, re
from tulga.contracts import FrozenMap, thaw

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

REFERENCE_PATTERN = r'^\$(?:[A-Za-z_][A-Za-z0-9_]*|\["(?:[^"\\]|\\.)*"\])(?:\.[A-Za-z_][A-Za-z0-9_]*|\[(?:0|[1-9][0-9]*|"(?:[^"\\]|\\.)*")\])*$'


def reference_schema(schema):
    """A data argument may be concrete or an authorized reference before grounding."""
    if not schema:
        return schema
    return {
        "anyOf": [
            schema,
            {
                "type": "string",
                "pattern": REFERENCE_PATTERN,
                "description": "A whole-value local binding reference, resolved before concrete type validation.",
            },
        ]
    }


def argument_location(location, key):
    """Describe argument structure without echoing arbitrary selector strings."""
    if type(key) is int:
        return f"{location}[{key}]"
    if isinstance(key, str) and len(key) <= 64:
        if _NAME.fullmatch(key):
            return f"{location}.{key}"
        if key in {"$concat", "$replace"}:
            return f"{location}[{json.dumps(key)}]"
    return location + "[field]"


def parse_reference(value):
    """Parse a whole-value binding expression, leaving ordinary strings alone."""
    if (
        not isinstance(value, str)
        or not value.startswith("$")
        or value.startswith("$$")
    ):
        return None
    decoder = json.JSONDecoder()

    def bracket(index):
        try:
            key, end = decoder.raw_decode(value, index + 1)
        except ValueError as exc:
            raise ValueError("invalid binding path") from exc
        if (
            end >= len(value)
            or value[end] != "]"
            or not (isinstance(key, str) or type(key) is int and key >= 0)
        ):
            raise ValueError("invalid binding path")
        return key, end + 1

    if value.startswith("$["):
        name, index = bracket(1)
        if not isinstance(name, str):
            raise ValueError("binding name must be a string")
    elif match := _NAME.match(value, 1):
        name, index = match[0], match.end()
    else:
        return None
    # Prose beginning with a dollar-prefixed word is still a literal.
    if index < len(value) and value[index].isspace():
        return None
    path = []
    while index < len(value):
        if value[index] == "[":
            key, index = bracket(index)
        elif value[index] == "." and (match := _NAME.match(value, index + 1)):
            key, index = match[0], match.end()
        else:
            raise ValueError("invalid binding path")
        path.append(key)
    return name, path


def reference_expression(name, path=()):
    if (
        not isinstance(name, str)
        or not isinstance(path, (list, tuple))
        or any(
            not (isinstance(key, str) or type(key) is int and key >= 0) for key in path
        )
    ):
        raise ValueError("invalid binding reference")
    root = name if _NAME.fullmatch(name) else f"[{json.dumps(name)}]"
    return (
        "$"
        + root
        + "".join(
            (
                f".{key}"
                if isinstance(key, str) and _NAME.fullmatch(key)
                else f"[{json.dumps(key)}]"
            )
            for key in path
        )
    )


__all__ = [
    "REFERENCE_PATTERN",
    "reference_schema",
    "argument_location",
    "parse_reference",
    "reference_expression",
]
