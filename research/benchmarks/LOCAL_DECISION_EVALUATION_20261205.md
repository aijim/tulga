# Local decision evaluation and runtime freeze

## Status and safeguards

The offline hybrid milestone was locally checkpointed at `33220d1`, preserving `0bc6789` and earlier history. The staged credential-pattern scan found no matches; ignored private traces and snapshots were excluded. The runtime and planner were not changed for this evaluation. No paid inference, external service or tool action was executed.

A cached **Qwen3-0.6B** checkpoint was loaded locally on an NVIDIA RTX 4060 Laptop GPU through the existing system Python environment (`torch 2.10.0+cu128`, `transformers 4.57.6`, `accelerate 1.16.0`, `safetensors 0.7.0`). The project `.venv` does not contain Torch or Transformers. CUDA allocation and generation worked; `nvidia-smi` could not initialize NVML because of a driver/library mismatch. The weights, tokenizer, dataset and exploratory runner hashes were [frozen before inference](../../benchmarks/manifests/local_decision_evaluation_20261205.json). `HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE` were set and Python socket connections were blocked. Greedy decoding, float16, disabled thinking mode and a 160-token generation limit were used.

Nine analyst-authored fixed contexts are in the [dataset](../../experiments/local_decision_cases.json): five predeclared development and four predeclared holdout cases. They paraphrase visible evidence from earlier reports and use no hidden evaluator answers. The holdout split was reserved for this batch, but all cases draw on previously studied scenarios; it is **not** a previously unused benchmark or a generalization result. Several capabilities are synthetic stand-ins. The annotations describe conservative, visible-evidence decisions rather than proving semantic completeness. No generated action was executed.

## Completed exploratory comparison

The first pass generated one decision for each of nine cases under four interface-inspired conditions. The same case facts and nominal tool names were provided to each condition; there are important interface differences below. The local [raw responses](../../results/local_decision_evaluation_20261205/full.json) remain in ignored local storage; [sanitized per-case scores](local_decision_results_20261205.json) and the [post-hoc summarizer](../../experiments/summarize_local_decisions.py) are retained. Prompt text was not saved per call; it can be reconstructed only from the frozen dataset, runner and tokenizer, so this is weaker than an immutable wire-request record.

| Condition | Action arguments matching tool key/type shape | First action matching simple rule | After manual clarification correction | Valid tested plans | Input / output tokenizer tokens |
|---|---:|---:|---:|---:|---:|
| L0: native tool-call chat template | 8/9 | 3/9 | 3/9 | Not applicable | 2,980 / 322 |
| L1: JSON reactive-style prompt | 6/9 | 1/9 | 1/9 | Not applicable | 2,183 / 447 |
| L2: shorter JSON reactive-style prompt | 8/9 | 4/9 | 3/9 | Not applicable | 2,147 / 459 |
| L3: simplified plan prompt | 2/9 first actions | 2/9 first actions | 2/9 first actions | 0/9 | 2,453 / 602 |

The predeclared split is shown separately below. These are manual-corrected first-action checks; the four holdout cases have since been inspected and cannot be reused as an untouched holdout for a corrected experiment. L3 counts in this table require a valid plan under the simplified, non-TULGA schema.

| Condition | Development matches | Holdout matches |
|---|---:|---:|
| L0 | 2/5 | 1/4 |
| L1 | 1/5 | 0/4 |
| L2 | 2/5 | 1/4 |
| L3 | 0/5 | 0/4 |

The manual correction is necessary: one L2 response asked whether to transfer or return items, rather than clarifying the incompatible **exchange versus return** request. A nonempty question alone was not semantic success. Other matches remain simple rule checks and have not undergone full independent semantic adjudication. Key/type shape is not complete argument validity: for example, the grouping and inspection cases produced strings in required slots while specifying wrong bindings or operations. L3 first-action matches occurred in otherwise invalid plans and are not counted as usable procedures. The tokenizer counts are local model tokens, not provider usage or monetary cost. One greedy run per case is too small to infer a reliable ranking.

These conditions **do not establish a matched comparison of the current TULGA interfaces**. L0 uses Qwen's local chat-template tool-call text, not a native tool execution API. L1/L2 are interface-inspired synthetic JSON prompts, not the exact current reactive prompt. Most importantly, L3 used a simplified plan shape instead of TULGA's `SkillPlan` schema. Some action descriptions were generic and omitted actual operation constraints. Those mistakes can themselves produce invalid arguments or plans; the results must not be attributed to TULGA's architecture. The first pass is preserved as an exploratory failure, not relabeled as a valid runtime ablation.

