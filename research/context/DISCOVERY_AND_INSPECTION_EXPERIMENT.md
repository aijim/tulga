# Discovery and bounded-inspection development experiments

These are small exploratory follow-ups on the same development tasks, not a general benchmark result. TULGA v0.1 remains at `c840ef5`; earlier code, manifests and run artifacts are preserved. Each model condition was predeclared separately and evaluated through the original benchmark evaluator. No task-specific solutions or evaluator information were provided to the model. Costs were not captured; token totals below are provider usage, not monetary cost. User-simulator usage is not included in the agent token totals. Different stochastic runs and interfaces preclude causal attribution.

## More discovery budget

For AppWorld, the same bounded directory and reactive controller were run with 20 rather than 8 model calls, against the same two dev-task variants. All four runs failed the official evaluator and ended blocked. The eight-call runs invoked no AppWorld APIs; each 20-call run invoked seven. Thus the earlier budget prevented world actions in these traces, but allowing more calls did not make either task succeed.

| Task | Model calls | Official success | World actions | Agent input / output / reasoning | Seconds |
|---|---:|---|---:|---:|---:|
| 50e1ac9_1, directory | 8 | False | 0 | 32,609 / 202 / 10 | 18.7 |
| 50e1ac9_1, directory | 20 | False | 7 | 144,492 / 786 / 0 | 51.8 |
| 50e1ac9_2, directory | 8 | False | 0 | 31,060 / 193 / 0 | 18.8 |
| 50e1ac9_2, directory | 20 | False | 7 | 140,765 / 817 / 29 | 46.8 |

Both 20-call runs used one application listing, five paginated listings, seven single-contract lookups and seven API invocations. No paid inference was attributed to configured workflow or host task-specific instructions. Host intervention was environment provisioning and launch; there was no in-run task-specific intervention. Runtime completion remained blocked, and no independent end-to-end correctness verdict is available.

## Semantic search, batch retrieval and cached contracts

The separate `SemanticDirectory` prototype exposes authorized action metadata using `text-embedding-3-small` semantic retrieval, up to five contracts in a single `describe_actions` call and a discovered-contract inventory carried across subsequent prompts. It delegates real invocation and validation to the existing authorized AppWorld backend. The combined experiment changes all three factors at once, so it cannot establish the contribution of any one factor. The index costs one embedding request per run; search queries cost another request each. These are recorded separately from planner calls. The cached contracts in these live runs remained in process for the duration of the task, not across a process restart.

| Task | Official success / runtime | Planner calls | Planner input / output / reasoning | World actions | Search / batch-contract calls | Embedding requests / tokens | Cached contracts | Seconds |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 50e1ac9_1 | False / blocked | 20 | 144,107 / 907 / 38 | 6 | 3 / 3 | 4 / 6,985 | 11 | 55.0 |
| 50e1ac9_2 | False / blocked | 20 | 166,702 / 1,044 / 87 | 8 | 1 / 2 | 2 / 6,956 | 11 | 59.1 |

The model also used ordinary listing and single-contract lookup operations. Task 1 produced two invalid decision errors; task 2 produced none. Embedding tokens and calls must be added to planner consumption when assessing total inference overhead. Neither run establishes a success or token advantage over its 20-call directory counterpart; the second used more planner input tokens. The search index is built from authorized descriptions, not evaluator data, and candidate lists are explicitly partial while the full authorized directory remains available.

`PersistentSemanticDirectory` is a separate post-evaluation adapter prototype. It snapshots discovered action names, and restores contracts only if the names are currently authorized by the target environment. A deterministic test checks restoration and rejection of an unauthorized name. It rebuilds the embedding index on construction, so index acquisition cost recurs; process-level persistence and cost reduction were not demonstrated live. This prototype was not part of the semantic benchmark runs and should not be confused with the per-run cache.

## Forced bounded product views

A separate τ² adapter experiment rendered original tool-result bindings over 2,048 bytes as explicitly partial previews, while retaining their complete scoped values. The runtime and official tools/evaluator remained unchanged. This tests whether the model will inspect a bounded result; it does not establish field-level retrieval when full retrieval is impossible. The first visible partial product preview did not contain the variants in the task-goal history. The existing `inspect_binding` tool and ordinary rendering of inspection results remained available.

| Retail task | Official reward | Model calls | Input / output tokens | Inspection operations | Forced partial prompts |
|---|---:|---:|---:|---|---:|
| 0 | 1.0 | 11 | 97,608 / 786 | 1 × `full` | 4 |
| 1 | 1.0 | 10 | 94,180 / 648 | 1 × `full` | 4 |

In both runs, the model voluntarily requested the full binding and then completed the task. The product was approximately 3,151 bytes and fit the inspection tool's 16,000-byte result limit; these tests do not demonstrate selecting a relevant field from an object larger than that limit. The forced condition also explicitly reminded the planner to inspect partial results, so it does not establish behavior without that reminder. Simulator trajectories differ between runs, and official reward is not a general measure of inspection reliability. The two examples are related retail development tasks.

## Verification and limitations

The main regression suite ran 273 tests with one paid-model test skipped before the later snapshot-only test was added; its targeted test passed separately. Deterministic tests cover ranking plumbing, batch authorization, partial-view transformation and directory snapshot authorization, not semantic retrieval quality or live restart. Frozen manifests are `benchmarks/manifests/cross_discovery_budget_v01.json`, `cross_semantic_discovery_v01.json`, and `cross_tau2_forced_views_v01.json`. Raw sanitized runs and prior source snapshots are in ignored `results/cross_benchmark/`. A larger held-out sample, independent correctness review, fine-grained retrieval from larger objects, durable cache evaluation and a matched component ablation remain open. Do not interpret lower consumption on incomplete tasks as a benefit for equivalent work.
