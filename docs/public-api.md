# Public API

The supported facade is `from tulga import TulgaAgent`. Version 0.1 is experimental and does not promise production compatibility. The host supplies a model with `complete(prompt)` returning a `ModelResponse`-compatible object and an authorized backend with `list_capabilities`, `validate`, and `execute` methods as appropriate. See the executable stub in the [README](../README.md).

```python
agent = TulgaAgent(model, tools, artifact_root="private/artifacts")
task = agent.submit("Prepare a report", execution_mode="autonomous", budget=12)
agent.advance(snapshot="private/task.snapshot.json")
status = agent.inspect(task)
# The host polls its external service, then delivers a correlated result:
# agent.observe(execution_id, {"status": "completed", "value": result})
agent.save("private/task.snapshot.json")
restored = TulgaAgent.resume("private/task.snapshot.json", model, tools)
```

- `submit(goal, execution_mode="reactive" | "autonomous", ...)` creates a task; reactive is the default. Named `inputs` require an artifact store and must be a losslessly JSON-serializable mapping of at most 32 named values and 5,000,000 encoded bytes. Both modes accept caller-supplied deterministic completion contracts; they do not prove that the natural-language goal is satisfied.
- `submit(..., conversational=True)` keeps a reactive task open after a response. `continue_task(task_id, message)` supplies the next user observation while that task is awaiting a turn. The existing call budget, bindings and history persist; the caller must cancel or otherwise manage the session lifecycle.
- `submit(..., semantic_verification=True)` optionally requests a budgeted semantic completion assessment for a terminal reactive task. It is not available with conversational turns, is not independent proof of goal satisfaction, and has not been evaluated in the focused pilot.
- `execute(goal, workflow, ...)` installs a configured skill plan or a trusted host workflow factory. Communication skills require authorized contacts.
- `advance(max_steps=..., deadline_at=..., snapshot=...)` performs runnable work; it does not start a background worker. A supplied timezone-aware deadline is stored in host state and reused on subsequent advances unless replaced. The host schedules subsequent calls.
- `observe(execution_id, result)` and `observe_event(event)` deliver external observations. Authentication and authorization of event sources remain host responsibilities.
- `inspect`, `outputs`, `artifact`, and `evidence` accept root task IDs and expose status and task-scoped results. `artifact(task_id, reference)` returns a shared value when the reference matches a task output or eligible intermediate binding and the workspace authorization permits access; it is not restricted to tables or a general file reader. `outputs` can contain sensitive data; evidence redaction is best effort.
- `save`, `resume`, and `cancel` operate on existing runtime state. Restoring requires compatible capabilities and accessible artifact paths. Cancellation cannot undo external side effects.

The default controller is the generic execution host. A trusted backend can provide `tulga_controller_factory`, or the host can explicitly pass `controller_factory=WorkplaceEventAgent`, to compose application-specific behavior. The supplied workplace file and reply backends provide this hint, and `CombinedBackend` forwards a single compatible hint. Contact workflows require the workplace composition; a custom legacy backend with no hint must supply the factory explicitly both when constructing and resuming the agent. The backend and factory are host-controlled code, not permissions granted by a model. Existing `session_headers`, `allowed_people` and `contacts` arguments remain for workplace compatibility; generic tasks do not require them.

The [project-reporting example](examples/PROJECT_MANAGEMENT_EXAMPLE.md) demonstrates configured procedures, approvals and host-operated continuation. See [execution](execution.md) for lifecycle semantics and [limitations](limitations.md) for security boundaries.

For trusted application code, `TulgaAgent.bind_information(task_id, name, data_ref)` binds an existing authorized workspace object into an active root task without acquiring fresh data. Object references are available in task output bindings. The host may supply `information_authorization` when constructing or resuming an agent, and may supply a trusted `authorization` for a separately published service object. Never take those contexts from the model or an unauthenticated caller; the runtime does not authenticate users or enforce external-service permissions. See [shared information](shared-information-migration.md).

### Reactive input and output mapping

The default reactive interface keeps the existing JSON and native prompt formats. Trusted hosts can optionally supply `reactive_input_mapper` and `reactive_output_mapper` to `TulgaAgent(...)` independently. The input function accepts a `NeuralRequest` and invocation ID and returns `(prompt_dict, native_tools_or_none, MappingContext)`. The output function accepts the model response and that same context and returns the existing reactive decision dictionary. The defaults are in [reactive_mapping.py](../tulga/runtime/unified/reactive_mapping.py); the small request and immutable context records are in [neural_mapping.py](../tulga/runtime/unified/neural_mapping.py). The mapper must accurately record references and capabilities it actually exposes; it is trusted host code, not a permission grant.

The mapping context captures binding IDs, versions and object/artifact identities without storing their values. Before a reactive action executes, the controller rejects a returned direct `$ref` or `$expr` reference whose binding was not exposed or has changed, and checks references inside the existing `arguments_json` adapter field. The runtime and backend still validate scope, arguments and authorization. This is an intentional safeguard for stale or hidden references; it does not establish that a model selected the semantically correct entity. Other opaque string formats are not interpreted as references by this check.

Custom mapper functions are not stored in snapshots. Supply them again to `TulgaAgent.resume(...)`; existing snapshots use the default functions if none are provided. Reactive decisions, standalone semantic interpretation, skill planning, and the optional completion assessment use the common neural invocation function with their respective mappers. Visual calls use a separate path. The historical stage 3 report is maintained in the separate experiment repository.

### Standalone semantic interpretation

`runtime.unified.semantic_extraction.interpret_information(client, observation, requirement, expected_type, ...)` runs one interpretation without starting an agent task. It uses the same `invoke_neural` function as reactive decisions, with its own replaceable input and output mapper functions. A resolved value is checked against the existing declared type. The returned mapping contains `result` and `provenance`, including the invocation ID, caller-supplied source references and model ID when supplied by the provider. It is a model interpretation, not an independently verified observation.

The caller must obtain source data through its authorized information-access path; `source_references` are provenance labels and do not perform authorization or retrieval. Passing a configured `GuardedClient` allows a host to set limits and a protected journal directory; a plain model client is wrapped with default byte limits and a private temporary journal, whose location is available in the optional trace. The trace also contains the invocation ID, usage when available, and structured failure stage. The existing `SkillPlanner.interpret` uses this boundary while keeping its existing return shape and leaving its declared-type check to the skill executor.
