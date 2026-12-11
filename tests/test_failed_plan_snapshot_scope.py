"""Restore explicitly published recovery outputs without weakening frame scope."""

from copy import deepcopy
import pytest
from tulga.core import (
    Call,
    Controller,
    ExecuteProgram,
    FinishGoal,
    Goal,
    Operation,
    OperationExecutor,
    OperationRegistry,
    Plan,
    ScriptInterpreter,
)
from tulga.core.controller.goal_solver import GoalSolver
from tulga.core.information_manager import output_binding_id
from tulga.contracts.values import thaw


def published_recovery():
    registry = OperationRegistry()
    registry.register(Operation("read", lambda args, ident: [{"n": 7}]))

    def fail(args, ident):
        raise ValueError("recorded read failure")

    registry.register(Operation("fail", fail))

    class Model:
        def decide(self, context):
            if not context["execution_records"]:
                return ExecuteProgram(
                    Plan(
                        "rows = call('read')\nderived = rows[0]['n'] + 1\nprivate = 9\ncall('fail')\nreturn rows",
                        recovery_bindings=("rows", "derived"),
                    )
                )
            return FinishGoal({})

    controller = Controller(
        {
            Goal: GoalSolver(Model()),
            Plan: ScriptInterpreter(),
            Call: OperationExecutor(registry),
        }
    )
    root = controller.submit(Goal("Publish declared completed work"))
    controller.run(100)
    (child,) = controller.children(root)
    assert (
        child.status.value == "failed"
        and controller.frames[root].status.value == "completed"
    )
    for name in ("rows", "derived"):
        assert (
            controller.frames[root].bindings[output_binding_id(child.id, name)]
            == child.partial_output_refs[name]
        )
    return controller, root, child


def test_restore_after_parent_publication_keeps_identity_types_and_provenance():
    controller, root, child = published_recovery()
    snapshot = controller.snapshot()
    restored = Controller.from_snapshot(snapshot)
    assert restored.snapshot() == snapshot
    for name in ("rows", "derived"):
        reference = output_binding_id(child.id, name)
        assert restored._information_view(root).resolve("$" + reference) == thaw(
            controller.data_store.value(child.partial_output_refs[name])
        )
    assert len(restored.data_store.entries) == len(controller.data_store.entries)


@pytest.mark.parametrize(
    "tamper", ["wrong_name", "undeclared", "untransferred", "sibling"]
)
def test_restore_still_rejects_unapproved_binding_access(tamper):
    controller, root, child = published_recovery()
    snapshot = deepcopy(controller.snapshot())
    private = child.bindings["private"]
    if tamper == "wrong_name":
        snapshot["frames"][root]["bindings"]["made_up"] = child.partial_output_refs[
            "rows"
        ]
    elif tamper == "undeclared":
        snapshot["frames"][child.id]["partial_output_refs"]["private"] = private
        snapshot["frames"][root]["bindings"][
            output_binding_id(child.id, "private")
        ] = private
    elif tamper == "untransferred":
        snapshot["frames"][root]["bindings"][
            output_binding_id(child.id, "private")
        ] = private
    else:
        sibling = controller.submit(Goal("Unrelated scope"))
        snapshot = controller.snapshot()
        snapshot["frames"][sibling]["bindings"][output_binding_id(child.id, "rows")] = (
            child.partial_output_refs["rows"]
        )
    with pytest.raises(ValueError, match="outside its authorized scope"):
        Controller.from_snapshot(snapshot)
