# Tulga

Tulga adds model-driven functions to Python. A function’s docstring states its objective, its signature defines its contract, and a model supplies Python cells when the function is called. Use Goals for decisions that need interpretation, and use ordinary Python for deterministic work and external operations.

## Installation

Requires Python 3.10 or later. From the repository root:

```sh
python -m pip install .
```

## Offline example

```python
from tulga import context, goal


@goal
def classify(text: str) -> str:
    """Classify the message as billing or general support."""


actions = iter([
    {"kind": "execute", "code": "category = 'billing'"},
    {"kind": "return", "name": "category"},
])
with context(model=lambda prompt: next(actions)):
    assert classify("I was charged twice") == "billing"
```

A real model adapter is a callable that accepts the context dictionary and returns an action dictionary or its JSON encoding. The actions are `execute` with `code`, `return` with the name of an existing variable, and `fail` with a reason. The adapter owns provider communication, authentication, and any provider retry policy.

## Compose with Python

Pass objects and functions as arguments or expose them by name with `@goal(namespace={"lookup": lookup})`. Each invocation gets a fresh namespace. Its cells share that dictionary, and Python functions defined by a cell can access the same globals. Arguments, exposed objects, and returned results retain their Python identity. Mutations to shared objects remain visible to their owners.

A Goal can call an ordinary function that calls another Goal. The child has its own namespace, and the parent can use the returned object directly. The [reimbursement example](examples/reimbursement.py) uses a Goal to select IDs and ordinary Python to sum the corresponding expenses.

## Async calls and events

Use `async def` for an asynchronous Goal and provide a model callable returning an awaitable. Generated cells support top-level `await`. For example, expose an async `request_approval` function and have the cell execute `approved = await request_approval(description)`. The call retains its namespace while it waits, and Tulga makes no further model request until the cell finishes. The host controls Futures, Queues, Events, routing, and task lifetimes. See the [approval example](examples/approval.py).

A sync Goal uses a sync model and executor. Async code can call a sync Goal directly with sync settings or use `asyncio.to_thread` to avoid blocking its event loop. Calling an async Goal from sync code gives the caller a coroutine to schedule or await. Tulga uses the host’s event loop.

## Configuration and limits

- `configure(model=...)` sets process defaults. `with context(...)` overrides settings while the scope is active.
- `@goal(max_steps=20)` sets the per-invocation decision limit. `context(max_steps=100)` shares a decision limit across calls in the scope, including nested and concurrent calls. An inner scope with its own limit charges both scopes. Calls outside an explicit context get independent shared limits. Limits count model decisions, including rejected proposals.
- `max_context_bytes` caps the compact ASCII JSON representation sent to the adapter. The context protects the objective, instructions and return contract, reports omissions, and shows bounded samples of collections. Provider-specific tokens and message overhead depend on the adapter.
- `summarize(value)` can provide a JSON-compatible view of an object. Returning `None` selects the default. A custom `context_builder(function=..., namespace=..., history=..., settings=...)` replaces the optional fields. The public `build_context` supplies the defaults, including `variables` and `history`. History captures bounded output from the cell’s default `print`. Namespace and history views are read-only at the mapping level. Values retain their Python identity.
- A custom `executor(code, namespace)` can replace cell execution. For async Goals it must return an awaitable. An optional synchronous `trace(event)` gets lifecycle metadata such as event names and invocation IDs. Trace callbacks receive no argument values, code, or output.
- `timeout` is in seconds. Sync Goals check for expiry between operations. Async Goals use native asyncio timeouts and cancellation at suspension points. CPU-bound Python or a blocking call can run past a deadline. A timeout is observed when control returns to Tulga or an asyncio suspension point. Decision limits do not measure execution time.

## Failure and recovery

Malformed actions, invalid returns, syntax errors, and selected arithmetic, lookup, attribute, name, type and value errors originating in generated Python receive bounded corrective feedback. The failed cell’s namespace and any effects remain visible. Host callback errors, provider failures and control-flow exceptions propagate. An explicit `fail` raises `GoalFailed`, and exhausting a decision budget raises `GoalBudgetExceeded`. Callers can use ordinary `try` and `except` and decide whether to start a fresh invocation.

For effectful operations, use deterministic code to enforce approval and other prerequisites. Supply operation-specific verification or idempotency keys when needed. A failed operation can have succeeded externally. Tulga does not replay failed cells or roll back effects. Invocation state lives in memory and is lost on process exit.

## Execution boundary

The default executor runs trusted generated Python in the host process. Explicit namespace exposure controls what is prebound. Generated code can still use builtins, imports and introspection, and can reach host resources available to the process. Use an appropriately isolated executor for untrusted code, and keep production credentials outside its reach. Process isolation changes how live object references, nested calls, awaitable events and effects can be shared.

The model sees the constructed context, including selected value previews and cell output. Use host-side context builders or summarizers to exclude sensitive information.

## Experimental results

Reported AppWorld test-normal scores (168 tasks):

| Configuration | Passed | Accuracy |
| --- | ---: | ---: |
| Refactored Tulga | 143/168 | 85.1% |
| Standalone persistent Python | 140/168 | 83.3% |
| Earlier Python-native prototype | 139/168 | 82.7% |
| Managed Tulga + persistent Python | 133/168 | 79.2% |

These are descriptive results, not controlled architecture-only comparisons. Guidance and exact evaluated refactor source identity are not fully verified; one run per configuration does not establish superiority. See [evaluation details](docs/experimental_results.md).

## Documentation

- [Architecture and execution semantics](docs/python_native_goals.md)
- [Reimbursement example](examples/reimbursement.py)
- [Async approval example](examples/approval.py)

## Related work

Listed for context, not as dependencies or a novelty claim: [CodeAct](https://arxiv.org/abs/2402.01030), [smolagents](https://github.com/huggingface/smolagents), [Marvin](https://github.com/PrefectHQ/marvin), [Magentic](https://github.com/jackmpcollins/magentic), and [Recursive Language Models](https://arxiv.org/abs/2512.24601). Persistent Python agents, including Capybara-style execution, share the basic code-execution loop; Tulga focuses on function-level composition, not a claim of a novel agent algorithm.

## Earlier implementations

The predecessor prototype scored 139/168 on AppWorld test-normal across two disjoint cohorts. That result measures the earlier prototype. The current package includes offline tests with scripted models and local functions. See [historical results](docs/experimental_results.md). The managed implementation and its documentation are preserved at commit `8fcaedec` on `archive/managed-tulga`.
