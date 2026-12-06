# Workflow control

Workflow control decides what can run and when a frame can finish. It is distinct from the persistence and visibility of the information used by a task.

## Frames and plans

[`TaskRuntime`](../tulga/runtime/unified/core.py) creates a root task with `create_task` and children with `create_subtask`. A `Frame` records an ID, goal, parent, constraints, input and output binding IDs, status, wait condition, active history and archived history. Runtime frame states include `active`, `waiting`, `blocked`, `completed` and `cancelled`; dependencies are represented in the hybrid plan, not as a separate field on `Frame`.

[`TaskPlan`](../tulga/runtime/unified/planner.py) describes tasks, their dependencies, information requirements and output specifications. [`HybridAgent`](../tulga/runtime/unified/agent.py) validates unique IDs, dependency topology, output producers and input visibility before installing a plan. It creates tasks when dependencies are completed. Plans may be revised, but already-started tasks cannot be silently changed by a revision.

The `LLMPlanner` proposes a structured plan or a `Decision`; the runtime validates and executes it. The planner does not directly mutate the binding store. `StatefulAgent.submit_task` creates the root and requests a plan. `WorkplaceEventAgent.install_plan` installs a caller-provided plan, while `submit_skill_plan` installs an explicitly configured skill composition. `submit_autonomous_task` uses the existing skill planner to create JSON skill/native fragments; these are distinct execution paths.

## Scheduling and lifecycle

[`EventManager.run`](../tulga/runtime/unified/events.py) processes pending events and iterates through eligible frames in process. It schedules dependent tasks, selects actions for active frames and skips waiting or blocked frames. A waiting sibling does not by itself prevent another active sibling from running. The workplace bridge serializes access to its backend action lease; this is not distributed or parallel execution.

An active frame may suspend until an event arrives. `complete_task` requires every child to be completed or cancelled; a blocked child prevents completion. It checks that declared outputs are local, valid and resolved. When a child completes, its declared outputs are exported to the parent; non-output local bindings and the frame's history are archived. Cancellation recursively cancels active children and archives their local state. Archived evidence remains accessible under the runtime's visibility rules; task completion does not delete shared data objects.

[`completion_contract.py`](../tulga/runtime/unified/completion_contract.py) provides deterministic preflight checks such as resolved outputs, types, fields, equality and action completion. Structural validity is not semantic goal satisfaction. Do not automatically infer that an existing file, a resolved binding or a completed frame means the requested answer is correct.

## Budgets, validation and failures

The hybrid agent charges a persisted decision budget for planning, action selection and interpretation. Invalid proposals are recorded and rejected; the event loop blocks a frame after repeated failures. The workplace skill path has a separate persisted inference budget and bounds clarification attempts. A failed action or an exhausted budget needs inspection or an explicit recovery decision; it is not a successful completion.

The deterministic [`WorkflowController`](../tulga/runtime/unified/core.py) and the earlier [meeting workflow](../tulga/workflows/meeting_feedback.py) are separate ways of controlling execution. They demonstrate predictable action sequences but should not be confused with a fully model-generated plan.

See [events](events.md), [state management](state-management.md) and [actions and skills](actions-and-skills.md). Relevant tests include [`test_hybrid_agent.py`](../tests/test_hybrid_agent.py), [`test_adaptive_agent.py`](../tests/test_adaptive_agent.py) and [`test_workplace_event_agent.py`](../tests/test_workplace_event_agent.py).
