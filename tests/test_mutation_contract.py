"""Offline mutation retry enforcement across ordinary frames and stored evidence."""

from copy import deepcopy
from dataclasses import replace
import json

import pytest

from tulga.core import (
    Call,
    Controller,
    ExecuteProgram,
    ExternalResult,
    FinishGoal,
    Operation,
    OperationExecutor,
    OperationRegistry,
    Plan,
    ScriptInterpreter,
)
from tulga import TulgaAgent


def identity(args):
    # Credentials and execution IDs do not change the intended effect.
    return {
        "scope": {"tenant": args["tenant"], "target": args["target"]},
        "key": {"set_value": args["value"]},
    }


def verification(args, attempt, observations):
    for record in reversed(observations):
        if record["operation"] == "inspect_target" and record["arguments"] == {
            "tenant": args["tenant"],
            "target": args["target"],
        }:
            result = record["result"]
            return {
                "status": (
                    "already_applied" if result == args["value"] else "safe_to_retry"
                ),
                "evidence_refs": [record["value_id"]],
            }
    return {"status": "unknown", "evidence_refs": []}


ARGS = {
    "tenant": "one",
    "target": "record",
    "value": "desired",
    "token": "credential-a",
}


def setup(*, applied=False, fail_count=1, verify=verification):
    state, calls = {}, []

    def write(args, invocation):
        calls.append((deepcopy(args), invocation))
        if len(calls) <= fail_count:
            if applied:
                state[(args["tenant"], args["target"])] = args["value"]
            raise TimeoutError("uncertain remote outcome")
        state[(args["tenant"], args["target"])] = args["value"]
        return {"written": True}

    registry = OperationRegistry()
    registry.register(
        Operation(
            "write",
            write,
            {"tenant": "str", "target": "str", "value": "str", "token": "str"},
            confirmed_effects=lambda args, result: (
                {"target": args["target"], "value": args["value"]},
            ),
            mutation_identity=identity,
            verify_mutation=verify,
            execution_type="external_mutation",
        )
    )
    registry.register(
        Operation(
            "inspect_target",
            lambda args, ident: state.get((args["tenant"], args["target"])),
            {"tenant": "str", "target": "str"},
        )
    )
    controller = Controller(
        {Call: OperationExecutor(registry), Plan: ScriptInterpreter()}
    )
    return controller, registry, state, calls


def invoke(controller, name="write", args=None):
    frame = controller.submit(Call(name, ARGS if args is None else args))
    controller.run()
    return controller.frames[frame]


def inspect_target(controller, tenant="one", target="record"):
    return invoke(controller, "inspect_target", {"tenant": tenant, "target": target})


def stored(controller, kind):
    return [
        (ref, entry["value"].to_dict())
        for ref, entry in controller.data_store.entries.items()
        if entry["provenance"].get("execution_evidence") == kind
    ]


def test_unresolved_retry_across_frames_and_changed_credentials_is_rejected():
    controller, _, _, calls = setup()
    first = invoke(controller)
    before = deepcopy(controller.snapshot()["frames"][first.id])
    second = invoke(controller, args={**ARGS, "token": "credential-b"})
    assert len(calls) == 1 and first.id != second.id
    assert second.error.code == "mutation_outcome_unresolved"
    assert controller.snapshot()["frames"][first.id] == before
    attempts = stored(controller, "mutation_attempt")
    assert len(attempts) == 1 and attempts[0][1]["status"] == "unknown"
    assert "credential" not in json.dumps(attempts[0][1]["identity"])


def test_verified_applied_effect_is_not_repeated_or_fabricated_as_success():
    controller, _, _, calls = setup(applied=True)
    invoke(controller)
    observation = inspect_target(controller)
    retry = invoke(controller)
    assert len(calls) == 1
    assert retry.status.value == "failed" and not retry.output_refs
    assert (
        retry.error.code == "mutation_already_applied"
        and retry.error.effect_status == "confirmed"
    )
    ((_, verified),) = stored(controller, "mutation_verification")
    assert verified["status"] == "already_applied"
    assert verified["evidence_refs"] == [observation.output_refs["result"]]
    assert invoke(controller).error.code == "mutation_already_applied"
    assert len(calls) == 1


def test_verified_safe_retry_executes_once_and_confirmed_effect_blocks_next_retry():
    controller, _, _, calls = setup()
    invoke(controller)
    inspect_target(controller)
    second = invoke(controller)
    assert second.status.value == "completed" and len(calls) == 2
    assert invoke(controller).error.code == "mutation_already_applied"
    assert len(calls) == 2


