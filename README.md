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

## Features

- **Python-native composition:** Goals and ordinary functions can call each other, passing live Python objects directly.
- **Persistent execution:** Cells share a namespace within each invocation.
- **Async support:** Async Goals can await external operations, events, or human approval using the host event loop.
- **Configurable runtime:** Set model adapters, decision budgets, context limits, timeouts, and custom context builders or executors through `configure()`, `context()`, and `@goal`.

## Failure handling and execution boundary

Goals provide bounded corrective feedback for selected execution errors. Explicit failures and exhausted budgets raise exceptions that callers can handle with ordinary Python. External effects are not rolled back or automatically replayed.

The default executor runs trusted generated Python in the host process. Use an isolated executor for untrusted code and avoid exposing sensitive data to the model.

## Experimental results

AppWorld test-normal (168 tasks):

| Configuration | Passed | Accuracy |
| --- | ---: | ---: |
| Tulga (final run) | 143/168 | **85.1%** |
| Standalone persistent Python | 140/168 | 83.3% |

These are descriptive results, not controlled architecture-only comparisons. The evaluated source revision and guidance have not been independently verified, and the difference does not establish superiority. See [evaluation details](docs/experimental_results.md) for earlier runs and limitations.

## Documentation

- [Architecture and execution semantics](docs/python_native_goals.md)
- [Reimbursement example](examples/reimbursement.py)
- [Async approval example](examples/approval.py)

## Related work

Listed for context, not as dependencies or a novelty claim: [CodeAct](https://arxiv.org/abs/2402.01030), [smolagents](https://github.com/huggingface/smolagents), [Marvin](https://github.com/PrefectHQ/marvin), [Magentic](https://github.com/jackmpcollins/magentic), and [Recursive Language Models](https://arxiv.org/abs/2512.24601). Persistent Python agents share the basic code-execution loop; Tulga focuses on function-level composition, not a claim of a novel agent algorithm.

## Earlier implementations

The managed implementation and its documentation are preserved at commit `8fcaedec` on `archive/managed-tulga`.
