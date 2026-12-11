"""Controller mechanism for authorized synchronous and external operations."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json

from tulga.contracts.validation import (
    validate_value,
    validate_collection,
    CollectionLimitError,
)

from tulga.contracts.programs import Call
from tulga.contracts.frames import CallState, ExecutionError, WaitCondition
from tulga.contracts.transitions import (
    Complete,
    Fail,
    Transition,
    Wait,
    InformationUpdate,
)
from tulga.contracts.events import ExternalResult
from tulga.contracts.values import FrozenMap
from tulga.core.executor.registry import OperationRegistry
from tulga.core.information_manager import (
    argument_location,
    unknown_metadata,
    validate_coverage,
)


class OperationExecutor:
    def __init__(self, registry: OperationRegistry):
        self.registry = registry

    def advance(self, frame, state, resume_event, information):
        operation = (
            self.registry.operations.get(frame.program.operation)
            if isinstance(frame.program, Call)
            else None
        )
        if operation is None:
            return self._advance(frame, state, resume_event, information)
        if operation.mutation_identity is None:
            if operation.execution_type == "external_mutation":
                return Transition(
                    state,
                    Fail(
                        ExecutionError(
                            "mutation_contract_required",
                            "external mutation requires a scoped mutation_identity contract",
                            effect_status="none",
                        )
                    ),
                )
            return self._advance(frame, state, resume_event, information)
        arguments = frame.program.arguments.to_dict()
        try:
            self._validate_arguments(operation, arguments)
        except (TypeError, ValueError) as exc:
            return Transition(
                state,
                Fail(
                    ExecutionError(
                        "operation_execution_failed", str(exc), effect_status="none"
                    )
                ),
            )
        try:
            identity = operation.mutation_identity(deepcopy(arguments))
            if (
                not isinstance(identity, dict)
                or set(identity) != {"scope", "key"}
                or any(
                    identity[name] is None
                    or identity[name] == ""
                    or identity[name] == {}
                    or identity[name] == []
                    for name in ("scope", "key")
                )
            ):
                raise ValueError("identity must declare nonempty scope and key")
            # Canonical finite JSON makes equality independent of mapping insertion order.
            identity = json.loads(json.dumps(identity, sort_keys=True, allow_nan=False))
        except Exception:
            return Transition(
                state,
                Fail(
                    ExecutionError(
                        "invalid_mutation_contract",
                        "mutation_identity: expected finite JSON with nonempty scope and key",
                        effect_status="none",
                    )
                ),
            )
        updates = ()
        try:
            # Never dispatch a mutation whose attempt cannot be retained under
            # the shared publication contract. Verification evidence is checked
            # by the same existing evidence-update path before any retry.
            validate_collection(
                {
                    "kind": "mutation_attempt",
                    "operation": operation.name,
                    "identity": identity,
                    "attempt_id": "pending",
                    "status": "unknown",
                },
                information.max_collection,
            )
            if resume_event is None:
                rejection, updates = self._retry_gate(
                    operation, arguments, identity, information
                )
                if rejection is not None:
                    return Transition(state, rejection, updates)
        except CollectionLimitError as exc:
            return Transition(
                state,
                Fail(
                    ExecutionError(
                        "collection_limit_exceeded",
                        str(exc),
                        effect_status="unknown" if resume_event is not None else "none",
                    )
                ),
            )
        transition = self._advance(frame, state, resume_event, information)
        if (
            resume_event is not None
            and not isinstance(resume_event, ExternalResult)
            or isinstance(resume_event, ExternalResult)
            and state.invocation_id != resume_event.execution_id
        ):
            return transition
        outcome = transition.outcome
        status = (
            "confirmed"
            if isinstance(outcome, Complete) and outcome.effects
            else (
                "pending"
                if isinstance(outcome, Wait)
                else (
                    outcome.error.effect_status
                    if isinstance(outcome, Fail)
                    else "unknown"
                )
            )
        )
        record = {
            "kind": "mutation_attempt",
            "operation": operation.name,
            "identity": identity,
            "attempt_id": f"call:{frame.frame.id}:{transition.next_state.attempt}",
            "status": status,
        }
        return replace(
            transition,
            updates=(
                *updates,
                *transition.updates,
                self._evidence_update(record, information),
            ),
        )

    @staticmethod
    def _evidence_update(record, information):
        validate_collection(record, information.max_collection)
        name = "__mutation_evidence"
        while name in information.refs:
            name += "_"
        return InformationUpdate(
            name,
            {"value": record, "provenance": {"execution_evidence": record["kind"]}},
        )

    @staticmethod
    def _retry_failure(operation, prior, code, status, evidence_refs=()):
        error = ExecutionError(
            code,
            {
                "mutation_already_applied": "the intended mutation is already confirmed; it was not repeated",
                "mutation_outcome_unresolved": "mutation outcome remains uncertain; verify it before retrying",
                "invalid_mutation_verification": "mutation verification contract did not establish valid evidence",
            }[code],
            effect_status=status,
        )
        return Fail(
            error,
            {
                "__failure_evidence": {
                    "kind": "descriptive_failure_evidence",
                    "executable": False,
                    "operation": operation.name,
                    "prior_attempt_ref": prior["value_id"],
                    "verification_evidence_refs": list(evidence_refs),
                    "failure": {
                        "code": error.code,
                        "message": error.message,
                        "effect_status": status,
                    },
                    "verification_required_before_retry": status != "confirmed",
                    "retry_disposition": (
                        "do_not_repeat_confirmed_effect"
                        if status == "confirmed"
                        else "verify_before_retry"
                    ),
                }
            },
        )

    def _retry_gate(self, operation, arguments, identity, information):
        records = information.execution_evidence.to_dict()
        ordered_records = sorted(records.values(), key=lambda record: record["order"])
        identity_key = json.dumps(identity, sort_keys=True, allow_nan=False)
        matching = [
            record
            for record in ordered_records
            if json.dumps(record.get("identity"), sort_keys=True, allow_nan=False)
            == identity_key
        ]
        attempts = {
            record["attempt_id"]: record
            for record in matching
            if record["kind"] == "mutation_attempt"
        }
        updates = []
        for prior in attempts.values():
            if prior["status"] == "confirmed":
                return self._retry_failure(
                    operation, prior, "mutation_already_applied", "confirmed"
                ), tuple(updates)
            if prior["status"] == "none":
                continue
            verified = next(
                (
                    record
                    for record in reversed(matching)
                    if record["kind"] == "mutation_verification"
                    and record["attempt_ref"] == prior["value_id"]
                    and record["status"] != "unknown"
                ),
                None,
            )
            if verified is None:
                verdict = {"status": "unknown", "evidence_refs": []}
                if operation.verify_mutation is not None:
                    try:
                        observations = tuple(
                            deepcopy(record)
                            for record in ordered_records
                            if record["kind"] == "observation"
                            and record["order"] > prior["order"]
                        )
                        verdict = operation.verify_mutation(
                            deepcopy(arguments), deepcopy(prior), observations
                        )
                        if (
                            not isinstance(verdict, dict)
                            or set(verdict) != {"status", "evidence_refs"}
                            or verdict["status"]
                            not in {"already_applied", "safe_to_retry", "unknown"}
                            or not isinstance(verdict["evidence_refs"], list)
                            or (
                                verdict["status"] != "unknown"
                                and not verdict["evidence_refs"]
                            )
                        ):
                            raise ValueError("invalid verification decision")
                        for ref in verdict["evidence_refs"]:
                            if (
                                not isinstance(ref, str)
                                or ref not in records
                                or records[ref]["kind"] != "observation"
                                or records[ref]["order"] <= prior["order"]
                            ):
                                raise ValueError(
                                    "verification requires a subsequent successful result"
                                )
                    except Exception:
                        return self._retry_failure(
                            operation, prior, "invalid_mutation_verification", "unknown"
                        ), tuple(updates)
                verified = {
                    "kind": "mutation_verification",
                    "operation": operation.name,
                    "identity": identity,
                    "attempt_ref": prior["value_id"],
                    **verdict,
                }
                # Retain every decision; unknown never acts as a durable resolution.
                updates.append(self._evidence_update(verified, information))
            if verified["status"] == "already_applied":
                return self._retry_failure(
                    operation,
                    prior,
                    "mutation_already_applied",
                    "confirmed",
                    verified["evidence_refs"],
                ), tuple(updates)
            if verified["status"] != "safe_to_retry":
                return self._retry_failure(
                    operation,
                    prior,
                    "mutation_outcome_unresolved",
                    "unknown",
                    verified["evidence_refs"],
                ), tuple(updates)
        return None, tuple(updates)

    @staticmethod
    def _validate_arguments(operation, arguments):
        for name in operation.inputs:
            if name not in arguments:
                raise ValueError(
                    f"{argument_location('arguments', name)}: required field is missing"
                )
        for name in arguments:
            if name not in operation.inputs:
                raise ValueError(
                    f"{argument_location('arguments', name)}: unexpected field"
                )
        for name, type_name in operation.inputs.items():
            try:
                validate_value(type_name, arguments[name])
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"{argument_location('arguments', name)}: {exc}"
                ) from exc

    def _advance(self, frame, state, resume_event, information):
        program = frame.program
        if not isinstance(program, Call):
            raise TypeError("OperationExecutor requires a Call")
        operation = self.registry.operations.get(program.operation)
        if isinstance(resume_event, ExternalResult):
            if state.invocation_id and resume_event.execution_id != state.invocation_id:
                return Transition(
                    state,
                    Fail(
                        ExecutionError(
                            "execution_correlation_mismatch",
                            "external result does not match the pending operation",
                            execution_ref=state.invocation_id,
                        )
                    ),
                )
            if resume_event.error is not None:
                return Transition(state, Fail(resume_event.error))
            try:
                return Transition(
                    state,
                    self._completion(
                        operation,
                        program.arguments.to_dict(),
                        resume_event.result,
                        information,
                    ),
                )
            except (TypeError, ValueError) as exc:
                return Transition(
                    state,
                    Fail(
                        ExecutionError(
                            "invalid_operation_result",
                            str(exc),
                            execution_ref=state.invocation_id,
                        ),
                        {"__operation_receipt": deepcopy(resume_event.result)},
                    ),
                )
        if resume_event is not None:
            return Transition(
                state,
                Fail(
                    ExecutionError(
                        "unexpected_resume_event",
                        "operation received an incompatible event",
                    )
                ),
            )
        attempt = state.attempt + 1
        invocation_id = f"call:{frame.frame.id}:{attempt}"
        if operation is None:
            return Transition(
                state,
                Fail(
                    ExecutionError(
                        "unknown_operation",
                        f"unknown operation: {program.operation}",
                        execution_ref=invocation_id,
                    )
                ),
            )
        dispatched = False
        received = False
        try:
            arguments = program.arguments.to_dict()
            self._validate_arguments(operation, arguments)
            dispatched = True
            result = operation.function(arguments, invocation_id)
            received = True
            if operation.reply_event_type:
                if not isinstance(result, dict) or result.get("status") != "waiting":
                    raise ValueError("asynchronous operation did not return waiting")
                execution_id = result.get("message_id") or result.get("execution_id")
                if not isinstance(execution_id, str) or not execution_id:
                    raise ValueError("asynchronous operation returned no execution ID")
                return Transition(
                    CallState(invocation_id=execution_id, attempt=attempt),
                    Wait(
                        WaitCondition("external_result", {"execution_id": execution_id})
                    ),
                )
            return Transition(
                CallState(invocation_id=invocation_id, attempt=attempt),
                self._completion(operation, arguments, result, information),
            )
        except Exception as exc:
            return Transition(
                CallState(invocation_id=invocation_id, attempt=attempt),
                Fail(
                    ExecutionError(
                        "operation_execution_failed",
                        str(exc),
                        effect_status="unknown" if dispatched else "none",
                        execution_ref=invocation_id,
                    ),
                    {"__operation_receipt": deepcopy(result)} if received else {},
                ),
            )

    @staticmethod
    def _completion(operation, arguments, result, information=None):
        output_types = {}
        effects = ()
        if operation is not None:
            if operation.confirms_result is not None and not operation.confirms_result(
                result
            ):
                detail = result.get("error") if isinstance(result, dict) else None
                return Fail(
                    ExecutionError(
                        "unconfirmed_operation",
                        detail or "operation result was not confirmed",
                    ),
                    {"result": deepcopy(result)},
                )
            validate_value(operation.output_type, result)
            output_types["result"] = operation.output_type
            if operation.confirmed_effects is not None:
                effects = operation.confirmed_effects(arguments, result)
        inputs = (
            {
                name: information.values.get(name, FrozenMap()).to_dict()
                for name in arguments
            }
            if information is not None
            else {}
        )
        try:
            metadata = (
                operation.output_metadata(arguments, result, inputs)
                if operation is not None and operation.output_metadata is not None
                else unknown_metadata(inputs)
            )
            metadata = {
                **metadata,
                "coverage": validate_coverage(result, metadata.get("coverage", ())),
            }
        except Exception as exc:
            error = ExecutionError(
                "invalid_operation_metadata",
                str(exc),
                effect_status="confirmed" if effects else "unknown",
            )
            return Fail(
                error,
                {
                    "__operation_receipt": deepcopy(result),
                    "__failure_evidence": {
                        "kind": "descriptive_failure_evidence",
                        "executable": False,
                        "operation": operation.name if operation is not None else None,
                        "failure": {
                            "code": error.code,
                            "message": error.message,
                            "effect_status": error.effect_status,
                        },
                        "completed_effects": effects,
                        "retry_disposition": (
                            "do_not_repeat_confirmed_effect"
                            if effects
                            else "verify_before_retry"
                        ),
                        "receipt_evidence": "__operation_receipt",
                    },
                },
            )
        return Complete(
            {"result": deepcopy(result)}, output_types, effects, {"result": metadata}
        )
