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
- `submit(..., compact_references=True)` enables compact references in model-generated reactive tool arguments for that task. It is opt-in, persists in snapshots, and is not supported in autonomous mode.
- `execute(goal, workflow, ...)` installs a configured skill plan or a trusted host workflow factory. Communication skills require authorized contacts.
- `advance(max_steps=..., deadline_at=..., snapshot=...)` performs runnable work; it does not start a background worker. The host schedules subsequent calls.
- `observe(execution_id, result)` and `observe_event(event)` deliver external observations. Authentication and authorization of event sources remain host responsibilities.
- `inspect`, `outputs`, `artifact`, and `evidence` expose status and task-scoped results. `artifact` is restricted to supported table artifacts produced by the task. `outputs` can contain sensitive data; evidence redaction is best effort.
- `save`, `resume`, and `cancel` operate on existing runtime state. Restoring requires compatible capabilities and accessible artifact paths. Cancellation cannot undo external side effects.

The default controller is the generic execution host. A trusted backend can provide `tulga_controller_factory`, or the host can explicitly pass `controller_factory=WorkplaceEventAgent`, to compose application-specific behavior. The supplied workplace file and reply backends provide this hint, and `CombinedBackend` forwards a single compatible hint. Contact workflows require the workplace composition; a custom legacy backend with no hint must supply the factory explicitly both when constructing and resuming the agent. The backend and factory are host-controlled code, not permissions granted by a model. Existing `session_headers`, `allowed_people` and `contacts` arguments remain for workplace compatibility; generic tasks do not require them.

The [project-reporting example](examples/PROJECT_MANAGEMENT_EXAMPLE.md) demonstrates configured procedures, approvals and host-operated continuation. See [execution](execution.md) for lifecycle semantics and [limitations](limitations.md) for security boundaries.

For trusted application code, `TulgaAgent.bind_information(task_id, name, data_ref)` binds an existing authorized workspace object into an active root task without acquiring fresh data. Object references are available in task output bindings. The host may supply `information_authorization` when constructing or resuming an agent, and may supply a trusted `authorization` for a separately published service object. Never take those contexts from the model or an unauthenticated caller; the runtime does not authenticate users or enforce external-service permissions. See [shared information](shared-information-migration.md).

### Reactive input and output mapping

The default reactive interface keeps the existing JSON and native prompt formats. Trusted hosts can optionally supply `reactive_input_mapper` and `reactive_output_mapper` to `TulgaAgent(...)` independently. The input function accepts a `NeuralRequest` and invocation ID and returns `(prompt_dict, native_tools_or_none, MappingContext)`. The output function accepts the model response and that same context and returns the existing reactive decision dictionary. The defaults are in [reactive_mapping.py](../runtime/unified/reactive_mapping.py); the small request and immutable context records are in [neural_mapping.py](../runtime/unified/neural_mapping.py). The mapper must accurately record references and capabilities it actually exposes; it is trusted host code, not a permission grant.

The mapping context captures binding IDs, versions and object/artifact identities without storing their values. Before a reactive action executes, the controller rejects a returned direct `$ref` or `$expr` reference whose binding was not exposed or has changed, and checks references inside the existing `arguments_json` adapter field. The runtime and backend still validate scope, arguments and authorization. This is an intentional safeguard for stale or hidden references; it does not establish that a model selected the semantically correct entity. Other opaque string formats are not interpreted as references by this check.

Custom mapper functions are not stored in snapshots. Supply them again to `TulgaAgent.resume(...)`; existing snapshots use the default functions if none are provided. Reactive decisions and standalone semantic interpretation use the common invocation boundary. Skill planning, visual calls and the optional completion assessment retain their current paths. See the [stage 3 report](REFACTORING_STAGE3.md) for guarantees and limitations.

### Compact references

With `compact_references=True`, a whole model-generated argument value such as `$task:action_3.songs[0].id` denotes a binding and path. `$action_3` is a short form for `task:action_3` when unambiguous; exact exposed IDs are also accepted. Use `["key.with.dots"]` for object keys that contain dots or other special characters, and `$["binding.id"]` for an exact binding ID with punctuation. Bare binding IDs start with a letter or underscore and contain letters, digits, underscores, colons or hyphens; bare field names start with a letter or underscore and contain letters, digits, underscores or hyphens. Array indexes are nonnegative integers. Strings beginning with `$$` lose one dollar and remain literal; strings with a dollar elsewhere are literal, not interpolation. A single leading `$` with an invalid reference is rejected. Existing structured `{"$ref":{"binding":"...","path":[...]}}` references remain supported.

