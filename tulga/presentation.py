"""Bounded, JSON-compatible views of a live Python namespace."""

import inspect
import json
from itertools import islice
from math import isfinite
from types import (
    BuiltinFunctionType,
    FunctionType,
    MappingProxyType,
    MethodType,
    UnionType,
)
from typing import get_args, get_origin

from .configuration import GoalFailed
from .model import ACTION_INSTRUCTIONS

INTERNAL_NAMES = frozenset({"__name__", "__builtins__"})
_MAX_VARIABLES = 48
_MAX_HISTORY = 8


def _type_name(cls):
    return type.__dict__["__name__"].__get__(cls)


def _text(text, limit):
    return text if len(text) <= limit else text[:limit] + "…"


def _annotation(value, depth=0):
    if value is inspect.Signature.empty:
        return ""
    if type(value) is str:
        return _text(value, 180)
    if value is None or value is type(None):
        return "None"
    if issubclass(type(value), type):
        return _text(_type_name(value), 180)
    if depth < 3 and (origin := get_origin(value)) is not None:
        if origin is UnionType:
            return _text(
                " | ".join(_annotation(arg, depth + 1) for arg in get_args(value)), 180
            )
        name = _annotation(origin, depth + 1)
        arguments = ", ".join(_annotation(arg, depth + 1) for arg in get_args(value))
        return _text(f"{name}[{arguments}]", 180)
    return _type_name(type(value))


def _signature(signature):
    # Formatting an ordinary Signature can call arbitrary repr() on defaults.
    class Display(str):
        def __repr__(self):
            return self

    parameters = []
    for parameter in signature.parameters.values():
        default = parameter.default
        if default is not inspect.Parameter.empty:
            if type(default) is str:
                default = _text(default, 32)
            elif not any(
                type(default) is kind for kind in (type(None), bool, float)
            ) and not (type(default) is int and default.bit_length() <= 128):
                default = Display("<" + _type_name(type(default)) + ">")
        annotation = parameter.annotation
        if annotation is not inspect.Parameter.empty:
            annotation = Display(_annotation(annotation))
        parameters.append(parameter.replace(default=default, annotation=annotation))
    annotation = signature.return_annotation
    if annotation is not inspect.Signature.empty:
        annotation = Display(_annotation(annotation))
    return str(signature.replace(parameters=parameters, return_annotation=annotation))


def _callable_view(value):
    target = value
    native_callables = (FunctionType, BuiltinFunctionType, MethodType)
    callable_object = not any(type(value) is kind for kind in native_callables)
    if callable_object:
        target = inspect.getattr_static(type(value), "__call__", None)
        if not any(type(target) is kind for kind in native_callables):
            return {"type": _type_name(type(value)), "callable": True}
    if type(target) is MethodType:
        target = target.__func__
    result = {"type": _type_name(type(value)), "callable": True}
    try:
        signature = inspect.signature(target, follow_wrapped=False, eval_str=False)
    except (TypeError, ValueError):
        pass
    else:
        if callable_object or type(value) is MethodType:
            signature = signature.replace(
                parameters=list(signature.parameters.values())[1:]
            )
        result["signature"] = _text(_signature(signature), 300)
    doc = target.__doc__
    if type(doc) is str:
        result["description"] = _text(inspect.cleandoc(doc[:1000]), 320)
    return result


def _summary(value, depth=0):
    kind = type(value)
    if value is None or kind is bool or (kind is int and value.bit_length() <= 128):
        return value
    if kind is float and isfinite(value):
        return value
    if kind is str:
        if len(value) <= 160:
            return value
        return {
            "type": "str",
            "length": len(value),
            "preview": _text(value, 160),
            "truncated": True,
        }
    if any(kind is builtin for builtin in (list, tuple, dict, set, frozenset, bytes)):
        result = {"type": _type_name(kind), "length": len(value)}
        if depth >= 2 or any(kind is builtin for builtin in (set, frozenset, bytes)):
            result["omitted"] = len(value)
        elif kind is dict:
            result["preview"] = [
                {"key": _summary(key, depth + 1), "value": _summary(item, depth + 1)}
                for key, item in islice(value.items(), 4)
            ]
            result["omitted"] = max(0, len(value) - 4)
        else:
            result["preview"] = [_summary(item, depth + 1) for item in islice(value, 4)]
            result["omitted"] = max(0, len(value) - 4)
        return result
    if callable(value):
        return _callable_view(value)
    return {"type": _type_name(kind)}


def _encoded_size(value):
    return len(
        json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    )


