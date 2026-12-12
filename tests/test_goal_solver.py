import unittest

from tulga.core import (
    Call,
    Controller,
    ExecuteProgram,
    FinishGoal,
    Goal,
    GoalSolver,
    OutputContract,
    Plan,
)
from tulga.contracts.frames import CallState, FrameStatus, GoalState
from tulga.contracts.transitions import Complete, Transition
from tulga.core.information_manager import InformationView


class ScriptedModel:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.contexts = []

    def decide(self, context):
        self.contexts.append(context)
        return self.responses.pop(0)


class GoalSolverTests(unittest.TestCase):
    def test_goal_can_spawn_call_and_finish_after_child_result(self):
        model = ScriptedModel(
            ExecuteProgram(Call("lookup", {"key": "answer"})),
            FinishGoal({"result": 42}),
        )
        solver = GoalSolver(model)

        class CallMechanism:
            def advance(self, frame, state, resume_event, information):
                return Transition(CallState(attempt=1), Complete({"result": 42}))

        controller = Controller({Goal: solver, Call: CallMechanism()})
        root = controller.submit(
            Goal("answer", output_contract=OutputContract("int")), frame_id="root"
        )
        controller.step()
        self.assertEqual(controller.frames[root].status, FrameStatus.WAITING)
        controller.step()
        controller.step()
        self.assertEqual(controller.frames[root].status, FrameStatus.COMPLETED)
        self.assertEqual(len(model.contexts), 2)
        self.assertIsNotNone(model.contexts[1]["resume_event"])

    def test_plan_selection_is_just_an_execute_program_decision(self):
        plan = Plan("return 1")
        model = ScriptedModel(ExecuteProgram(plan))
        solver = GoalSolver(model)
        goal = Goal("use a deterministic plan")
        frame = type("FrameView", (), {"program": goal})()
        transition = solver.advance(frame, GoalState(), None, InformationView())
        self.assertEqual(transition.outcome.program, plan)

    def test_invalid_grounding_and_output_contract_are_recoverable_rejections(self):
        invalid_model = ScriptedModel({"kind": "execute"})
        solver = GoalSolver(invalid_model)
        controller = Controller({Goal: solver})
        frame = controller.submit(Goal("invalid"), frame_id="invalid")
        controller.step()
        self.assertEqual(controller.frames[frame].status, FrameStatus.READY)
        self.assertIsNone(controller.frames[frame].error)
        self.assertTrue(controller.frames[frame].execution_state.preparation_error)

        wrong_output = GoalSolver(ScriptedModel(FinishGoal({"result": "not an int"})))
        controller = Controller({Goal: wrong_output})
        frame = controller.submit(
            Goal("typed", output_contract=OutputContract("int")), frame_id="typed"
        )
        controller.step()
        self.assertEqual(controller.frames[frame].status, FrameStatus.READY)

    def test_context_preserves_constraints_completion_and_execution_records(self):
        model = ScriptedModel(
            ExecuteProgram(Call("lookup", {"key": "answer"})),
            FinishGoal({"result": 42}),
        )
        solver = GoalSolver(model)

        class CallMechanism:
            def advance(self, frame, state, resume_event, information):
                return Transition(
                    CallState(invocation_id="lookup-result", attempt=1),
                    Complete({"result": 42}),
                )

        controller = Controller({Goal: solver, Call: CallMechanism()})
        controller.submit(
            Goal(
                "answer",
                constraints=("use documented operations",),
                completion_contract={"required_operations": ["lookup"]},
            ),
            frame_id="root",
        )
        controller.step()
        controller.step()
        controller.step()
        self.assertEqual(
            model.contexts[0]["constraints"], ["use documented operations"]
        )
        self.assertEqual(model.contexts[0]["goal"], "answer")
        self.assertEqual(
            model.contexts[0]["completion_contract"],
            {"required_operations": ["lookup"]},
        )
        self.assertEqual(
            model.contexts[1]["execution_records"][0]["operation"], "lookup"
        )
        self.assertEqual(
            model.contexts[1]["execution_records"][0]["status"], "succeeded"
        )
        self.assertEqual(
            model.contexts[1]["execution_records"][0]["arguments"], {"key": "answer"}
        )
        self.assertEqual(
            model.contexts[1]["execution_records"][0]["result_id"], "lookup-result"
        )


if __name__ == "__main__":
    unittest.main()
