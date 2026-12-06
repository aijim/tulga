# Inspection and tracing

Inspection is intended to explain what the runtime recorded: task state, events, decisions, action results and provenance. It is not an independent evaluator of whether the agent accomplished the user's goal.

## Available views

- `StatefulAgent.inspect()` returns frame summaries, active and archived bindings, inbox and subscriptions, timers, blocked frames, decision and failure records, transitions, budgets and recorded input/output usage.
- `WorkplaceEventAgent.inspect()` adds the workplace state: pending actions, frame queues, timeline, backend state and related execution records. Skill plans, steps, traces and inference budgets live in runtime agent state under `__skills__`.
- [`SnapshotViews`](../tulga/runtime/unified/storage.py) separates logical current-state and history views. These are derived from one runtime snapshot, not independently durable database tables.
- `python -m runtime.unified.inspect SNAPSHOT` prints a JSON summary of a saved snapshot. It can reveal sensitive values; use only in a controlled environment.

Stable frame, binding, event and execution identifiers connect records. A binding's provenance can reference its producing action, an observation, a shared data object or source bindings; follow those references to inspect the evidence. Completed frames archive their histories and non-exported bindings, so inspecting only active context can miss earlier evidence.

## Interpretation of records

Decision traces record model usage when the provider returns it. Missing usage is not zero cost. A rejected proposal is evidence of a validation failure, not proof of a tool side effect. An action receipt or an event marked delivered establishes a runtime transition, not the semantic correctness of a result. Likewise, a timer or timeout is not a user reply.

The recorded v8 equipment audit classifies 47 model invocations in the separate experiment repository. Its locally estimated repeated-component tokens are not provider-billed attribution and do not prove those components can all be removed. The later HR task has its own four-condition comparison in that repository; those single runs differ in planning and host setup and do not establish broad superiority.

Diagnostic redaction is best effort and removes some original prompt and response content. Raw snapshots and artifacts remain sensitive and unencrypted. See [persistence and operations](persistence-and-operations.md) and [SECURITY_REMEDIATION.md](operations/SECURITY_REMEDIATION.md) before sharing traces.

## Scoped binding inspection

The workplace `inspect_binding` capability accepts a binding ID, operation and JSON-object string in `options`. It resolves the binding through the current task's existing authorization checks. Its result is limited to 16,000 serialized JSON bytes; an oversized result raises an error, so the caller must request a narrower view. `describe`, `schema`, `preview` and `full` use `{}`. `field` accepts `path`, `offset` and `limit` (1–4,000; default 1,000). `rows` accepts the same keys with a 1–100 limit (default 10); `filter` additionally requires `field` and `equals`, using exact typed equality. `aggregate` accepts `path`, `operation` (`count`, `sum`, `min`, `max`) and, except for count, a numeric `field`. `search` requires a nonempty `query` and accepts `path`; it returns up to 20 case-insensitive matches. Offsets default to zero. `field` slices strings and lists; for scalar values it returns the selected value.

A path is an array of object keys and list indexes. An explicitly supplied path, including `[]`, is always used as written. For `rows`, `filter` and `aggregate`, if the path is omitted and the value matches the existing `schema`/`rows` table shape, the operation selects the logical rows automatically. Other objects still require an explicit path to their list. Filtering and aggregation options reject unsupported keys; errors identify the supported options instead of guessing alternative names. Numeric aggregation currently accepts JSON integers and floats, not the decimal strings used by some table operations. A sum containing floats is returned as a decimal string; count and other numeric results retain their corresponding JSON representation.

These operations do not grant access to a binding. A task still needs authorization to resolve it, and inspection is not a substitute for a fresh external acquisition. The reactive repeat guard does not repeat an identical failed action; its feedback distinguishes registered read-only actions from actions that may have external effects.
