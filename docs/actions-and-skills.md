# Actions and skills

## Registered actions

An [`Action`](../tulga/runtime/unified/core.py) declares its name, function, input and output types, precondition, optional effect, execution kind and reuse semantics. `ActionRegistry.register` rejects duplicate names. Before executing an action, the runtime resolves supported references and expressions, validates the argument names and types, checks preconditions, and validates the returned value against the action contract. A registered output type is runtime-owned; the model need not redefine it.

`execute_action` can resolve a result into a local output binding and record an idempotency receipt. For a future reply, the immediate result is a correlation record, while the information requirement is fulfilled by a later observation. Preconditions and receipt checks do not make arbitrary external side effects transactional or secure; external services remain responsible for their own authorization and idempotency.

## Reusable skills

[`skills.py`](../tulga/runtime/unified/skills.py) defines a skill registry, plan schema and executor. Current skills include `request_information`, `collect_information`, `calculate`, `interpret_information`, `notify` and a meeting-feedback-oriented `generate_artifact`. `native_action` is also a skill. `generate_artifact` is a specific feedback-spreadsheet implementation, not a general document generator; the generic `ExecutionHost` removes it from its skill catalog, while workplace composition can provide it.

`collect_information` takes a recipient list, shared requirement and question, expected type and optional deadline (the runtime supplies a five-minute default). It creates a child frame and output binding for each recipient, sends requests, suspends independently, interprets each reply and aggregates the resolved values. In the workplace bridge, either caller-provided mappings or the registered `discover_contacts` capability supplies the room and sender; a shared question can use `{recipient}` and an explicitly configured contact can override it. A clarification is bounded, and failed or incomplete information is not silently treated as a complete semantic result.

`interpret_information` performs a semantic model call on collected observations. `notify` sends a message through the configured workplace callback without requesting a reply. `calculate` sums values or selected record fields and can multiply each value by a weight field. With `unit="minor_currency"`, prices and weights must be integers, so arithmetic in minor units is exact. Ordinary floating-point calculations remain approximate. Calculated bindings retain source-binding references when their inputs came from earlier skill outputs.

The workplace API exposes explicit `submit_skill_plan` and model-generated `submit_autonomous_task`. The latter uses the existing JSON skill planner to compose registered skills and `native_action` steps. Native steps currently support synchronous actions; asynchronous information acquisition uses the dedicated skills or the reactive action interface. A plan can set `complete=false` to request a bounded subsequent fragment after its existing steps finish. Safe failed calculations or semantic interpretations can be replanned; failed external side effects require inspection rather than automatic repetition. A live HR task used model-selected collection and an incremental native-action fragment. The evaluation record is in the separate experiment repository.

## Other execution forms

[`CompositeExecution`](../tulga/runtime/unified/composite.py) is a separate serializable sequential continuation for expressions and delegated external actions. It does not itself provide the workplace parallel-collection controller. [`runtime/execution_binding`](../tulga/runtime/execution_binding) provides structured references and deterministic expressions. The experimental restricted Python interpreter under [`runtime/python_interface`](../tulga/runtime/python_interface) is not a security sandbox and is not the default workplace execution interface.

Tests: [`test_skills.py`](../tests/test_skills.py), [`test_composite_continuation.py`](../tests/test_composite_continuation.py), [`test_workplace_skill_collection.py`](../tests/test_workplace_skill_collection.py).

## Registering capabilities for the public facade

`TulgaAgent` accepts an authorized capability backend through its `tools` argument. A workplace backend exposes `list_capabilities()`, `validate(name, arguments)` and `execute(name, arguments, execution_id)`; `CombinedBackend` can combine backends. The workplace event bridge registers these descriptions in its existing runtime `ActionRegistry`, retains the declared `execution_type` where supplied, and invokes backend validation before execution. The shared backend adapter used by the generic and workplace hosts currently maps declared capability inputs to strings; structured capability arguments can be encoded as explicitly validated JSON strings. Implement polling for asynchronous capabilities and ensure authorization in the host/backend. Do not expose credentials in prompts. See `adapters/workplace/table_processing.py` and the [public API guide](public-api.md) for concrete examples.

The supported built-in skills are the fixed `SKILLS` contracts in `runtime/unified/skills.py`; version 0.1 does not provide a public dynamic plugin-registration API for new skills. Applications can compose the existing skills in configured plans and register additional native operations as capabilities. Historical lower-level users may construct and register `Action` objects directly with `ActionRegistry`; that is a runtime interface, not a separate public scheduler.
