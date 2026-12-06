# Context management

The runtime can retain more information than an inference needs. A context is a particular view for a planning, action-selection or interpretation call; it is not a replacement for the binding store or an independent source of truth.

## Unified runtime context

[`TaskRuntime.build_context`](../tulga/runtime/unified/core.py) constructs a dictionary containing the frame's goal, inherited constraints, active task, visible resolved bindings, selected beliefs, active history and registered action descriptions. Optional `information_access` requests can include inventories from the information resolver. In this base path the visible binding values are included; artifact storage by itself does **not** guarantee that all model prompts are small.

[`HybridAgent.context`](../tulga/runtime/unified/agent.py) applies additional task-level selection: it limits bindings to inputs, outputs and local values by default for a child frame, includes unresolved bindings and a bounded active-history slice, and adds recent referenced observations and the task contract. The observation-interpretation context removes the action list. Context retrieval requested from an archive is separately recorded. Actual inclusion depends on the adapter and inference purpose.

The skill interpreter has a narrower prompt consisting of the semantic requirement, expected type and observation. Applicable task constraints are incorporated into that requirement. Skill execution can therefore avoid repeating the complete action registry for each interpretation, whether its plan was configured or model-generated. The ordinary hybrid planner continues to have the authorized registered actions available.

## Binding views and inspection

[`runtime/artifacts/views.py`](../tulga/runtime/artifacts/views.py) provides identity, semantic, schema, summary, preview, projection, full and automatic views. The automatic view uses a full value at or below its byte threshold and a bounded preview above it. `binding_view` defaults to 4,096 bytes; the flat reactive controller uses 32,768 bytes when inspection is registered. A partial view is labeled; it must not be presented as the complete observation. The artifact-backed workplace experiments use these views and [`inspect_binding`](../tulga/adapters/workplace/inspection.py), which supports bounded field and row access, filtering, aggregation and text search.

This projection is adapter-dependent. Do not assume that every `StatefulAgent` or `WorkplaceEventAgent` inference automatically uses the W2 workplace projection. Full values remain in the runtime/artifact store and can be accessed for permitted deterministic operations; inspection may add model calls and can still omit information needed for a decision.

The older [`context/context_manager.py`](../tulga/context/context_manager.py), semantic and structural selectors, and Python-style renderer are separate experimental interfaces. Their presence is not evidence that the unified event path uses semantic retrieval or Python serialization.

## Design and verification considerations

- Keep the user's goal, applicable constraints and the evidence necessary for a decision visible. Do not treat a preview as a complete object.
- Retain exact observations and provenance outside the default prompt, and provide authorized retrieval when a missing fact is recognized.
- Measure total input tokens and extra retrieval calls, not just the size of one prompt or the amount archived.
- A value existing in a binding does not guarantee that the model selects it correctly. A successful hash check does not establish context sufficiency.

Historical measurements and their limitations are in the separate experiment repository. For runtime coverage see [`test_state_context.py`](../tests/test_state_context.py) and [`test_artifact_bindings.py`](../tests/test_artifact_bindings.py).
