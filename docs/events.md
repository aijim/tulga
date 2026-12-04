# Events and asynchronous execution

[`EventManager`](../runtime/unified/events.py) implements an in-process inbox, subscriptions and timers. The host or adapter delivers external observations; the manager performs deterministic matching and resumes a waiting frame when a subscription matches.

## Event lifecycle

An `Event` contains an ID, type, timezone-aware timestamp, source, payload and optional sender, correlation ID and task ID. Supported types are `user_instruction`, `message_received`, `tool_result`, `timer`, `task_completion`, `state_change`, `execution_failure` and `user_correction`.

`receive` stores a new event. Repeating an identical event ID and payload returns false; using the same ID with different content raises an error. Subscriptions specify an event type and optional sender, correlation ID, task ID or source. Routing records an unmatched or ambiguous result rather than choosing an arbitrary frame. A matched event becomes an observation linked to the receiving frame, and its subscription is marked delivered. `fire_due` creates timer events; a caller or scheduler must advance the clock and run the manager.

## Workplace asynchronous actions

The [workplace bridge](../adapters/workplace/event_agent.py) registers backend capabilities as actions. An asynchronous request must identify an unresolved intention binding before the side effect. When a backend returns `waiting`, the bridge records a pending execution, its owning frame, arguments, continuation and deadline, then subscribes for the correlated `tool_result`. The immediate correlation record and the future reply are distinct values.

On a later `run_until_idle`, the bridge polls pending actions, receives terminal results, routes matching events, and lets the owning frame continue. Pending requests and per-frame event queues are included in the snapshot. The bridge also accepts `receive_result` and `receive_event` from its host. A late reply to a timed-out or cancelled request is retained as evidence; it is not silently treated as a successful current response.

`RocketChatReplies` accepts a sender user ID or username and filters a direct-message room by sender and time. This is weaker than a guaranteed reply-to relationship. Overlapping waits for the same sender and room are rejected by the bridge, but a late reply in a reused conversation can still be ambiguous. See [WORKPLACE_REPLY_DIAGNOSIS.md](../research/procedural-execution/WORKPLACE_REPLY_DIAGNOSIS.md).

## Operational boundaries

The event loop and workplace action lease are in process. The bridge releases its backend lease while a frame waits; browser contexts are isolated per frame, but the workspace and services are shared. Polling and backend operations are serialized, and external services are not transactional. A crash after an external side effect but before durable state is saved can cause duplicate effects. Neither timers nor external replies progress when no host process runs the scheduler.

The recorded workplace skill run demonstrated multiple waits, process restoration and out-of-order live replies. It is an engineering demonstration, not proof of general reliability. See [`test_workplace_event_agent.py`](../tests/test_workplace_event_agent.py), [`test_workplace_skill_collection.py`](../tests/test_workplace_skill_collection.py) and [WORKPLACE_EVENT_SCHEDULING.md](../research/procedural-execution/WORKPLACE_EVENT_SCHEDULING.md).