def build_context(*, function, namespace, history, settings):
    """Default optional context fields for a Goal. All previews are bounded samples."""
    names = (
        name
        for name in reversed(namespace)
        if type(name) is str and name not in INTERNAL_NAMES
    )
    visible = dict.fromkeys(
        (
            *settings["inputs"],
            *settings["exposed_names"],
            *islice(names, _MAX_VARIABLES),
        )
    )
    variables = {}
    for name in visible:
        if name not in namespace:
            continue
        value = namespace[name]
        summary = (
            settings["summarize"](value) if settings["summarize"] is not None else None
        )
        variables[name] = _summary(value) if summary is None else summary
    return {
        "variables": variables,
        "history": [dict(event) for event in history[-_MAX_HISTORY:]],
    }


def model_context(
    function,
    signature,
    objective,
    namespace,
    history,
    settings,
    inputs,
    remaining,
    exposed_names,
):
    invocation_remaining, shared_remaining = remaining
    serial = {
        "objective": objective,
        "signature": _signature(signature),
        "return_annotation": _annotation(signature.return_annotation),
        "instructions": settings.instructions,
        "action_protocol": ACTION_INSTRUCTIONS,
        "limits": {
            "invocation_remaining": invocation_remaining,
            "shared_remaining": shared_remaining,
        },
        "inputs": list(inputs),
        "omitted": {"variables": 0, "history": 0, "fields": 0, "summaries": 0},
    }
    available = sum(type(key) is str and key not in INTERNAL_NAMES for key in namespace)
    if _encoded_size(serial) > settings.max_context_bytes:
        raise GoalFailed(
            "context limit cannot fit the objective, signature and instructions"
        )
    options = MappingProxyType(
        {
            "inputs": inputs,
            "exposed_names": exposed_names,
            "summarize": settings.summarize,
            "max_context_bytes": settings.max_context_bytes,
            "instructions": settings.instructions,
            "invocation_remaining": invocation_remaining,
            "shared_remaining": shared_remaining,
        }
    )
    builder = settings.context_builder or build_context
    additions = builder(
        function=function,
        namespace=MappingProxyType(namespace),
        history=tuple(MappingProxyType(event) for event in history),
        settings=options,
    )
    if type(additions) is not dict or any(type(key) is not str for key in additions):
        raise TypeError("context_builder must return a dict with string keys")
    summaries = additions.get("variables", {})
    events = additions.get("history", [])
    if type(summaries) is not dict or any(type(key) is not str for key in summaries):
        raise TypeError("context variables must be a dict with string keys")
    if type(events) not in (list, tuple):
        raise TypeError("context history must be a list or tuple")

    # Reserve the latest observation and prefer names over larger value previews.
    omitted = serial["omitted"]
    omitted.update(variables=available, history=len(history))
    if _encoded_size(serial) > settings.max_context_bytes:
        raise GoalFailed(
            "context limit cannot fit the objective, signature and instructions"
        )
    cap = settings.max_context_bytes

    def fits():
        try:
            return _encoded_size(serial) <= cap
        except (TypeError, ValueError, RecursionError) as error:
            raise TypeError(
                "context builders and summarizers must return JSON-compatible data"
            ) from error

    for field, empty in (("variables", {}), ("history", [])):
        serial[field] = empty
        if not fits():
            del serial[field]
    if events and "history" in serial:
        serial["history"].append(events[-1])
        if not fits():
            serial["history"].pop()
        else:
            omitted["history"] = max(0, omitted["history"] - 1)
    if "variables" in serial:
        pending = {}
        for name, value in summaries.items():
            serial["variables"][name] = {"summary_omitted": True}
            if not fits():
                del serial["variables"][name]
            else:
                pending[name] = value
        omitted["variables"] = max(0, available - len(pending))
        omitted["summaries"] = len(pending)
        for name, value in pending.items():
            serial["variables"][name] = value
            if not fits():
                serial["variables"][name] = {"summary_omitted": True}
            else:
                omitted["summaries"] -= 1
    if "history" in serial and serial["history"]:
        for event in reversed(events[:-1]):
            serial["history"].insert(0, event)
            if not fits():
                serial["history"].pop(0)
                break
            omitted["history"] = max(0, omitted["history"] - 1)
    for name, value in additions.items():
        if name in serial or name in ("variables", "history"):
            continue
        serial[name] = value
        if not fits():
            del serial[name]
            omitted["fields"] += 1
    if not fits():
        # Omission counts themselves can grow a few bytes as fields are dropped.
        for field in ("variables", "history"):
            serial.pop(field, None)
        omitted.update(variables=available, history=len(history), summaries=0)
        if not fits():
            raise GoalFailed("context limit cannot fit the required fields")
    return serial
