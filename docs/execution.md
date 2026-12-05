# Execution

The host chooses an execution strategy explicitly; there is no automatic mode selector.

- **Reactive:** `submit(...)` defaults to selecting one action or response at a time in a root frame. It does not require initial task decomposition. Its prompt includes all recorded execution history, scoped bindings and provenance; manageable values are visible directly. When inspection is available, values larger than 32 KiB use an explicitly partial view. Without inspection, values remain visible in full, which can exceed model context limits.
- **Autonomous:** `submit(..., execution_mode="autonomous")` asks the skill planner to compose registered skills and native actions. Plan fragments, dependencies, validation and bounded recovery use the existing skill executor.
- **Configured:** `execute(...)` installs a host-provided plan or invokes a trusted workflow factory. This verifies runtime behavior; it is not evidence of autonomous planning.

Frames can be active, waiting, completed, blocked or cancelled. The event manager correlates observations and timers with waiting work; unrelated runnable frames can proceed. A host must poll integrations or deliver events, call `advance`, and save snapshots. A deadline is checked between operations; an in-flight side effect may not stop at the deadline.

Completion contracts check declared structural or deterministic requirements where supported. Plan completion does not prove that the original natural-language goal is satisfied. Recovery is bounded, and retries of uncertain external side effects require reconciliation. Details: [workflow control](workflow-control.md), [events](events.md), [actions and skills](actions-and-skills.md), and [persistence](persistence-and-operations.md).

For procedural replanning, large binding values are shown as explicitly partial previews only when the existing scoped inspection capability is registered and the binding is visible to descendant frames. The stored value and exact `$output` transfer remain unchanged. Large failure evidence and values without that access path remain complete. The runtime does not automatically split a semantic operation that declares several large inputs; hosts can impose a prompt-size limit before model submission, at the risk of blocking necessary work.

Terminal reactive tasks may opt into a separate model-based semantic completion assessment. Its inference consumes the same task budget, respects step limits and can be restored from a snapshot. An incomplete or unverifiable assessment returns control to the reactive loop. Model judgment is fallible and does not override a failed deterministic contract; this optional mode has deterministic coverage but no live accuracy evaluation yet.

Synchronous configured native steps create their named output binding in the task before execution; successful results resolve to information objects in that binding. Dependent `$output` references therefore do not require transferring a child-owned binding. Asynchronous collection and general task-frame completion still use their existing export behavior, and completion contracts continue to inspect task-level named bindings.

The reactive controller selects registered actions; it does not directly dispatch arbitrary registered skills or configured plans. A trusted host can compose separate reactive and configured tasks through `bind_information`, including after restoring a snapshot. This host-mediated path and event-driven fixture replay are covered in the [offline hybrid evaluation](../research/benchmarks/OFFLINE_HYBRID_EXECUTION_EVALUATION.md); they do not establish automatic strategy selection or autonomous skill choice.