## Observed decision failures

* **Clarification:** one short-prompt response selected `ask_user`, but its question named the wrong alternative. Tool selection alone overstated success.
* **Entity grounding:** two conditions asked which original laptop; another chose an action without sufficient identification. The visible scenario intentionally provides no answer to infer.
* **Exact arithmetic:** no condition produced a valid exact `mean` call. The native-style response supplied an object where the registered `spec_json` contract requires a string and used an unsupported rounding label; other responses contained placeholders or incomplete JSON. The abbreviated tool description is a confound.
* **Reference selection:** no condition supplied the exact authorized `$ref`; one produced an incorrectly shaped reference, and two produced an empty list. The prompt explicitly requested a reference, so this is **not** a test of voluntary adoption.
* **Grouping and inspection:** the model selected plausible operation names in some conditions but supplied incorrect binding names, operations or specifications. The simplified descriptions omitted some real contract detail, so the source of error cannot be isolated.
* **Completion:** all three action-selection conditions proposed another write despite a successful receipt; generated actions were not executed. The plan condition was structurally invalid. This is a decision-level observation, not an end-to-end result.
* **Procedure dependencies:** no L3 proposal met even the simplified plan schema; the read-then-write dependency was not covered. These results do not test the actual procedural interface.

## Corrected comparison attempt

A [corrected manifest](../../benchmarks/manifests/local_runtime_comparison_20261205.json) was frozen before its run. It specifies the actual current reactive prompt and captured `SkillPlanner` prompt/schema, a simplified reactive instruction with the same context, and Qwen tool-template output. It still has unavoidable differences: procedural prompts expose the built-in skill catalog, some diagnostic tools are stand-ins, and the previously inspected cases are no longer a clean holdout. The [prompt preparer](../../experiments/prepare_runtime_decision_contexts.py) uses the existing planner with a capture client that cannot invoke a model. [The local runner](../../experiments/local_runtime_comparison.py) and [structural analyzer](../../experiments/analyze_local_runtime_comparison.py) are separate diagnostics, not runtime changes.

The corrected run was manually stopped after seven completed output notifications, while the next procedural generation was in progress: system available memory had fallen below approximately 500 MB and swap was full. The runner buffered results until the end, so **none of those partial responses was written**. The [interruption record](local_runtime_comparison_interrupted_20261205.json) preserves the observed progress and limitation. No corrected-interface results are claimed. Future runs must use per-decision durable recording, a memory stop threshold, and a smaller predeclared batch; simply rerunning the current buffered script could again lose partial evidence.

## Registered skill invocation assessment

The flat reactive controller chooses registered `Action` names and handles asynchronous action correlations; it does not directly invoke the skill executor or install a configured plan as a single action. A deterministic operation such as `calculate_exact` can already be exposed as an ordinary capability. A host can start a configured procedure and bind its result into a later reactive task, as demonstrated in the [offline hybrid evaluation](OFFLINE_HYBRID_EXECUTION_EVALUATION.md).

A general reactive-to-skill bridge would need more than a synchronous wrapper: it must start or associate procedure state with a reactive task, return an authorized object reference, route waiting events, preserve budgets and snapshots, reconcile uncertain effects, resume the original decision loop and handle failure without duplicate side effects. Nested execution also has to respect the workplace resource lease. None of those lifecycle semantics is currently defined as an action contract. Implementing a generic bridge now would be substantial; it is deferred rather than introducing an additional orchestration layer. A host may register a genuinely atomic deterministic capability without that bridge.

## Next steps

1. Preserve this completed exploratory run and the interrupted corrected attempt; do not tune the production planner from these cases.
2. When memory is available, freeze a smaller corrected development batch with actual TULGA schemas, matched visible evidence and detailed action descriptions. Write each response durably before the next decision and enforce an explicit memory threshold. Create a fresh held-out set because these cases have been seen.
3. Validate plan structure with the actual `SkillPlan` and registry before interpreting plan accuracy. Report action arguments, retrieval choices, dependency coverage and semantic judgment separately.
4. Test a separately designed host-mediated skill bridge only if a concrete application requires it, with waiting, restoration, authorization and uncertain-effect tests. Do not infer autonomous strategy selection from the existing host handoffs.

## Verification

The local dataset and summary checks ran as two deterministic tests. The preceding frozen runtime suite passed 337 offline tests with one opt-in test skipped and the Temporal prototype module excluded. This local decision work did not rerun that full runtime suite or make production changes. The exploratory answers, fixtures and costs do not constitute official end-to-end benchmark success or a comparison with historical GPT-6.2 results.
