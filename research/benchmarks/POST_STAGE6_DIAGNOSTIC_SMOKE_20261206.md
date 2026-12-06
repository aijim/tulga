# Post-Stage 6 diagnostic: interrupted smoke

The owner approved the [diagnostic proposal](POST_STAGE6_DIAGNOSTIC_PROPOSAL_20261206.md). The first smoke task, τ² retail `0`, ran against runtime commit `895d0a18006e9b562a67262e37f04342aae60ef7`; the [smoke manifest](../../benchmarks/manifests/post_stage6_smoke_20261206.json) records the pinned benchmark, experimental harness hashes and spending partitions. No production source changed. The predeclared guard-stop rule stopped the batch; the workplace smoke and all eight remaining tasks were not started.

| Measure | Result |
| --- | --- |
| Official reward | Unknown; evaluator not run |
| Runtime completion | Active when stopped by the experimental guard |
| Independent goal correctness | Unknown; no final-state verification |
| Agent calls | 9 completed; 86,276 input and 597 output tokens, including 15 reasoning tokens |
| User simulator | 4 completed calls; 2,575 input and 236 output tokens |
| Provider-reported cache details | Agent: 0 cached input, 86,249 cache-write input; simulator cache-write detail unavailable |
| External actions | Five executed with no reported tool error: user lookup, order lookup, two product lookups and one exchange |
| Conservative ledger reservations after completed calls | $0.874178; not billed cost |
| Approximate cost from recorded usage | $0.221646 agent + $0.001408 simulator = **$0.223054**, assuming standard 30-minute cache-write and historical GPT-4.1 mini rates. Not an invoice; other charges and applicable pricing are unknown. |
| Reference selection / inspections | No selected reference or inspection in the captured nine agent decisions. |

The exchange tool returned a non-error result, but that alone does not prove correct arguments, final external state, user satisfaction or benchmark success. The decisive failure was an **experimental budget stop**, not an established model or runtime failure. The selected task's official evaluator was deliberately not run on this interrupted execution.

## Why it stopped

The phase has a $3 aggregate reservation ceiling, partitioned **$1.50** for retail agent plus simulator, **$1.30** for workplace agent and **$0.20** for workplace simulator/evaluator. This retail run reached $0.874178 of conservatively settled reservations. The runner reported a reservation rejection before submission. Its stop sentinel is also used for prompt-size rejection, and it does not persist the rejected request size or proposed reservation; the exact guard branch is therefore unverified. The conservative reservation limit is a plausible explanation given the accumulated ledger and prior prompt sizes. An in-flight request is reserved at an assumed $10 per million input and $15 per million output tokens for `gpt-6.2-sol`; this covers standard long-context 12-hour cache-write and long-output rates but can overstate short prompts materially. Upon receiving a durably recorded response with valid token usage, the reservation settles at those same conservative rates. The ledger reserves on UTF-8 bytes plus a fixed overhead assumption; it is not a provider billing cap. Failed or unaccounted calls retain their reservations. Missing or excessive usage stops execution.

The guard is designed to stop before submission on a rejected reservation or oversized prompt, not at $1.50 of observed usage; the rejection therefore does not show that the account spent $1.50 or that the model failed. The next attempted prompt was not submitted. Preserved partial artifacts are under `results/post_stage6_diagnostic_20261206/retail/` with restrictive file permissions; they can contain private task data and must not be published unreviewed. The source and experiment-only guard changes are retained under that ignored result directory. No runtime modifications or unmetered paid preflight were performed.

## Readiness verification and limitations

The frozen τ² checkout is `eb922f20204e3ed2e639699c87c6844f294d48e2`; the selected task's evaluator does not require model inference. The experimental candidate guard and adapter/driver checks passed **8 tests, 4 subtests**, with one warning, and IPv4/IPv6 Python socket connections blocked. Three older recorder tests failed because the frozen experiment candidate intentionally changed price assumptions and now raises on missing usage rather than retaining a reservation silently; six other checks passed in that run. The targeted candidate tests verify conservative settlement, rejected reservations, missing usage and unapproved models. This Python-level block is not an OS network namespace.

The workplace task was not initialized. Its simulator/evaluator proxy, overall charge coverage and AppWorld experimental metering still require verification. Actual provider charges and account-wide spending cannot be guaranteed by a local guard. To continue, review the partial trace and a separately frozen budget policy; retain the original $10 aggregate ceiling and include the known expenditure and unknown-charge allowance. Do not automatically replay the incomplete task or start another benchmark batch. Record the exact rejection category and attempted size without exposing its contents. A less conservative per-request reservation requires a defensible token bound and actual service tier/cache-retention assumptions; it must be tested before use. Preserve this interrupted run as an infrastructure-stopped result.
