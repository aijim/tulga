"""Bounded, deterministic JSON collection transformations.

No Python supplied by a model is executed. Equality is structural JSON equality;
ordering is stable for ties and mixed or missing sort values are rejected.
"""

import json
import math
from copy import deepcopy

from tulga.core.information_manager.paths import project_path

MAX_ITEMS = 10_000
MAX_BYTES = 5_000_000
MAX_OPERATIONS = 32


def _bounded(value):
    encoded = json.dumps(
        value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    if len(encoded.encode("utf-8")) > MAX_BYTES:
        raise ValueError("collection data exceeds byte limit")
    return value


def _list(value):
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        raise ValueError("bounded list required")
    return value


def _validate_path(path):
    if (
        not isinstance(path, list)
        or len(path) > 32
        or any(not isinstance(x, str) and (type(x) is not int or x < 0) for x in path)
    ):
        raise ValueError("path must contain field names and nonnegative indices")


def _path(value, path):
    _validate_path(path)
    return project_path(value, path)


def _key(item, path):
    value = _path(item, path)
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )


def transform_collection(data, others, operations):
    """Apply a bounded pipeline to JSON values, preserving original types."""
    _list(data)
    _list(others)
    _bounded([data, others, operations])
    if len(others) > 16 or any(
        not isinstance(x, list) or len(x) > MAX_ITEMS for x in others
    ):
        raise ValueError("others must contain at most 16 bounded lists")
    if not isinstance(operations, list) or not 1 <= len(operations) <= MAX_OPERATIONS:
        raise ValueError("one to 32 operations required")
    value = deepcopy(data)
    for index, spec in enumerate(operations):
        if not isinstance(spec, dict) or not isinstance(spec.get("op"), str):
            raise ValueError("operation must be an object with an op")
        op = spec["op"]
        rows = _list(value)
        if op == "pluck":
            if (
                set(spec) - {"op", "path", "flatten"}
                or "path" not in spec
                or type(spec.get("flatten", False)) is not bool
            ):
                raise ValueError("invalid pluck")
            _validate_path(spec["path"])
            extracted = [_path(row, spec["path"]) for row in rows]
            if spec.get("flatten", False):
                if any(not isinstance(x, list) for x in extracted):
                    raise ValueError("flatten requires lists")
                value = [item for group in extracted for item in group]
            else:
                value = extracted
        elif op in ("unique", "union", "intersection", "difference"):
            allowed = {"op", "path"} if op == "unique" else {"op", "path", "other"}
            if op in ("intersection", "difference"):
                allowed.add("other_path")
            if set(spec) - allowed or (op != "unique" and "other" not in spec):
                raise ValueError("invalid set operation")
            path = spec.get("path", [])
            _validate_path(path)
            if op == "unique":
                source = rows
                permitted = None
            else:
                n = spec["other"]
                if type(n) is not int or n < 0 or n >= len(others):
                    raise ValueError(
                        f"operations[{index}].other must be a zero-based index into others, which contains {len(others)} arrays"
                    )
                other = others[n]
                source = rows + other if op == "union" else rows
                other_path = spec.get("other_path", path)
                _validate_path(other_path)
                permitted = (
                    {_key(item, other_path) for item in other}
                    if op != "union"
                    else None
                )
            seen = set()
            value = []
            for item in source:
                key = _key(item, path)
                if key not in seen and (
                    permitted is None or (key in permitted) == (op == "intersection")
                ):
                    seen.add(key)
                    value.append(deepcopy(item))
        elif op == "filter":
            if set(spec) != {"op", "path", "comparison", "value"} or spec[
                "comparison"
            ] not in ("eq", "ne", "lt", "le", "gt", "ge", "in"):
                raise ValueError("invalid filter")
            target = spec["value"]
            comparison = spec["comparison"]
            _validate_path(spec["path"])
            if comparison == "in" and not isinstance(target, list):
                raise ValueError("in requires a list")
            membership = {_key(x, []) for x in target} if comparison == "in" else None

            def matches(row):
                v = _path(row, spec["path"])
                if comparison in ("eq", "ne"):
                    same = _key(v, []) == _key(target, [])
                    return same if comparison == "eq" else not same
                if comparison == "in":
                    return _key(v, []) in membership
                if (
                    isinstance(v, bool)
                    or isinstance(target, bool)
                    or type(v) not in (int, float, str)
                    or type(target) not in (int, float, str)
                    or (isinstance(v, str) != isinstance(target, str))
                ):
                    raise ValueError(
                        "ordered filter requires comparable numbers or strings"
                    )
                return {
                    "lt": lambda: v < target,
                    "le": lambda: v <= target,
                    "gt": lambda: v > target,
                    "ge": lambda: v >= target,
                }[comparison]()

            value = [row for row in rows if matches(row)]
        elif op == "sort":
            if set(spec) != {"op", "path", "order"} or spec["order"] not in (
                "ascending",
                "descending",
            ):
                raise ValueError(
                    f"operations[{index}] sort requires path and order; order must be 'ascending' or 'descending'"
                )
            _validate_path(spec["path"])
            keys = [_path(row, spec["path"]) for row in rows]
            if any(
                isinstance(k, bool)
                or type(k) not in (int, float, str)
                or (isinstance(k, float) and not math.isfinite(k))
                for k in keys
            ):
                raise ValueError("sort keys must be finite numbers or strings")
            if keys and any(
                isinstance(k, str) != isinstance(keys[0], str) for k in keys
            ):
                raise ValueError("mixed sort key types")
            value = [
                row
                for _, row in sorted(
                    zip(keys, rows),
                    key=lambda pair: pair[0],
                    reverse=spec["order"] == "descending",
                )
            ]
        elif op == "take":
            if (
                set(spec) != {"op", "count"}
                or type(spec["count"]) is not int
                or not 0 <= spec["count"] <= MAX_ITEMS
            ):
                raise ValueError("invalid take")
            value = rows[: spec["count"]]
        elif op == "select":
            fields = spec.get("fields")
            if (
                set(spec) != {"op", "fields"}
                or not isinstance(fields, list)
                or not fields
                or len(fields) > 64
                or any(not isinstance(x, str) or not x for x in fields)
                or len(set(fields)) != len(fields)
            ):
                raise ValueError("invalid select")
            value = [{field: _path(row, [field]) for field in fields} for row in rows]
        elif op == "count":
            if set(spec) != {"op"} or index != len(operations) - 1:
                raise ValueError("count must be the final operation")
            value = len(rows)
        else:
            raise ValueError("unknown collection operation")
        if isinstance(value, list):
            _list(value)
        _bounded(value)
    return value