def test_safe_verification_for_one_attempt_does_not_authorize_later_attempt():
    controller, _, _, calls = setup(fail_count=2)
    invoke(controller)
    inspect_target(controller)
    second = invoke(controller)
    assert second.error.code == "operation_execution_failed" and len(calls) == 2
    third = invoke(controller)
    assert third.error.code == "mutation_outcome_unresolved" and len(calls) == 2
    inspect_target(controller)
    assert invoke(controller).status.value == "completed" and len(calls) == 3


def test_different_targets_and_scopes_are_distinct_mutations():
    controller, _, _, calls = setup()
    invoke(controller)
    assert (
        invoke(controller, args={**ARGS, "target": "other"}).status.value == "completed"
    )
    assert (
        invoke(controller, args={**ARGS, "tenant": "two"}).status.value == "completed"
    )
    assert len(calls) == 3
    assert invoke(controller).error.code == "mutation_outcome_unresolved"


def test_older_wrong_target_or_failed_observation_does_not_verify_retry():
    controller, registry, _, calls = setup()
    inspect_target(controller)  # Predates the uncertain attempt.
    invoke(controller)
    inspect_target(controller, target="other")
    assert invoke(controller).error.code == "mutation_outcome_unresolved"

    def fail(args, ident):
        raise RuntimeError("observation failed")

    registry.operations["inspect_target"] = replace(
        registry.operations["inspect_target"], function=fail
    )
    assert inspect_target(controller).status.value == "failed"
    assert invoke(controller).error.code == "mutation_outcome_unresolved"
    assert len(calls) == 1


@pytest.mark.parametrize(
    "verdict",
    [
        {"status": "safe_to_retry", "evidence_refs": []},
        {"status": "already_applied", "evidence_refs": ["invented"]},
        {"status": "yes", "evidence_refs": []},
        {"status": "safe_to_retry", "evidence_refs": [7]},
    ],
)
def test_invalid_verification_cannot_authorize_dispatch(verdict):
    controller, _, _, calls = setup(verify=lambda *args: verdict)
    invoke(controller)
    assert invoke(controller).error.code == "invalid_mutation_verification"
    assert len(calls) == 1


def test_no_verification_rule_means_unresolved_not_automatic_retry():
    controller, _, _, calls = setup(verify=None)
    invoke(controller)
    inspect_target(controller)
    assert (
        invoke(controller).error.code == "mutation_outcome_unresolved"
        and len(calls) == 1
    )


def test_snapshot_preserves_attempts_verification_and_scope_isolation():
    controller, registry, _, calls = setup()
    failed = invoke(controller)
    inspect_target(controller)
    controller = Controller.from_snapshot(
        json.loads(json.dumps(controller.snapshot())),
        {Call: OperationExecutor(registry), Plan: ScriptInterpreter()},
    )
    assert invoke(controller).status.value == "completed" and len(calls) == 2
    snapshot = json.loads(json.dumps(controller.snapshot()))
    restored = Controller.from_snapshot(
        snapshot, {Call: OperationExecutor(registry), Plan: ScriptInterpreter()}
    )
    assert restored.snapshot() == snapshot
    assert invoke(restored).error.code == "mutation_already_applied" and len(calls) == 2
    view = restored._information_view(failed.id)
    assert not view.resolve("$__mutation_evidence")["identity"].get("frame_id")
    with pytest.raises(ValueError, match="unknown or invalid"):
        view.resolve('$["' + stored(restored, "mutation_attempt")[-1][0] + '"]')


def test_pending_async_mutation_blocks_new_frame_and_correlated_result_resolves_it():
    registry = OperationRegistry()
    calls = []
    registry.register(
        Operation(
            "write",
            lambda args, ident: calls.append(ident)
            or {"status": "waiting", "execution_id": "request"},
            {"tenant": "str", "target": "str", "value": "str", "token": "str"},
            reply_event_type="done",
            confirmed_effects=lambda args, result: ({"target": args["target"]},),
            mutation_identity=identity,
        )
    )
    controller = Controller({Call: OperationExecutor(registry)})
    first = invoke(controller)
    assert first.status.value == "waiting"
    assert (
        invoke(controller).error.code == "mutation_outcome_unresolved"
        and len(calls) == 1
    )
    snapshot = json.loads(json.dumps(controller.snapshot()))
    controller = Controller.from_snapshot(snapshot, {Call: OperationExecutor(registry)})
    controller.deliver_external_result(
        first.id, ExternalResult("request", {"done": True})
    )
    controller.run()
    assert (
        invoke(controller).error.code == "mutation_already_applied" and len(calls) == 1
    )


def test_parent_receives_uncertainty_without_undeclared_executable_recovery_bindings():
    _, registry, _, calls = setup()

    class Model:
        context = None

        def decide(self, context):
            if not context["execution_records"]:
                return ExecuteProgram(Call("write", ARGS))
            if len(context["execution_records"]) == 1:
                return ExecuteProgram(Call("write", ARGS))
            self.context = context
            return FinishGoal({})

    model = Model()
    agent = TulgaAgent(model, registry)
    root = agent.submit("Attempt and explicitly recover")
    agent.advance()
    assert agent.inspect(root)["status"] == "completed" and len(calls) == 1
    recovery = model.context["execution_records"][-1]["recovery"]
    assert (
        recovery["verification_required_before_retry"] and recovery["prior_attempt_ref"]
    )
    assert not model.context["information"]


