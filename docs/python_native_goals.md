# Python-native Goals

A Goal is a synchronous Python callable whose objective is declared in a docstring and whose procedure is chosen at invocation time. The prototype is an independent package under [experiments/python_goals](../experiments/python_goals/README.md).

## Architecture

```mermaid
flowchart TD
    H[Host Python function] --> G[Decorated Goal callable]
    subgraph R[Goal runtime]
        G --> F[Invocation frame]
        F --> C[GoalContext]
        D[Execute / Finish / Fail] --> F
        F --> P[Native Python exec]
        P --> F
    end
    C --> M[Host-provided model adapter]
    M --> D
    P --> T[Exposed Python callables]
    T --> G
    F --> V[Validated return value or exception]
    V --> H
```

The decorator binds arguments with inspect.signature, validates annotations using Typeguard, and dispatches to the runtime active in GoalRuntime.task(). The runtime owns the frame and decision loop. The model adapter is supplied by the host.

## Composition

```python
from python_goals import goal

@goal
def identify_ids(records: list[dict], policy: str) -> list[int]:
    """Select records that satisfy the policy."""

def total(records: list[dict], policy: str) -> int:
    ids = set(identify_ids(records, policy))
    return sum(r["amount"] for r in records if r["id"] in ids)

@goal(capabilities=[total])
def summarize(records: list[dict], policy: str) -> dict:
    """Return the eligible total in a dictionary."""
```

With a host-provided adapter and an active task context, the outer Goal can execute a cell calling total(), which invokes identify_ids() in a child frame. The parent resumes its cell after the child returns. This example illustrates composition; it is not a complete live adapter.

## Frame and lifecycle

Each invocation has a unique ID, optional parent ID, namespace, completed-cell history and decision count. Context variables track the active task and frame. Bound arguments, explicit capabilities and standard builtins initialize a fresh namespace. Cells execute using the same dictionary for globals and locals.

The model receives the objective, signature, input names, capability descriptions, binding summaries, completed-cell code and remaining decision budgets. Collections are summarized by size rather than automatically serialized.

| Decision | Effect |
| --- | --- |
| Execute(code) | Execute a native Python cell and record its code on success. |
| Finish(binding) | Return the existing named object after type validation. |
| Fail(reason) | Raise GoalFailed. |

The invocation and enclosing task count all model decisions, including terminal decisions. Exhaustion raises GoalBudgetExceeded. Cell exceptions propagate normally. Finally, the runtime restores the parent frame and releases its own references; returned objects and functions may retain references under normal Python semantics.

## Execution boundary

The current implementation uses in-process exec with standard builtins. Explicit capabilities are an interface convention, not an authorization boundary. Namespace separation is not a sandbox; introspection, imports and shared mutable references remain possible. Decision budgets do not bound execution time inside a cell. External effects are not rolled back. Durable recovery and asynchronous Goals are not implemented.

Use trusted scripted adapters for offline tests. Live execution requires a suitable isolation design and host integration. The external AppWorld harness is not included.

## Relationship to managed Tulga

The original [managed runtime](managed_runtime.md) uses Programs, WorkFrames, explicit stored values and managed Plans. Python-native Goals instead use native Python object references, functions and exceptions, adding invocation-local objective resolution. The two packages are independent. The [evaluation](experimental_results.md) tests top-level Goal execution; it does not establish a benefit from nested composition.
