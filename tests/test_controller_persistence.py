import json
import tempfile
import unittest
from pathlib import Path

from tulga.core import (
    Call,
    Complete,
    Controller,
    ControllerEventManager,
    ExternalResult,
    FrameStatus,
    Goal,
    Plan,
    ScriptInterpreter,
)
from tulga.contracts.frames import CallState, WaitCondition
from tulga.contracts.transitions import Transition, Wait


class PersistedCallMechanism:
    def advance(self, frame, state, resume_event, information):
        return Transition(CallState(attempt=1), Complete({"result": 8}))


class WaitingMechanism:
    def advance(self, frame, state, resume_event, information):
        if resume_event is None:
            return Transition(
                CallState(),
                Wait(
                    WaitCondition(
                        "external_event",
                        {"event_type": "reply", "match": {"correlation_id": "c1"}},
                    )
                ),
            )
        return Transition(
            CallState(attempt=1), Complete({"result": resume_event.payload["value"]})
        )


class ControllerPersistenceTests(unittest.TestCase):
    def test_snapshot_round_trip_preserves_goal_completion_requirements(self):
        controller = Controller()
        controller.submit(
            Goal("complete", completion_contract={"required_operations": ["submit"]})
        )
        snapshot = controller.snapshot()
        self.assertEqual(Controller.from_snapshot(snapshot).snapshot(), snapshot)

    def test_nested_plan_checkpoint_restores_continuation(self):
        mechanisms = {Plan: ScriptInterpreter(), Call: PersistedCallMechanism()}
        controller = Controller(mechanisms)
        root = controller.submit(Plan("x = call('value')\nreturn x"), frame_id="root")
        controller.step()
        self.assertEqual(controller.frames[root].status, FrameStatus.WAITING)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "controller.json"
            controller.save(path)
            restored = Controller.load(path, mechanisms)
            self.assertEqual(restored.frames[root].status, FrameStatus.WAITING)
            self.assertEqual(len(restored.children(root)), 1)
            current = restored.frame_view(restored.frames[root])
            self.assertEqual(
                current.frame.execution_records[0]["arguments"].to_dict(), {}
            )
            restored.run(10)
            self.assertEqual(restored.frames[root].status, FrameStatus.COMPLETED)
            self.assertEqual(restored.frames[root].outputs["result"], 8)
            record = restored.frames[root].execution_records[0]
            self.assertEqual(record["result_id"], record["id"])

    def test_event_deduplication_out_of_order_delivery_and_waiting_cancellation(self):
        controller = Controller({Call: WaitingMechanism()})
        manager = ControllerEventManager(controller)
        frame = controller.submit(Call("wait"), frame_id="wait")

        self.assertTrue(
            manager.receive(
                {"id": "reply-1", "type": "reply", "correlation_id": "c1", "value": 7}
            )
        )
        self.assertEqual(manager.process_pending(), [])
        controller.step()
        self.assertEqual(manager.process_pending(), [frame])
        self.assertFalse(
            manager.receive(
                {"id": "reply-1", "type": "reply", "correlation_id": "c1", "value": 7}
            )
        )
        controller.step()
        self.assertEqual(controller.frames[frame].status, FrameStatus.COMPLETED)

        cancelled = controller.submit(Call("wait"), frame_id="cancelled")
        controller.step()
        controller.cancel(cancelled, "cancelled by caller")
        manager.receive(
            {"id": "reply-2", "type": "reply", "correlation_id": "c1", "value": 9}
        )
        self.assertEqual(manager.process_pending(), [])
        self.assertEqual(controller.frames[cancelled].status, FrameStatus.CANCELLED)

    def test_snapshot_rejects_missing_program_and_duplicate_event_collision(self):
        controller = Controller({Call: WaitingMechanism()})
        controller.submit(Call("wait"), frame_id="root")
        snapshot = controller.snapshot()
        snapshot["frames"]["root"]["program_id"] = "missing"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.json"
            path.write_text(json.dumps(snapshot), encoding="utf-8")
            with self.assertRaises(ValueError):
                Controller.load(path, {Call: WaitingMechanism()})

        manager = ControllerEventManager(controller)
        manager.receive({"id": "same", "type": "reply", "value": 1})
        with self.assertRaises(ValueError):
            manager.receive({"id": "same", "type": "reply", "value": 2})


if __name__ == "__main__":
    unittest.main()
