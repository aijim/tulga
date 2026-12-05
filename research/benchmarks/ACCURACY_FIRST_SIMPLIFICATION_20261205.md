# Accuracy-first execution and focused τ² pilot

## Scope and implementation

The public `TulgaAgent.submit` defaults to lightweight reactive execution; autonomous and configured execution remain explicit choices. The existing workplace task runtime, registry, event scheduler, artifact store, bindings and skill executor remain authoritative. No new controller, automatic cache or strategy selector was introduced.

Reactive prompts retain the complete recorded history rather than only its last 12 entries. Scoped binding views include version and provenance; values up to 32 KiB are directly visible. Larger values are bounded only when a registered `inspect_binding` operation is available, and otherwise remain visible in full. Observations remain visible in full. These choices improve information availability but can cause context overflow and repeated serialization. The separately tested τ² lossless-deduplication wrapper remains optional; the general reactive controller does not currently apply it.

`conversational=True` keeps a reactive root active after a response. `continue_task` records the next user message in that same task, retaining its authorized bindings and remaining inference budget. The τ² adapter now uses this mode for continuing active sessions. A pending tool call cannot be bypassed by a new user message; a blocked or cancelled task instead starts a new root with the public conversation. Explicit new observations do not automatically reuse cached data or replace a fresh external read. There is no automatic detection of task replacement or semantic continuity. A conversational task remains active at the benchmark stop signal unless the host cancels or completes it; it is not evidence that the task goal was satisfied.

Reactive callers may supply existing deterministic completion contracts. If a model proposes completion before the specified checks pass, the error is returned to the existing decision loop and remaining call budget bounds continuation. The contract checks existing bindings and receipts; it is not an independently extracted task specification and does not verify semantic satisfaction. After the frozen pilot, an optional `semantic_verification=True` mode was added for terminal reactive tasks: the existing model assesses the original goal, constraints, proposed response, scoped bindings and recorded history in a separate budgeted step. Incomplete, unverifiable or invalid assessments return control to the existing loop. This assessment is not independent proof, may miss omitted requirements or contradict evidence, and was not evaluated in the pilot. It is not available on conversational turns. Automatic construction of sufficient independent checks remains unresolved.

The previously identified pre-effect 404 recovery fix and conservative unknown-effect handling are retained; see [the targeted recovery report](WORKPLACE_RECOVERY_CORRECTION_20261205.md). Grouped filtering and exact minor-currency sums exist; the generic procedural `calculate` skill supports sums and weighted sums, while a general exact division/mean/percentage operation available to all reactive workloads has not been established. A deterministic arithmetic policy is present in prompts, but voluntary selection is not guaranteed. Artifact edits preserve supported content and do not silently overwrite outputs.

Both execution modes share the capability registry, authorization checks, artifacts, runtime state and event bridge, but the flat reactive loop and skill-plan executor still have distinct control code. Consolidating these loops would need a concrete replacement plan and compatibility tests; simply merging them could remove useful event-driven procedural execution. Legacy benchmark adapters and experimental code remain separate and are not a second public default. See [architecture evidence](../ARCHITECTURE_EVIDENCE.md).

## Deterministic checks

The final offline suite passed **317 tests, one skipped**. Focused tests cover continuing user turns, retained exact binding references, restoration, complete reactive history, deterministic-contract and semantic-assessment failure, bounded continuation, scoped authorization, official tool delivery and recovery. These are deterministic tests, not autonomous correctness evidence.

## Exploratory official-task pilot

The [frozen manifest](../../benchmarks/manifests/accuracy_first_tau2_20261205.json) specifies two retail tasks, same model and simulator, official evaluation and authorized tools, 30 steps and 5 errors, and a conservative reservation guard. Task 27 is a previously diagnosed return-versus-exchange clarification failure. Task 5 was not found in the existing failure matrix; other unindexed historical use cannot be excluded. Conditions are B1 conventional full-history agent and T1 current lightweight reactive session. Their native-tool versus JSON-decision interfaces differ; simulator utterances also differ. Each is a single run; this is not a controlled causal ablation.

| Task | B1 official | T1 official | First consequential issue / independent observation |
|---|---:|---:|---|
| 27 | 1.0 | 0.0 | B1 asked which incompatible request the user preferred and executed the exchange. T1 transferred to a human without asking the preference; no exchange was executed. This is a planning failure candidate, not a proven consequence of information management. |
| 5 | 0.0 | 0.0 | Both conversations ended with the simulator's `###STOP###` in the same user message confirming a return, before another agent turn could execute it. Database reward was zero in both. The frozen traces do not establish the counterfactual outcome if another turn had occurred. |

Both conditions terminated through the official user-stop interface; runtime conversation state is distinct from official termination. For task 27, the baseline's observed database mutation and official result support substantive completion of the exchange; T1's observed transfer did not execute it. For task 5, no return action was executed, so the requested final world state was not established. No complete independent verification beyond recorded tool and evaluator state is claimed. Original scenario differences and evaluator/termination limitations remain relevant. The T1 task 5 selected the benchmark's `calculate` tool twice; this does not validate general exact arithmetic or semantic grounding.

| Task | Condition | Agent calls | Agent input / output | Simulator calls | Simulator input / output | Approx. agent + simulator cost |
|---|---|---:|---:|---:|---:|---:|
| 27 | B1 | 11 | 56,783 / 667 | 5 | 3,716 / 225 | $0.15048 |
| 27 | T1 | 7 | 48,112 / 411 | 3 | 1,674 / 97 | $0.12520 |
| 5 | B1 | 9 | 43,249 / 622 | 5 | 3,929 / 174 | $0.11619 |
| 5 | T1 | 11 | 94,910 / 715 | 5 | 3,808 / 174 | $0.24621 |

Agent and simulator token counts come from recorded provider responses. T1 has provider-reported 30-minute cache-write counts; B1's response lacks cached-input details. The illustrative total charges B1 input at the previous local cache-write rate ($2.50/M), T1 input using reported cache categories, agent output at $10/M and simulator input/output at $0.40/$1.60 per million. Actual B1 cache charges may differ: the benchmark's own reported B1 agent cost was $0.05466 and $0.04144, much lower than these estimates. Neither estimate is an invoice; unknown provider pricing and missing cache information prevent an exact total-cost or 1.5× conclusion. The estimated aggregate T1/B1 ratio is about 1.39, but task 27 did not complete equivalent work and task 5 failed in both, so it is not an efficiency result. Official evaluator model calls were excluded for these two tasks by preflight checks.

For each task and condition, private ignored `results/accuracy_first_tau2_20261205/<task>_<condition>.json` contains official trajectories, evaluator result and termination; corresponding `_inferences.json` contains sanitized immutable agent and simulator request/response records and provider usage. Operational state and synthetic customer information remain private. No broad benchmark run was performed.
