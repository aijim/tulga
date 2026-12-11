import json
import unittest

from tulga.contracts.programs import Call, Goal, Plan
from tulga.contracts.frames import (
    CallState,
    ExecutionError,
    Frame,
    FrameStatus,
    PlanState,
    WaitCondition,
    validate_transition,
)
from tulga.contracts.events import ChildCompleted
from tulga.contracts.transitions import Complete, Spawn, Transition, Wait
from tulga.contracts.values import as_dict


class RuntimeContractTests(unittest.TestCase):
    def test_programs_are_deeply_immutable_and_serializable(self):
        arguments = {"payload": {"items": [1, 2]}}
        call = Call("lookup", arguments)
        goal = Goal("Assess result", {"result": call.arguments["payload"]})
        plan = Plan("return value", {"goal": goal.inputs})

        arguments["payload"]["items"].append(3)
        self.assertEqual(call.arguments["payload"]["items"], (1, 2))
        with self.assertRaises(TypeError):
            call.arguments["payload"]["items"] += (3,)

        encoded = json.dumps(as_dict(plan), sort_keys=True)
        self.assertIn('"script": "return value"', encoded)
        self.assertEqual(as_dict(call)["arguments"]["payload"]["items"], [1, 2])

    def test_frame_relationship_and_mechanism_state_are_serializable(self):
        root = Frame("root", None, "program-root", execution_state=CallState(attempt=1))
        child = Frame(
            "child",
            root.id,
            "program-child",
            inputs={"source": {"value_ref": "v1"}},
            execution_state=PlanState(
                program_counter=4,
                control_stack=({"loop": 1},),
                pending_assignment="result",
            ),
        )
        self.assertEqual(child.parent_id, root.id)
        self.assertEqual(child.inputs["source"]["value_ref"], "v1")
        self.assertEqual(as_dict(child)["execution_state"]["program_counter"], 4)
        self.assertEqual(as_dict(child)["status"], "ready")

    def test_legal_lifecycle_transitions_and_terminal_protection(self):
        validate_transition(FrameStatus.READY, FrameStatus.RUNNING)
        validate_transition(FrameStatus.RUNNING, FrameStatus.WAITING)
        validate_transition(FrameStatus.WAITING, FrameStatus.READY)
        validate_transition(FrameStatus.RUNNING, FrameStatus.FAILED)
        validate_transition(FrameStatus.READY, FrameStatus.CANCELLED)
        with self.assertRaises(ValueError):
            validate_transition(FrameStatus.READY, FrameStatus.COMPLETED)
        with self.assertRaises(ValueError):
            validate_transition(FrameStatus.COMPLETED, FrameStatus.READY)

    def test_outcomes_and_resume_events_are_typed(self):
        child = Call("fetch", {"id": {"value_ref": "customer"}})
        transition = Transition(
            next_state=CallState(invocation_id="inv-1", attempt=1),
            outcome=Spawn(child),
        )
        self.assertEqual(transition.outcome.program.operation, "fetch")
        self.assertEqual(
            ChildCompleted("child", {"value": {"value_ref": "v2"}}).outputs["value"][
                "value_ref"
            ],
            "v2",
        )
        self.assertEqual(
            Wait(WaitCondition("external", {"source": "backend"})).condition.kind,
            "external",
        )
        self.assertEqual(
            as_dict(Complete({"answer": {"value_ref": "v3"}}))["outputs"]["answer"][
                "value_ref"
            ],
            "v3",
        )
        self.assertEqual(
            as_dict(ExecutionError("validation", "bad input"))["code"], "validation"
        )


if __name__ == "__main__":
    unittest.main()
