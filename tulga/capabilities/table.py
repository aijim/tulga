"""Small declarative table operations; no generated Python or SQL is evaluated."""

import json
import re
from decimal import Decimal, InvalidOperation, localcontext, ROUND_HALF_EVEN

import pandas as pd

MAX_ROWS = 10000
MAX_COLUMNS = 64
MAX_BYTES = 5_000_000
KINDS = {"string", "integer", "decimal", "boolean"}


def _decimal(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"-?\d{1,24}(?:\.\d{1,12})?", value
    ):
        raise ValueError(
            "decimal values must be decimal strings with at most 24 integer and 12 fractional digits"
        )
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("invalid decimal") from exc


def _decode(table, missing):
    if not isinstance(table, dict) or set(table) != {"schema", "rows"}:
        raise ValueError("table requires schema and rows")
    schema, rows = table["schema"], table["rows"]
    if (
        not isinstance(schema, dict)
        or not 1 <= len(schema) <= MAX_COLUMNS
        or any(
            not isinstance(k, str) or not k or len(k) > 128 or v not in KINDS
            for k, v in schema.items()
        )
    ):
        raise ValueError("invalid table schema")
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("table row limit exceeded")
    if missing not in ("reject", "drop"):
        raise ValueError("missing policy must be reject or drop")
    clean, dropped = [], 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != set(schema):
            raise ValueError("each row must exactly match the schema")
        if any(v is None for v in row.values()):
            if missing == "reject":
                raise ValueError("missing value encountered")
            dropped += 1
            continue
        parsed = {}
        for key, kind in schema.items():
            v = row[key]
            if kind == "decimal":
                parsed[key] = _decimal(v)
            elif kind == "integer" and type(v) is int and abs(v) <= 10**24:
                parsed[key] = v
            elif kind == "string" and isinstance(v, str) and len(v) <= 4096:
                parsed[key] = v
            elif kind == "boolean" and type(v) is bool:
                parsed[key] = v
            else:
                raise ValueError("value does not match schema for " + key)
        clean.append(parsed)
    return (
        pd.DataFrame(clean, columns=list(schema), dtype=object),
        dict(schema),
        dropped,
    )


def _columns(names, schema, *, allow_empty=False):
    if (
        not isinstance(names, list)
        or (not names and not allow_empty)
        or any(not isinstance(x, str) or x not in schema for x in names)
        or len(set(names)) != len(names)
    ):
        raise ValueError(
            "unknown, duplicate, or missing columns; provided: "
            + repr(names)
            + "; available columns: "
            + repr(list(schema))
        )
    return names


