# Context Constructor

The Context Constructor transforms authorized execution information into input for a model invocation. It is a presentation boundary, not the agent's memory, scheduler or execution engine.

The Context Constructor is a functional component operating on Controller-authorized Information, not a separate owner of persistent state. Its output is a temporary model-facing representation.

## Inputs and outputs

The constructor receives a frame view, an authorized information view and a resume event. The default implementation also receives a read-only snapshot callback for hierarchy and history presentation. Rendering and schema helpers prepare the model-facing request.

Conceptual flow:

```text
Goal + constraints + authorized information + execution evidence
                              |
                     Context Constructor
                              |
                   Bounded model presentation
```

## What the model sees

The default context includes the current objective, explicit inputs, inherited constraints, frame identity and execution state, decision allowance, ancestor progress, output/completion contracts, successful-operation facts, local information descriptors, execution records and resume event.

For example, a Goal to total expenses may see a binding descriptor for `transactions`, a selected preview, and the outcome of the operation that retrieved it. The stored transaction list remains independently available to authorized execution.

Illustrative presentation (not the exact wire schema):

```json
{
  "goal": "Calculate total expenses",
  "information": {"transactions": {"type": "list", "preview": [12, 8]}},
  "constraints": ["Use exact arithmetic"]
}
```

A preview is not evidence that only two records exist.

## History and context bounds

The constructor renders execution history according to lifecycle. Completed children can be represented by published outputs and compact execution summaries. Failed children retain detailed error, successful-prefix and recovery evidence before request bounding. Active work can expose depth-bounded progress. Ancestor bindings are not implicitly imported.

Request bounding changes presentation, not persistent information. Omissions are marked. If mandatory context cannot fit, the request fails before inference rather than silently discarding required content. The default constructor uses deterministic assembly and compression, not learned relevance ranking.

Omission markers distinguish a visible binding, whose original value remains
available to authorized execution, from a `host_trace` pointer, which requires
host inspection. A trace pointer is not an executable reference or an automatic
retrieval tool. If the remaining objectives, constraints, metadata, failure evidence
and capability contracts still exceed the request limit, construction reports
`context_limit_exceeded`. Persistent evidence is retained for inspection.

Preparation feedback is projected from the existing execution trace. Equivalent
rejections can be grouped with occurrence counts and first/last positions within a
bounded presentation; distinct paths and diagnostic details remain distinguishable.
These are historical observations, not permanent constraints. A later attempt does
not prove an earlier problem was resolved. This projection does not rewrite the
trace or create a separate error-memory store.

Core instructions describe the decision interface, authorized references and
execution contracts. They do not prescribe application searches, eligibility rules
or ranking strategies. Supply domain and task-solving guidance through Goal
`constraints` or a custom constructor/renderer.

For AppWorld, `AppWorldContextConstructor` describes its API payload format and
resource counters. Optional `APPWORLD_TASK_GUIDANCE` is available from
`tulga.adapters.appworld.context` for a host to pass as constraints; it is not
automatically injected. Its ranking/search advice is task policy, not a generic
completeness guarantee. Coverage continues to describe acquired information;
it does not establish that the agent has collected enough to satisfy its Goal.

## Model interface

The Controller's GoalSolver coordinates inference. The constructor and renderer prepare input; the injected external model performs inference. JSON and native tool interfaces have different rendering and schema requirements. The constructor does not interpret the response or dispatch operations.

## Customization

`TulgaAgent` accepts a custom `context_constructor` and `prompt_renderer`. An alternative constructor can experiment with projections or relevance selection without replacing the persistent information architecture. It must respect authorized scope and preserve mandatory execution facts.

## Implementation map

- `tulga/core/context_constructor/constructor.py`: context assembly and history.
- `renderer.py`: model-facing presentation.
- `schema.py`: native operation schemas.
- `limits.py`: request bounding.
- `projection.py`: reusable projection helpers.

See [Information Management](information_management.md), [Controller](controller.md) and [Response Grounding](response_grounding.md).
