from __future__ import annotations
from tulga.contracts.frames import FrameView, StepResult
from tulga.storage.serialization import (
    _program_dict,
    _output_contract,
    _program_from_dict,
    _state_dict,
    _state_from_dict,
    _frame_dict,
    _frame_from_dict,
    _resume_event_dict,
    _resume_event_from_dict,
)
from tulga.storage.snapshots import read_snapshot, write_snapshot

"""Small sequential Controller for the Stage 1 execution contracts.

This is an additive runtime boundary.  It deliberately does not know how to
prompt a model, interpret scripts, or invoke application operations; those
behaviors are supplied as execution mechanisms.
"""


from dataclasses import dataclass, replace
import json
from pathlib import Path
from typing import Any, Generic, Protocol, TypeVar
import uuid

from tulga.contracts.programs import Call, Goal, Plan, Program, OutputContract
from tulga.contracts.frames import (
    CallState,
    BudgetState,
    ExecutionError,
    ExecutionState,
    Frame,
    FrameStatus,
    GoalState,
    PlanState,
    WaitCondition,
    validate_transition,
)
from tulga.contracts.events import (
    ChildCompleted,
    ChildFailed,
    ExternalEvent,
    ExternalResult,
    ResumeEvent,
)
from tulga.contracts.transitions import (
    Complete,
    Continue,
    Fail,
    InformationUpdate,
    Outcome,
    Spawn,
    Transition,
    Wait,
)
from tulga.contracts.values import FrozenMap, as_dict
from tulga.contracts.validation import DEFAULT_MAX_COLLECTION, CollectionLimitError
from tulga.core.information_manager import (
    DataStore,
    InformationView,
    validate_coverage,
    output_binding_id,
)


def _result_id(child):
    state = child.execution_state
    return (
        state.invocation_id
        if isinstance(state, CallState) and state.invocation_id
        else child.id
    )


class ExecutionMechanism(Protocol):
    def advance(
        self,
        frame: FrameView,
        state: ExecutionState,
        resume_event: ResumeEvent | None,
        information: InformationView,
    ) -> Transition:
        """Advance one frame without manipulating the working hierarchy."""


T = TypeVar("T")


