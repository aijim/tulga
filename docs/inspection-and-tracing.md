# Inspection and tracing

Inspection is intended to explain what the runtime recorded: task state, events, decisions, action results and provenance. It is not an independent evaluator of whether the agent accomplished the user's goal.

## Available views

- `StatefulAgent.inspect()` returns frame summaries, active and archived bindings, inbox and subscriptions, timers, blocked frames, decision and failure records, transitions, budgets and recorded input/output usage.
- `WorkplaceEventAgent.inspect()` adds the workplace state: pending actions, frame queues, timeline, backend state and related execution records. Skill plans, steps, traces and inference budgets live in runtime agent state under `__skills__`.
- [`SnapshotViews`](../runtime/unified/storage.py) separates logical current-state and history views. These are derived from one runtime snapshot, not independently durable database tables.
- `python -m runtime.unified.inspect SNAPSHOT` prints a JSON summary of a saved snapshot. It can reveal sensitive values; use only in a controlled environment.

Stable frame, binding, event and execution identifiers connect records. A binding's provenance can reference its producing action, an observation, a shared data object or source bindings; follow those references to inspect the evidence. Completed frames archive their histories and non-exported bindings, so inspecting only active context can miss earlier evidence.

## Interpretation of records

Decision traces record model usage when the provider returns it. Missing usage is not zero cost. A rejected proposal is evidence of a validation failure, not proof of a tool side effect. An action receipt or an event marked delivered establishes a runtime transition, not the semantic correctness of a result. Likewise, a timer or timeout is not a user reply.

The recorded v8 equipment audit classifies 47 model invocations in [WORKPLACE_DECISION_AUDIT.md](../research/procedural-execution/WORKPLACE_DECISION_AUDIT.md). Its locally estimated repeated-component tokens are not provider-billed attribution and do not prove those components can all be removed. The later HR task has its own four-condition comparison in [WORKPLACE_AUTONOMOUS_EVALUATION.md](../research/benchmarks/WORKPLACE_AUTONOMOUS_EVALUATION.md); those single runs differ in planning and host setup and do not establish broad superiority.

Diagnostic redaction is best effort and removes some original prompt and response content. Raw snapshots and artifacts remain sensitive and unencrypted. See [persistence and operations](persistence-and-operations.md) and [SECURITY_REMEDIATION.md](operations/SECURITY_REMEDIATION.md) before sharing traces.
