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
