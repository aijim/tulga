# Frozen broader retail pilot

A1.1 was selected and frozen after the five-task Sol regression because it retained 5/5 official rewards with lower input use. Before looking at the new task contents, 20 task IDs were sampled without replacement with `random.Random(20261203)` from numerically sorted retail IDs excluding 0–4. The saved prior top-level benchmark records contained task IDs 0–4 only. The exact IDs and procedure are in `results/frozen_a1_1/selection.json`; A1.1's source manifest SHA-256 is `520954241b34977db310d38e54bc5d04375f8efa658802468ffc3d9ad0734335`. No evaluated code was tuned against the selected tasks. A0 and A1.1 use GPT-6.2 Sol with medium reasoning, the pinned τ² commit, the same policy, native tools, GPT-4.1-mini user simulator, evaluator, seed and 30-step / 5-error limits. The official agent uses its Responses bridge and A1.1 uses the direct Responses client; the models still take different trajectories and user-simulator interactions.

| Metric | A0 official | A1.1 optimized native |
| --- | ---: | ---: |
| Official reward 1 | 15/20 | 12/20 |
| DB match | 15/20 | 12/20 |
| Mean agent input tokens/task | 52,187.5 | 78,469.4 |
| Total input / output tokens | 1,043,750 / 12,626 | 1,569,387 / 13,720 |
| Model calls | 207 | 202 |
| Mean input tokens/call | 5,042.3 | 7,769.2 |
| Reported reasoning tokens | 708 | 1,466 |
| Mean simulation duration | 35.5 s | 37.3 s |
| Tool errors | 0 | 0 |
| Recorded A1.1 invalid decisions | not measured | 0 |
| Estimated uncached agent cost | $2.2138 | $3.2760 |

All 40 runs returned official task rewards. NL assertion components were 1.0 in 17, 0.0 in one, and unreported in two runs for each architecture; unreported is not a pass. Each architecture hit the step limit twice. Costs use published standard uncached Sol input/output rates, include reported reasoning in output, and omit cache effects, unreported retries, simulator and evaluator costs. They are not invoices. Full metrics, paired per-task scores, raw prompts, outputs, evaluator records and A1.1 runtime snapshots are in `results/broad_retail/`.

The paired rewards differed on five tasks. On task 21 A0 reached the step limit while A1.1 earned 1. On task 15 A1.1 did not make the modification call that appeared in A0's successful trajectory. On task 93 both attempted an exchange but A1.1's database check failed. On task 92 A1.1 transferred to a human rather than making the two return calls present in A0's trajectory. On task 76 A1.1 reached the step limit while A0 earned 1. These are trace-level observations, not independently adjudicated causal explanations or proof that an alternative action was invalid. Context misses have not been annotated.

This is one stochastic run per condition on 20 sampled tasks, not a definitive estimate of model or architecture superiority. A1.1 used about 50% more input tokens per task than A0 in this sample, even though its development-set mean was about 32% below frozen A1.1's predecessor A1. The pilot does not test A2: no composite skill was selected in its five live development runs.
