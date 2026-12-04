# Execution

The host chooses an execution strategy explicitly; there is no automatic mode selector.

- **Reactive:** `submit(..., execution_mode="reactive")` selects one action or response at a time in a root frame. It does not require initial task decomposition. Its default prompt includes visible binding views and recent execution history.
- **Autonomous:** `submit(..., execution_mode="autonomous")` asks the skill planner to compose registered skills and native actions. Plan fragments, dependencies, validation and bounded recovery use the existing skill executor.
- **Configured:** `execute(...)` installs a host-provided plan or invokes a trusted workflow factory. This verifies runtime behavior; it is not evidence of autonomous planning.

Frames can be active, waiting, completed, blocked or cancelled. The event manager correlates observations and timers with waiting work; unrelated runnable frames can proceed. A host must poll integrations or deliver events, call `advance`, and save snapshots. A deadline is checked between operations; an in-flight side effect may not stop at the deadline.

Completion contracts check declared structural or deterministic requirements where supported. Plan completion does not prove that the original natural-language goal is satisfied. Recovery is bounded, and retries of uncertain external side effects require reconciliation. Details: [workflow control](workflow-control.md), [events](events.md), [actions and skills](actions-and-skills.md), and [persistence](persistence-and-operations.md).
