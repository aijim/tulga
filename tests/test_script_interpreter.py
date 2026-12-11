import json
import unittest

from tulga.core import Call, Complete, Controller, Goal, Plan, ScriptInterpreter
from tulga.contracts.frames import CallState, FrameStatus
from tulga.contracts.transitions import Transition
from tulga.contracts.values import as_dict


class DeterministicCallMechanism:
    def advance(self, frame, state, resume_event, information):
        program = frame.program
        value = program.arguments.get("value", 1)
        return Transition(CallState(attempt=1), Complete({"result": value * 2}))


class DeterministicGoalMechanism:
    def advance(self, frame, state, resume_event, information):
        return Transition(CallState(), Complete({"result": "goal-result"}))


class ScriptInterpreterTests(unittest.TestCase):
    def controller(self):
        interpreter = ScriptInterpreter(max_steps=100, max_iterations=10)
        return Controller(
            {
                Plan: interpreter,
                Call: DeterministicCallMechanism(),
                Goal: DeterministicGoalMechanism(),
            }
        )

    def test_sequential_call_and_serialized_suspension(self):
        controller = self.controller()
        root = controller.submit(
            Plan("value = call('double', value=2)\nreturn value"), frame_id="root"
        )
        controller.step()
        self.assertEqual(controller.frames[root].status, FrameStatus.WAITING)
        json.dumps(as_dict(controller.frames[root].execution_state))
        controller.step()
        controller.step()
        self.assertEqual(controller.frames[root].status, FrameStatus.COMPLETED)

    def test_bounded_iteration_and_conditional_use_same_child_runtime(self):
        script = (
            "results = []\n"
            "for item in items:\n"
            "    result = call('double', value=item)\n"
            "    results = append(results, result)\n"
            "if len(results) == 2:\n"
            "    return results\n"
            "else:\n"
            "    return []\n"
        )
        # len() is intentionally not part of the restricted language; verify
        # rejection rather than accidentally exposing arbitrary calls.
        controller = self.controller()
        root = controller.submit(Plan(script, {"items": [1, 2]}), frame_id="root")
        controller.run(20)
        self.assertEqual(controller.frames[root].status, FrameStatus.FAILED)

        script = (
            "results = []\n"
            "for item in items:\n"
            "    result = call('double', value=item)\n"
            "    results = append(results, result)\n"
            "return results\n"
        )
        controller = self.controller()
        root = controller.submit(Plan(script, {"items": [1, 2]}), frame_id="root")
        controller.run(20)
        self.assertEqual(controller.frames[root].status, FrameStatus.COMPLETED)

    def test_nested_goal_and_ast_rejection(self):
        controller = self.controller()
        root = controller.submit(
            Plan("answer = goal('evaluate')\nreturn answer"), frame_id="root"
        )
        controller.run(10)
        self.assertEqual(controller.frames[root].status, FrameStatus.COMPLETED)
        self.assertEqual(len(controller.children(root)), 1)
        self.assertIsInstance(
            controller.programs[controller.frames[root].program_id], Plan
        )

        controller = self.controller()
        root = controller.submit(Plan("import os\nreturn 1"), frame_id="bad")
        controller.step()
        self.assertEqual(controller.frames[root].status, FrameStatus.FAILED)
        self.assertEqual(controller.frames[root].error.code, "script_error")


if __name__ == "__main__":
    unittest.main()
