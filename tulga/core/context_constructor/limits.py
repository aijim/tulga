import json
from tulga.core.information_manager import reference_expression, inferred_type
from copy import deepcopy
from tulga.contracts.validation import InferenceLimitError


def bound_context(context, fits):
    """Bound presentation only; scope, contracts and failure semantics are protected."""
    if fits(context):
        return context
    result = deepcopy(context)
    omissions = []

    def remove_display_pointers(value):
        if isinstance(value, dict):
            if set(value) == {"shown_at"}:
                return {
                    "omitted": True,
                    "context_origin": value["shown_at"],
                    "reason": "bounded context",
                }
            return {key: remove_display_pointers(part) for key, part in value.items()}
        if isinstance(value, list):
            return [remove_display_pointers(part) for part in value]
        return value

    result = remove_display_pointers(result)
    bindings = result.get("information", {})
    result.pop("context_value_references", None)
    result["context_omissions"] = omissions
    result["context_representation"] = (
        "Omission records are descriptions, not stored values. Executable binding references "
        "resolve to original typed data. host_trace references require host inspection and "
        "do not grant executable data access. Full evidence remains persisted."
    )
    candidates = []
    for name, descriptor in bindings.items():
        if "value" in descriptor:
            candidates.append(
                (
                    len(json.dumps(descriptor["value"], default=str)),
                    descriptor,
                    "value",
                    {
                        "binding": reference_expression(name),
                        "value_id": descriptor.get("value_id"),
                    },
                    f"information.{name}.value",
                )
            )
    for name, value in result.get("inputs", {}).items():
        inspect = (
            {"binding": reference_expression(name)}
            if name in bindings
            else {
                "frame_id": result.get("frame_id"),
                "input": name,
                "access": "host_trace",
            }
        )
        candidates.append(
            (
                len(json.dumps(value, default=str)),
                result["inputs"],
                name,
                inspect,
                f"inputs.{name}",
            )
        )
    for record in result.get("execution_records", []):
        for field in ("execution_history", "output"):
            if field in record:
                links = [
                    reference_expression(name)
                    for name, desc in bindings.items()
                    if desc.get("child_id") == record.get("id")
                ]
                inspect = {
                    "trace_ref": record.get("id"),
                    "access": "host_trace",
                    "bindings": links,
                }
                candidates.append(
                    (
                        len(json.dumps(record[field], default=str)),
                        record,
                        field,
                        inspect,
                        f"execution_records.{record.get('id')}.{field}",
                    )
                )
    for _, owner, field, inspect, path in sorted(
        candidates, key=lambda item: item[0], reverse=True
    ):
        value = owner[field]
        marker = {"omitted": True, "reason": "request_limit", "inspect": inspect}
        if isinstance(value, (list, dict, str)):
            marker["type"] = inferred_type(value)
            marker["length"] = len(value)
        owner[field] = marker
        omissions.append({"path": path, "inspect": inspect})
        if fits(result):
            return result
    raise InferenceLimitError(
        "context_limit_exceeded: necessary objectives, constraints, binding metadata, "
        "failure/pending-work descriptions and capability contracts cannot fit the declared request limits. "
        "Full stored information is preserved; further host inspection or an explicit policy change is required."
    )
