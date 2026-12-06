# Accuracy-first retail smoke — 2026-12-06

Following approval of the revised resource policy, a fresh Tulga run of τ² retail task `27` completed and received official reward **0.0**. Its matched history run stopped after its first agent response because the recorded response did not expose the provider service tier; no official history score is available. Per the frozen stop rule, no other tasks were launched. The earlier interrupted run remains a separate infrastructure interruption and was not resumed or overwritten.

The [pre-inference manifest](../../benchmarks/manifests/accuracy_first_retail_smoke_20261206.json) freezes runtime checkpoint `795278a`, all candidate Python source hashes, task, model, simulator, seed, guards and limits. The isolated experimental candidate retains the current Tulga runtime and uses a 40-step official limit, five errors, 1,000,000-byte prompt guard, 2,048/1,024 agent/simulator output caps and $4 per-run conservative reservation cap. The retail ledger carries the earlier $0.9103718 conservative settlement and $1 unknown-charge allowance within its $30 partition; the history-pilot ledger has a separate $13.50 batch cap. Both local caps are conditional on routing, pricing and token-bound assumptions, not account-wide billing limits.

## Results

| Condition | Official score | Termination | Agent / simulator calls | Recorded agent input / output | Result |
| --- | ---: | --- | ---: | ---: | --- |
| Current Tulga reactive | 0.0 | Official user stop | 8 / 3 | 73,253 / 451 | Completed; official evaluator ran. Independent end-to-end correctness not established. |
| Conventional history | Unknown | Guard-stopped | 1 / 1 | 3,623 / 62 | Incomplete; official evaluator did not run. |

In the Tulga trajectory, official tool calls included user lookup, user details, two order reads, product details and `transfer_to_human_agents` (simulation message index 14). The run ends with the user stop signal. This is observed action selection and an official score, not a causal determination that a particular architectural mechanism failed. The historical task concerns incompatible requested order operations; whether a clarification would have led to the desired outcome in this new simulated conversation remains a counterfactual. No independent final database verification was performed.

Both conditions used the same pinned τ² benchmark, task, model, medium reasoning, GPT-4.1 mini simulator, seed, 40-step limit and registered underlying official tools. Their prompting and action interfaces differ, and simulator conversations are stochastic. The history condition did not finish, so the pair cannot be used for accuracy or cost comparisons.

## Accounting and stop diagnosis

All 11 Tulga agent and simulator responses reported `service_tier=default` and valid usage; the revised ledger settled their combined conservative reservations to $0.3723566. Agent input included 73,229 30-minute cache-write tokens and zero cached reads; the simulator used 1,657 input and 80 output tokens. At the earlier documented standard rates, the estimated agent-plus-simulator inference cost is **$0.1884213**; actual billed charges remain unknown.

The history simulator response reported a default tier and settled at $0.0005776. The following history-agent response was durably recorded with 3,623 input and 62 output tokens, but the LiteLLM-transformed `raw_data` did not include `service_tier`. The request wrapper explicitly supplied `service_tier=default`, but the predeclared policy also requires a verifiable provider response tier. The ledger therefore retained that response's full **$0.179215** outstanding reservation and stopped; it did not infer a tier or retry. No budget exhaustion or model-performance conclusion follows from this stop. The saved per-request record is completed because the response was received, while the ledger remains outstanding because settlement verification failed.

Exact private records are `results/performance_baseline_accuracy_20261206/retail/27_full_history.json`, `27_full_history_inferences.json`, `27_history.json`, `27_history_inferences.json`, `tulga_ledger.json`, and `history_ledger.json`. The result manifest records sanitized usage and guard status. Do not expose raw simulator conversations, credentials or snapshots.

## Verification and remaining work

The process-safe experimental ledger passed deterministic checks for concurrent reservations, missing or excess usage, unknown/non-default tiers, retained outstanding reservations and known prior/unknown allowances. Separate offline fixture tests verified that both current Tulga and history agent requests and simulator calls pass through recording; combined checks yielded **12 passed and 3 subtests**, with one upstream deprecation warning. These fixtures included a service tier in the history response; the actual LiteLLM response did not, which is an unanticipated instrumentation difference rather than a reason to weaken the guard. No production runtime or official evaluator was modified.

Before retrying history, capture verifiable service-tier evidence from the actual provider response without changing the baseline's decisions or tool contracts, test the experimental wrapper offline and freeze a separately identified candidate. Preserve the outstanding reservation and count this unsuccessful attempt against the pilot budget. Do not silently settle it using a guessed tier. Eight other retail tasks still require evaluator-model metering, and workplace service initialization and complete proxy routing remain unverified. AppWorld passed deterministic initial environment checks, but the broader batch remains unlaunched. The current smoke supports a scored Tulga task result, not a matched benchmark comparison or a conclusion about general accuracy.
