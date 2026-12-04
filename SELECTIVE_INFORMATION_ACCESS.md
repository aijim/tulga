# Selective information access: development investigation

## Status and preserved evidence

The cross-benchmark pilot source, manifests and sanitized report were committed as `3da2c83`; the framework evaluated remains `c840ef5`. Raw pilot artifacts, frozen source archives and unsuccessful runs remain under ignored `results/cross_benchmark/`. A bounded scan of the 29 newly committed files found no OpenAI-key, AWS-access-key or private-key patterns; that is not an exhaustive security audit. No benchmark scoring rules or frozen runtime files were changed.

A live retail-0 inspection retest was attempted and saved as `results/cross_benchmark/tau2_retail0_inspection.json`. The official user simulator failed authentication before any agent model decision; there is no score. A second retail-0 attempt after sourcing the replacement credential also returned HTTP 401 before the agent acted; it is preserved as `results/cross_benchmark/tau2_retail0_inspection_credential_retry.json`. The retail-1 retest and the paid AppWorld/ToolSandbox comparisons were subsequently run after correcting the shell environment; see the results below. All attempts and the separate predeclared manifests remain preserved. The restricted sample does not establish a general improvement.

## τ² information access

Both prior retail trajectories requested product `1656367028`, whose returned object contains `name`, `product_id` and 20 `variants`. Each variant contains `item_id`, `options`, `available` and `price`. The event's partial view replaced its nested result with `<nested value omitted>`; it did not show the variants' identifiers, option combinations, availability or prices. The official raw tool response in the preserved simulation still contains them. Both agents repeated the lookup and handed off, citing missing variants. This supports a concrete access/interface diagnosis; it does not prove that access alone would make the model choose correctly.

`adapters/tau2/inspectable_reactive.py` records every successful tool result as an additional local, scoped binding before normal event delivery, retaining the unmodified original observation. JSON values are losslessly parsed for field access. The existing `BindingInspectionBackend` exposes bounded field/schema/preview operations with explicit completeness indicators, validates ranges and applies the runtime's scope check. It can inspect the variants mapping without hard-coded product knowledge. Exact strings and identifiers survive. The existing action interface uses `arguments_json`: automatic runtime `$ref` expansion *inside that string* remains unsupported; the model can inspect values and supply exact authorized arguments. The adapter creates a root per user turn, so these result bindings are local to that turn and are archived on completion; cross-turn reuse through this inspection interface is not established. The test covers complete-value recovery, a 12-item list, preservation of an exact result and rejection of sibling-scope access. It does not establish live success.

## AppWorld prompt audit

The saved reactive prompts were measured offline with `cl100k_base`. Counts below serialize components separately; token boundaries differ from the provider's tokenizer and surrounding prompt, so components must not be added to claim exact provider accounting. The schema/other catalog split is also separately serialized and is not expected to sum to the catalog count. Both runs used eight calls and the same 473 authorized APIs.

| Eight-call development run | Local catalog estimate | Schema substring estimate | Catalog excluding schema substring estimate | Binding value views | Binding metadata | History tool results/events | Other history | Goal + constraints | Planner instruction | Provider input / output |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `50e1ac9_1` | 702,784 | 507,216 | 153,952 | 9,551 | 1,773 | 11,404 | 801 | 368 | 816 | 712,791 / 1,018 |
| `50e1ac9_2` sequential retry | 702,784 | 507,216 | 153,952 | 9,223 | 1,773 | 11,076 | 797 | 352 | 816 | 711,920 / 973 |

The output decision schema is embedded in the planner instruction and is not independently attributed. Tool results appear in both binding views and history; component counts do not determine how much is safely removable. The catalog is present in every recorded prompt and contains the complete contract for all 473 APIs, whether or not each API is relevant to the next decision. This is direct evidence of repeated serialization, not evidence that a particular catalog can safely be removed. Run `python -m experiments.audit_appworld_prompts` with the preserved private records to regenerate the estimates.

## Discovery prototype and controlled comparison

`adapters/appworld/directory.py` derives application names, paginated action descriptions and exact schemas from `AppWorldBackend.docs`; invocation delegates back to that same authorized backend and its schema validation. It is a presentation facade over the existing authorized source, not a second action registry. All applications remain discoverable; no evaluator or task-specific API choices are supplied. An official local AppWorld world smoke discovered 11 applications and 473 authorized actions, retrieved a contract and invoked the authorized documentation API; one official world interaction was recorded. Fake-world unit tests cover unknown actions, malformed arguments and pagination. This verifies only the exercised contracts.

`benchmarks/manifests/cross_appworld_context_v01.json` predeclares the same two development tasks, model, budgets and four conditions. `experiments/cross_appworld_context.py` implements full catalog/full views, selected application catalogs/full views, directory/full views, and directory/bounded views with scoped inspection. Application selection is a model-invoked action, rather than a host choice of a task solution; all authorized actions remain discoverable. Full-view conditions expand only previously visible scoped binding and observation references. The client records the actual rendered prompts because the unmodified runtime's traces contain its pre-render prompts. Discovery calls consume inference/action work and are to be counted, not treated as free. The four conditions differ in directory and inspection capabilities as required by the experiment; task environment and authorized underlying APIs are unchanged. These prototypes were subsequently evaluated on the two predeclared development tasks; results are below.

## ToolSandbox official baseline

