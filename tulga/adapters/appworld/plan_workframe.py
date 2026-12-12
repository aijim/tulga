"""Admit the existing bounded Plan language at AppWorld's native boundary."""

import ast
import keyword
from copy import deepcopy
from jsonschema import Draft202012Validator

from tulga.contracts import Call, Plan
from tulga.contracts.validation import OperationPreparationError
from tulga.core.executor.script_interpreter import (
    ScriptInterpreter,
    ScriptValidationError,
)
from tulga.core.information_manager import argument_location
from tulga.core.response_grounding.preparation import reference_errors
from tulga.adapters.appworld.plan_cost import admit_plan_cost, COMPLETION_CELL_RESERVE

PLAN_NAME_PATTERN = r"^[A-Za-z_][A-Za-z0-9_]*$"
MAX_SCRIPT_CHARACTERS = 32000


def plan_admission_description():
    limits = ScriptInterpreter.DEFAULT_LIMITS
    return (
        "Execute an admitted bounded script, not unrestricted Python. "
        f"The script allows at most {MAX_SCRIPT_CHARACTERS} characters, "
        f"{limits['max_ast_nodes']} AST nodes and nesting depth {limits['max_nesting']}. "
        f"Each for loop allows at most {limits['max_iterations']} items; "
        f"supported collections are bounded to {limits['max_collection']} items; "
        f"each interpreter advance allows {limits['max_steps']} internal steps. "
        "These limits do not increase model-decision or external-interaction budgets."
        " A Plan result is exactly its returned value. If a visible binding saved holds "
        "{'feed': rows}, reference $saved.feed, not $saved.value.feed. The context "
        "descriptor's value field is not an executable reference-path segment. "
        "An ordinary AppWorld Call returns a receipt; its API payload is at "
        "result['value']['parsed_output']. Returning that payload from a Plan "
        "does not add receipt layers."
        f" AppWorld Plan admission reserves {COMPLETION_CELL_RESERVE} cell for explicit task completion "
        "when successful-path cell cost is known. Unknown Plan costs are reported "
        "without speculative enforcement; execution limits still apply."
    )


def plan_parameters_schema(forbidden_actions=()):
    name = {
        "type": "string",
        "pattern": PLAN_NAME_PATTERN,
        "not": {"enum": list(keyword.kwlist)},
    }
    return {
        "type": "object",
        "description": plan_admission_description(),
        "properties": {
            "script": {
                "type": "string",
                "minLength": 1,
                "maxLength": MAX_SCRIPT_CHARACTERS,
                "description": "Bounded interpreter script. Use call, assignment, for, if and return. Return one result.",
            },
            "inputs": {
                "type": "object",
                "propertyNames": name,
                "additionalProperties": True,
                "description": "Optional explicit local inputs; pass caller references here. No implicit caller binding access.",
            },
            "recovery_bindings": {
                "type": "array",
                "items": name,
                "uniqueItems": True,
                "description": "Optional local names to publish if the Plan fails; other results remain evidence.",
            },
        },
        "required": ["script"],
        "additionalProperties": False,
    }


def validate_plan_arguments(arguments, forbidden_actions=()):
    errors = sorted(
        Draft202012Validator(plan_parameters_schema(forbidden_actions)).iter_errors(
            arguments
        ),
        key=lambda error: str(list(error.absolute_path)),
    )
    messages = []
    for error in errors:
        path = "arguments"
        for key in error.absolute_path:
            path = argument_location(path, key)
        if error.validator == "required":
            messages.extend(
                f"{path}.{key}: required field"
                for key in error.validator_value
                if key not in error.instance
            )
        elif error.validator == "additionalProperties":
            extra = set(error.instance) - set(error.schema.get("properties", {}))
            messages.extend(
                f"{argument_location(path, key)}: unsupported fields; use script with optional inputs and recovery_bindings"
                for key in sorted(extra)
            )
        else:
            messages.append(f"{path}: violates {error.validator} constraint")
    if messages:
        raise OperationPreparationError("; ".join(messages[:8]))
    return deepcopy(arguments)


