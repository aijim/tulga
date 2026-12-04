# Execution-centric bindings

This experimental implementation is separate from the existing τ² agents and does not modify their outputs or prior experiments.

`runtime/execution_binding/` provides an incremental store, guarded updates, lifecycle validation, safe reference paths, deterministic operations and tool-result capture. Bindings have stable IDs, names, optional meaning and intention, expected type, status, provenance, dependencies and versions. A successful result is decoded as JSON when possible and otherwise retained as text; the exact raw tool observation and source action are retained in provenance. Duplicate output IDs are rejected. A failed or rejected tool call invalidates its unresolved output instead of resolving it. Existing unrelated bindings survive create, resolve, update and invalidation. Explicit updates require the expected version.

References have the form `{"$ref":{"binding":"order","path":["items",0,"item_id"]}}`. The runtime checks binding existence, resolution, validity and each dictionary key/list index, and then validates the resolved arguments against the native tool's schema before execution. Both literals and references are supported in the reference conditions. Exact reproduction of a selected value is guaranteed by deterministic lookup; choosing a semantically correct binding or path is still the model's responsibility.

The generic internal operations are `get_field`, `select`, `filter`, `count`, `sum`, `compare` and `sort`. Their output is a separate derived binding with provenance and a dependency on the input binding. Computation uses no task-specific policy or hard-coded answer. Invalid operations are logged and consume budget. Automatic dependency-driven invalidation is not implemented.

`adapters/tau2/execution_agent.py` asks the model for a JSON decision, optional output binding, and—in the B3/B4 conditions—optional references; B4 also permits internal operations. An observed tool result is captured directly when an output binding was declared, without a separate extraction call. Calls without a declaration stay in the complete visible history and are not bound. Unstructured user observations remain in history. B2–B4 preserve full history plus bindings, rather than implementing context projection. Their prompt currently includes both the bound value and raw-observation provenance, so structured content can be duplicated in context and increase token cost. State is incrementally maintained instead of being replaced.

## Conditions and limits

- B1: original semantic-state replacement agent.
- B2: execution agent with direct tool-result binding and incremental store; literal tool arguments.
- B3: B2 plus references; literals remain allowed.
- B4: B3 plus generic internal operations.

All use the same pinned retail benchmark, native tools and policy, model, user model, seed, step and error limits. A B4 internal operation is charged as a simulator step through `BudgetedOrchestrator`, including failed operations; the accompanying additional model calls are tracked. B1's state-update model calls are counted as calls and tokens, consistent with the existing pilot. The step accounting does not impose equal LLM-call budgets. The benchmark allows a pending native tool response to complete before checking termination, so recorded step counts can exceed the nominal 30-step limit; this behavior applies to every condition.

Important confounds: B1 uses the existing agent's native tool-calling protocol and recent-history/state prompt; B2–B4 use a JSON planning protocol and full history plus a store, with single native tool calls per action and strict pre-validation of native argument schemas; B1 relies on the benchmark tool path. Thus B1 versus B2 cannot isolate direct binding alone. B2 versus B3 and B3 versus B4 are closer ablations, but model-generated decisions and user-simulator utterances vary; five tasks and one run are only an integration pilot. Internal computations, references and output bindings are model-selected and may not be used. Reference failures are deterministic to detect; incorrect but well-formed reference selections and incorrect literals require manual annotation and are reported unknown, not zero. Tool errors and official reward are not substitutes for that annotation.

Run the offline replay and pilot:

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m experiments.execution_binding_offline
.venv/bin/python -m experiments.execution_binding_pilot --conditions B1 B2 B3 B4
```

The offline test exhaustively checks structured successful tool observations from the saved five-task pilot, comparing decoded values, raw source observations and all matching identifier leaf paths. Its exact identifier resolution checks use known paths extracted from the observations; they do not measure autonomous model reference selection.

A separate model-backed path-selection probe uses saved order-shaped tool outputs and asks for generic fields (the order ID, the first item ID, and the first payment-method ID) without putting the expected values or paths in the request. It checks both path validity and resolved value against that visible data. This is a narrow diagnostic, not an end-to-end agent evaluation; the same fields are repeated across five observed examples. Run it with `.venv/bin/python -m experiments.reference_selection_probe` and see `results/reference_selection_probe.jsonl`.