def test_declared_external_mutation_without_identity_is_rejected_before_dispatch():
    calls = []
    registry = OperationRegistry()
    registry.register(
        Operation(
            "write", lambda *args: calls.append(1), execution_type="external_mutation"
        )
    )
    controller = Controller({Call: OperationExecutor(registry)})
    failure = invoke(controller, args={})
    assert failure.error.code == "mutation_contract_required" and not calls


def test_reference_grounding_precedes_identity_and_evidence_is_not_executable_data():
    _, registry, _, calls = setup()
    observed = []

    def check_identity(args):
        observed.append(deepcopy(args))
        return identity(args)

    registry.operations["write"] = replace(
        registry.operations["write"], mutation_identity=check_identity
    )

    class Model:
        def decide(self, context):
            if len(context["execution_records"]) < 2:
                return ExecuteProgram(
                    Call("write", {name: "$" + name for name in ARGS})
                )
            return FinishGoal({})

    agent = TulgaAgent(Model(), registry)
    root = agent.submit("Use exact scoped arguments", inputs=ARGS)
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    assert observed == [ARGS, ARGS] and len(calls) == 1
    assert set(agent._controller.frames[root].bindings) == set(ARGS)


def test_unknown_verification_is_retained_but_rechecked_after_new_observation():
    controller, _, _, calls = setup()
    invoke(controller)
    assert invoke(controller).error.code == "mutation_outcome_unresolved"
    assert stored(controller, "mutation_verification")[0][1]["status"] == "unknown"
    inspect_target(controller)
    assert invoke(controller).status.value == "completed" and len(calls) == 2
    statuses = [
        record["status"] for _, record in stored(controller, "mutation_verification")
    ]
    assert statuses == ["unknown", "safe_to_retry"]


def test_declared_identity_is_type_sensitive_and_mapping_order_independent():
    registry = OperationRegistry()
    calls = []

    def write(args, invocation):
        calls.append(args)
        raise RuntimeError("unknown")

    registry.register(
        Operation(
            "write",
            write,
            {"key": "json"},
            mutation_identity=lambda args: (
                {"key": args["key"], "scope": {"b": 2, "a": 1}}
                if len(calls) % 2
                else {"scope": {"a": 1, "b": 2}, "key": args["key"]}
            ),
        )
    )
    controller = Controller({Call: OperationExecutor(registry)})
    invoke(controller, args={"key": 1})
    assert (
        invoke(controller, args={"key": 1}).error.code == "mutation_outcome_unresolved"
    )
    assert (
        invoke(controller, args={"key": True}).error.code
        == "operation_execution_failed"
    )
    assert len(calls) == 2


@pytest.mark.parametrize(
    "bad_identity",
    [
        None,
        {},
        {"scope": "x"},
        {"scope": "", "key": "x"},
        {"scope": "x", "key": float("nan")},
        {"scope": object(), "key": "x"},
    ],
)
def test_invalid_identity_contract_is_rejected_before_dispatch(bad_identity):
    controller, registry, _, calls = setup()
    registry.operations["write"] = replace(
        registry.operations["write"], mutation_identity=lambda args: bad_identity
    )
    frame = invoke(controller)
    assert frame.error.code == "invalid_mutation_contract" and not calls


def test_old_evidence_cannot_be_cited_by_a_verification_callback():
    controller, registry, _, calls = setup()
    old = inspect_target(controller)
    invoke(controller)
    registry.operations["write"] = replace(
        registry.operations["write"],
        verify_mutation=lambda *args: {
            "status": "safe_to_retry",
            "evidence_refs": [old.output_refs["result"]],
        },
    )
    assert (
        invoke(controller).error.code == "invalid_mutation_verification"
        and len(calls) == 1
    )


def test_async_known_no_effect_failure_permits_a_fresh_attempt():
    from tulga.core import ExecutionError

    calls = []
    registry = OperationRegistry()
    registry.register(
        Operation(
            "write",
            lambda args, ident: calls.append(ident)
            or {"status": "waiting", "execution_id": ident},
            {"tenant": "str", "target": "str", "value": "str", "token": "str"},
            reply_event_type="done",
            mutation_identity=identity,
        )
    )
    controller = Controller({Call: OperationExecutor(registry)})
    first = invoke(controller)
    controller.deliver_external_result(
        first.id,
        ExternalResult(
            first.execution_state.invocation_id,
            error=ExecutionError(
                "not_dispatched", "backend established no effect", effect_status="none"
            ),
        ),
    )
    controller.run()
    assert invoke(controller).status.value == "waiting" and len(calls) == 2


