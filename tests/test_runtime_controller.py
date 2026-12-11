import unittest

from tulga.contracts.programs import Call, Goal
from tulga.contracts.frames import CallState, ExecutionError, FrameStatus, WaitCondition
from tulga.contracts.events import ChildCompleted, ExternalResult
from tulga.contracts.transitions import (
    Complete,
    Continue,
    Fail,
    Spawn,
    Transition,
    Wait,
)
from tulga.core.controller.controller import Controller


class RootGoalMechanism:
    def advance(self, frame, state, resume_event, information):
        if resume_event is None:
            return Transition(CallState(), Spawn(Call("lookup", {"key": "answer"})))
        if isinstance(resume_event, ChildCompleted):
            return Transition(CallState(), Complete(resume_event.outputs))
        raise AssertionError(f"unexpected resume event: {resume_event!r}")


class CallMechanism:
    def advance(self, frame, state, resume_event, information):
        return Transition(CallState(attempt=1), Complete({"value": 42}))


class WaitingCallMechanism:
    def advance(self, frame, state, resume_event, information):
        if resume_event is None:
            return Transition(
                CallState(), Wait(WaitCondition("external", {"kind": "reply"}))
            )
        if isinstance(resume_event, ExternalResult):
            return Transition(
                CallState(attempt=1), Complete({"value": resume_event.result})
            )
        raise AssertionError(f"unexpected resume event: {resume_event!r}")


class FailingCallMechanism:
    def advance(self, frame, state, resume_event, information):
        return Transition(
            CallState(attempt=1),
            Fail(ExecutionError("known_failure", "operation failed")),
        )


class RuntimeControllerTests(unittest.TestCase):
    def test_sequential_spawn_completion_and_parent_resume(self):
        controller = Controller(
            {Goal: RootGoalMechanism(), Call: CallMechanism()},
            max_frames=4,
            max_depth=2,
        )
        root = controller.submit(Goal("answer the question"), frame_id="root")

        first = controller.step()
        self.assertEqual(first.status, "advanced")
        self.assertEqual(controller.frames[root].status, FrameStatus.WAITING)
        children = controller.children(root)
        self.assertEqual(len(children), 1)
        self.assertEqual(children[0].parent_id, root)

        controller.step()
        self.assertEqual(
            controller.frames[children[0].id].status, FrameStatus.COMPLETED
        )
        self.assertEqual(controller.frames[root].status, FrameStatus.READY)
        self.assertIsInstance(controller.pending_resume_events[root], ChildCompleted)

        controller.step()
        self.assertEqual(controller.frames[root].status, FrameStatus.COMPLETED)
        self.assertEqual(len(controller.children(root)), 1)

    def test_external_wait_and_resume_event(self):
        controller = Controller({Call: WaitingCallMechanism()})
        frame_id = controller.submit(Call("wait_for_reply"), frame_id="waiting")
        controller.step()
        self.assertEqual(controller.frames[frame_id].status, FrameStatus.WAITING)
        controller.deliver_external_result(
            frame_id, ExternalResult("execution-1", "done")
        )
        self.assertEqual(controller.frames[frame_id].status, FrameStatus.READY)
        controller.step()
        self.assertEqual(controller.frames[frame_id].status, FrameStatus.COMPLETED)

    def test_failure_is_structured_and_cancellation_propagates(self):
        controller = Controller({Call: FailingCallMechanism()})
        failed = controller.submit(Call("fail"), frame_id="failed")
        controller.step()
        self.assertEqual(controller.frames[failed].status, FrameStatus.FAILED)
        self.assertEqual(controller.frames[failed].error.code, "known_failure")

        parent = controller.submit(Call("parent"), frame_id="parent")
        child = controller.create_frame(
            Call("child"), parent_id=parent, frame_id="child"
        )
        controller.cancel(parent, "caller requested cancellation")
        self.assertEqual(controller.frames[parent].status, FrameStatus.CANCELLED)
        self.assertEqual(controller.frames[child].status, FrameStatus.CANCELLED)
        with self.assertRaises(ValueError):
            controller.cancel(parent, "again")

    def test_frame_and_depth_budgets_are_not_bypassed_by_children(self):
        controller = Controller(max_frames=2, max_depth=1)
        root = controller.submit(Call("root"), frame_id="root")
        controller.create_frame(Call("child"), parent_id=root, frame_id="child")
        with self.assertRaises(RuntimeError):
            controller.create_frame(Call("too-many"), parent_id=root)
        with self.assertRaises(RuntimeError):
            controller.create_frame(Call("too-deep"), parent_id="child")


if __name__ == "__main__":
    unittest.main()
