"""Static successful-path cell accounting, not program execution or scheduling."""

from tulga.contracts.validation import OperationPreparationError


import ast

COMPLETION_CELL_RESERVE = 1


class _UnknownCost(ValueError):
    pass


def plan_cells(tree, inputs, api_names):
    """Return a proven call count or an explicit reason it cannot be established."""
    lengths = {
        name: len(value)
        for name, value in inputs.items()
        if isinstance(value, (list, tuple))
    }
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    aliases.setdefault(target.id, set()).add(node.value.id)
                    aliases.setdefault(node.value.id, set()).add(target.id)

    def related(names):
        result = set(names)
        pending = list(names)
        while pending:
            for name in aliases.get(pending.pop(), set()) - result:
                result.add(name)
                pending.append(name)
        return result

    def writes(nodes):
        return {
            n.id
            for node in nodes
            for n in ast.walk(node)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
        } | {
            n.func.value.id
            for node in nodes
            for n in ast.walk(node)
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name)
            and n.func.attr == "append"
        }

    def length(node, env):
        if isinstance(node, ast.Name):
            return env.get(node.id)
        if isinstance(node, (ast.List, ast.Tuple)) and not any(
            isinstance(x, ast.Starred) for x in node.elts
        ):
            return len(node.elts)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):

            def sequence_kind(part):
                if isinstance(part, ast.List) or isinstance(part, ast.ListComp):
                    return "list"
                if isinstance(part, ast.Tuple):
                    return "tuple"
                if (
                    isinstance(part, ast.Call)
                    and isinstance(part.func, ast.Name)
                    and part.func.id == "list"
                ):
                    return "list"
                if isinstance(part, ast.BinOp) and isinstance(part.op, ast.Add):
                    left, right = sequence_kind(part.left), sequence_kind(part.right)
                    return left if left == right else None
                return None

            left, right = length(node.left, env), length(node.right, env)
            if (
                left is not None
                and right is not None
                and sequence_kind(node.left) is not None
                and sequence_kind(node.left) == sequence_kind(node.right)
            ):
                return left + right
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "list"
            and len(node.args) == 1
            and not node.keywords
        ):
            inner = node.args[0]
            if (
                isinstance(inner, ast.Call)
                and isinstance(inner.func, ast.Name)
                and inner.func.id == "range"
                and not inner.keywords
            ):
                try:
                    arguments = [ast.literal_eval(arg) for arg in inner.args]
                    if all(type(value) is int for value in arguments):
                        return len(range(*arguments))
                except (ValueError, TypeError, OverflowError):
                    return None
            return length(inner, env)
        if (
            isinstance(node, ast.ListComp)
            and len(node.generators) == 1
            and not node.generators[0].ifs
        ):
            return length(node.generators[0].iter, env)
        return None

    def expression_cost(node):
        count = 0
        for call in ast.walk(node):
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "call"
            ):
                continue
            operation = call.args[0].value
            if operation in api_names:
                count += 1
            elif operation not in {"calculate_exact", "transform_collection"}:
                raise _UnknownCost(
                    f"{operation} has data-dependent or undeclared cell cost"
                )
        return count

    def has_calls(node):
        return any(
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == "call"
            for n in ast.walk(node)
        )

    def block(nodes, env):
        count = 0
        for node in nodes:
            if (
                isinstance(node, (ast.If, ast.For))
                and not has_calls(node)
                and not any(isinstance(n, ast.Return) for n in ast.walk(node))
            ):
                # Local work consumes no environment cells, but may change a
                # collection used by a later effectful loop. Do not execute it
                # or infer its resulting values.
                for name in related(writes([node])):
                    env.pop(name, None)
                continue
            if isinstance(node, ast.If):
                raise _UnknownCost(
                    "conditional control flow has unknown successful-path cost"
                )
            if isinstance(node, ast.For):
                size = length(node.iter, env)
                if size is None:
                    raise _UnknownCost(
                        f"line {node.lineno}: loop cardinality is unknown"
                    )
                headers = [
                    node.iter,
                    *(
                        inner.iter
                        for item in node.body
                        for inner in ast.walk(item)
                        if isinstance(inner, ast.For) and has_calls(inner)
                    ),
                ]
                dependencies = {
                    n.id
                    for header in headers
                    for n in ast.walk(header)
                    if isinstance(n, ast.Name)
                }
                if related(dependencies) & writes(node.body):
                    raise _UnknownCost(
                        f"line {node.lineno}: loop collection may be changed by its body"
                    )
                if size and any(
                    isinstance(n, ast.Return)
                    for item in node.body
                    for n in ast.walk(item)
                ):
                    raise _UnknownCost(f"line {node.lineno}: loop may return early")
                if size:
                    local = dict(env)
                    local.pop(node.target.id, None)
                    count += size * block(node.body, local)
                for name in related(writes(node.body) | {node.target.id}):
                    env.pop(name, None)
                continue
            count += expression_cost(node)
            if isinstance(node, ast.Return):
                return count
            changed = writes([node])
            known = length(node.value, env) if isinstance(node, ast.Assign) else None
            for name in related(changed):
                env.pop(name, None)
            if isinstance(node, ast.Assign) and known is not None:
                env[node.targets[0].id] = known
        return count

    try:
        if not any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "call"
            for node in ast.walk(tree)
        ):
            return {
                "status": "known",
                "plan_cells": 0,
                "basis": "no registered operation Calls",
            }
        return {
            "status": "known",
            "plan_cells": block(tree.body, lengths),
            "basis": "successful-path registered API Calls under the current one-API-per-cell adapter route",
        }
    except _UnknownCost as error:
        return {"status": "unknown", "plan_cells": None, "reason": str(error)}


def completion_reservation(world):
    used, limit = getattr(world, "num_interactions", None), getattr(
        world, "max_interactions", None
    )
    remaining = (
        max(0, limit - used)
        if type(used) is int and type(limit) is int and used >= 0 and limit >= 0
        else None
    )
    # Native Plans are admitted during an active task and cannot submit inside
    # themselves. Do not probe task_completed(): AppWorld implements it via an
    # untracked supervisor request (or a remote environment request).
    reserve = COMPLETION_CELL_RESERVE
    return {
        "unit": "environment cells",
        "required_completion_cells": reserve,
        "remaining_cells": remaining,
        "available_plan_cells": (
            max(0, remaining - reserve) if remaining is not None else None
        ),
        "policy": "enforce known successful-path Plan cost only; admit unknown costs without guessing",
    }


def admit_plan_cost(backend, tree, inputs, information):
    resolved, _ = information.transfer(inputs)
    assessment = {
        **plan_cells(tree, resolved, set(backend.docs)),
        **completion_reservation(backend.world),
    }
    assessment["remaining_cells_at_admission"] = assessment.pop("remaining_cells")
    assessment["admission"] = "unchecked_unknown_cost_or_budget"
    if (
        assessment["status"] == "known"
        and assessment["remaining_cells_at_admission"] is not None
    ):
        required = assessment["plan_cells"] + assessment["required_completion_cells"]
        assessment["admission"] = (
            "admitted"
            if required <= assessment["remaining_cells_at_admission"]
            else "rejected"
        )
    backend.last_plan_admission = assessment
    if assessment["admission"] == "rejected":
        raise OperationPreparationError(
            f"AppWorld Plan cell budget: {assessment['plan_cells']} planned cells + "
            f"{assessment['required_completion_cells']} reserved for explicit completion exceeds "
            f"{assessment['remaining_cells_at_admission']} remaining cells; reduce known work. "
            "No operations executed."
        )
