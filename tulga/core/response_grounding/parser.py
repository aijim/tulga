"""Explicit single-decision normalization; malformed output is never completion."""

import json
from tulga.contracts.validation import OperationPreparationError


def parse_json(value, location):
    def invalid_constant(constant):
        raise OperationPreparationError(
            f"{location}: non-finite JSON number {constant}"
        )

    try:
        return json.loads(value, parse_constant=invalid_constant)
    except json.JSONDecodeError as exc:
        raise OperationPreparationError(
            f"{location}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc
    except OperationPreparationError:
        raise
    except (ValueError, RecursionError) as exc:
        raise OperationPreparationError(
            f"{location}: JSON value exceeds parser limits"
        ) from exc


def normalize_native_reply(response):
    calls = getattr(response, "tool_calls", None)
    if calls is None:
        calls = []
    if not isinstance(calls, list):
        raise OperationPreparationError("native response.tool_calls: expected an array")
    if len(calls) > 1:
        raise OperationPreparationError(
            "expected at most one native tool call; submit one decision at a time"
        )
    if calls:
        call = calls[0]
        if not isinstance(call, dict):
            raise OperationPreparationError("native tool call: expected an object")
        if "arguments" not in call:
            raise OperationPreparationError(
                "native tool call.arguments: required field"
            )
        arguments = call["arguments"]
        if isinstance(arguments, str):
            arguments = parse_json(arguments, "native tool call.arguments")
        return normalize_response(
            {"kind": "tool", "name": call.get("name"), "arguments": arguments}
        )
    text = getattr(response, "text", None)
    if not isinstance(text, str) or not text.strip():
        raise OperationPreparationError(
            "native response: provide one tool call or nonempty final text"
        )
    # Final text is explicitly permitted by the native interface. This is not a
    # fallback from a failed JSON-decision parse.
    return {"kind": "respond", "text": text}


def normalize_response(response):
    if hasattr(response, "text"):
        response = response.text
    if isinstance(response, str):
        response = parse_json(response, "model response")
    if not isinstance(response, dict):
        raise OperationPreparationError("model response: expected one decision object")
    pending, seen = [response], set()
    while pending:
        part = pending.pop()
        if isinstance(part, (dict, list)) and id(part) not in seen:
            seen.add(id(part))
            if isinstance(part, dict):
                if any(not isinstance(key, str) for key in part):
                    raise OperationPreparationError(
                        "decision objects require string field names"
                    )
                pending.extend(part.values())
            else:
                pending.extend(part)
    try:
        json.dumps(response, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise OperationPreparationError(
            "decision values must be finite JSON data"
        ) from exc
    kind = response.get("kind")
    if kind == "tool":
        allowed = {"kind", "name", "arguments"}
        if not isinstance(response.get("name"), str) or not response["name"].strip():
            raise OperationPreparationError(
                "decision.name: required nonempty capability name"
            )
        if "arguments" not in response or not isinstance(response["arguments"], dict):
            raise OperationPreparationError(
                "decision.arguments: required object (use {} for no arguments)"
            )
    elif kind == "respond":
        allowed = {"kind", "text"}
        if "text" not in response:
            raise OperationPreparationError(
                "decision.text: required final response value"
            )
    else:
        raise OperationPreparationError(
            "decision.kind: expected 'tool' or 'respond'; provide one explicit decision"
        )
    extra = set(response) - allowed
    if extra:
        raise OperationPreparationError(
            "decision: unsupported fields: " + ", ".join(sorted(extra))
        )
    return response
