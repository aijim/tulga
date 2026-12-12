# Executor

The Executor implements deterministic execution mechanisms for Calls and Plans. It is part of the same Controller-managed runtime as model-driven Goals, not a separate autonomous agent or skill engine.

The Executor operates on authorized inputs from the Controller-owned Information foundation. It returns results and proposed updates through transitions rather than writing persistent information independently.

## Capabilities and operations

A capability describes an available operation to the runtime and model. A registered `Operation` provides an implementation, named input types, output type, description and optional asynchronous, confirmation, effect, metadata and mutation-verification hooks.

The host supplies authorized operations through an OperationRegistry or backend. External services and credentials remain outside core.

## Call execution

OperationExecutor finds the registered operation, validates concrete arguments, dispatches the invocation, validates the result and returns an outcome. Asynchronous operations return a correlated wait condition; a matching external result resumes the Call without redispatch.

For example, an illustrative `read_expenses` operation may return `[12, 8]`. The Executor returns the result to the Controller, which stores it and publishes the declared output. The Executor does not independently modify parent bindings.

## Plan execution

ScriptInterpreter executes admitted bounded Python-like Plans. It maintains control state and local values across advances. A Plan can spawn Calls, Goals and nested Plans through managed control constructs. At a child invocation it suspends, returns a Spawn outcome, and resumes after Controller delivery.

Illustrative Plan logic (not a complete public API example):

```python
amounts = [12, 8, 5]
total = 0
for amount in amounts:
    total = total + amount
return total
```

The expected logical output is `25`. A Plan has one result, which may be structured. Successful assignments can survive iterations; iterations are not transactions.

### Writing a Plan

Use assignments, arithmetic, comparisons, `if`/`else`, bounded `for` loops and
`return` in a managed Plan. The managed helpers include `append`, `json_encode`,
`concat_text` and `replace_text`. Additional Python computation, such as `len`,
comprehensions and sorting, requires the optional hybrid executor.

The managed primitives are `call("operation", ...)`, `goal("instruction", ...)`
and `plan("script", ...)`. A child Goal or Plan accepts explicit `inputs` and an
optional `output_type`. Calls execute in program order. A successful observation
does not automatically stop later operations: use an explicit condition and
`return` to finish the Plan early. `return` exits the whole Plan, not only a loop.
`break`, `continue`, `while`, imports and user-defined functions are unsupported.

Plans return one output named `result`. An object or collection can be the value
of that result; named `OutputContract.fields` are rejected before execution.
Use `OutputContract(output_type="dict")` to require an object result, rather than
declaring separate named outputs. Goals support their own named output contracts.

## Managed and hybrid execution

Managed interpretation is the default. An optional native Python executor delegates admitted pure computational regions to a filtered worker. Managed Calls, Goals and control boundaries remain in the existing Plan runtime. Native execution does not provide arbitrary Python, external tool access or general multi-Call batching.

```python
from tulga.adapters.python import SandboxedPythonProcess
from tulga.core import ScriptInterpreter
from tulga.core.executor.native_python import NativePythonExecutor

plan_executor = ScriptInterpreter(
    native_python=NativePythonExecutor(SandboxedPythonProcess())
)
# Pass plan_executor=plan_executor to TulgaAgent.
```

This configures the optional executor; it does not execute a Plan. The worker must support the required isolation, otherwise execution fails closed. Native region outputs are validated and published atomically at region boundaries. Successful logical outputs should be partition-invariant; failure state and resource stops may depend on region boundaries.

### Binding-local changes

Tulga uses values, not persistent Python object identities. With hybrid execution,
supported `append`, `sort`, `reverse` and augmented assignments replace the named
binding's value. Other bindings keep their previous values, including values nested
inside another collection.

For example, the following hybrid Plan returns `[[1]]`:

```python
a = [1]
b = [a]
a.append(3)
return b
```

After the append, `a` contains `[1, 3]`; `b` still contains `[[1]]`. This is
binding-local copy-on-write, and deliberately differs from ordinary Python alias
mutation. Splitting a successful computation into different native regions must
not change its logical output.

