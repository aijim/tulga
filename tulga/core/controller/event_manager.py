"""Event routing adapter for Controller-native waiting Frames."""

from __future__ import annotations

from copy import deepcopy

from tulga.contracts.events import ExternalEvent, ExternalResult
from tulga.contracts.frames import FrameStatus


class ControllerEventManager:
    """Deduplicate and route events without polling or mechanism knowledge."""

    def __init__(self, controller):
        self.controller = controller
        self.inbox: dict[str, dict] = {}

    def receive(self, event: dict) -> bool:
        if (
            not isinstance(event, dict)
            or not isinstance(event.get("id"), str)
            or not event["id"]
        ):
            raise ValueError("event id is required")
        event = deepcopy(event)
        event_id = event["id"]
        existing = self.inbox.get(event_id)
        if existing is not None:
            if existing["event"] != event:
                raise ValueError("event id collision")
            return False
        self.inbox[event_id] = {"event": event, "status": "pending"}
        return True

    def snapshot(self):
        return deepcopy(self.inbox)

    def restore(self, inbox):
        if not isinstance(inbox, dict):
            raise ValueError("event_inbox must be an object")
        restored = deepcopy(inbox)
        for event_id, entry in restored.items():
            if (
                not isinstance(entry, dict)
                or not isinstance(entry.get("event"), dict)
                or entry.get("status") not in {"pending", "delivered"}
                or entry["event"].get("id") != event_id
            ):
                raise ValueError("invalid persisted event receipt")
        self.inbox = restored

    def process_pending(self) -> list[str]:
        resumed = []
        for event_id, entry in self.inbox.items():
            if entry["status"] != "pending":
                continue
            event = entry["event"]
            frame_id = self._match(event)
            if frame_id is None:
                continue
            frame = self.controller.frames[frame_id]
            if event.get("type") == "tool_result":
                self.controller.deliver_external_result(
                    frame_id,
                    ExternalResult(
                        event.get("execution_id", event_id), event.get("result")
                    ),
                )
            else:
                self.controller.deliver_external_event(
                    frame_id,
                    ExternalEvent(event_id, event.get("type", "event"), event),
                )
            entry["status"] = "delivered"
            resumed.append(frame_id)
        return resumed

    def _match(self, event):
        for frame in self.controller.frames.values():
            if frame.status != FrameStatus.WAITING or frame.wait_condition is None:
                continue
            condition = frame.wait_condition
            if (
                condition.kind == "external_result"
                and event.get("type") == "tool_result"
            ):
                expected = condition.details.get("execution_id")
                if event.get("execution_id") == expected:
                    return frame.id
            if condition.kind == "external_event":
                if event.get("type") != condition.details.get("event_type"):
                    continue
                match = condition.details.get("match", {})
                if all(event.get(key) == value for key, value in match.items()):
                    return frame.id
        return None
