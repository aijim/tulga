# Python-native Goals

This offline prototype implements synchronous, objective-driven functions as a small Python library. It lives outside the Tulga package and has no dependency on the Tulga runtime.

## Try it

From this directory, install the library and its test dependency, then run the offline suite.

```sh
python -m pip install -e '.[test]'
python -m pytest -q
```

A Goal declaration supplies a docstring and Python annotations. The caller sees the declared signature and receives an ordinary Python object. This example uses a scripted adapter and makes no network requests.

```python
from python_goals import Execute, Finish, GoalRuntime, goal


@goal
def eligible_ids(expenses: list[dict], limit: int = 100) -> list[int]:
    """Choose expense IDs whose amount is within the reimbursement limit."""


def reimbursement(expenses):
    selected = set(eligible_ids(expenses))
    return sum(item["amount"] for item in expenses if item["id"] in selected)


class Scripted:
    def __init__(self):
        self.actions = iter((
            Execute("eligible = [item for item in expenses if item['amount'] <= limit]"),
            Execute("result = [item['id'] for item in eligible]"),
            Finish("result"),
        ))

    def next_action(self, context):
        return next(self.actions)


runtime = GoalRuntime(Scripted())
with runtime.task(max_steps=5):
    assert reimbursement([{"id": 1, "amount": 45}, {"id": 2, "amount": 120}]) == 45
```

## Invocation semantics

- Each Goal call creates a fresh namespace. Cells within that call use the same dictionary for Python globals and locals. A function defined in one cell can read bindings created by later cells.
- A Goal starts with its bound arguments, standard Python builtins, and the explicit callables listed in `@goal(capabilities=[...])`. It receives no implicit bindings from its caller. Capability names, signatures, and docstrings are included in model context. A capability can itself be a Goal, or it can call one using ordinary Python.
- A nested call gets its own frame and namespace. Its parent resumes the same Python cell with the child's return value or exception. Goals can be invoked through deterministic Python functions in either direction.
- `Execute(code)` runs a native Python cell. `Finish(binding)` selects an existing name in the current namespace. `Fail(reason)` raises `GoalFailed`. The model receives bounded summaries of local values plus the code of completed cells. If it needs to see details of a collection, it can bind a small Python string that describes the relevant items.
- Argument binding follows `inspect.signature`, including defaults and variadic arguments. Typeguard checks input and output annotations, including every item in typed lists and dictionaries. The runtime returns the original object. Mutating a shared object is visible to anyone who has a reference to it.
- `max_steps` on the Goal and the budget of `runtime.task()` both count model decisions, including the finishing or failing decision. Nested and sequential Goals share the task budget. Exhaustion raises `GoalBudgetExceeded` with a `scope` identifying the exhausted budget. Ordinary Python exceptions raised by a cell or capability propagate to the caller.
- On exit, the runtime releases its references to the invocation namespace and restores the parent frame. A returned function can still keep and use its globals through normal Python references. A failure does not roll back changes to input objects or effects of capabilities.

## Execution boundary

The prototype uses native `exec` in-process with normal builtins. Namespace isolation governs ordinary binding lookup. It does not sandbox Python, prevent access through introspection, or impose a time limit on code inside a cell. Use trusted scripts for the offline experiment. Running model-generated code live would require a separate isolation design compatible with the host objects and capabilities being exposed.
