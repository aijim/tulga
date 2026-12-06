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

- `submit(goal, execution_mode="reactive" | "autonomous", ...)` creates a task; reactive is the default. Named JSON `inputs` require an artifact store. Both modes accept caller-supplied deterministic completion contracts; they do not prove that the natural-language goal is satisfied.
- `submit(..., conversational=True)` keeps a reactive task open after a response. `continue_task(task_id, message)` supplies the next user observation while that task is awaiting a turn. The existing call budget, bindings and history persist; the caller must cancel or otherwise manage the session lifecycle.
- `submit(..., semantic_verification=True)` optionally requests a budgeted semantic completion assessment for a terminal reactive task. It is not available with conversational turns, is not independent proof of goal satisfaction, and has not been evaluated in the focused pilot.
- `execute(goal, workflow, ...)` installs a configured skill plan or a trusted host workflow factory. Communication skills require authorized contacts.
- `advance(max_steps=..., deadline_at=..., snapshot=...)` performs runnable work; it does not start a background worker. The host schedules subsequent calls.
- `observe(execution_id, result)` and `observe_event(event)` deliver external observations. Authentication and authorization of event sources remain host responsibilities.
- `inspect`, `outputs`, `artifact`, and `evidence` expose status and task-scoped results. `artifact` is restricted to supported table artifacts produced by the task. `outputs` can contain sensitive data; evidence redaction is best effort.
- `save`, `resume`, and `cancel` operate on existing runtime state. Restoring requires compatible capabilities and accessible artifact paths. Cancellation cannot undo external side effects.

The [project-reporting example](examples/PROJECT_MANAGEMENT_EXAMPLE.md) demonstrates configured procedures, approvals and host-operated continuation. See [execution](execution.md) for lifecycle semantics and [limitations](limitations.md) for security boundaries.

For trusted application code, `TulgaAgent.bind_information(task_id, name, data_ref)` binds an existing authorized workspace object into an active root task without acquiring fresh data. Object references are available in task output bindings. The host may supply `information_authorization` when constructing or resuming an agent, and may supply a trusted `authorization` for a separately published service object. Never take those contexts from the model or an unauthenticated caller; the runtime does not authenticate users or enforce external-service permissions. See [shared information](shared-information-migration.md).

### Reactive input and output mapping

The default reactive interface keeps the existing JSON and native prompt formats. Trusted hosts can optionally supply `reactive_input_mapper` and `reactive_output_mapper` to `TulgaAgent(...)` independently. The input function accepts a `NeuralRequest` and invocation ID and returns `(prompt_dict, native_tools_or_none, MappingContext)`. The output function accepts the model response and that same context and returns the existing reactive decision dictionary. The defaults are in [reactive_mapping.py](../runtime/unified/reactive_mapping.py); the small request and immutable context records are in [neural_mapping.py](../runtime/unified/neural_mapping.py). The mapper must accurately record references and capabilities it actually exposes; it is trusted host code, not a permission grant.

The mapping context captures binding IDs, versions and object/artifact identities without storing their values. Before a reactive action executes, the controller rejects a returned direct `$ref` or `$expr` reference whose binding was not exposed or has changed, and checks references inside the existing `arguments_json` adapter field. The runtime and backend still validate scope, arguments and authorization. This is an intentional safeguard for stale or hidden references; it does not establish that a model selected the semantically correct entity. Other opaque string formats are not interpreted as references by this check.

Custom mapper functions are not stored in snapshots. Supply them again to `TulgaAgent.resume(...)`; existing snapshots use the default functions if none are provided. Only reactive decisions use this boundary so far: skill planning, semantic operations, visual calls and the optional completion assessment retain their current paths. See the [stage 1–2 report](REFACTORING_STAGE1_2.md) for guarantees and limitations.
