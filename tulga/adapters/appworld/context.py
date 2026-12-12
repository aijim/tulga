"""Read-only AppWorld resource measurements through the existing context boundary."""

from tulga.core.context_constructor import DefaultContextConstructor
from tulga.contracts import Call, Plan, FrozenMap
import json
from copy import deepcopy
from tulga.adapters.appworld.plan_cost import completion_reservation

# Optional task-solving guidance for the host's AppWorld evaluation/application
# constraints. It is not a runtime guarantee and is not injected automatically.
APPWORLD_TASK_GUIDANCE = (
    "Prefer deterministic tools for exact calculations, pagination, deduplication and aggregation. "
    "Before changing state, verify every eligibility condition for each candidate. "
    "When a condition is about another source, check that source directly. "
    "Prefer an exact lookup by a verified identifier when checking whether a specific record exists. "
    "A limited or fuzzy search cannot establish absence. An unchecked candidate does not qualify for a change. "
    "For a ranking across several sources, establish full membership before joining metadata and sorting. "
    "Review previous arguments, outcomes, and tool-reported errors before retrying. "
    "Use result IDs only where the tool documents how to reference an earlier result.",
)

APPWORLD_VALUE_GUIDANCE = (
    "AppWorld API capabilities encode their payload in arguments_json. The AppWorld adapter "
    "resolves whole-value binding expressions inside that JSON object before serialization. "
    "Use $$ for a literal leading dollar in this documented payload format. Ordinary registered "
    "operations retain their own argument contracts. AppWorld Call payloads are at "
    "result['value']['parsed_output']; a Plan's returned value adds no implicit receipt layers."
)


def execution_usage(controller):
    """Report admitted logical work separately from rejected preparation attempts."""
    decisions = [
        event["decision"]
        for event in controller.execution_trace
        if event["kind"] == "decision"
    ]
    rejections = [
        decision for decision in decisions if decision.get("kind") == "rejected"
    ]
    plan_rejections = sum(
        str(decision.get("error", "")).startswith(
            "execute_plan rejected before execution:"
        )
        for decision in rejections
    )
    plans = sum(
        isinstance(controller.programs[frame.program_id], Plan)
        for frame in controller.frames.values()
    )
    return {
        "logical_operation_calls": sum(
            isinstance(controller.programs[frame.program_id], Call)
            for frame in controller.frames.values()
        ),
        "decision_rejections": len(rejections),
        "plan_preparation_rejections": plan_rejections,
        "plan_selections": plans + plan_rejections,
    }


def resource_usage(world):
    """Measure separate resources; unavailable API counts are never reported as zero."""
    cells = getattr(world, "num_interactions", None)
    limit = getattr(world, "max_interactions", None)
    requester = getattr(world, "requester", None)
    requests = getattr(requester, "requests", None)
    # A remote environment's local requester is not evidence of remote usage.
    api_count = (
        len(requests)
        if isinstance(requests, list)
        and not getattr(world, "remote_environment_url", None)
        else None
    )
    return {
        "environment_cells": {
            "unit": "world.execute calls",
            "scope": "task",
            "used": cells,
            "limit": limit,
            "remaining": (
                max(0, limit - cells)
                if type(cells) is int and type(limit) is int
                else None
            ),
        },
        "external_api_requests": {
            "unit": "tracked API requests",
            "scope": "task",
            "used": api_count,
            "limit": None,
            "remaining": None,
            "source": (
                "world.requester.requests" if api_count is not None else "unavailable"
            ),
        },
        "api_requests_per_cell": {
            "unit": "API requests",
            "scope": "one environment cell",
            "limit": getattr(world, "max_api_calls_per_interaction", None),
        },
    }


class AppWorldContextConstructor(DefaultContextConstructor):
    def __init__(self, world, *, include_plan_summary=True, backend=None):
        super().__init__(include_plan_summary=include_plan_summary)
        self.world = world
        self.backend = backend

    @classmethod
    def _execution_summary(cls, calls, **options):
        # Only the AppWorld context knows that its API receipt arguments use
        # this wrapper. Generic summaries never interpret string payloads.
        logical_calls = []
        for call in calls:
            entry = dict(call)
            args = dict(entry["arguments"])
            if set(args) == {"arguments_json"} and isinstance(
                args["arguments_json"], str
            ):
                try:
                    payload = json.loads(args["arguments_json"])
                    if isinstance(payload, dict):
                        entry["arguments"] = payload
                except json.JSONDecodeError:
                    pass
            logical_calls.append(FrozenMap(entry))
        return super()._execution_summary(logical_calls, **options)

    def build(self, frame, information, resume_event):
        context = super().build(frame, information, resume_event)
        context["constraints"] = list(
            dict.fromkeys([*context["constraints"], APPWORLD_VALUE_GUIDANCE])
        )
        context["resources"] = resource_usage(self.world)
        context["resources"]["completion_reservation"] = completion_reservation(
            self.world
        )
        if self.backend is not None and self.backend.last_plan_admission is not None:
            context["resources"]["last_plan_admission"] = deepcopy(
                self.backend.last_plan_admission
            )
        return context
