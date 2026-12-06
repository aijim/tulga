# Planning and model integration

The model makes semantic proposals; deterministic runtime code validates and executes them. Model access is configured separately from the action registry and task state.

## Planner contracts

[`LLMPlanner`](../tulga/runtime/unified/planner.py) supports task decomposition, action selection and observation interpretation. Its Pydantic schemas define `TaskPlan`, `PlannedTask`, `Decision` and `Interpretation`; strict validation rejects malformed fields and incompatible proposals. The prompt includes a JSON schema and asks for a JSON object; the client does not rely on an API-enforced structured-output mode here.

`HybridAgent.plan_task` asks for a plan and validates dependencies, output identities and visibility. `select_action` asks for one decision within an active frame. The supported decisions include executing an action, creating or resolving bindings, requesting archived context, creating or revising tasks, waiting, completing, failing and requesting clarification. `interpret_observation` can propose typed binding updates from an observation already visible to the frame. Validation establishes structural and scope constraints, not whether an extracted fact is true.

Immediate action outputs are derived from registered action contracts. A future information requirement is a separate intention binding resolved from a later event. Invalid decisions are recorded and rejected before an invalid action is executed; the event loop can make bounded further decisions and records a blocked frame after repeated failures. Planning, action selection and interpretation consume the hybrid agent's persisted budget. An external action that has already executed cannot be rolled back merely because a later step fails.

## Model clients and skill interpretation

[`agent/model_client.py`](../tulga/agent/model_client.py) uses the official OpenAI Python SDK behind the existing Chat Completions and Responses client interfaces. Automatic SDK retries are disabled to preserve the previous call semantics. The Responses client accepts a model name and optional reasoning effort, returns provider usage when available, supports native tool calls, and has a bounded image-input method. Runtime logic receives a client object; changing the model configuration does not itself change the task state or action contracts. Provider availability, model identifiers and rates must be verified for the actual deployment. Native API structured outputs have not been enabled or evaluated in this migration.

[`SkillPlanner`](../tulga/runtime/unified/skills.py) proposes JSON skill/native-action plan fragments or interprets information. `WorkplaceEventAgent.submit_autonomous_task` supplies the user instruction and registered contracts; a model may select the collection skill and the registered contact-discovery action. The runtime validates the plan before execution. A `complete=false` fragment can be extended after its outputs are available, with bounded retries and a persisted inference budget. An earlier live run used a caller-provided plan, while a later run actually used a model-generated plan; the evaluation record is in the separate experiment repository.

## Context, traces and limitations

See [context management](context-management.md) for the information presented to each call. Planner and skill diagnostic traces retain prompts, responses, usage and validation errors with best-effort redaction. Sanitized traces can differ from the actual model inputs and outputs where secrets were removed. Raw operational state can still contain sensitive data.

Model calls can fail, return invalid decisions, consume a budget without progress, misinterpret observations or choose an inappropriate tool. Successful parsing or structural validation does not establish policy compliance or semantic correctness. The project does not currently establish a general advantage over conventional agents. Evidence and comparison caveats are in [integrations and evaluation](integrations-and-evaluation.md).
