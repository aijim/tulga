"""Resolve authorized values and lower admitted programs without dispatch."""

from dataclasses import replace
import json
from tulga.contracts import *
from tulga.contracts.validation import OperationPreparationError
from tulga.core.information_manager import parse_reference, argument_location


def reference_errors(values, information, *, location="inputs", encoded_fields=()):
    """Check independent reference leaves without dispatch or type speculation."""
    errors = []

    def visit(value, path):
        if isinstance(value, dict):
            for key, item in value.items():
                visit(item, argument_location(path, key))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                visit(item, argument_location(path, index))
        else:
            try:
                if parse_reference(value):
                    information.resolve(value, location=path)
            except (ValueError, TypeError, KeyError) as exc:
                message = str(exc)
                if not message.startswith(path + ":"):
                    message = f"{path}: {message}"
                if "field not found" in message:
                    message += " Reference paths address the stored value; the context descriptor adds no implicit value layer."
                errors.append(message)

    for name, value in values.items():
        path = argument_location(location, name)
        if (
            name in encoded_fields
            and isinstance(value, str)
            and "$" in value
            and value.lstrip().startswith("{")
        ):
            try:
                value = json.loads(value)
            except ValueError:
                continue  # Encoded structure is checked by its existing contract.
        visit(value, path)
    return errors


def resolve_child(decision, information, encoded_arguments=None, lower_operation=None):
    try:
        return prepare_child(decision, information, encoded_arguments, lower_operation)
    except (ValueError, TypeError, KeyError) as exc:
        if lower_operation is None or not isinstance(decision.program, Call):
            raise
        name = decision.program.operation
        raise OperationPreparationError(
            f"{name} rejected before execution: {exc}"
        ) from exc


def prepare_child(decision, information, encoded_arguments=None, lower_operation=None):
    program = decision.program
    field_name = "arguments" if isinstance(program, Call) else "inputs"
    raw_inputs = {**getattr(program, field_name).to_dict(), **decision.inputs.to_dict()}
    if isinstance(program, Call) and lower_operation is not None:
        program = lower_operation(program.operation, raw_inputs, information)
        field_name = "arguments" if isinstance(program, Call) else "inputs"
        raw_inputs = getattr(program, field_name).to_dict()
    encoded_fields = (
        tuple(encoded_arguments(program.operation))
        if isinstance(program, Call) and encoded_arguments is not None
        else ()
    )
    problems = reference_errors(raw_inputs, information, encoded_fields=encoded_fields)
    if problems:
        raise ValueError("\n".join(problems))
    arguments, refs = information.transfer(raw_inputs)
    metadata = {name: information.metadata(value) for name, value in raw_inputs.items()}
    if isinstance(program, Call) and encoded_arguments is not None:
        for field in encoded_fields:
            raw = raw_inputs.get(field)
            if isinstance(raw, str) and "$" in raw and raw.lstrip().startswith("{"):
                source = information.metadata(json.loads(raw))
                source["coverage"] = [
                    {**annotation, "path": []} for annotation in source["coverage"]
                ]
                metadata[field] = source
                arguments[field] = json.dumps(
                    information.resolve(json.loads(raw)),
                    ensure_ascii=False,
                    allow_nan=False,
                )
    return replace(program, **{field_name: arguments}), refs, metadata
