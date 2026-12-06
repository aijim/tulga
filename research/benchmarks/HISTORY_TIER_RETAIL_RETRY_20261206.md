# History provider-tier capture and retail retry — 2026-12-06

The fresh conventional history retry completed τ² retail task `27` with official reward **0.0**. The previously completed Tulga reactive run also scored **0.0**. Both ended on the official user-stop signal; independent end-to-end correctness was not established. One matched task cannot establish general accuracy or a causal architectural effect.

## Instrumentation correction

The interrupted history run's request specified the standard tier, but LiteLLM converted the underlying Responses API result into a chat-style response that omitted the provider's `service_tier` and replaced its response ID. The guard therefore correctly retained the original $0.179215 reservation and stopped. That run and its raw evidence remain unchanged.

A separately frozen experiment-only wrapper captures minimal metadata from the actual HTTPS `api.openai.com/v1/responses` provider response before conversion. It verifies the standard tier, HTTP status, endpoint, model and provider usage; links the provider ID to LiteLLM's encoded bridge ID and the converted response ID; then matches input/output usage with the history agent's converted response. The converted response is durably recorded before evidence validation, and the original model response and decision are returned unchanged. If metadata is missing, inconsistent, duplicated or non-default, the existing reservation remains outstanding and the run stops. The wrapper captures no authorization header or complete additional provider payload. It is synchronous experiment instrumentation, not a production change.

Offline checks exercised the installed LiteLLM conversion path against a mocked HTTP provider with sockets disabled. They covered response identity and usage, default and non-default tier behavior, missing or altered evidence, no evidence, multiple responses, and the budget ledger. Ten tests and eight subtests passed; six deprecation warnings included a warning about multiprocessing fork in the test process. The [frozen retry manifest](../../benchmarks/manifests/history_tier_retry_20261206.json) records source hashes and limits. The initial offline prototype exposed LiteLLM's encoded provider response ID and generated chat ID; the final check explicitly verifies both sides of that conversion.

## Matched task results

| Condition | Official reward | Termination | Agent calls | Simulator calls | Agent input / output | Simulator input / output | Estimated cost |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Tulga reactive | 0.0 | User stop | 8 | 3 | 73,253 / 451 | 1,657 / 80 | $0.1884213 |
| History retry | 0.0 | User stop | 8 | 3 | 36,034 / 463 | 1,675 / 91 | $0.0377418 |

All eight history-agent provider responses supplied verified default-tier metadata, and their provider usage matched the converted history responses. Tulga recorded 73,229 30-minute cache-write input tokens and no cache reads; history recorded 2,525 cache-write and 21,597 cached input tokens. Reported output includes 48 Tulga and 45 history reasoning tokens. The costs apply the previous standard-tier input, cache-write, cache-read and output assumptions plus simulator usage; they are estimates, not invoices. No model-based evaluator calls applied to this particular task.

Both simulations show the same sequence of official tool names: user lookup, user details, two order-detail reads, product details, then transfer to human agents. Both completed with a zero reward. Simulator messages and agent interfaces can differ even with the same seed, and no independent final-world correctness check was made. This is an observed shared outcome, not proof of a common reasoning cause. The lower estimated history cost is not an efficiency result for successfully completed equivalent work: both received official zero and the evidence does not establish substantive success.

The matched history retry used the same $4 per-task and $13.50 history batch limits and retained every entry from the earlier interrupted attempt. After the retry, the history ledger shows $0.1870088 in settled reservations and the original **$0.179215 outstanding**, totaling $0.3662238. The $0.1870088 includes the prior interrupted simulator settlement; the old unresolved reservation was not retroactively repriced. Unknown charges and actual provider billing remain unknown. Private request records, snapshots and results are retained under `results/performance_baseline_history_retry_20261206/`; the shared history ledger and its pre-retry copy remain in `results/performance_baseline_accuracy_20261206/retail/`.

## Remaining readiness

This resolves the provider-tier evidence gap for this history Responses-API path. The eight selected retail tasks with model-evaluated criteria still need separately verified evaluator metering, and the workplace service/proxy paths have not yet demonstrated complete metering and isolation. No AppWorld or workplace model run was launched. The larger 30-task baseline remains unrun, and production mapping and control behavior remain frozen.
