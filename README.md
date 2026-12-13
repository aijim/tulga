# Tulga

**An experimental Python-native library for objective-driven computation.**

A conventional Python function defines a procedure. A Goal defines an objective, inputs and a return contract; a model determines the procedure at invocation time. Tulga explores composing these two forms of computation using ordinary Python.

The repository contains two research implementations: the lightweight [Python-native Goals prototype](experiments/python_goals/README.md) and the original managed Tulga agent runtime. The former is independent of the latter. Installing from the repository root with `pip install .` installs the original managed runtime; install the native prototype from `experiments/python_goals` instead.

## Quick start

Python 3.10 or later is required.

```sh
git clone https://github.com/aijim/tulga.git
cd tulga/experiments/python_goals
python -m pip install -e '.[test]'
python -m pytest -q
```

This offline example uses scripted model decisions, not paid inference.

```python
from python_goals import Execute, Finish, GoalRuntime, goal

@goal
def eligible_ids(expenses: list[dict], limit: int = 100) -> list[int]:
    """Choose expense IDs within the reimbursement limit."""

def reimbursement(expenses):
    selected = set(eligible_ids(expenses))
    return sum(e["amount"] for e in expenses if e["id"] in selected)

class Scripted:
    def __init__(self):
        self.actions = iter([
            Execute("result = [e['id'] for e in expenses if e['amount'] <= limit]"),
            Finish("result"),
        ])

    def next_action(self, context):
        return next(self.actions)

runtime = GoalRuntime(Scripted())
with runtime.task(max_steps=5):
    print(reimbursement([{"id": 1, "amount": 45}, {"id": 2, "amount": 120}]))
# 45
```

## Design

- Native Python for deterministic computation and model-generated cells.
- A fresh invocation frame for each Goal, with a persistent local namespace across its cells.
- Explicit arguments, callable capabilities and validated return types.
- Nested Goals and ordinary Python functions compose through normal calls and exceptions.
- Per-invocation and shared task decision budgets; runtime-owned frame references are released on exit.

The prototype is synchronous. It uses in-process Python execution with standard builtins, not a security sandbox. Shared mutable objects and external effects are not rolled back. Live model adapters and AppWorld harnesses used for the reported evaluation are not included in this prototype.

See [Python-native architecture and semantics](docs/python_native_goals.md) and the [prototype guide](experiments/python_goals/README.md).

## Experimental results

AppWorld test-normal, 168 tasks:

| Configuration | Passed | Success rate |
| --- | ---: | ---: |
| Standalone persistent Python | 140/168 | 83.3% |
| Python-native Goals | 139/168 | 82.7% |
| Managed Tulga + persistent Python | 133/168 | 79.2% |
| Managed Tulga + stateless Python | 133/168 | 79.2% |

The standalone and stateless managed controls used hand-written task guidance. Guidance for the original persistent managed run is not independently verified. The first native batch reported no learned guidance (whether hand-written guidance was used is unspecified); guidance for the second batch is not documented in the available summary. These rows are not architecture-only comparisons. The exact evaluated native source revision is unverified.

The earlier managed-runtime evaluation scored 230/336 attempts (68.5%) across two runs with a different revision and interface; it is reported separately in the results guide.

The Python-native result combines two disjoint batches (17/43 and 122/125). The standalone loop achieved the highest observed score. These descriptive comparisons do not establish equivalence, architectural superiority, or the benefit of nested Goal composition. The split was used during development; evaluation harnesses and raw traces are external to this repository.

See [experimental results](docs/experimental_results.md) for details and limitations.

## Documentation

| Guide | Scope |
| --- | --- |
| [Python-native Goals](docs/python_native_goals.md) | Invocation, composition, scope and execution boundaries |
| [Prototype quick start](experiments/python_goals/README.md) | Installation and runnable offline example |
| [Experimental results](docs/experimental_results.md) | Current and historical evaluation |
| [Original Tulga README](docs/managed_runtime.md) | Managed runtime installation, examples and related work |
| [Original architecture](docs/architecture.md) | Controller, Information and execution model |
| [Original programmer's guide](docs/understanding_tulga.md) | Programs, WorkFrames and managed execution |

## Related work

These approaches are listed for context, not as dependencies or a novelty claim.

- [Marvin](https://github.com/PrefectHQ/marvin) and [Magentic](https://github.com/jackmpcollins/magentic): Python interfaces for model-backed functions.
- [CodeAct](https://arxiv.org/abs/2402.01030) and [smolagents](https://github.com/huggingface/smolagents): agents that generate executable code.
- [Recursive Language Models](https://arxiv.org/abs/2512.24601): model-driven computation in a REPL with recursive model calls.

Related work on the original managed architecture is listed in its [guide](docs/managed_runtime.md).

## Status

Experimental research software, not a production agent platform. The original managed runtime remains available; the Python-native prototype investigates a smaller programming abstraction rather than claiming a better agent framework.
