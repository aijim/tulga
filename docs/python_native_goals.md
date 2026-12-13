# Python-native execution

Tulga is a Python library, not a replacement scheduler or interpreter. The public API is goal, configure, context, build_context, GoalFailed and GoalBudgetExceeded.

## Invocation

1. The decorator binds arguments and validates annotations.
2. A fresh namespace contains arguments, explicitly exposed objects and Python builtins.
3. The context builder observes the namespace and recent history, presenting bounded JSON-compatible summaries.
4. The host model callable receives that context and returns an execute, return or fail action.
5. Execute runs native Python in the same namespace; the next model request observes its current state.
6. Return selects an existing variable, validates its type and returns the original object. Fail raises an exception.

The implementation is in [execution.py](../tulga/execution.py), [presentation.py](../tulga/presentation.py), [model.py](../tulga/model.py) and [configuration.py](../tulga/configuration.py).

## Scope and composition

Each invocation owns a separate namespace and history. Ordinary Python calls handle nesting; shared mutable objects retain identity. A child call receives explicit arguments and its own context. No separate WorkFrame or value store is required.

## Context

The default builder prioritizes inputs, exposed names and recent variables, summarizes collections with bounded previews, and includes recent cell history and bounded print output. Required objective, signature, instructions and action protocol are protected by the byte limit; omissions are reported. Custom builders and summarizers can change optional presentation. A read-only mapping is not deep object isolation. The byte limit is not a provider token limit.

## Events and concurrency

Async decorated functions use an awaitable model adapter and support top-level await in generated cells. The host owns the asyncio event loop, Futures, Queues and event routing. While a cell awaits an event, its namespace remains alive and no further model request is made for that invocation. See [approval example](../examples/approval.py). Sync calls require sync adapters; do not block the event loop with slow sync work.

## Recovery and limits

Malformed actions, invalid returns, syntax errors and selected generated-code exceptions receive bounded corrective feedback. Host callback errors, provider errors and control-flow exceptions propagate. Partial mutations and external effects survive failed cells; no automatic replay or rollback is provided. Verify uncertain effects before retrying. Explicit failure and exhausted budgets raise GoalFailed and GoalBudgetExceeded respectively.

Context managers share decision budgets across nested and concurrent calls; inner explicit limits also charge enclosing limits. Timeouts are cooperative and cannot interrupt arbitrary blocking code. State is in memory, not durable.

## Security

Default execution is in-process with normal builtins, imports and introspection. Explicit namespace exposure is not a security boundary. Use a suitable isolated executor for untrusted code and keep credentials outside its reach. Custom context builders can reduce sensitive data exposure but do not sandbox execution.

## Historical implementation

The managed runtime and original guides remain available at [the pre-refactor main commit](https://github.com/aijim/tulga/tree/a782f96568859c0c1d9ed2e5987b0689001e8f20).
