"""Validate the transport-independent model action protocol."""

import json
import keyword

ACTION_INSTRUCTIONS = (
    'Return one JSON action: {"kind":"execute","code":"..."}, '
    '{"kind":"return","name":"variable"}, or {"kind":"fail","reason":"..."}. '
    "Return an existing Python variable. Collection previews are samples. "
    "Failed cells can leave changes. Inspect current state before repeating an effect."
)
_FIELDS = {"execute": "code", "return": "name", "fail": "reason"}
_MAX_ACTION_BYTES = 65_536


class InvalidAction(ValueError):
    pass


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InvalidAction("action contains duplicate fields")
    return result


def parse_action(response):
    if type(response) is str:
        if (
            len(response) > _MAX_ACTION_BYTES
            or len(response.encode("utf-8", "surrogatepass")) > _MAX_ACTION_BYTES
        ):
            raise InvalidAction("action exceeds the size limit")
        try:
            response = json.loads(response, object_pairs_hook=_unique_fields)
        except (ValueError, RecursionError) as error:
            raise InvalidAction(
                "action must be valid JSON with unique fields"
            ) from error
    if (
        type(response) is not dict
        or len(response) != 2
        or any(type(key) is not str for key in response)
    ):
        raise InvalidAction(
            "action requires a kind and exactly one corresponding field"
        )
    kind = response.get("kind")
    field = _FIELDS.get(kind) if type(kind) is str else None
    if field is None or type(response.get(field)) is not str:
        raise InvalidAction(
            "expected execute with code, return with name, or fail with reason"
        )
    value = response[field]
    if (
        len(value) > _MAX_ACTION_BYTES
        or len(value.encode("utf-8", "surrogatepass")) > _MAX_ACTION_BYTES
    ):
        raise InvalidAction("action field exceeds the size limit")
    if not value.strip() or (
        kind == "return" and (not value.isidentifier() or keyword.iskeyword(value))
    ):
        raise InvalidAction(
            f"{field} must be a valid nonempty {'Python name' if kind == 'return' else 'string'}"
        )
    if kind == "execute":
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as error:
            raise InvalidAction("code must be valid Unicode text") from error
        if "\0" in value:
            raise InvalidAction("code cannot contain a null character")
    return kind, value
