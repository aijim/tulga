# AppWorld cache and response-phase pilot

These development-only runs investigate the current AppWorld integration. They do not establish general benchmark performance. Raw logs and snapshots can contain simulated credentials and must remain private.

## Cacheable API catalog

`experiments.performance_appworld_runner --cache-catalog` places the stable policy and registered action catalog in a developer message with an explicit cache breakpoint, and puts the task, constraints, bindings and history in a separate user message. This is opt-in and changes message boundaries and roles; it is not a byte-identical prompt, and model behavior may change. The existing runtime authorization, schemas and evaluation remain in force. The generic Tulga interface is unchanged.

One `fac291d_1` development run with `gpt-5.6-luna`, medium reasoning and 15 decisions passed the official evaluator in 13 model calls. Provider usage reported 1,130,490 input tokens, 991,416 cached input tokens and 3,444 output tokens. Estimated token charges using the documented standard 30-minute cache write and read prices are about $0.056. In the previous uncached run of the same task and budget, the evaluator failed after 12 calls, with 1,104,580 input tokens, zero cache reads and 4,173 output tokens; estimated token charges were about $0.281. These are separate single model trajectories, not a controlled estimate of average savings or proof of a reliability improvement. Provider invoices remain authoritative.

## Response phases

The OpenAI Responses client previously concatenated text from intermediate `commentary` messages and `final_answer` messages. For a decision interface expecting one JSON object, that concatenation can be invalid even if every individual message is valid. The client now selects `final_answer` messages when present, ignores commentary as a decision, retains the raw response, and falls back to unphased messages for compatible older providers. A commentary-only response without tool calls is rejected as incomplete. Native function calls are still processed as before.

On a development run with JSON-object mode but the old client, 4 of 6 combined responses were invalid JSON; all six final-phase messages parsed as JSON. A separate run after the phase fix, without JSON mode or catalog caching, produced three parseable decisions, but still failed the official task: the model declared access unavailable rather than checking the account credentials. A subsequent separate development run added a generic instruction to check the supervisor credential APIs and review task evidence before completion. The model called the credential and profile APIs but still failed the task after five decisions. These single runs show the parsing bug and remaining planning/completion limitations, not a measured success-rate improvement.

`experiments.appworld_json_pilot`, `experiments.appworld_access_pilot` and `experiments.appworld_verify_pilot` are opt-in research wrappers. JSON-object mode alone does not guarantee the decision schema, and semantic verification is not a ground-truth evaluator. The access and verification wrappers are not default runtime behavior.

The verification wrapper was also tried once on `fac291d_1` after the phase fix, at a 15-decision limit with caching disabled. The official result was failure. All 15 decisions were consumed with the Tulga task still active, and no semantic assessment call occurred; the AppWorld supervisor completion flag was already set. The current assessment is triggered by a local final response, not by the external `supervisor__complete_task` call. Therefore this run does not test whether the assessment can improve completion and it cannot establish that external completion was correctly verified.
