"""Resolve authorized values and lower admitted programs without dispatch."""

from dataclasses import replace
from tulga.contracts import *
from tulga.contracts.validation import OperationPreparationError
from tulga.core.information_manager import argument_location


def reference_errors(values, information, *, location="inputs"):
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
                information.resolve(value, location=path)
            except OperationPreparationError as exc:
                message = str(exc)
                if not message.startswith(path + ":"):
                    message = f"{path}: {message}"
                if "field not found" in message:
                    message += " Reference paths address the stored value; the context descriptor adds no implicit value layer."
                errors.append(message)

    for name, value in values.items():
        visit(value, argument_location(location, name))
    return errors


def resolve_child(decision, information, lower_operation=None):
    try:
        return prepare_child(decision, information, lower_operation)
    except OperationPreparationError as exc:
        if lower_operation is None or not isinstance(decision.program, Call):
            raise
        raise OperationPreparationError(
            f"{decision.program.operation} rejected before execution: {exc}"
        ) from exc


def prepare_child(decision, information, lower_operation=None):
    program = decision.program
    field_name = "arguments" if isinstance(program, Call) else "inputs"
    raw_inputs = {**getattr(program, field_name).to_dict(), **decision.inputs.to_dict()}
    prepared = None
    if isinstance(program, Call) and lower_operation is not None:
        lowered = lower_operation(program.operation, raw_inputs, information)
        # Reuse the existing child-preparation outcome when an adapter must
        # transfer metadata across an application serialization boundary.
        prepared = lowered if isinstance(lowered, Spawn) else None
        program = prepared.program if prepared is not None else lowered
        field_name = "arguments" if isinstance(program, Call) else "inputs"
        raw_inputs = getattr(program, field_name).to_dict()
        if prepared is not None:
            raw_inputs.update(prepared.inputs.to_dict())
    problems = reference_errors(raw_inputs, information)
    if problems:
        raise OperationPreparationError("\n".join(problems))
    arguments, refs = information.transfer(raw_inputs)
    metadata = {name: information.metadata(value) for name, value in raw_inputs.items()}
    if prepared is not None:
        refs.update(prepared.input_refs)
        metadata.update(prepared.input_metadata)
    return replace(program, **{field_name: arguments}), refs, metadata