class Controller:
    """Sequential owner of frames, dispatch, outcomes, and resume delivery."""

    def __init__(
        self,
        mechanisms: dict[type[Program], ExecutionMechanism] | None = None,
        *,
        max_frames: int | None = None,
        max_depth: int | None = None,
        max_collection: int = DEFAULT_MAX_COLLECTION,
    ) -> None:
        if max_frames is not None and (type(max_frames) is not int or max_frames < 1):
            raise ValueError("max_frames must be a positive integer")
        if max_depth is not None and (type(max_depth) is not int or max_depth < 0):
            raise ValueError("max_depth must be a nonnegative integer")
        self.programs: dict[str, Program] = {}
        self.frames: dict[str, Frame] = {}
        self.mechanisms = dict(mechanisms or {})
        self.pending_resume_events: dict[str, ResumeEvent] = {}
        self.data_store = DataStore(max_collection=max_collection)
        self.execution_trace: list[FrozenMap] = []
        self.max_frames = max_frames
        self.max_depth = max_depth
        self._sequence = 0

    def register_mechanism(
        self, program_type: type[Program], mechanism: ExecutionMechanism
    ) -> None:
        if program_type not in (Call, Goal, Plan):
            raise TypeError("mechanisms must be registered for Call, Goal, or Plan")
        self.mechanisms[program_type] = mechanism

    def create_frame(
        self,
        program: Program,
        *,
        parent_id: str | None = None,
        inputs: dict[str, Any] | FrozenMap | None = None,
        input_refs: FrozenMap | None = None,
        input_metadata: FrozenMap | None = None,
        frame_id: str | None = None,
        program_id: str | None = None,
        budget: BudgetState | None = None,
    ) -> str:
        if not isinstance(program, (Call, Goal, Plan)):
            raise TypeError("program must be Call, Goal, or Plan")
        if parent_id is not None:
            parent = self.frames.get(parent_id)
            if parent is None:
                raise KeyError(f"unknown parent frame: {parent_id}")
            if parent.status in {
                FrameStatus.COMPLETED,
                FrameStatus.FAILED,
                FrameStatus.CANCELLED,
            }:
                raise ValueError("terminal parent cannot create a child")
            depth = self.depth(parent_id) + 1
        else:
            depth = 0
        if self.max_depth is not None and depth > self.max_depth:
            raise RuntimeError("frame hierarchy depth budget exhausted")
        if self.max_frames is not None and len(self.frames) >= self.max_frames:
            raise RuntimeError("frame creation budget exhausted")
        explicit = dict(
            program.arguments if isinstance(program, Call) else program.inputs
        )
        explicit.update(inputs or {})
        aliases = dict(input_refs or {})
        for name, source in aliases.items():
            if (
                parent_id is None
                or source not in parent.bindings
                or name not in explicit
            ):
                raise ValueError(
                    "explicit input transfer requires a local binding in the parent"
                )
            explicit[name] = self.data_store.value(parent.bindings[source])
        for name, value in explicit.items():
            self.data_store.validate(value, location=f"input {name}")
        self._sequence += 1
        fid = frame_id or f"frame-{self._sequence}-{uuid.uuid4().hex[:8]}"
        pid = program_id or f"program-{self._sequence}-{uuid.uuid4().hex[:8]}"
        if fid in self.frames or pid in self.programs:
            raise ValueError("duplicate frame or program ID")
        stored_inputs = {
            name: (
                parent.bindings[aliases[name]]
                if name in aliases
                else self.data_store.add(
                    value,
                    {
                        **(input_metadata or {}).get(name, {}).get("provenance", {}),
                        "frame_id": fid,
                        "input": name,
                    },
                    coverage=(input_metadata or {}).get(name, {}).get("coverage", ()),
                )
            )
            for name, value in explicit.items()
        }
        program = self._with_inputs(program, explicit)
        self.programs[pid] = program
        if isinstance(program, Goal):
            execution_state = GoalState()
        elif isinstance(program, Plan):
            execution_state = PlanState()
        else:
            from tulga.contracts.frames import CallState

            execution_state = CallState()
        self.frames[fid] = Frame(
            id=fid,
            parent_id=parent_id,
            program_id=pid,
            inputs=explicit,
            bindings=stored_inputs,
            input_refs=stored_inputs,
            execution_state=execution_state,
            budget=budget or BudgetState(),
        )
        self._trace(fid, "created", parent_id=parent_id)
        return fid

    @staticmethod
    def _with_inputs(program, values):
        return replace(
            program, **{"arguments" if isinstance(program, Call) else "inputs": values}
        )

    def _trace(self, frame_id, kind, **details):
        self.execution_trace.append(
            FrozenMap({"frame_id": frame_id, "kind": kind, **details})
        )

    def submit(self, program: Program, **kwargs: Any) -> str:
        return self.create_frame(program, **kwargs)

    def depth(self, frame_id: str) -> int:
        depth = 0
        current = self.frames[frame_id]
        while current.parent_id is not None:
            depth += 1
            current = self.frames[current.parent_id]
        return depth

    def children(self, frame_id: str) -> tuple[Frame, ...]:
        return tuple(
            frame for frame in self.frames.values() if frame.parent_id == frame_id
        )

    def select_runnable_frame(self) -> Frame | None:
        return next(
            (
                frame
                for frame in self.frames.values()
                if frame.status == FrameStatus.READY
            ),
            None,
        )

    def frame_view(self, frame: Frame) -> FrameView:
        try:
            program = self.programs[frame.program_id]
        except KeyError as exc:
            raise RuntimeError(f"missing program for frame {frame.id}") from exc
        records = tuple(
            self._context_record(frame, record) for record in frame.execution_records
        )
        completed_plans = {}
        for child in self.children(frame.id):
            if child.status == FrameStatus.COMPLETED and isinstance(
                self.programs[child.program_id], Plan
            ):
                completed_plans[child.id] = self._completed_plan_calls(child)
        ancestors = []
        current = frame
        decision_scopes = [frame]
        while current.parent_id is not None:
            current = self.frames[current.parent_id]
            decision_scopes.append(current)
            ancestor_program = self.programs[current.program_id]
            children = self.children(current.id)
            ancestors.append(
                FrozenMap(
                    {
                        "frame_id": current.id,
                        "objective": getattr(
                            ancestor_program,
                            "instruction",
                            getattr(ancestor_program, "objective", ""),
                        ),
                        "status": current.status.value,
                        "progress": {
                            "completed_children": sum(
                                child.status == FrameStatus.COMPLETED
                                for child in children
                            ),
                            "failed_children": sum(
                                child.status == FrameStatus.FAILED for child in children
                            ),
                        },
                        "constraints": getattr(ancestor_program, "constraints", ()),
                    }
                )
            )
        budget = frame.budget
        if isinstance(frame.execution_state, GoalState):
            remaining = []
            for scope in decision_scopes:
                if scope.budget.decisions is None:
                    continue
                used = 0
                for candidate in self.frames.values():
                    ancestor = candidate
                    while ancestor.id != scope.id and ancestor.parent_id is not None:
                        ancestor = self.frames[ancestor.parent_id]
                    if ancestor.id == scope.id and isinstance(
                        candidate.execution_state, GoalState
                    ):
                        used += candidate.execution_state.decision_count
                remaining.append(max(0, scope.budget.decisions - used))
            if remaining:
                budget = replace(
                    budget,
                    decisions=frame.execution_state.decision_count + min(remaining),
                )
        completed_operations = set()
        if isinstance(program, Goal):
            for candidate in self.frames.values():
                candidate_program = self.programs[candidate.program_id]
                if candidate.status != FrameStatus.COMPLETED or not isinstance(
                    candidate_program, Call
                ):
                    continue
                ancestor = candidate
                while ancestor.id != frame.id and ancestor.parent_id is not None:
                    ancestor = self.frames[ancestor.parent_id]
                if ancestor.id == frame.id:
                    completed_operations.add(candidate_program.operation)
        return FrameView(
            replace(frame, execution_records=records, budget=budget),
            program,
            tuple(reversed(ancestors)),
            FrozenMap(completed_plans),
            tuple(sorted(completed_operations)),
        )

    def _completed_plan_calls(self, plan):
        calls = []
        for record in plan.execution_records:
            step = self.frames.get(record.get("id"))
            if step is None or step.parent_id != plan.id:
                continue
            program = self.programs[step.program_id]
            if isinstance(program, Call):
                calls.append(
                    {
                        "operation": program.operation,
                        "arguments": step.inputs,
                        "status": record["status"],
                    }
                )
        return tuple(calls)

    def _context_record(self, frame, record):
        child = self.frames.get(record.get("id"))
        if child is None or child.parent_id != frame.id:
            return record
        program = self.programs[child.program_id]
        if isinstance(program, Call):
            return FrozenMap(
                {
                    **record,
                    "arguments": child.inputs,
                    **(
                        {"output": child.outputs}
                        if record.get("status") == "succeeded"
                        else {}
                    ),
                }
            )
        return FrozenMap(
            {
                **record,
                "trace_ref": child.id,
                "goal": getattr(
                    program, "instruction", getattr(program, "objective", "")
                ),
                **(
                    {
                        "child_progress": [
                            {"operation": step["operation"], "status": step["status"]}
                            for step in child.execution_records
                        ]
                    }
                    if record.get("status") == "failed"
                    else {}
                ),
            }
        )

    def _information_view(self, frame_id):
        frame = self.frames[frame_id]
        values, bound = {}, {}
        for name, identity in frame.bindings.items():
            entry = self.data_store.entries[identity]
            bound[name] = entry["value"]
            values[name] = {key: entry[key] for key in ("type", "provenance")}
            if "coverage" in entry:
                values[name]["coverage"] = entry["coverage"]
            values[name]["value_id"] = identity
            if "child_id" in entry["provenance"]:
                values[name]["child_id"] = entry["provenance"]["child_id"]
        evidence = {}
        if isinstance(self.programs[frame.program_id], Call):
            # Read-only execution evidence for capability enforcement, never local lookup.
            orders = {}
            for order, event in enumerate(self.execution_trace):
                if event["kind"] == "binding":
                    orders.setdefault(event["value_id"], order)
                elif event["kind"] == "completed":
                    for ref in event.get("outputs", {}).values():
                        orders.setdefault(ref, order)
            results = {
                child.output_refs["result"]: child
                for child in self.frames.values()
                if isinstance(self.programs[child.program_id], Call)
                and child.status == FrameStatus.COMPLETED
                and "result" in child.output_refs
            }
            for identity, entry in self.data_store.entries.items():
                producer = self.frames.get(entry["provenance"].get("frame_id"))
                if (
                    entry["provenance"].get("execution_evidence")
                    in {"mutation_attempt", "mutation_verification"}
                    and entry["provenance"]
                    .get("binding", "")
                    .startswith("__mutation_evidence")
                    and producer is not None
                    and isinstance(self.programs[producer.program_id], Call)
                ):
                    evidence[identity] = {
                        **entry["value"],
                        "value_id": identity,
                        "order": orders[identity],
                    }
                if identity in results:
                    producer = results[identity]
                    evidence[identity] = {
                        "kind": "observation",
                        "value_id": identity,
                        "order": orders[identity],
                        "operation": self.programs[producer.program_id].operation,
                        "arguments": producer.inputs,
                        "result": entry["value"],
                    }
        return InformationView(
            values, bound, frame.bindings, evidence, self.data_store.max_collection
        )

    def mechanism_for(self, frame: Frame) -> ExecutionMechanism:
        program = self.programs[frame.program_id]
        for program_type in (type(program),):
            if program_type in self.mechanisms:
                return self.mechanisms[program_type]
        raise RuntimeError(
            f"no execution mechanism registered for {type(program).__name__}"
        )

    def step(self) -> StepResult[Outcome]:
        frame = self.select_runnable_frame()
        if frame is None:
            return StepResult(None, status="idle")
        running = replace(frame, status=FrameStatus.RUNNING)
        self.frames[frame.id] = running
        self._trace(frame.id, "running")
        mechanism = self.mechanism_for(running)
        resume_event = self.pending_resume_events.pop(frame.id, None)
        transition = mechanism.advance(
            self.frame_view(running),
            running.execution_state,
            resume_event,
            self._information_view(frame.id),
        )
        self.apply_transition(frame.id, transition)
        return StepResult(frame.id, transition.outcome, status="advanced")

    def run(self, max_steps: int = 100) -> list[StepResult[Outcome]]:
        if type(max_steps) is not int or max_steps < 0:
            raise ValueError("max_steps must be a nonnegative integer")
        results: list[StepResult[Outcome]] = []
        for _ in range(max_steps):
            result = self.step()
            if result.frame_id is None:
                break
            results.append(result)
        return results

    def apply_transition(self, frame_id: str, transition: Transition) -> None:
        frame = self.frames[frame_id]
        validate_transition(frame.status, self._status_for(transition.outcome))
        try:
            self._validate_publication(transition)
        except CollectionLimitError as exc:
            transition = self._publication_failure(frame, transition, exc)
        outcome = transition.outcome
        next_status = self._status_for(outcome)
        validate_transition(frame.status, next_status)
        updated = replace(
            frame, execution_state=transition.next_state, status=next_status
        )
        if isinstance(outcome, Complete):
            refs = self._store_outputs(
                updated, outcome.outputs, outcome.output_types, outcome.output_metadata
            )
            updated = replace(
                updated,
                outputs=outcome.outputs,
                output_types=outcome.output_types,
                output_refs=refs,
            )
        self.frames[frame_id] = updated
        self._apply_updates(frame_id, transition.updates)
        if transition.decision is not None:
            self._trace(frame_id, "decision", decision=transition.decision)
        if isinstance(outcome, Complete):
            self._trace(frame_id, "completed", outputs=refs, effects=outcome.effects)
        elif isinstance(outcome, Fail):
            failed = self.frames[frame_id]
            partial_refs = FrozenMap(
                {
                    **{
                        name: failed.bindings[name]
                        for name in outcome.recovery_bindings
                        if name in failed.bindings
                    },
                }
            )
            self.frames[frame_id] = replace(
                failed, error=outcome.error, partial_output_refs=partial_refs
            )
            self._trace(
                frame_id,
                "failed",
                error=as_dict(outcome.error),
                partial_outputs={
                    **self._store_outputs(updated, outcome.partial_outputs, {}),
                    **partial_refs,
                },
            )
        elif isinstance(outcome, Wait):
            self._trace(frame_id, "waiting", condition=as_dict(outcome.condition))

        if isinstance(outcome, Spawn):
            child_id = self.create_frame(
                outcome.program,
                parent_id=frame_id,
                inputs=outcome.inputs,
                input_refs=outcome.input_refs,
                input_metadata=outcome.input_metadata,
            )
            program = outcome.program
            record = {
                "id": child_id,
                "operation": (
                    program.operation
                    if isinstance(program, Call)
                    else type(program).__name__
                ),
                "status": "waiting",
            }
            self._trace(
                frame_id,
                "invoked",
                **record,
                input_refs=self.frames[child_id].input_refs,
            )
            self.frames[frame_id] = replace(
                self.frames[frame_id],
                status=FrameStatus.WAITING,
                wait_condition=WaitCondition("child", {"child_id": child_id}),
                execution_records=self.frames[frame_id].execution_records
                + (FrozenMap(record),),
            )
        elif isinstance(outcome, Complete):
            self._deliver_child_result(
                frame_id,
                ChildCompleted(
                    frame_id,
                    outcome.outputs,
                    outcome.output_types,
                    refs,
                    self._output_metadata(refs),
                    outcome.effects,
                ),
            )
        elif isinstance(outcome, Fail):
            self._deliver_child_result(
                frame_id,
                self._child_failed(self.frames[frame_id]),
            )
        elif isinstance(outcome, Wait):
            self.frames[frame_id] = replace(
                self.frames[frame_id], wait_condition=outcome.condition
            )
        elif isinstance(outcome, Continue):
            self.frames[frame_id] = replace(self.frames[frame_id], wait_condition=None)

    def _validate_publication(self, transition):
        outcome = transition.outcome
        values = (
            outcome.outputs
            if isinstance(outcome, Complete)
            else outcome.partial_outputs if isinstance(outcome, Fail) else {}
        )
        for name, value in values.items():
            self.data_store.validate(value, location=f"output {name}")
        if isinstance(outcome, Spawn):
            program = outcome.program
            inputs = dict(
                program.arguments if isinstance(program, Call) else program.inputs
            )
            inputs.update(outcome.inputs)
            for name, value in inputs.items():
                self.data_store.validate(value, location=f"child input {name}")
        for update in transition.updates:
            spec = update.data
            if "child_id" not in spec and "alias" not in spec:
                self.data_store.validate(
                    spec.get("value", spec), location=f"binding {update.kind}"
                )

    def _publication_failure(self, frame, transition, error):
        # This is value admission, not scheduling/replanning. Preserve external
        # execution evidence even when a computational receipt cannot be bound.
        outcome = transition.outcome
        program = self.programs[frame.program_id]
        effects = outcome.effects if isinstance(outcome, Complete) else ()
        status = (
            outcome.error.effect_status
            if isinstance(outcome, Fail)
            else (
                "confirmed"
                if effects
                else "unknown" if isinstance(program, Call) else "none"
            )
        )
        self._trace(
            frame.id,
            "publication_rejected",
            reason=str(error),
            effects=effects,
            rejected_outcome=as_dict(outcome),
        )
        evidence = []
        for update in transition.updates:
            spec = update.data
            if (
                isinstance(program, Call)
                and update.kind.startswith("__mutation_evidence")
                and spec.get("provenance", {}).get("execution_evidence")
                in {"mutation_attempt", "mutation_verification"}
            ):
                try:
                    self.data_store.validate(spec.get("value", spec))
                except CollectionLimitError:
                    continue
                evidence.append(update)
        recovery = (
            outcome.recovery_bindings
            if isinstance(outcome, Fail)
            else program.recovery_bindings if isinstance(program, Plan) else ()
        )
        state = (
            frame.execution_state
            if isinstance(program, Plan)
            else transition.next_state
        )
        return Transition(
            state,
            Fail(
                ExecutionError(
                    "collection_limit_exceeded",
                    str(error),
                    effect_status=status,
                    execution_ref=getattr(transition.next_state, "invocation_id", None),
                ),
                {"__failure_evidence": {"trace_ref": frame.id}},
                recovery_bindings=recovery,
            ),
            tuple(evidence),
            FrozenMap({"kind": "publication_rejected", "error": str(error)}),
        )

    def _store_outputs(self, frame, outputs, types, metadata=None):
        program = self.programs[frame.program_id]
        operation = (
            program.operation if isinstance(program, Call) else type(program).__name__
        )
        return FrozenMap(
            {
                name: self.data_store.add(
                    value,
                    {
                        **(metadata or {}).get(name, {}).get("provenance", {}),
                        "child_id": frame.id,
                        "output": name,
                        "operation": operation,
                        "result_id": _result_id(frame),
                        "confirmed": name in types,
                    },
                    types.get(name),
                    (metadata or {}).get(name, {}).get("coverage", ()),
                )
                for name, value in outputs.items()
            }
        )

    def _output_metadata(self, refs):
        return FrozenMap(
            {
                name: {
                    key: value
                    for key, value in self.data_store.entries[ref].items()
                    if key in {"coverage", "provenance"}
                }
                for name, ref in refs.items()
            }
        )

    def _child_failed(self, child):
        refs = child.partial_output_refs
        values = FrozenMap(
            {name: self.data_store.value(ref) for name, ref in refs.items()}
        )
        evidence = FrozenMap()
        for event in reversed(self.execution_trace):
            if event["frame_id"] == child.id and event["kind"] == "failed":
                identity = event.get("partial_outputs", {}).get("__failure_evidence")
                if identity:
                    evidence = self.data_store.value(identity)
                break
        return ChildFailed(
            child.id, child.error, values, refs, self._output_metadata(refs), evidence
        )

    def _apply_updates(
        self, frame_id: str, updates: tuple[InformationUpdate, ...]
    ) -> None:
        if not updates:
            return
        frame = self.frames[frame_id]
        bindings = dict(frame.bindings)
        for update in updates:
            spec = update.data
            if "child_id" in spec:
                child = self.frames.get(spec["child_id"])
                output = spec.get("output")
                if child is None or child.parent_id != frame_id:
                    raise ValueError("binding transfer requires a direct child")
                if spec.get("partial") is True:
                    if (
                        child.status != FrameStatus.FAILED
                        or output not in child.partial_output_refs
                    ):
                        raise ValueError(
                            "binding transfer requires a declared recovery output"
                        )
                    identity = child.partial_output_refs[output]
                else:
                    if (
                        child.status != FrameStatus.COMPLETED
                        or output not in child.output_types
                        or output not in child.output_refs
                    ):
                        raise ValueError(
                            "binding transfer requires a confirmed direct child output"
                        )
                    identity = child.output_refs[output]
            elif "alias" in spec:
                if spec["alias"] not in bindings:
                    raise ValueError("binding alias must reference a local name")
                identity = bindings[spec["alias"]]
            else:
                identity = self.data_store.add(
                    spec["value"] if "value" in spec else spec,
                    {
                        **spec.get("provenance", {}),
                        "frame_id": frame_id,
                        "binding": update.kind,
                    },
                    coverage=spec.get("coverage", ()),
                )
            if bindings.get(update.kind) != identity:
                bindings[update.kind] = identity
                self._trace(frame_id, "binding", name=update.kind, value_id=identity)
        self.frames[frame_id] = replace(frame, bindings=bindings)

    @staticmethod
    def _status_for(outcome: Outcome) -> FrameStatus:
        if isinstance(outcome, Spawn):
            return FrameStatus.WAITING
        if isinstance(outcome, Complete):
            return FrameStatus.COMPLETED
        if isinstance(outcome, Wait):
            return FrameStatus.WAITING
        if isinstance(outcome, Fail):
            return FrameStatus.FAILED
        if isinstance(outcome, Continue):
            return FrameStatus.READY
        raise TypeError("unknown runtime outcome")

    def _deliver_child_result(self, child_id: str, event: ResumeEvent) -> None:
        child = self.frames[child_id]
        if child.parent_id is None:
            return
        parent = self.frames[child.parent_id]
        if parent.status != FrameStatus.WAITING:
            return
        if not parent.wait_condition or parent.wait_condition.kind != "child":
            return
        if parent.wait_condition.details.get("child_id") != child_id:
            return
        self.pending_resume_events[parent.id] = event
        records = list(parent.execution_records)
        for index, record in enumerate(records):
            if record.get("id") != child_id:
                continue
            if isinstance(event, ChildCompleted):
                completed = {
                    **record.to_dict(),
                    "status": "succeeded",
                }
                completed["result_id"] = _result_id(child)
                completed["output_refs"] = child.output_refs
                if event.effects:
                    completed["effects"] = event.effects
                records[index] = FrozenMap(completed)
            elif isinstance(event, ChildFailed):
                records[index] = FrozenMap(
                    {
                        **record.to_dict(),
                        "status": "failed",
                        "error": as_dict(event.error),
                        "partial_output_refs": event.partial_output_refs,
                    }
                )
            break
        self.frames[parent.id] = replace(
            parent,
            status=FrameStatus.READY,
            wait_condition=None,
            execution_records=tuple(records),
        )
        self._trace(parent.id, "resumed", child_id=child_id)

    def deliver_external_result(self, frame_id: str, result: ExternalResult) -> None:
        frame = self.frames[frame_id]
        if frame.status != FrameStatus.WAITING:
            raise ValueError("frame is not waiting")
        self.pending_resume_events[frame_id] = result
        self.frames[frame_id] = replace(
            frame, status=FrameStatus.READY, wait_condition=None
        )
        self._trace(frame_id, "external_result", execution_id=result.execution_id)

    def deliver_external_event(self, frame_id: str, event: ExternalEvent) -> None:
        frame = self.frames[frame_id]
        if frame.status != FrameStatus.WAITING:
            raise ValueError("frame is not waiting")
        self.pending_resume_events[frame_id] = event
        self.frames[frame_id] = replace(
            frame, status=FrameStatus.READY, wait_condition=None
        )
        self._trace(
            frame_id,
            "external_event",
            event_id=event.event_id,
            event_type=event.event_type,
        )

    def cancel(self, frame_id: str, reason: str) -> None:
        frame = self.frames[frame_id]
        if frame.status in {
            FrameStatus.COMPLETED,
            FrameStatus.FAILED,
            FrameStatus.CANCELLED,
        }:
            raise ValueError("terminal frame cannot be cancelled")
        for child in self.children(frame_id):
            if child.status not in {
                FrameStatus.COMPLETED,
                FrameStatus.FAILED,
                FrameStatus.CANCELLED,
            }:
                self.cancel(child.id, reason)
        self.frames[frame_id] = replace(
            frame,
            status=FrameStatus.CANCELLED,
            error=ExecutionError("cancelled", reason),
            wait_condition=None,
        )
        self.pending_resume_events.pop(frame_id, None)
        self._trace(frame_id, "cancelled", reason=reason)

    def snapshot(self) -> dict[str, Any]:
        return {
            "version": 2,
            "programs": {
                pid: _program_dict(self._with_inputs(program, {}))
                for pid, program in self.programs.items()
            },
            "frames": {
                fid: _frame_dict(replace(frame, inputs={}, outputs={}))
                for fid, frame in self.frames.items()
            },
            "pending_resume_events": {
                fid: _resume_event_dict(event)
                for fid, event in self.pending_resume_events.items()
            },
            "data_store": self.data_store.snapshot(),
            "execution_trace": [event.to_dict() for event in self.execution_trace],
            "limits": {
                "max_frames": self.max_frames,
                "max_depth": self.max_depth,
                "max_collection": self.data_store.max_collection,
            },
            "sequence": self._sequence,
        }

    def save(self, path: str | Path) -> None:
        write_snapshot(path, self.snapshot())

    @classmethod
    def load(
        cls,
        path: str | Path,
        mechanisms: dict[type[Program], ExecutionMechanism] | None = None,
    ) -> "Controller":
        return cls.from_snapshot(read_snapshot(path), mechanisms)

    @classmethod
    def from_snapshot(cls, data, mechanisms=None):
        version = data.get("version")
        if version not in (1, 2):
            raise ValueError("unsupported controller snapshot version")
        limits = data.get("limits", {})
        controller = cls(mechanisms, **limits)
        controller.programs = {
            pid: _program_from_dict(program)
            for pid, program in data.get("programs", {}).items()
        }
        controller.frames = {
            fid: _frame_from_dict(frame)
            for fid, frame in data.get("frames", {}).items()
        }
        controller.data_store = DataStore.from_snapshot(
            data.get("data_store", {}),
            max_collection=controller.data_store.max_collection,
        )
        controller.execution_trace = [
            FrozenMap(event) for event in data.get("execution_trace", ())
        ]
        for frame in controller.frames.values():
            if frame.program_id not in controller.programs:
                raise ValueError("snapshot frame references missing program")
            if frame.parent_id is not None and frame.parent_id not in controller.frames:
                raise ValueError("snapshot frame references missing parent")
            visited = {frame.id}
            ancestor = frame.parent_id
            while ancestor is not None:
                if ancestor in visited:
                    raise ValueError("snapshot contains an ancestor cycle")
                visited.add(ancestor)
                ancestor = controller.frames[ancestor].parent_id
            program = controller.programs[frame.program_id]
            if version == 1:
                inputs = dict(
                    program.arguments if isinstance(program, Call) else program.inputs
                )
                inputs.update(frame.inputs)
                input_refs = {
                    name: controller.data_store.add(
                        value, {"frame_id": frame.id, "input": name}
                    )
                    for name, value in inputs.items()
                }
                output_refs = controller._store_outputs(
                    frame, frame.outputs, frame.output_types
                )
                frame = replace(
                    frame,
                    inputs=inputs,
                    input_refs=input_refs,
                    bindings=input_refs,
                    output_refs=output_refs,
                )
            else:
                try:
                    for identity in frame.bindings.values():
                        controller.data_store.value(identity)
                    if any(
                        frame.bindings.get(name) != ref
                        for name, ref in frame.partial_output_refs.items()
                    ):
                        raise ValueError(
                            "snapshot recovery outputs must reference local bindings"
                        )
                    inputs = {
                        name: controller.data_store.value(ref)
                        for name, ref in frame.input_refs.items()
                    }
                    outputs = {
                        name: controller.data_store.value(ref)
                        for name, ref in frame.output_refs.items()
                    }
                except KeyError as exc:
                    raise ValueError("snapshot frame references missing data") from exc
                frame = replace(frame, inputs=inputs, outputs=outputs)
            controller.frames[frame.id] = frame
            controller.programs[frame.program_id] = controller._with_inputs(
                program, frame.inputs
            )
        for fid, event in data.get("pending_resume_events", {}).items():
            if event.get("type") == "ChildCompleted":
                child = controller.frames.get(event["child_id"])
                if (
                    child is None
                    or child.parent_id != fid
                    or child.status != FrameStatus.COMPLETED
                ):
                    raise ValueError(
                        "snapshot resume event references an invalid child"
                    )
                if "outputs" in event and FrozenMap(event["outputs"]) != child.outputs:
                    raise ValueError(
                        "snapshot resume event differs from the child's output"
                    )
                controller.pending_resume_events[fid] = ChildCompleted(
                    child.id,
                    child.outputs,
                    child.output_types,
                    child.output_refs,
                    controller._output_metadata(child.output_refs),
                    next(
                        (
                            e.get("effects", ())
                            for e in reversed(controller.execution_trace)
                            if e["frame_id"] == child.id and e["kind"] == "completed"
                        ),
                        (),
                    ),
                )
            elif event.get("type") == "ChildFailed" and "error" not in event:
                child = controller.frames.get(event["child_id"])
                if (
                    child is None
                    or child.parent_id != fid
                    or child.status != FrameStatus.FAILED
                    or child.error is None
                ):
                    raise ValueError(
                        "snapshot resume event references an invalid failed child"
                    )
                controller.pending_resume_events[fid] = controller._child_failed(child)
            else:
                controller.pending_resume_events[fid] = _resume_event_from_dict(event)
        if any(
            fid not in controller.frames for fid in controller.pending_resume_events
        ):
            raise ValueError("snapshot resume event references missing frame")
        if version == 1:
            for fid, values in data.get("information", {}).items():
                if fid not in controller.frames:
                    raise ValueError("snapshot information references missing frame")
                controller._apply_updates(
                    fid,
                    tuple(
                        InformationUpdate(name, spec) for name, spec in values.items()
                    ),
                )
        else:
            for frame in controller.frames.values():
                for name, identity in frame.output_refs.items():
                    provenance = controller.data_store.entries[identity]["provenance"]
                    program = controller.programs[frame.program_id]
                    operation = (
                        program.operation
                        if isinstance(program, Call)
                        else type(program).__name__
                    )
                    if (
                        provenance.get("child_id") != frame.id
                        or provenance.get("output") != name
                        or provenance.get("result_id") != _result_id(frame)
                        or provenance.get("operation") != operation
                    ):
                        raise ValueError(
                            "snapshot output provenance does not match its producing frame"
                        )
                recovery_transfers = {
                    output_binding_id(child.id, name): identity
                    for child in controller.children(frame.id)
                    if child.status == FrameStatus.FAILED
                    and isinstance(controller.programs[child.program_id], Plan)
                    for name, identity in child.partial_output_refs.items()
                    if name in controller.programs[child.program_id].recovery_bindings
                }
                for name, identity in frame.bindings.items():
                    provenance = controller.data_store.entries[identity]["provenance"]
                    producer = controller.frames.get(provenance.get("child_id"))
                    if (
                        identity not in frame.input_refs.values()
                        and recovery_transfers.get(name) != identity
                        and provenance.get("frame_id") != frame.id
                        and (producer is None or producer.parent_id != frame.id)
                    ):
                        raise ValueError(
                            "snapshot contains a binding outside its authorized scope"
                        )
        for fid, frame in controller.frames.items():
            # Older snapshots stored another copy of each child's outputs in history.
            records = []
            for record in frame.execution_records:
                child = controller.frames.get(record.get("id"))
                if (
                    child is not None
                    and child.parent_id == fid
                    and record.get("status") == "succeeded"
                    and record.get("output") == child.outputs
                ):
                    record = FrozenMap(
                        {
                            **{
                                key: value
                                for key, value in record.items()
                                if key not in {"output", "arguments"}
                            },
                            "output_refs": child.output_refs,
                        }
                    )
                records.append(record)
            controller.frames[fid] = replace(frame, execution_records=tuple(records))
        controller._sequence = data.get("sequence", len(controller.frames))
        return controller
