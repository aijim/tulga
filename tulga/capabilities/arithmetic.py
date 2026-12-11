"""Bounded decimal arithmetic for registered action execution."""

import json
import re
from decimal import (
    Decimal,
    InvalidOperation,
    localcontext,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
)

_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,23})(?:\.[0-9]{1,12})?\Z")


def calculate_exact(spec_json):
    if not isinstance(spec_json, str) or len(spec_json) > 32000:
        raise ValueError("bounded JSON specification required")
    spec = json.loads(
        spec_json,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("non-finite value")),
    )
    return calculate_exact_spec(spec)


def calculate_exact_spec(spec):
    """Compute from already grounded, structured arguments."""
    if not isinstance(spec, dict) or set(spec) - {
        "operation",
        "values",
        "places",
        "rounding",
    }:
        raise ValueError(
            "spec must be an object containing operation, values, places, and optional rounding"
        )
    operation = spec.get("operation")
    values = spec.get("values")
    places = spec.get("places")
    rounding = spec.get("rounding", "half_even")
    if operation == "division":
        operation = "divide"
    if operation not in ("sum", "divide", "mean", "percentage", "round"):
        raise ValueError(
            "unsupported operation; choose sum, divide (or division), mean, percentage, or round"
        )
    if not isinstance(values, list) or not 1 <= len(values) <= 1000:
        raise ValueError(
            f"values must be an array of 1 to 1000 integers or decimal strings; received {type(values).__name__}"
        )
    if operation in ("divide", "percentage") and len(values) != 2:
        raise ValueError("two values required")
    if operation == "round" and len(values) != 1:
        raise ValueError("one value required")
    if type(places) is not int or not 0 <= places <= 12:
        raise ValueError("places must be an integer from 0 to 12")
    if rounding not in ("half_even", "half_up"):
        raise ValueError("unsupported rounding")
    numbers = []
    for index, value in enumerate(values):
        if type(value) is int:
            value = str(value)
        if not isinstance(value, str) or not _NUMBER.fullmatch(value):
            raise ValueError(
                f"values[{index}] must be an integer or a bounded decimal string without exponent notation"
            )
        numbers.append(Decimal(value))
    try:
        with localcontext() as ctx:
            ctx.prec = 80
            if operation == "sum":
                result = sum(numbers, Decimal(0))
            elif operation == "mean":
                result = sum(numbers, Decimal(0)) / len(numbers)
            elif operation == "round":
                result = numbers[0]
            else:
                if not numbers[1]:
                    raise ValueError("division by zero")
                result = numbers[0] / numbers[1]
                if operation == "percentage":
                    result *= 100
            result = result.quantize(
                Decimal(1).scaleb(-places),
                rounding=ROUND_HALF_EVEN if rounding == "half_even" else ROUND_HALF_UP,
            )
    except InvalidOperation as exc:
        raise ValueError("arithmetic result exceeds precision") from exc
    return {
        "value": format(result, "f"),
        "operation": operation,
        "places": places,
        "rounding": rounding,
        "numeric_semantics": "decimal with explicit rounding",
    }