The official role's legacy Chat Completions tool transport rejected Sol. `experiments/toolsandbox_responses_bridge.py` translates chat tool calls and correlated results to the Responses API; `experiments/cross_toolsandbox_responses.py` adapts the resulting function calls back into the official role's `ChatCompletion` object. The official scenario, execution environment and evaluator remain unchanged. Translation and the official tool-call serializer passed deterministic checks in their respective dependency environments. The bridge is an experimental transport modification, not the untouched official client; it was subsequently exercised live as reported below. The previous unmatched-model baseline remains separately reported in `CROSS_BENCHMARK_EVALUATION.md`. Same-model results are reported separately below, with the interface and transport differences retained.

## Verification and remaining work

The complete main-environment suite ran 271 tests: 270 passed and one paid live-model test was skipped. The Python 3.11 ToolSandbox serializer check and separate AppWorld world smoke also passed. The initial one-off serializer check used the wrong function signature and failed; the corrected check passed. These checks do not validate response conversion against the provider, autonomous inspection selection, live correctness, matching benchmark environments, or process restoration.

The predeclared retests and development comparison were subsequently run after correcting shell initialization. Costs were not captured for these runs. Continue to distinguish context sufficiency and completion equivalence before making efficiency claims.

### Authentication diagnosis after sourced-shell retries

With `~/.bashrc` sourced in the invoking shell, an independent HTTPS request to OpenAI's `/v1/models` returned HTTP 401. A minimal `gpt-4.1-mini` Responses request independently returned HTTP 401. The configured endpoint hostname was `api.openai.com`. The credential inherited by Python remained unchanged after importing τ² and LiteLLM; neither LiteLLM's global API key nor its global OpenAI key was configured, and no `.env` was found in the working-directory search or on the τ² module path. τ² calls `load_dotenv()` with its default non-overriding behavior. The directly tested credential is therefore rejected by OpenAI independently of benchmark execution. This does not establish whether it was revoked, malformed, expired or otherwise invalid. At that point the model-backed evaluation was blocked and no new benchmark score had been produced; the correction and subsequent results follow.

**Correction:** Subsequent testing identified an interactive-shell guard in `~/.bashrc` before the key assignment. The earlier non-interactive `source` returned before that assignment and retained a different inherited credential; it did not test the current terminal key. An interactive Bash shell loaded the terminal credential, successfully authenticated to `/v1/models`, and completed a minimal `gpt-4.1-mini` inference. The earlier HTTP 401 diagnoses describe the inherited credential, not the validity of the terminal credential.

## Live results after correcting shell initialization

The terminal key authenticated using an interactive Bash shell. The two τ² retail retests both achieved official reward **1.0**, compared with 0 in the prior adapter runs. Each used 10 agent calls; task 0 used 82,937 input / 662 output tokens and task 1 used 82,927 / 647. Elapsed times were 37.6 and 35.4 seconds. The model made **zero inspection calls**. The 3,151-byte product was stored as a parsed binding whose full view fit the existing inline threshold, exposing all 20 variants directly. Thus this demonstrates successful information access through a binding on these runs, not voluntary inspection of omitted values. User simulator behavior can differ between runs; these are not controlled causal estimates.

The predeclared four-condition AppWorld comparison used the same reactive controller, Sol medium, eight inference calls and authorized APIs for each condition. All scores are official boolean task success; all were false. Each task is a variant of the same development task. Full-view prompt adaptation is external to the frozen controller; interfaces, directory operations and discovery overhead differ as specified by the conditions. No model-independent correctness assessment or cost data is available.

| Task | Condition | Runtime | Calls | Input / output / reasoning tokens | Official world actions | Discovery calls | Inspection calls | Seconds |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 50e1ac9_1 | full catalog, full views | completed | 8 | 739,129 / 625 / 35 | 7 | 0 | 0 | 34.7 |
| 50e1ac9_1 | selected applications, full views | blocked | 8 | 110,158 / 316 / 0 | 4 | 4 | 0 | 22.6 |
| 50e1ac9_1 | directory, full views | blocked | 8 | 31,470 / 186 / 0 | 0 | 8 | 0 | 21.4 |
| 50e1ac9_1 | directory, bounded views | blocked | 8 | 32,609 / 202 / 10 | 0 | 8 | 0 | 18.7 |
| 50e1ac9_2 | full catalog, full views | blocked | 8 | 727,853 / 714 / 19 | 8 | 0 | 0 | 36.4 |
| 50e1ac9_2 | selected applications, full views | blocked | 8 | 108,140 / 216 / 0 | 3 | 5 | 0 | 20.8 |
| 50e1ac9_2 | directory, full views | blocked | 8 | 31,499 / 207 / 15 | 0 | 8 | 0 | 18.7 |
| 50e1ac9_2 | directory, bounded views | blocked | 8 | 31,060 / 193 / 0 | 0 | 8 | 0 | 18.8 |

The directory conditions consumed their entire budget on discovery and never called an official AppWorld action; selected-application conditions performed fewer official actions than full catalog. Neither bounded run invoked inspection. The token differences cannot be treated as efficiency gains for equivalent work, and these runs do not establish context sufficiency or compare full versus bounded data after meaningful execution. Full-catalog task 1 completed the runtime but still failed official evaluation. Raw sanitized traces, including the actual prompts sent by the presentation wrapper, remain in the ignored results directory.

The official ToolSandbox role using the Responses transport completed both same-model Sol/medium scenarios: `cellular_off` similarity **0.98075**, 3 calls and 387 / 39 input/output tokens; `get_cellular` similarity **0.96416**, 4 calls and 517 / 50 tokens. Prior TULGA Sol runs scored 0.96416 on both scenarios. These are official continuous milestone similarities, not binary pass rates. They use the same model but differ in role prompts, JSON versus native tool interfaces, simulator trajectories and execution budgeting; the baseline transport was adapted from the benchmark's original Chat Completions client. No general architectural superiority is established. The original failed legacy and unmatched-model attempts remain preserved.