Mutating methods must be standalone statements on a named list, such as
`a.append(3)`. Forms such as `result = a.append(3)` or
`container["items"].append(3)` are rejected. In a managed-only Plan, use
`a = append(a, 3)` to produce and assign a replacement list.

### Native computation restrictions

Hybrid execution adds supported list/dictionary comprehensions, string formatting,
approved builtins and approved string/collection methods. Sorting keys may use a
simple lambda. Use `record["field"]` for data access; native attribute access is
restricted to approved method calls. Convert iterators and views to lists before
passing them across a managed boundary, for example `list(records.keys())`.

The supported function and method inventories are defined in
[execution_partition.py](../tulga/core/executor/execution_partition.py), rather
than unrestricted Python. Dynamic calls, arbitrary object methods, generators,
sets and native invocations of external tools are unsupported. All external
operations still pass through managed Calls. The supplied sandbox requires Linux
x86_64 and an available syscall filter; it has no automatic trusted-local fallback.

### Limits and publication

These are the implementation defaults; a host may supply supported explicit
settings. They are separate limits with separate meanings.

| Limit | Default | What it bounds |
|---|---:|---|
| Published collection size | 1,000 entries | Each nested list or dictionary in a persistent value, across execution backends |
| Managed loop iterations | 100 | The input collection of each managed `for` loop |
| Managed execution steps | 1,000 | Managed Plan execution, independently of host advances |
| Plan AST size / nesting | 500 nodes / 32 levels | Plan admission |
| Native region AST size | 500 nodes | Both original and normalized native computation |
| Native wall time | 2 seconds | One worker invocation |
| Native address space | 256 MiB | One worker process |
| Native serialized input / output | 1 MiB each | Communication with the worker |

Publication limits apply recursively, including to Call results, native expression
results and every output of a native region. All region outputs must pass before
any is published. Temporary native collections may exceed 1,000 entries if the
published outputs fit and computation stays within worker limits. Region outputs
are inferred by the partitioner, so a named intermediate may itself be an output;
do not assume every Python local is exempt from publication checks.

Managed loop limits do not count native computational iterations. Native work
remains subject to its sandbox limits. Model decisions, model request size,
application invocations, host advances and overall deadlines are separate host or
application policies; raising one does not raise the others.

## Effects and failures

Before-dispatch rejection has no external effect. After dispatch, an error can leave the effect uncertain. Capability-declared mutation identity and verification allow the runtime to check uncertain outcomes before retrying. This does not guarantee universal exactly-once execution or rollback.

Failed Plans retain successful-prefix evidence and declared recovery outputs. The parent can choose fresh work; remaining-work descriptions are not automatically executable continuations.

A native region is one atomic computation and publication unit. An exception,
timeout or invalid output publishes none of that region's outputs. Previously
committed values and external effects remain intact. Recovery uses the last
committed state, with evidence identifying the failed region and available values.
Changing region boundaries may therefore change recovery state after failure, even
though successful logical outputs must stay the same. There is no statement-level
checkpointing, cross-region rollback or serialization of a suspended Python worker.

## Implementation map

- `tulga/core/executor/registry.py`: operation registration and backend adaptation.
- `operation_executor.py`: Call execution and mutation checks.
- `script_interpreter.py`: managed Plans and continuation state.
- `execution_partition.py`: native-region admission and partitioning.
- `native_python.py`: computational transfer and validation.
- `tulga/adapters/python/process.py`: concrete worker transport.

See [Controller](controller.md), [Response Grounding](response_grounding.md) and [Information Management](information_management.md).

## Admission failures

Managed and hybrid script validation raise the same `ScriptValidationError` for
unsupported syntax, iterator transfers and admission limits. The public exception
remains available from `tulga.core`. Invalid Plans are rejected before child
execution; the Goal receives feedback and can try another decision within its
budget. Unexpected validator exceptions remain runtime errors rather than
recoverable model feedback. Native worker validation uses the same admission
rules without importing the runtime into the isolated worker.
