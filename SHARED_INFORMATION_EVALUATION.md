# Shared information evaluation

The official runs use the frozen source manifest in `results/shared_info_workplace/source_manifest.sha256`. They are compatibility tests of an intermediate shared-information prototype: the existing workplace adapter supplies no cache contracts or authorization context, so reuse is disabled. Later changes to revalidation timing, exact snapshot selection and related-history grants are not in this frozen source. Model is Sol medium; evaluation is official. One run per task is not a controlled estimate.

| Task | Official | Runtime outcome | Model calls | Input tokens | Output tokens | External actions | Cache decisions | Seconds |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| pm-send-hello-message | 5/5 | completed | 4 | 17,817 | 335 | 3 | 0 | 14.7 |
| ds-merge-multiple-sheets | 3/3 | completed | 18 | 175,117 | 2,820 | 17 | 0 | 103.6 |

2 of 2 official runs evaluated: 192,934 agent input tokens, 3,155 output tokens, 22 model calls, 20 delegated actions and 0 cache decisions. Estimated agent-only cost at the previously assumed uncached $2/million input and $10/million output rates is $0.417; evaluator, simulator and caching effects are excluded.

The simulated resolver test in `results/acquisition_audit/simulation.json` has four deterministic reads without reuse versus one acquisition and three hits with reuse; both conditions make zero LLM calls. The controlled input did not change, so it cannot measure stale-data errors. Revalidation and freshness behavior are covered by unit tests rather than a workplace evaluation. The current resolver retains per-call acquisition and revalidation durations but does not calculate third-party service or model charges.

These frozen compatibility runs did not implement independent workplace sibling scheduling or delegated-action caching, and did not provide durable external effects or authenticated authorization. The later event bridge is evaluated separately; these results do not measure it. The historical audit found three repeated requests with different captured results; none can be safely assumed redundant.
