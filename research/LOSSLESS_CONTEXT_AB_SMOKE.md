# Lossless-context A/B smoke

The four predeclared τ² retail task runs in [the executable manifest](../benchmarks/manifests/lossless_context_ab_executable_20261205.json) completed. The exact 100 source-file hashes matched before each run. Both model preflight checks succeeded. The runs use the same TULGA reactive controller, Sol model and reasoning setting, optional reference and inspection interfaces, authorized tools, simulator model, seed, limits and official evaluator. B differs by replacing only independently reconstructable duplicate prompt payloads with prompt-local references. Simulator conversations nevertheless varied: no corresponding user message texts were byte-identical within either task pair. This is two development/regression tasks and one stochastic run per condition, not evidence of generalization or causal superiority.

## Results

| Task | Condition | Official reward | Termination | Agent calls | Agent input / output | Simulator calls; input / output | Estimated cost | Runtime s | Dedup payload occurrences |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| 0 | A — full history | 1.0 | User stop | 10 | 86,946 / 717 | 5; 3,697 / 282 | $0.226450 | 36.0 | 0 |
| 0 | B — deduplicated | 1.0 | User stop | 10 | 84,940 / 762 | 5; 3,613 / 238 | $0.221781 | 33.3 | 4 |
| 1 | A — full history | 1.0 | User stop | 9 | 82,258 / 535 | 4; 2,728 / 177 | $0.212356 | 25.7 | 0 |
| 1 | B — deduplicated | 1.0 | User stop | 9 | 79,308 / 582 | 4; 2,896 / 186 | $0.205532 | 24.7 | 7 |

Across these two tasks, A used 169,204 agent input tokens and B 164,248: **4,956 fewer**, or **2.93%**, with 19 agent calls each. Agent output was 1,252 versus 1,344 tokens. Aggregate estimated agent-plus-simulator costs were $0.438806 and $0.427313, respectively; the $0.011493 difference is approximately 2.62%. These numbers reflect different conversations and outputs and cannot isolate the causal effect of the renderer. Each agent and simulator request has recorded usage; no agent errors or inference errors were recorded.

Estimated costs use previously documented standard token rates and the provider-reported 30-minute cache-write categories. The agent recorded zero cached input and 86,916 / 84,910 / 82,231 / 79,281 cache-write input tokens, respectively. Simulator cached-input breakdowns are unavailable and are charged as uncached in these estimates. Agent reasoning tokens, included in output, were 33 / 96 / 0 / 0. Pricing, taxes, account discounts and other charges can differ; these are not billing invoices. The four-run combined estimate is approximately $0.866119, excluding a minimal two-model preflight of roughly $0.000078; the local reservation ledger is not an expenditure record. Simulator and agent calls are both counted. Neither selected task required a paid evaluator assertion.

## What was verified

- All four simulations reached `USER_STOP`; their per-turn TULGA roots were completed. Official evaluator reward was 1.0 in each. A user-stop/runtime state does not alone establish semantic correctness.
- The host compared each saved `exchange_delivered_order_items` argument object against the frozen task's expected action. All four matched all expected fields; each was followed by a tool message marked `executed` with `error=false`: task 0 `simulation.messages[18–19]`, task 1 `simulation.messages[16–17]` in their respective raw records. Each official reward record also contains a DB check. This verifies the observed action and official evaluation, not every aspect of user intent or external delivery.
- No model selected a runtime `$ref` and no inspection action was used. Consequently these runs do **not** measure autonomous reference selection or argument-hydration accuracy. Prompt-only context references are a different mechanism.
- The B agent replaced 4 and 7 payload occurrences on tasks 0 and 1, respectively. Nine B prompts contained at least one replacement. An offline reconstruction of all nine from the saved bindings and matching scoped versions reproduced each sanitized pre-deduplication prompt as exactly serialized JSON. This is evidence of structural preservation for those prompts, not proof of identical model understanding.
- On the B trajectories themselves, local `o200k_base` replay estimates that the transformations removed 1,837 input tokens in task 0 and 3,244 in task 1. Those fixed-trajectory estimates are distinct from the provider-recorded differences between independently generated A and B runs.

The simulator trajectories had the same number of user turns within each pair but their actual texts varied. Source conditions are A=`full_history`, B=`deduplicated`; no cross-turn scope change, new cache, or aggressive compact views were enabled. The model and provider can still behave stochastically. Both tasks were previously used for regression, and no broad or held-out evaluation was attempted.

## Evidence and limits

Raw official trajectories and runtime snapshots remain private in ignored `results/lossless_context_ab_live_20261205/{0,1}_{full_history,deduplicated}.json`; corresponding immutable agent and simulator records are in matching `_inferences.json` files. `budget_ledger.json` contains conservative pre-request reservations, not actual costs. The source manifest's hashes, `calls[].deduplication` paths, actual redacted prompts, provider usage, action indices and official results support this report. Preflight records are also retained in that ignored directory.

The results support feasibility of applying B in these two tasks while retaining official success and exact reconstructability of the recorded replaced payloads. They do not establish general safety, reference-grounding accuracy, cross-turn reuse, selective inspection reliability, or a reliable efficiency advantage. Further experiments require a separately reviewed protocol and should include repeats and previously unused tasks.
