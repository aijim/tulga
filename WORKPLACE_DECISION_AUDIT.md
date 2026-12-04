# Equipment-task decision audit

The frozen v8 trace contains one decomposition call and 46 action-selection calls, including two rejected proposals. Categorization uses each recorded frame and decision; rejected calls are grouped separately. A category describes the primary purpose of a call, and a single decision may have more than one purpose.

| Primary purpose | Calls | Input tokens | Output tokens |
|---|---:|---:|---:|
| task decomposition | 1 | 1,787 | 2,292 |
| recipient discovery and authentication | 10 | 65,632 | 2,223 |
| catalog retrieval and extraction | 5 | 19,245 | 1,996 |
| completion and lifecycle | 10 | 54,234 | 226 |
| request generation and acquisition | 4 | 12,708 | 660 |
| reply interpretation and binding | 4 | 15,621 | 1,366 |
| reconciliation and temporary evidence | 5 | 37,509 | 1,041 |
| report calculation and formatting | 3 | 11,564 | 638 |
| artifact writing and verification | 3 | 10,552 | 194 |
| rejected decision / recovery | 2 | 9,600 | 702 |

Total: 47 calls, 238,452 input tokens and 11,338 output tokens. Counts are provider-reported usage captured by the agent; coworker and evaluator calls are excluded. `decision_audit.json` contains one record per invocation, without prompt contents or credentials.

The four recipient-specific request decisions and four subsequent semantic interpretation decisions are similar, but the interpretation decisions carry different evidence. Four additional completion decisions followed the reply binding resolutions. They are candidates for a parameterized collection procedure and deterministic lifecycle handling, not proof that all 12 calls can be eliminated safely. Routing of the four replies and scheduling did not require separate model calls.

The trace does not show a deterministic aggregation tool or composite skill invocation. The model generated the calculation and report text, and the runtime wrote and reread files; the independently checked arithmetic does not prove that the model used deterministic computation. Reconciliation and report preparation also used temporary files and binding resolution; their safety and semantic content need to be preserved if optimized.

The registered `collect_information` skill already creates one child per recipient, uses deterministic fan-out, independently waits, invokes semantic interpretation per reply, and collects results. It currently uses the skill executor’s `send_message`/`message_received` interface, not the workplace bridge’s `request_reply`/`tool_result` continuations. The sequential composite executor supports external continuation and expressions but is not the workplace parallel collection controller. Registration alone is not evidence of live use.

Input contexts repeatedly include action definitions and task constraints, and active-frame contexts include previously recorded local observations. Exact repeated components are estimated below; the net savings of a different procedure require a matched execution, including all interpretation and recovery calls.

Local token estimates for repeated exact components (using sanitized saved prompts and `o200k_base`; repeated means identical to an earlier value in the same component, not necessarily removable):

| Component | Total estimated tokens | Repeated estimated tokens |
|---|---:|---:|
| instruction | 13,105 | 12,690 |
| output_json_schema | 51,939 | 50,355 |
| available_actions | 45,496 | 44,528 |
| constraints | 2,867 | 2,806 |
| parent_goal | 3,772 | 3,690 |
| goal | 1,264 | 931 |
| bindings | 62,297 | 5,050 |
| active_history | 11,213 | 0 |
| recent_observations | 15,556 | 5,611 |

These component totals are local estimates, not provider-billed attribution. Cross-component overlaps are not counted, serialization costs are omitted, and repeated instructions or constraints may still be necessary.

## Controlled procedure regression

The existing collection skill was tested with a preinstalled, parameterized plan for four recipients. It issued four messages without per-recipient planning calls, restored after the first reverse-order reply, interpreted four replies with four scripted model calls, and used the existing calculation skill to sum the returned numeric `value` fields in integer minor units. Missing or nonnumeric fields fail rather than silently summing. This adds generic record-field aggregation to the existing calculation skill.

The comparison is directional, not a matched benchmark: v8 used four request-generation calls, four interpretation/binding calls and four completion calls, whereas this controlled skill test used four scripted interpretation calls after a preinstalled plan. It used a simulated messenger, not the workplace adapter; it does not measure real model tokens, setup calls, error recovery, task correctness, or official score. A workplace-specific comparison requires connecting the existing collection continuation to workplace actions and then executing a separate frozen run.
