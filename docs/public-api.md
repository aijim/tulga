# TULGA public API

`from tulga import TulgaAgent` exposes a small facade over `WorkplaceEventAgent` and its existing `TaskRuntime`. The caller supplies a model client and authorized capability backend. There is no new scheduler or authoritative state store. This is a first public facade over a prototype, not a production compatibility guarantee. Import from a repository checkout with the runtime and workplace dependencies installed; a distributable Python package has not yet been published.

```python
from agent.model_client import OpenAIResponsesClient
from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.table_processing import TableProcessingBackend
from tulga import TulgaAgent

# Obtain credentials and authorized service adapters from the host, not task text.
client = OpenAIResponsesClient(base_url, model_name, api_key)
tools = CombinedBackend(authorized_service_backend, TableProcessingBackend())
agent = TulgaAgent(client, tools, artifact_root=artifact_directory,
                   session_headers=authorized_session_headers)

task = agent.submit('Prepare the report', execution_mode='autonomous', budget=12)
agent.advance(snapshot='private/task.snapshot.json')
status = agent.inspect(task)
# For pending requests, the host polls an authorized service and delivers its
# terminal response with agent.observe(execution_id, result).
agent.save('private/task.snapshot.json')
agent = TulgaAgent.resume('private/task.snapshot.json', client, tools)
```

Methods:

* `submit(goal, execution_mode='reactive'|'autonomous', constraints=..., budget=..., inputs=...)` submits a natural-language goal. Autonomous `inputs` are a mapping of names to JSON values, attached as scoped bindings with a bounded planner view; an artifact store is required. Table-processing inputs must be artifact-backed; set an artifact threshold below their serialized size (for example, `artifact_threshold=1`). Reactive input seeding and reactive completion contracts are not supported. The reactive mode uses the existing hybrid planner and can still create task frames; it is **not** yet a hierarchy-free lightweight loop.
* `execute(goal, workflow, inputs=..., contacts=...)` installs an existing `SkillPlan` or calls a trusted host-supplied factory `workflow(inputs)` to construct one. Inputs are ordinary trusted host values, not executable model code. Communication skills require authorized contacts in the existing adapter format; native-only workflows do not. This does not provide a generic automatic workflow compiler.
* `advance(max_steps=..., deadline_at=..., snapshot=...)` runs currently available work. Callers must poll external services or schedule future advances; it is not a background daemon. The runtime checks deadlines between operations but cannot always cancel an in-flight external action.
* `observe(execution_id, result)` delivers a correlated external result; `observe_event(event)` accepts the existing validated runtime event. The host is responsible for authenticating and authorizing event sources. `inspect(task_id)` returns task-scoped status and pending requests; `outputs(task_id)` returns declared root outputs; `outputs(task_id, include_intermediate=True)` also returns completed skill outputs, and `artifact(task_id, reference)` retrieves a table artifact produced by and referenced in a task output. `evidence(task_id)` returns redacted task-scoped events, receipts and output provenance.
* `save(path)` and `TulgaAgent.resume(path, model, tools, ...)` retain existing runtime snapshot semantics. Supply compatible registered capabilities and keep artifact paths available. Operational snapshots may contain service credentials and private data; protect access and storage. Redaction is best effort and does not make snapshots safe to publish.
* `cancel(task_id, reason=...)` cancels the local root and descendants and prevents associated waiting subscriptions and timers from progressing. It cannot undo an external action already sent or guarantee cancellation of in-flight operations; late results are recorded as observations rather than resuming cancelled work.

The caller is the authorization boundary for this in-process facade. `outputs` may contain sensitive task data and is deliberately not redacted. Completion of a plan is not semantic proof of goal satisfaction; inspect completion assessments and independently verify important deliverables. This interface does not automatically select an execution mode or provide exactly-once external delivery.