Only arguments emitted by the model are interpreted. Values retrieved from bindings or external tools are not recursively interpreted as references; their original types are preserved. Before execution, references must name bindings exposed in that inference and pass existing scope, validity and version checks. Resolution does not establish that the model chose the correct field.

The AppWorld adapter additionally declares its `arguments_json` wrapper as a compact-reference-aware JSON field. In opt-in reactive tasks the host parses that model-generated object, checks and resolves its references under the runtime lock, serializes the result, and applies the original API schema. The adapter exposes JSON-decodable API output in `parsed_output` alongside the original `output`; for example, `$action_1.value.parsed_output.access_token` can refer to a token returned by a preceding login action. No arbitrary opaque string fields are parsed. Hosts using custom input mappers must accurately report the bindings exposed to the model, and custom backends must explicitly declare compatible JSON-wrapper fields.

### Model-selectable collection and control primitives

`TulgaAgent(model, backend, enable_collection_primitives=True)` opts in to these capabilities in the same registry as backend actions. The choice is saved in snapshots. Existing agents remain unchanged by default. Compact references are separately enabled per task with `submit(..., compact_references=True)`.

`transform_collection` takes `data` (a list), `others` (a list of additional lists), and `operations` (a pipeline). Operations are `pluck`, `unique`, `union`, `intersection`, `filter`, `sort`, `take`, `select` and `count`. For example, this removes duplicate IDs and counts them:

```json
{"data":"$action_1.items","others":[],"operations":[{"op":"unique","path":["song_id"]},{"op":"count"}]}
```

`path` is a list of object keys or array indices; `union` and `intersection` select a list in `others` by zero-based `other` index. Equality compares JSON values structurally, and sorting is stable on ties. Missing paths and incompatible values fail rather than being silently discarded. Pipelines have a 32-operation limit; lists are limited to 10,000 items and the data to 5 MB. No model-generated Python runs.

`execute_plan` accepts `plan` and `inputs` to execute the existing synchronous `sequence` and sequential `foreach` controls through model-exposed actions. Use `{"$input":"name"}` and `{"$step":"id"}` for plan-local references. Plans are limited to 100 actions, 50 items per loop, 201 frames and nesting depth 6. Only actions exposed in the current model request can run; hosts can exclude terminal actions. Effects from completed steps are not rolled back, and interrupted plans do not resume automatically. Goal-directed `subtask` requires a trusted host-supplied `control_goal_runner`; it is not an automatic nested model agent. Supply that callback again when resuming a snapshot. See [control capabilities](control-capabilities.md) for the plan format.

When a backend supplies trusted, read-only pagination contracts, `collect_pages` is also exposed. It takes an action name, non-pagination `arguments`, and `max_pages` (1–50), and returns `items`, `complete`, `pages_completed`, and a stop reason. A short page marks completion under the host's contract; a limit or page failure returns `complete=false`. Direct references to incomplete results' items are rejected by `transform_collection` and `execute_plan`; this is a safeguard for these direct references, not general provenance tracking for copied or manually supplied data. Pagination invokes the underlying API once per page and remains subject to its limits. The AppWorld adapter currently declares contracts for six Spotify list/search APIs; other APIs require explicit host contracts.

### Standalone semantic interpretation

`runtime.unified.semantic_extraction.interpret_information(client, observation, requirement, expected_type, ...)` runs one interpretation without starting an agent task. It uses the same `invoke_neural` function as reactive decisions, with its own replaceable input and output mapper functions. A resolved value is checked against the existing declared type. The returned mapping contains `result` and `provenance`, including the invocation ID, caller-supplied source references and model ID when supplied by the provider. It is a model interpretation, not an independently verified observation.

The caller must obtain source data through its authorized information-access path; `source_references` are provenance labels and do not perform authorization or retrieval. Passing a configured `GuardedClient` allows a host to set limits and a protected journal directory; a plain model client is wrapped with default byte limits and a private temporary journal, whose location is available in the optional trace. The trace also contains the invocation ID, usage when available, and structured failure stage. The existing `SkillPlanner.interpret` uses this boundary while keeping its existing return shape and leaving its declared-type check to the skill executor.
