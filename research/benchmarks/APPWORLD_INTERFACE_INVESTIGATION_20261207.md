# AppWorld tool-interface investigation

These are single development-task runs with GPT-5.6 Luna, medium reasoning, and a 15-decision limit. They are exploratory, not a matched statistical comparison or a held-out benchmark score. Earlier test-split cases were inspected separately; this investigation uses only the development split. Raw artifacts can contain simulated credentials and should remain private.

## What happened

The Responses API can emit multiple assistant messages with `commentary` and `final_answer` phases. Development traces contained JSON-shaped action proposals in commentary, followed by a final decision that assumed additional actions had occurred. Tulga correctly must not execute commentary as tool calls, and cannot assume the proposed work happened. Whether those intermediate proposals caused the model's final decision is an inference, not established causality.

Native function calling was tested as an alternative. The host records and accounts for native model requests, tool definitions and provider usage using the same recorder as JSON mode; the normal Tulga action validation and AppWorld evaluator remain in use. `--interface native` is experimental and does not currently combine with `--cache-catalog` in this harness.

| Task and condition | Official evaluator | Observed behavior |
| --- | --- | --- |
| `50e1ac9_1`, corrected JSON, 2,048 output tokens | Fail | Three decisions; the model reported credentials unavailable without first looking them up. |
| `50e1ac9_1`, native, 2,048 output tokens | Pass | Fifteen decisions, 11 AppWorld interactions; it retrieved app data and submitted the correct task answer. The external task was complete but Tulga's local task remained active at the decision limit. Four repeated completion calls followed the first one. |
| `d4e9306_1`, corrected JSON, 2,048 output tokens | Fail, 2/6 checks | Stopped after ten calls when one provider response exhausted the 2,048-output-token cap; five decisions remained. Nine world interactions had occurred. |
| `d4e9306_1`, native before object normalization | Fail, 1/6 checks | A native call supplied a JSON object where the adapter expected a JSON string; repeated invalid calls caused the runtime to block after three decisions without world interactions. |
| `d4e9306_1`, native with object normalization | Fail, 2/6 checks | Fifteen calls, 14 world interactions; it made multiple requested changes but did not finish. One call embedded a structured reference inside a JSON-string parameter, which is not resolved as a runtime reference and failed validation. |
| `d4e9306_1`, JSON, 4,096 output tokens | Fail, 3/6 checks | Fifteen decisions, 14 world interactions; no incomplete-response stop. The external completion flag was set, but the official evaluator still failed. |

Different prompt formats, nondeterministic model choices, cache conditions and the newly added argument normalization are confounds. One pass under native calling is useful evidence that the interface can work, not evidence of a general causal advantage. The matched-history experiment used the earlier client behavior and should not be attributed entirely to Tulga's state design.

## Changes made

* AppWorld's output mapper serializes a native caller's object-valued `arguments_json` to an equivalent JSON string. Only known AppWorld actions are normalized; non-finite values are rejected, and ordinary runtime reference checks, argument limits and the original API JSON-schema validation still apply. A test checks both a valid object and a schema-invalid one.
* The AppWorld runner exposes `--interface native` for a reactive agent, records native requests and responses through the same inference recorder, and rejects the currently unsupported combination with `--cache-catalog`. `experiments.appworld_native_guard_offline` verifies an actual offline AppWorld tool invocation, official-evaluation path, and accounting for a native inference.
* The output cap is configurable using `--max-output-tokens` (default remains 2,048); the recorded request, response validation and reservation use the chosen value. A 4,096-cap run above tested this separately, with a changed adapter and a new stochastic trajectory.
* After consuming its full decision budget, the runner performs one no-inference scheduler tick. This records the root task as blocked instead of leaving it apparently active. The external task-completion flag and official success remain separately recorded; blocked does not imply either success or failure in the external world.

## Outstanding work

The `arguments_json` wrapper still prevents general structured references inside the encoded string from being hydrated by the runtime. Any extension must validate the reference against the exact model-visible binding snapshot, preserve scope and data types, and validate the resolved API argument. Some paths selected by the model may themselves be semantically wrong even if hydration is implemented. No automatic hydration was added here.

Likewise, Tulga's semantic completion assessment currently runs on a local response and does not guard the external AppWorld supervisor completion action. The resulting distinction between external completion, official evaluation and local task status needs a considered terminal-action contract; do not treat any one of those as proof of the others. Model-generated verification is not ground truth.
