# Structured control capabilities

`runtime.unified.ControlExecutor` provides a synchronous host-facing interface for composing registered actions in local task frames. It supports `sequence`, `foreach`, and `subtask`. It does not execute generated Python. The caller supplies an active parent frame and receives the ID of a result binding exported to that frame.

```python
from tulga.runtime.unified import ControlExecutor

control = ControlExecutor(runtime)
body = {
    'control': 'sequence',
    'steps': [
        {'id': 'doubled', 'action': 'double',
         'arguments': {'x': {'$input': 'item'}}},
    ],
    'outputs': {'value': {'$step': 'doubled'}},
}
binding = control.execute('parent', {
    'control': 'foreach',
    'collection': {'$input': 'items'},
    'body': body,
}, {'items': [1, 2, 3]})
results = runtime.retrieve_binding('parent', binding).value
# [{'value': 2}, {'value': 4}, {'value': 6}]
```

The example assumes an existing active frame with ID `parent` and a `double` action registered with the runtime. A complete runnable test is in [test_control_capabilities.py](../tests/test_control_capabilities.py). `sequence` steps may instead contain `{'id': ..., 'capability': ..., 'inputs': ...}` to nest another capability. Input and prior step references use `{'$input': name}` and `{'$step': id}` respectively. A step result from a nested capability is the entire exported result. The sequence's `outputs` mapping is its result.

`foreach` accepts a list or an input reference to a list. Each body receives the explicit inputs plus `item` and `index`; those two names are reserved for the current iteration. Its default `on_failure` is `fail_fast`. With `on_failure: collect`, each result is an ordered `{'status': 'completed', 'value': ...}` or `{'status': 'failed', 'error': ...}` record. Only `concurrency: 1` is currently supported; other values are rejected.

For goal-driven execution, construct `ControlExecutor(runtime, goal_runner=runner)`. The host-provided synchronous `runner(frame_id, goal, inputs)` returns a mapping with exactly the names listed in the subtask's `outputs`. A subtask specification is `{'control': 'subtask', 'goal': '...', 'outputs': ['result']}`. The runner can use the supplied frame and the existing runtime to perform authorized work. It is responsible for implementing goal-driven reasoning and respecting its own budget; this interface does not automatically connect the flat reactive controller.

Every capability invocation creates a child frame. Explicit inputs become local bindings, and the result is exported on completion; other local bindings and the frame's active history are archived. Action results and receipts, including idempotency keys, remain available through the runtime's existing provenance and snapshot mechanisms. Existing descendant/global binding visibility and inherited constraints still apply: a frame is not a security sandbox, and the host remains responsible for authorization. Scope closure does not delete archived information.

These capabilities run synchronously and do not provide durable continuation during an invocation, retries, automatic procedure acquisition, compatibility checks, or neural fallback. A saved runtime can preserve completed results and receipts, but an interrupted external effect may need reconciliation before another invocation. Do not use this interface for asynchronous actions. The capabilities are not yet advertised as model-selectable tools in the reactive interface.

## Stateful iteration

A sequential `foreach` may declare `carry: {'initial': ..., 'from_output': 'name'}`. The initial value can contain input references. Each body receives `carry` in addition to `item` and `index`; all three names are reserved when carry is enabled. `from_output` must name an output declared by the body. The body completes before that output becomes the carry for the next item. The result is `{'results': [...], 'carry': final_value}`; with an empty collection, the final value is the initial carry. Without `carry`, the existing list result and behavior remain unchanged.

For example, the subtask is nested inside a sequence using the existing `capability` and `inputs` form:

```python
body = {
    'control': 'sequence',
    'steps': [{
        'id': 'work',
        'capability': {'control': 'subtask', 'goal': 'Process the current item',
                       'outputs': ['answer', 'advice']},
        'inputs': {'item': {'$input': 'item'}, 'carry': {'$input': 'carry'}},
    }],
    'outputs': {
        'answer': {'$step': 'work', 'path': ['answer']},
        'next': {'$step': 'work', 'path': ['advice']},
    },
}
spec = {'control': 'foreach', 'collection': {'$input': 'items'},
        'body': body, 'on_failure': 'collect',
        'carry': {'initial': None, 'from_output': 'next'}}
```

Input and step references optionally accept `path`, a list of dictionary keys and nonnegative list indices, with the same projection rules as runtime binding references. For example, `{'$input': 'item', 'path': ['details', 0]}`. A bad or missing path fails the iteration. The executor does not infer or rewrite literal item data; procedures must refer to the current `item` explicitly.

A successful action returning `False` is **not** a failed iteration. To use an existing boolean check as a gate, follow it with a registered action whose precondition requires `True`, or use a registered checking action that raises on failure. Only after the full body succeeds is its output committed. Under `collect`, failed iterations return failure records and retain the last committed carry. Under `fail_fast`, the exception propagates; the cancelled foreach frame's archived `<frame-id>:carry` binding records the last committed value and its provenance. Completed action receipts, local bindings and histories remain in the runtime's existing evidence and archives.

When a control specification includes carry, its carry or returned value can contain the existing `{'$ref': {'binding': ..., 'path': [...]}}` form. In that case, returned references to local resolved bindings are promoted through the control scopes and made visible to descendants of the receiving scope, so subsequent iterations and the caller can resolve them after the producer closes. This explicitly exports the referenced information and changes its visibility; hosts must apply their normal authorization rules. References that are invalid, inaccessible, or point to an archived binding are rejected. Failure traces can remain archived in their producing scope; only successful outputs update carry.

A goal runner may return advice or a reference to a trace as ordinary output. It and the host's input mapper decide what to produce and present; the executor does not construct experience, select advice, or embed earlier traces into later ones. Passing a prior trace into a runner still makes it the runner's responsibility to avoid copying it recursively.
