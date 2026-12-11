from __future__ import annotations
from typing import Any
from tulga.contracts.operations import Operation


class OperationRegistry:
    def __init__(self) -> None:
        self.operations: dict[str, Operation] = {}

    def register(self, operation: Operation) -> None:
        if not isinstance(operation, Operation):
            raise TypeError("operation required")
        if operation.name in self.operations:
            raise ValueError("duplicate operation")
        for name in ("mutation_identity", "verify_mutation"):
            rule = getattr(operation, name)
            if rule is not None and not callable(rule):
                raise TypeError(f"{name} must be callable")
        if (
            operation.verify_mutation is not None
            and operation.mutation_identity is None
        ):
            raise ValueError("verify_mutation requires mutation_identity")
        self.operations[operation.name] = operation

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                "name": op.name,
                "inputs": dict(op.inputs),
                "output_type": op.output_type,
                "description": op.description,
                "asynchronous": op.reply_event_type is not None,
                "execution_type": op.execution_type,
                "mutation_identity_declared": op.mutation_identity is not None,
                "mutation_verification_declared": op.verify_mutation is not None,
            }
            for op in self.operations.values()
        ]


def registry_from_backend(backend: Any) -> OperationRegistry:
    """Build operations from an authorized backend without creating a host."""

    registry = OperationRegistry()
    for spec in backend.list_capabilities():
        name = spec["name"]
        asynchronous = bool(spec.get("asynchronous", False))
        for flag, method in (
            ("mutation_identity", "mutation_identity"),
            ("mutation_verification", "verify_mutation"),
        ):
            if spec.get(flag) is True and not callable(getattr(backend, method, None)):
                raise ValueError(f"{name}: declared {method} rule is missing")

        def invoke(arguments, execution_id, *, _name=name, _backend=backend):
            checked = _backend.validate(_name, arguments)
            return _backend.execute(_name, checked, execution_id)

        registry.register(
            Operation(
                name=name,
                function=invoke,
                inputs=dict(spec.get("inputs", {})),
                output_type=spec.get("output_type", "json"),
                description=spec.get("description", ""),
                reply_event_type="tool_result" if asynchronous else None,
                confirms_result=getattr(backend, "confirms_result", None),
                confirmed_effects=getattr(backend, "confirmed_effects", None),
                output_metadata=(
                    (
                        lambda args, result, inputs, _name=name: backend.output_metadata(
                            _name, args, result, inputs
                        )
                    )
                    if hasattr(backend, "output_metadata")
                    else None
                ),
                mutation_identity=(
                    (lambda args, _name=name: backend.mutation_identity(_name, args))
                    if spec.get("mutation_identity") is True
                    else None
                ),
                verify_mutation=(
                    (
                        lambda args, attempt, observations, _name=name: backend.verify_mutation(
                            _name, args, attempt, observations
                        )
                    )
                    if spec.get("mutation_verification") is True
                    else None
                ),
                execution_type=spec.get("execution_type", "unknown"),
            )
        )
    return registry
