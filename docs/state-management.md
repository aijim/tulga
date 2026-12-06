# State management

[`TaskRuntime`](../tulga/runtime/unified/core.py) holds frames, a `BindingStore`, observations, action receipts, beliefs, transition events and agent-specific state. The runtime is the authority for changes; planner text and a rendered prompt are not authoritative state.

## Bindings

A [`Binding`](../tulga/runtime/binding.py) has an ID, name, type, meaning, scope and visibility, plus resolution, validity, version, provenance and dependencies. Its storage mode is explicit: `unresolved`, `inline`, `artifact` or `shared`. An unresolved binding is not the same as a resolved binding whose value is `None`.

`TaskRuntime.create_binding` assigns the frame as the binding scope and defaults visibility to `local`; callers can explicitly choose another supported visibility. `resolve_binding` requires a valid unresolved binding in the current frame; `update_binding` supports version checks for a resolved value. The store validates values and records evidence. `local` bindings are visible to their own frame, `descendants` bindings to that frame and its descendants, and `global` bindings more broadly. Siblings cannot normally read each other's local bindings; use declared output export or explicit shared-information access.

On completion, `export_binding` transfers a declared output to the parent. Other local bindings are archived. An archived binding or frame history may be retrieved through the permitted parent/owner access or a related-history grant. This is scoped runtime visibility, not a complete identity and access management system.

## Evidence and data lifetime

Observations have stable IDs and are retained separately from action receipts. Reusing an observation ID with different content is rejected. Bindings can cite observations, actions or other source bindings in their provenance. `receipts` support idempotency-key checks inside the restored runtime; they cannot alone guarantee exactly-once execution at an external service.

The opt-in [shared-information layer](shared-information.md) separates a task's requirement and binding from the acquired data object's lifetime. An artifact-backed or shared binding can refer to a value rather than storing it inline. Exact values must remain available to the runtime even when a prompt displays only a bounded view.

`runtime.beliefs` is a simple runtime dictionary. [`runtime/belief_store.py`](../tulga/runtime/belief_store.py) and older context modules contain separate experimental belief helpers. They are not full OCHS world-belief maintenance and should not be treated as a synchronized view of the current world.

## State and history interfaces

[`SnapshotViews`](../tulga/runtime/unified/storage.py) presents logical current-state and historical-record views of a runtime snapshot. These are Python interfaces over the snapshot, not independent append-only or database-backed stores. [Persistence and operations](persistence-and-operations.md) describes actual durability and security limits.

Tests: [`test_unified_runtime.py`](../tests/test_unified_runtime.py), [`test_information_resolver.py`](../tests/test_information_resolver.py) and [`test_workplace_event_agent.py`](../tests/test_workplace_event_agent.py).
