# Shared information in the unified runtime

`TaskRuntime` now stores values resolved into task bindings as immutable `DataObject` instances. This covers ordinary action results, task-supplied values, semantic and deterministic skill results, and asynchronous reply bindings. The physical binding stores an object reference; the value and its provenance live on the information object. Small values can remain inline in that object; sufficiently large losslessly JSON-serializable values are stored in the existing content-addressed `FileArtifactStore`. A binding view resolves the value and provenance when needed. Task-local names and execution state remain separate from object lifetime.

Each resolution creates a distinct object with type, description, timestamp, content hash and provenance. Equal observations may share content but retain distinct object IDs. Updating a local binding creates a new object and changes that binding to reference it; other bindings continue to identify the earlier version. Objects remain available after task completion or cancellation unless a host explicitly removes the underlying storage; no garbage collector or automatic acquisition cache has been added.

`TulgaAgent.bind_information(task_id, name, data_ref)` is a trusted-host API for binding an existing authorized workspace object into an active independent root task. The caller can obtain the reference from `outputs(..., include_intermediate=True)` or existing runtime information APIs. It does not initiate an external read or establish freshness. The host may provide `information_authorization` at construction or restoration; a different context is rejected on restoration. For an explicitly published service-authorized object, trusted host code may pass its existing `authorization` to `bind_information`; never accept that context from the model or an unauthenticated caller. Without one, the runtime creates a random workspace context and persists it with the snapshot. For example:

```python
agent = TulgaAgent(model, tools)
first = agent.submit('Acquire information')
agent.advance()
# Obtain the appropriate data_ref from the first task's outputs and evidence.
second = agent.submit('Use that information')
agent.bind_information(second, 'source', data_ref)
agent.advance()
```

The host must select the correct object; exact transfer does not establish semantic grounding. The LLM cannot authorize itself by supplying a string, object ID or content hash. This is a single trusted-runtime boundary, not an identity provider or multi-tenant sandbox. Isolate workspace processes and storage, protect snapshots, and enforce current external-service permissions in adapters.

## Table results and other actions

`process_table` registers each result as a shared object. The runtime binds its output to the object rather than to the operation descriptor. The descriptor remains in the execution receipt as compact action metadata. A dependent step can use `{"$output":"name"}` in a table binding argument; dependency validation controls ordering and the information resolver authorizes the object. The old table-descriptor fallback and table-specific grant ledger are removed. `TulgaAgent.artifact` matches the supplied data or artifact reference against a root task output or eligible intermediate binding, then reads the object through the workspace authorization; an artifact hash alone is not authorization. The method also accepts non-table shared values.

For ordinary actions with output bindings and idempotency keys, receipts reference the immutable result object instead of duplicating the value. Actions executed without an output binding still record their result directly. The existing acquisition resolver remains separate: explicit fresh reads still call the external source, while authorized historic reuse is an explicit decision. Observation publication verifies its original action receipt and creates a service-authorized object without deleting the prior workspace object.

## Boundaries that remain

* A binding to a separately published service-authorized object cannot be silently updated under the workspace authorization. Explicit reauthorization and rebinding under the appropriate host context are required; cross-boundary version updates are not generalized.
* Task hierarchy still controls execution, scheduling, cancellation and local binding visibility. Asynchronous collection and general frame completion still export their output **bindings** to the parent task. Independent tasks share an object through a host-authorized binding; a guessed object ID does not create a binding. Removing the remaining export machinery would require changing execution contracts and is not part of this migration.
* `Binding` still has fields used by current runtime and historical prototype code, including type, scope, resolution, validity and binding-version metadata. It is not yet a two-field mapping. The unused intention, semantic-definition, producer and update-policy fields were removed; asynchronous `intention_binding` is a reply-correlation field, not an acquisition-purpose field.
* `BindingStore` retains its value-backed interface for historical prototype code outside `TaskRuntime`. The unified runtime's resolution and update paths use information objects. Historical implementations and evaluations are maintained in the separate experiment repository; snapshots containing removed binding fields are not translated by the current loader.
* Snapshot metadata and artifact files are separate; atomic multi-file persistence and multi-process consistency are not established. Corrupt or missing artifacts fail integrity checks. Binary workspace files use existing adapter operations.
* Binding access is checked against the active task's visibility and the host-authorized object association; this is not automatic context inclusion. Existing procedural large-document projection and inspection access remain in place. No intelligent retrieval or automatic information caching is introduced.
* A historical configured one-task attendance fixture in the separate experiment repository acquired and parsed source and roster CSVs, calculated and grouped values, and wrote a workbook without model calls or intermediate host processing. The roster fixture was prepared from recorded replies before execution. This is an oracle workflow, not an autonomous benchmark result.

The offline evaluation and source manifest are maintained in the separate experiment repository.