def test_backend_contract_hooks_reach_generic_enforcement():
    from tulga.core import registry_from_backend

    class Backend:
        calls = 0

        def list_capabilities(self):
            return [
                {
                    "name": "write",
                    "inputs": {"target": "str"},
                    "execution_type": "external_mutation",
                    "mutation_identity": True,
                    "mutation_verification": True,
                }
            ]

        def validate(self, name, args):
            return args

        def execute(self, name, args, invocation):
            self.calls += 1
            raise RuntimeError("unknown outcome")

        def mutation_identity(self, name, args):
            assert name == "write"
            return {"scope": "test", "key": args["target"]}

        def verify_mutation(self, name, args, attempt, observations):
            assert name == "write"
            return {"status": "unknown", "evidence_refs": []}

    backend = Backend()
    controller = Controller({Call: OperationExecutor(registry_from_backend(backend))})
    invoke(controller, args={"target": "one"})
    assert (
        invoke(controller, args={"target": "one"}).error.code
        == "mutation_outcome_unresolved"
    )
    assert backend.calls == 1
    backend.verify_mutation = None
    with pytest.raises(ValueError, match="declared verify_mutation rule is missing"):
        registry_from_backend(backend)


def test_sorted_snapshot_keys_do_not_change_attempt_or_verification_chronology():
    controller, registry, _, calls = setup(fail_count=2)
    invoke(controller)
    inspect_target(controller)
    invoke(controller)  # Safe proof was consumed by another uncertain attempt.
    snapshot = json.loads(json.dumps(controller.snapshot(), sort_keys=True))
    restored = Controller.from_snapshot(
        snapshot, {Call: OperationExecutor(registry), Plan: ScriptInterpreter()}
    )
    assert (
        invoke(restored).error.code == "mutation_outcome_unresolved" and len(calls) == 2
    )
    inspect_target(restored)
    assert invoke(restored).status.value == "completed" and len(calls) == 3


def test_aliasing_old_observation_does_not_make_verification_fresh():
    _, registry, _, calls = setup()

    class Model:
        def decide(self, context):
            count = len(context["execution_records"])
            if count == 0:
                return ExecuteProgram(
                    Call("inspect_target", {"tenant": "one", "target": "record"})
                )
            if count in (1, 3):
                return ExecuteProgram(Call("write", ARGS))
            if count == 2:
                binding = "$" + next(iter(context["information"]))
                return ExecuteProgram(
                    Plan("copy = prior\nreturn copy", inputs={"prior": binding})
                )
            return FinishGoal({})

    agent = TulgaAgent(Model(), registry)
    root = agent.submit("Retain an older result without refreshing its evidence time")
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    retry = agent._controller.children(root)[-1]
    assert retry.error.code == "mutation_outcome_unresolved" and len(calls) == 1


def test_verifier_observations_remain_chronological_after_sorted_restore():
    controller, registry, state, calls = setup()
    invoke(controller)
    inspect_target(
        controller
    )  # Absent, then a later authoritative observation says applied.
    state[("one", "record")] = "desired"
    inspect_target(controller)
    restored = Controller.from_snapshot(
        json.loads(json.dumps(controller.snapshot(), sort_keys=True)),
        {Call: OperationExecutor(registry)},
    )
    assert invoke(restored).error.code == "mutation_already_applied" and len(calls) == 1


def test_internal_evidence_binding_does_not_overwrite_explicit_input():
    registry = OperationRegistry()
    registry.register(
        Operation(
            "write",
            lambda args, ident: args["__mutation_evidence"],
            {"__mutation_evidence": "str"},
            mutation_identity=lambda args: {
                "scope": "test",
                "key": args["__mutation_evidence"],
            },
        )
    )
    controller = Controller({Call: OperationExecutor(registry)})
    first = invoke(controller, args={"__mutation_evidence": "user-data"})
    view = controller._information_view(first.id)
    assert view.resolve("$__mutation_evidence") == "user-data"
    assert (
        invoke(controller, args={"__mutation_evidence": "user-data"}).error.code
        == "mutation_outcome_unresolved"
    )


def test_an_alias_capability_cannot_bypass_an_unresolved_effect_identity():
    controller, registry, _, calls = setup()
    registry.register(replace(registry.operations["write"], name="write_alias"))
    invoke(controller)
    assert (
        invoke(controller, name="write_alias").error.code
        == "mutation_outcome_unresolved"
    )
    assert len(calls) == 1
    inspect_target(controller)
    assert (
        invoke(controller, name="write_alias").status.value == "completed"
        and len(calls) == 2
    )
    assert (
        invoke(controller).error.code == "mutation_already_applied" and len(calls) == 2
    )