def transform(left, spec, right=None):
    """Transform explicitly typed JSON rows; return a typed JSON table and metadata."""
    if not isinstance(spec, dict) or set(spec) - {
        "operation",
        "missing",
        "columns",
        "filters",
        "group_by",
        "aggregates",
        "sort",
        "join",
        "derived",
    }:
        raise ValueError("invalid operation specification")
    missing = spec.get("missing")
    frame, schema, dropped = _decode(left, missing)
    op = spec.get("operation")
    allowed = {
        "select": {"columns"},
        "filter": {"filters"},
        "sort": {"sort"},
        "group_aggregate": {"group_by", "aggregates"},
        "join": {"join"},
        "derive": {"derived"},
    }
    if op not in allowed or set(spec) != {"operation", "missing"} | allowed[op]:
        raise ValueError("operation parameters do not match contract")
    with localcontext() as ctx:
        ctx.prec = 64
        if op == "select":
            cols = _columns(spec.get("columns"), schema)
            frame, schema = frame[cols], {c: schema[c] for c in cols}
        elif op == "filter":
            filters = spec.get("filters")
            if not isinstance(filters, list) or not 1 <= len(filters) <= 16:
                raise ValueError("one to 16 filters required")
            for rule in filters:
                if not isinstance(rule, dict) or set(rule) != {
                    "column",
                    "operator",
                    "value",
                }:
                    raise ValueError("invalid filter")
                col, operator, value = rule["column"], rule["operator"], rule["value"]
                _columns([col], schema)
                if operator not in ("eq", "ne", "lt", "le", "gt", "ge"):
                    raise ValueError("unsupported comparison")
                # Validate the literal using the same type rules as input rows.
                _, _, _ = _decode(
                    {"schema": {col: schema[col]}, "rows": [{col: value}]}, "reject"
                )
                if schema[col] == "decimal":
                    value = _decimal(value)
                mask = {
                    "eq": lambda s: s == value,
                    "ne": lambda s: s != value,
                    "lt": lambda s: s < value,
                    "le": lambda s: s <= value,
                    "gt": lambda s: s > value,
                    "ge": lambda s: s >= value,
                }[operator](frame[col])
                frame = frame[mask]
        elif op == "sort":
            sorts = spec.get("sort")
            if (
                not isinstance(sorts, list)
                or not 1 <= len(sorts) <= MAX_COLUMNS
                or any(
                    not isinstance(x, dict)
                    or set(x) != {"column", "ascending"}
                    or type(x["ascending"]) is not bool
                    for x in sorts
                )
            ):
                raise ValueError("invalid sort")
            cols = _columns([x["column"] for x in sorts], schema)
            frame = frame.sort_values(
                cols, ascending=[x["ascending"] for x in sorts], kind="stable"
            )
        elif op == "group_aggregate":
            keys = _columns(spec.get("group_by"), schema, allow_empty=True)
            aggs = spec.get("aggregates")
            if not isinstance(aggs, list) or not 1 <= len(aggs) <= MAX_COLUMNS - len(
                keys
            ):
                raise ValueError("invalid aggregations")
            out_schema = {k: schema[k] for k in keys}
            instructions = {}
            for a in aggs:
                if not isinstance(a, dict) or set(a) != {"column", "function", "as"}:
                    raise ValueError("invalid aggregation")
                col, fn, name = a["column"], a["function"], a["as"]
                _columns([col], schema)
                if fn not in ("sum", "count", "min", "max"):
                    raise ValueError(
                        "invalid aggregation function "
                        + repr(fn)
                        + "; expected sum, count, min, or max"
                    )
                if (
                    not isinstance(name, str)
                    or not name
                    or len(name) > 128
                    or name in out_schema
                ):
                    raise ValueError(
                        "invalid or duplicate aggregation output name "
                        + repr(name)
                        + "; choose a unique nonempty name"
                    )
                if fn == "sum" and schema[col] not in ("integer", "decimal"):
                    raise ValueError("sum requires numeric data")
                out_schema[name] = "integer" if fn == "count" else schema[col]
                instructions[name] = pd.NamedAgg(column=col, aggfunc=fn)
            if keys:
                frame = frame.groupby(
                    keys, sort=False, dropna=False, as_index=False
                ).agg(**instructions)
            else:
                values = {}
                for name, instruction in instructions.items():
                    series = frame[instruction.column]
                    fn = instruction.aggfunc
                    if not len(series) and fn in ("min", "max"):
                        raise ValueError("min/max of an empty table is undefined")
                    value = getattr(series, fn)()
                    if (
                        not len(series)
                        and fn == "sum"
                        and out_schema[name] == "decimal"
                    ):
                        value = Decimal(0)
                    values[name] = value
                frame = pd.DataFrame([values], dtype=object)
            schema = out_schema
        elif op == "derive":
            rules = spec["derived"]
            if not isinstance(rules, list) or not 1 <= len(rules) <= 16:
                raise ValueError("one to 16 derived columns required")

            def minute(value):
                if not isinstance(value, str) or not re.fullmatch(
                    r"(?:[01]?\d|2[0-3]):[0-5]\d", value
                ):
                    raise ValueError("time must be HH:MM")
                h, m = map(int, value.split(":"))
                return h * 60 + m

            def require_rule_fields(rule, required, label):
                missing = sorted(required - set(rule))
                unexpected = sorted(set(rule) - required, key=str)
                if missing or unexpected:
                    raise ValueError(
                        f"{label}; required fields: {sorted(required)}; missing: {missing}; unexpected: {unexpected}"
                    )

            for rule in rules:
                if not isinstance(rule, dict):
                    raise ValueError("invalid derived column")
                kind = rule.get("function")
                name = rule.get("as")
                if (
                    not isinstance(name, str)
                    or not name
                    or len(name) > 128
                    or name in schema
                ):
                    raise ValueError("invalid derived column name")
                if len(schema) >= MAX_COLUMNS:
                    raise ValueError("output column limit exceeded")
                if kind == "time_difference":
                    require_rule_fields(
                        rule,
                        {"function", "start", "end", "as"},
                        "invalid time difference",
                    )
                    start, end = rule["start"], rule["end"]
                    _columns([start, end], schema)
                    if schema[start] != "string" or schema[end] != "string":
                        raise ValueError("time columns must be strings")
                    values = [
                        minute(b) - minute(a) for a, b in zip(frame[start], frame[end])
                    ]
                    if any(v < 0 for v in values):
                        raise ValueError("overnight time differences require dates")
                    frame[name] = values
                    schema[name] = "integer"
                elif kind == "time_between":
                    require_rule_fields(
                        rule,
                        {"function", "column", "lower", "upper", "inclusive", "as"},
                        "invalid time range",
                    )
                    if type(rule["inclusive"]) is not bool:
                        raise ValueError(
                            "invalid time range; inclusive must be a boolean"
                        )
                    col = rule["column"]
                    _columns([col], schema)
                    if schema[col] != "string":
                        raise ValueError("time column must be string")
                    lower, upper = minute(rule["lower"]), minute(rule["upper"])
                    if lower > upper:
                        raise ValueError("invalid time range")
                    frame[name] = [
                        (
                            int(lower <= minute(v) <= upper)
                            if rule["inclusive"]
                            else int(lower < minute(v) < upper)
                        )
                        for v in frame[col]
                    ]
                    schema[name] = "integer"
                elif kind == "time_after":
                    require_rule_fields(
                        rule,
                        {"function", "column", "threshold", "as"},
                        "invalid time comparison",
                    )
                    col = rule["column"]
                    _columns([col], schema)
                    if schema[col] != "string":
                        raise ValueError("time column must be string")
                    threshold = minute(rule["threshold"])
                    frame[name] = [int(minute(v) > threshold) for v in frame[col]]
                    schema[name] = "integer"
                elif kind == "divide":
                    required = {"function", "numerator", "denominator", "places", "as"}
                    if (
                        not required <= set(rule)
                        or set(rule) - required - {"scale", "unit_divisor"}
                        or ("scale" in rule and "unit_divisor" in rule)
                    ):
                        raise ValueError(
                            "invalid division fields; require numerator, denominator, places, as and optionally unit_divisor; legacy scale cannot be combined with unit_divisor"
                        )
                    num, den = rule["numerator"], rule["denominator"]
                    _columns([num, den], schema)
                    if schema[num] not in ("integer", "decimal") or schema[den] not in (
                        "integer",
                        "decimal",
                    ):
                        raise ValueError("division requires numeric columns")
                    scale = rule.get("unit_divisor", rule.get("scale", 1))
                    places = rule["places"]
                    if type(scale) is not int or not 1 <= scale <= 1000000:
                        raise ValueError(
                            "invalid division unit_divisor "
                            + repr(scale)
                            + "; expected integer 1..1000000; result = numerator / (denominator * unit_divisor), e.g. 60 for minutes to hours; legacy scale has the same semantics"
                        )
                    if type(places) is not int or not 0 <= places <= 12:
                        raise ValueError(
                            "invalid division places "
                            + repr(places)
                            + "; expected integer 0..12 with half-even rounding"
                        )
                    quantum = Decimal(1).scaleb(-places)
                    values = []
                    for a, b in zip(frame[num], frame[den]):
                        if not b:
                            raise ValueError("division by zero")
                        values.append(
                            (Decimal(a) / (Decimal(b) * scale)).quantize(
                                quantum, rounding=ROUND_HALF_EVEN
                            )
                        )
                    frame[name] = values
                    schema[name] = "decimal"
                else:
                    raise ValueError(
                        "unsupported derived operation; each derived rule requires function: time_difference, time_between, time_after, or divide"
                    )
        elif op == "join":
            join = spec.get("join")
            if (
                not isinstance(join, dict)
                or set(join) != {"keys", "how", "cardinality"}
                or join["how"] not in ("inner", "left")
                or join["cardinality"]
                not in ("one_to_one", "one_to_many", "many_to_one")
            ):
                raise ValueError("invalid join specification")
            other, other_schema, right_dropped = _decode(right, missing)
            dropped += right_dropped
            keys = _columns(join["keys"], schema)
            _columns(keys, other_schema)
            if any(schema[k] != other_schema[k] for k in keys) or (
                set(schema) & set(other_schema)
            ) != set(keys):
                raise ValueError("join columns incompatible or overlapping")
            # With one-to-many or many-to-one, output is bounded by the non-unique side plus unmatched left rows.
            if len(frame) + len(other) > MAX_ROWS:
                raise ValueError("join input rows exceed combined bound")
            frame = frame.merge(
                other,
                on=keys,
                how=join["how"],
                validate=join["cardinality"],
                sort=False,
            )
            if missing == "reject" and frame.isna().any().any():
                raise ValueError("join produced missing values")
            if missing == "drop":
                before = len(frame)
                frame = frame.dropna()
                dropped += before - len(frame)
            schema = {
                **schema,
                **{k: v for k, v in other_schema.items() if k not in keys},
            }
            if len(schema) > MAX_COLUMNS:
                raise ValueError("join output columns exceed limit")
        else:
            raise ValueError("unsupported table operation")
        if len(frame) > MAX_ROWS:
            raise ValueError("output row limit exceeded")
        rows = []
        for record in frame.to_dict(orient="records"):
            row = {}
            for key, kind in schema.items():
                value = record[key]
                if kind == "decimal":
                    row[key] = format(value, "f")
                elif kind == "integer":
                    row[key] = int(value)
                elif kind == "boolean":
                    row[key] = bool(value)
                else:
                    row[key] = str(value)
            rows.append(row)
        output = {"schema": schema, "rows": rows}
        _decode(output, "reject")  # Outputs must remain valid as future inputs.
        if len(json.dumps(output, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
            raise ValueError("output size limit exceeded")
        return output, {
            "row_count": len(rows),
            "dropped_rows": dropped,
            "numeric_semantics": "integers and decimal strings; exact aggregation",
        }