def lower_operation(backend, name, arguments, information, *, interpreter=None):
    if name != "execute_plan":
        if name in backend.docs:
            return backend.prepare_api_call(name, arguments, information)
        if name in {"collect_pages", "transform_collection", "calculate_exact"}:
            problems = reference_errors(arguments, information, location="arguments")
            if problems:
                raise OperationPreparationError("\n".join(problems))
            backend.validate(name, information.resolve(arguments))
        return Call(name, arguments)
    backend.validate(name, arguments)
    script = arguments["script"]
    inputs = arguments.get("inputs", {})
    recovery = arguments.get("recovery_bindings", [])
    # Syntax is a prerequisite for program-dependent admission. Input reference
    # checks are independent of executable AST validation and never dispatch.
    try:
        ast.parse(script)
    except (SyntaxError, RecursionError) as exc:
        raise OperationPreparationError(
            f"script: executable admission rejected: {exc}"
        ) from exc
    problems = reference_errors(inputs, information)
    try:
        tree = (interpreter or ScriptInterpreter()).validate(script)
    except (OperationPreparationError, ScriptValidationError, SyntaxError) as exc:
        raise OperationPreparationError(
            "\n".join([f"script: executable admission rejected: {exc}", *problems])
        ) from exc
    if problems:
        raise OperationPreparationError("\n".join(problems))
    try:
        capabilities = {item["name"]: item for item in backend.list_capabilities()}
        allowed = set(backend.docs) | {
            "collect_pages",
            "transform_collection",
            "calculate_exact",
        }
        terminal_operations = set(backend.control_forbidden_action_names())
        allowed -= terminal_operations
        declared = set(inputs)
        has_return = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                declared.add(node.id)
            if isinstance(node, ast.Return):
                has_return = True
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue  # Computational method calls were validated by the interpreter.
            if node.func.id in {"goal", "plan"}:
                raise OperationPreparationError(
                    "native AppWorld scripts invoke registered Calls only; nested goal/plan invocation is not exposed"
                )
            if node.func.id != "call":
                continue
            operation = node.args[0].value
            if operation in terminal_operations:
                raise OperationPreparationError(
                    f"script line {node.lineno}: Operation '{operation}' cannot be invoked inside a Plan. "
                    "Invoke it directly as a native tool call after the Plan has completed "
                    "and the task requirements have been satisfied."
                )
            if operation not in allowed:
                raise OperationPreparationError(
                    f"script line {node.lineno}: unauthorized operation"
                )
            fields = {item.arg for item in node.keywords}
            expected = set(capabilities[operation]["inputs"])
            if fields != expected:
                raise OperationPreparationError(
                    f"script line {node.lineno}: call arguments must match the registered fields {sorted(expected)}"
                )
            if operation in backend.docs:
                payload = next(
                    item.value for item in node.keywords if item.arg == "arguments_json"
                )
                if isinstance(payload, ast.Constant):
                    backend.validate_api_argument_names(
                        operation, backend._decode_api_arguments(payload.value)
                    )
                elif (
                    isinstance(payload, ast.Call)
                    and isinstance(payload.func, ast.Name)
                    and payload.func.id == "json_encode"
                    and isinstance(payload.args[0], ast.Dict)
                ):
                    keys = payload.args[0].keys
                    if all(
                        isinstance(key, ast.Constant) and isinstance(key.value, str)
                        for key in keys
                    ):
                        backend.validate_api_argument_names(
                            operation, {key.value: None for key in keys}
                        )
        if not has_return:
            raise OperationPreparationError(
                "script requires an explicit return of its single result"
            )
        if any(binding not in declared for binding in recovery):
            raise OperationPreparationError(
                "recovery_bindings must name declared inputs or local assignment/loop targets"
            )
    except (OperationPreparationError, ScriptValidationError, SyntaxError) as exc:
        raise OperationPreparationError(
            f"script: executable admission rejected: {exc}"
        ) from exc
    admit_plan_cost(backend, tree, inputs, information)
    return Plan(
        script,
        inputs,
        objective="AppWorld execute_plan",
        recovery_bindings=tuple(recovery),
    )
