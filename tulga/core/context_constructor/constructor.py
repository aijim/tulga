from __future__ import annotations
from collections.abc import Mapping
from copy import copy, deepcopy
import hashlib, json, re
from tulga.contracts import *
from tulga.core.information_manager import *
from .limits import bound_context


class DefaultContextConstructor:
    include_plan_summary = True
    _execution_snapshot = None
    _REPEATED_VALUE_MIN_BYTES = 4096
    _PREPARATION_FEEDBACK_BYTES = 8192
    _PREPARATION_FEEDBACK_RECORDS = 16
    _SENSITIVE_ARGUMENT = re.compile(
        r"token|password|passwd|secret|authorization|cookie|headers|credential|api[_-]?key|private[_-]?key",
        re.I,
    )

    def __init__(self, *, include_plan_summary=True):
        self.include_plan_summary = include_plan_summary

    def with_execution_history(self, read_snapshot):
        constructor = copy(self)
        constructor._execution_snapshot = read_snapshot
        return constructor

    bound = staticmethod(bound_context)

    @classmethod
    def _preparation_feedback(cls, trace, frame_id):
        """A bounded, frame-local view of evidence; never a resolution ledger."""
        groups = {}
        decision_number = 0
        for index, event in enumerate(trace):
            if event.get("frame_id") != frame_id or event.get("kind") != "decision":
                continue
            decision_number += 1
            decision = event.get("decision", {})
            message = decision.get("error")
            if decision.get("kind") != "rejected" or not isinstance(message, str):
                continue
            if message in groups:
                record = groups[message]
                record["occurrence_count"] += 1
                record["last_seen"] = decision_number
                record["inspect"]["last_trace_index"] = index
                continue
            match = re.search(
                r"\binputs(?:\.[A-Za-z_][A-Za-z_0-9]*|\[[^\]\n]+\])*", message
            )
            category = (
                "iterator_transfer"
                if "non-JSON iterator/view" in message
                else (
                    "invalid_reference_path"
                    if "field not found" in message or "invalid binding path" in message
                    else (
                        "unknown_binding"
                        if "unknown or invalid information binding" in message
                        else "preparation_rejection"
                    )
                )
            )
            digest = hashlib.sha256(message.encode()).hexdigest()
            groups[message] = {
                "category": category,
                "argument_path": match[0] if match else None,
                "message": message[:1024],
                "message_sha256": digest,
                "message_omitted": len(message) > 1024,
                "occurrence_count": 1,
                "first_seen": decision_number,
                "last_seen": decision_number,
                "inspect": {
                    "access": "host_trace",
                    "frame_id": frame_id,
                    "first_trace_index": index,
                    "last_trace_index": index,
                },
            }
        if not groups:
            return None
        result = {
            "meaning": "Historical preparation rejections, not execution constraints. "
            "Later attempts do not establish resolution. Inspect omitted evidence in the persistent trace.",
            "records": [],
            "distinct_total": len(groups),
            "omitted_distinct": len(groups),
            "inspect": {"access": "host_trace", "frame_id": frame_id},
        }
        for record in sorted(
            groups.values(), key=lambda row: row["last_seen"], reverse=True
        ):
            candidate = {
                **result,
                "records": [*result["records"], record],
                "omitted_distinct": len(groups) - len(result["records"]) - 1,
            }
            if (
                len(json.dumps(candidate, ensure_ascii=False).encode())
                <= cls._PREPARATION_FEEDBACK_BYTES
            ):
                result = candidate
            if len(result["records"]) >= cls._PREPARATION_FEEDBACK_RECORDS:
                break
        return result

    @classmethod
    def _reference_repeated_values(cls, context):
        """Render repeated large values once within this authorized context."""
        seen = {}
        referenced = False

        def project(value, path):
            nonlocal referenced
            if isinstance(value, (dict, list, str)):
                encoded = json.dumps(
                    value, ensure_ascii=False, default=str, separators=(",", ":")
                ).encode()
                if len(encoded) >= cls._REPEATED_VALUE_MIN_BYTES:
                    digest = hashlib.sha256(encoded).digest()
                    if digest in seen:
                        referenced = True
                        return {"shown_at": seen[digest]}
                    seen[digest] = path
            if isinstance(value, dict):
                return {
                    key: project(
                        item,
                        path + "/" + str(key).replace("~", "~0").replace("/", "~1"),
                    )
                    for key, item in value.items()
                }
            if isinstance(value, list):
                return [
                    project(item, f"{path}/{index}") for index, item in enumerate(value)
                ]
            return value

        for field in ("inputs", "information", "execution_records", "resume_event"):
            context[field] = project(context[field], f"#/{field}")
        if referenced:
            context["context_value_references"] = (
                "A shown_at JSON pointer locates an identical value in this context. "
                "Use the information bindings for executable references."
            )
        return context

    @staticmethod
    def _uncompressed_history(snapshot, owner_id, child_id, events, depth=None):
        """Expand only the requested child's subtree, without importing its bindings."""
        child = snapshot["frames"].get(child_id)
        if child is None or child.get("parent_id") != owner_id:
            return None
        store = snapshot["data_store"]
        trace = []
        for event in events.get(child_id, ()):
            if event.get("partial_outputs"):
                event = {
                    **event,
                    "partial_outputs": {
                        name: store[ref]["value"]
                        for name, ref in event["partial_outputs"].items()
                    },
                }
            trace.append(event)
        result = {
            "frame_id": child_id,
            "status": child["status"],
            "inputs": {
                name: store[ref]["value"] for name, ref in child["input_refs"].items()
            },
            "results": {
                name: store[ref]["value"] for name, ref in child["output_refs"].items()
            },
            "execution_records": (
                [
                    {
                        **step,
                        "execution_history": DefaultContextConstructor._uncompressed_history(
                            snapshot,
                            child_id,
                            step["id"],
                            events,
                            None if depth is None else depth - 1,
                        ),
                    }
                    for step in child["execution_records"]
                ]
                if depth != 0
                else []
            ),
            "execution_trace": trace,
        }
        if child.get("error") is not None:
            result["error"] = child["error"]
        return result

    @classmethod
    def _execution_summary(cls, calls, *, snapshot=None, plan_id=None):
        children = []
        if snapshot is not None:
            plan = snapshot["frames"].get(plan_id, {})
            for record in plan.get("execution_records", []):
                child = snapshot["frames"].get(record["id"])
                if (
                    child is not None
                    and child["parent_id"] == plan_id
                    and snapshot["programs"][child["program_id"]]["type"] == "call"
                ):
                    children.append(child)
        entries = []
        for index, call in enumerate(calls):
            entry = call.to_dict()
            args = entry.pop("arguments")
            encoded = args.get("arguments_json")
            if isinstance(encoded, str):
                try:
                    decoded = json.loads(encoded)
                    if isinstance(decoded, dict):
                        args = decoded
                except ValueError:
                    pass
            targets = {}
            for key, value in args.items():
                if cls._SENSITIVE_ARGUMENT.search(key):
                    continue
                values = value if isinstance(value, list) else [value]
                if len(values) <= 16 and all(
                    item is None
                    or type(item) in (int, float, bool)
                    or isinstance(item, str)
                    and len(item) <= 120
                    for item in values
                ):
                    targets[key] = value
                else:
                    targets[key] = {"type": inferred_type(value)}
                    if isinstance(value, (str, list, dict)):
                        targets[key]["length"] = len(value)
            if targets:
                entry["arguments"] = targets
            if index < len(children):
                child = children[index]
                entry["trace_ref"] = child["id"]
                if child.get("output_refs"):
                    entry["result_refs"] = child["output_refs"]
                identifiers = {}
                for name, ref in child.get("output_refs", {}).items():
                    cls._result_identifiers(
                        snapshot["data_store"][ref]["value"],
                        identifiers,
                        name,
                    )
                if identifiers:
                    entry["result_identifiers"] = identifiers
            entries.append(entry)
        return entries

    @classmethod
    def _result_identifiers(cls, value, identifiers, path, depth=0):
        """Expose bounded identity evidence without importing a child's bindings."""
        if not isinstance(value, dict) or depth > 4:
            return
        for key, item in value.items():
            if len(identifiers) >= 16:
                return
            if cls._SENSITIVE_ARGUMENT.search(key):
                continue
            location = path + "/" + key.replace("~", "~0").replace("/", "~1")
            if (key == "id" or key.endswith("_id")) and (
                type(item) is int or isinstance(item, str) and len(item) <= 120
            ):
                identifiers[location] = item
            elif isinstance(item, dict):
                cls._result_identifiers(item, identifiers, location, depth + 1)

    def build(self, frame, information, resume_event):
        goal = frame.program
        workframe = getattr(frame, "frame", frame)
        ancestors = getattr(frame, "ancestors", ())
        records = [
            record.to_dict() for record in getattr(workframe, "execution_records", ())
        ]
        snapshot = (
            self._execution_snapshot() if self._execution_snapshot is not None else None
        )
        if snapshot is not None and (
            any(record.get("status") != "succeeded" for record in records)
            or self.include_plan_summary
            and getattr(frame, "completed_plan_calls", None)
        ):
            events = {}
            for event in snapshot["execution_trace"]:
                events.setdefault(event["frame_id"], []).append(event)
            for record in records:
                if record.get("status") == "succeeded":
                    continue
                child = snapshot["frames"].get(record.get("id"), {})
                depth = (
                    None
                    if child.get("status") in {"failed", "cancelled", "interrupted"}
                    else 1
                )
                history = self._uncompressed_history(
                    snapshot,
                    workframe.id,
                    record.get("id"),
                    events,
                    depth,
                )
                if history is not None and history["status"] != "completed":
                    record.pop("child_progress", None)
                    record["execution_history"] = history
                    for event in reversed(events.get(record.get("id"), ())):
                        if event["kind"] == "failed" and (
                            identity := event.get("partial_outputs", {}).get(
                                "__failure_evidence"
                            )
                        ):
                            record["recovery"] = snapshot["data_store"][identity][
                                "value"
                            ]
                            break
        bindings = information.values.to_dict()
        for name, descriptor in bindings.items():
            # Call results are already rendered once in the history.
            if name in information.bound_values and not any(
                record.get("id") == descriptor.get("child_id") and "output" in record
                for record in records
            ):
                if name not in getattr(workframe, "input_refs", {}):
                    descriptor["value"] = thaw(information.bound_values[name])
        for record in records:
            output_refs = record.pop("output_refs", {})
            partial_refs = record.pop("partial_output_refs", {})
            if partial_refs:
                record["recovery_bindings"] = {
                    name: reference_expression(key)
                    for name in partial_refs
                    if (key := output_binding_id(record["id"], name)) in bindings
                }
            if self.include_plan_summary:
                calls = getattr(frame, "completed_plan_calls", {}).get(record.get("id"))
                if calls:
                    record["execution_summary"] = self._execution_summary(
                        calls,
                        snapshot=snapshot,
                        plan_id=record["id"],
                    )
            if "trace_ref" in record and output_refs:
                record["output_bindings"] = {
                    name: reference_expression(key)
                    for name in output_refs
                    if (key := output_binding_id(record["id"], name)) in bindings
                }
        if isinstance(resume_event, ChildCompleted):
            resume = {"child_id": resume_event.child_id, "status": "completed"}
        elif isinstance(resume_event, ChildFailed):
            resume = {
                "child_id": resume_event.child_id,
                "status": "failed",
                "error": as_dict(resume_event.error),
            }
            if resume_event.failure_evidence:
                resume["recovery"] = as_dict(resume_event.failure_evidence)
        else:
            resume = as_dict(resume_event) if resume_event is not None else None
        context = {
            "instruction": goal.instruction,
            # Keep the task objective explicit at the model boundary.  The
            # runtime uses `instruction` internally; `goal` preserves the
            # distinction between the task and the behavioral policy.
            "goal": goal.instruction,
            "inputs": getattr(workframe, "inputs", goal.inputs).to_dict(),
            "constraints": list(
                dict.fromkeys(
                    [
                        *(
                            constraint
                            for entry in ancestors
                            for constraint in entry["constraints"]
                        ),
                        *goal.constraints,
                    ]
                )
            ),
            "frame_id": getattr(workframe, "id", None),
            "execution_state": as_dict(
                getattr(workframe, "execution_state", GoalState())
            ),
            "decision_budget": (
                {
                    "remaining": max(
                        0,
                        workframe.budget.decisions
                        - workframe.execution_state.decision_count,
                    )
                }
                if getattr(workframe, "budget", None) is not None
                and workframe.budget.decisions is not None
                else {"remaining": None}
            ),
            "ancestors": [entry.to_dict() for entry in ancestors],
            "output_contract": {
                "output_type": goal.output_contract.output_type,
                "fields": goal.output_contract.fields.to_dict(),
            },
            "completion_contract": goal.completion_contract.requirements.to_dict(),
            "completed_operations": list(getattr(frame, "completed_operations", ())),
            "information": bindings,
            "execution_records": records,
            "resume_event": resume,
        }
        if snapshot is not None:
            feedback = self._preparation_feedback(
                snapshot["execution_trace"], getattr(workframe, "id", None)
            )
            if feedback is not None:
                context["preparation_feedback"] = feedback
        return self._reference_repeated_values(context)
