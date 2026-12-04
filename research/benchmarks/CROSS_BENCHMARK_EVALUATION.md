# TULGA v0.1 cross-benchmark pilot

## Scope, frozen versions and limitations

TULGA framework source was frozen at `c840ef5` (`v0.1.0`). Existing frozen experiments and benchmark data were not changed. The new adapters and runners are separate from the runtime; their hashes, task selections and any subsequent retests are recorded in `benchmarks/manifests/cross_*v01.json`, with frozen copies under the ignored `results/cross_benchmark/frozen/`. Raw trajectories can contain task data and must remain access-controlled. Three benchmarks, two selected tasks each and one model run per condition are a pilot, not the requested 20–30-task study and not statistically representative. The two AppWorld dev tasks are variations of the same base task, which further limits diversity.

* [τ²-bench](https://github.com/sierra-research/tau2-bench), repository HEAD and prior checkout `eb922f20204e3ed2e639699c87c6844f294d48e2` (2.0.0), English text retail, airline and telecom. This is the same pinned source revision as the project's earlier τ² work; earlier reports still have different task selection, agents and possibly settings and are not treated as matched results here.
* [AppWorld](https://github.com/StonyBrookNLP/appworld), `42b5bcf3cd334fee33f0c37c02070a9f5807add5`, data 0.2.0, dev tasks only. AppWorld's benchmark restrictions prohibit test-set task-wise error analysis; this work does not use those test sets.
* [ToolSandbox](https://github.com/apple-aiml-research/ToolSandbox), `c8571d7854316d2e1c5f288e59fe1e34e53f6dd1`, two offline-capable scenarios, isolated Python 3.11 dependencies.

TULGA uses `gpt-6.2-sol`, Responses API, medium reasoning; τ² uses its official user simulator `gpt-4.1-mini` at temperature 0 and seed 42. τ² B0 is the official agent and B1 the existing history agent, both Sol/medium; native tool formats and prompt construction differ. AppWorld B1 is a local history loop with the same documented APIs and eight-inference budget; it was implemented after the first T1/T2 outcomes and is not an official AppWorld agent. AppWorld has no live external user simulator in these runs. ToolSandbox uses its official `gpt-4.1-mini` user role; its B0 Sol baseline could not use function tools through its legacy Chat Completions transport. The alternate B0 uses a different model, `gpt-4.1-mini`, so no matched inference comparison is possible. No results were combined across benchmarks.

The two τ² retail IDs were used in earlier development, so they are not held out from this project's implementation history. The airline and telecom tasks were selected by benchmark order, not randomly. None of these small sets supports a generalization estimate.

## Compatibility and external capability status

| Benchmark | Deterministic checks | Outstanding limitations |
|---|---|---|
| τ² | Existing and new tests cover discovery, strict argument validation, orchestrator delegation, correlated tool-message delivery, runtime observation/binding storage and call-budget accounting. A scripted retail scenario used the official orchestrator and official ENV evaluator (reward 0, not a task evaluation). | Adapter creates a separate TULGA root for each user turn. The wrapper exposes tool arguments as a JSON string and cannot resolve references inside that string. Tool-result projection can omit details without a τ² retrieval action. T2 procedural delegation is not integrated. |
| AppWorld | `AppWorldBackend` exposes only APIs in task-authorized function-call docs, checks JSON schemas and sends a fixed host-generated API call to the official world. A real dev-world smoke discovered 473 APIs, logged a read, changed supervisor status through the official API and invoked the official evaluator. It used no model; evaluator false is not a task result. | API arguments are JSON strings; runtime reference resolution inside those strings is unsupported. API results are captured as bounded observations; the adapter does not grant arbitrary Python, evaluator access or hidden ground truth. World-owned persistence and `max_interactions` remain authoritative. T2 supports synchronous native calls; no official B0 adapter is supplied. |
| ToolSandbox | Its official role loop, execution environment and milestone evaluator ran with a scripted TULGA role and user. The compatibility test verified cellular state mutation, result observation, runtime completion and budget; similarity 0.98075 is a scripted test, not autonomous success. An initial serializer failure was retained, then corrected using the benchmark's own function-call conversion. | Runtime uses Python 3.11 because pinned `ccy==1.3.1` cannot install on the available Python 3.12. Benchmark pins OpenAI 1.17 while TULGA uses OpenAI 3; the T1 role uses an isolated model-call bridge. Its official Sol B0 could not use the provider's legacy chat tool interface. T2 procedural async delegation and a matched history baseline are not implemented. |

AppWorld initialization first failed with Pydantic 2.14.4/FastAPI import incompatibility, then with FastAPI 0.165.1 rejecting its route declaration. The isolated environment was repaired with Pydantic 2.12.5 and FastAPI 0.121.3, and `pip check` passed. A runner launched from the benchmark checkout also failed because that checkout's `experiments` package shadowed TULGA's; subsequent runs used the TULGA checkout as working directory. The original ToolSandbox Python 3.12 install failed due the pinned `ccy` version; Python 3.11 with `httpx==0.27.2` passed dependency checks. These are environment/setup failures, not model scores.

The main Python 3.12 regression suite ran 265 tests: 264 passed and one paid live-model test was skipped. The seven targeted τ²/AppWorld adapter tests passed; the official ToolSandbox scripted check ran separately in Python 3.11. These tests cover specific flows only; they do not establish matching of every tool, automatic reference resolution within JSON strings, or restart of a live benchmark process.

## τ²: official rewards and execution costs

All are single runs of selected tasks. `B0` is official; `B1` is history; `T1` is TULGA flat reactive. Inputs/outputs are agent tokens, excluding the simulated user and evaluator. Official success is the official reward of 1. Per-condition action availability and limits were the same; T1's JSON-string tool adapter, context projection, new root per user turn and local recovery differ from direct native tool calling. The T1 adapter was corrected after an initial unscored retail run, so the first retail score is a post-failure retest against the original baseline runs. Provider-reported baseline costs are estimates; T1 cost was not captured and is unknown. Model output token usage includes reasoning where reported.

| Task | Official reward B0 / B1 / T1 | Calls B0 / B1 / T1 | Input tokens B0 / B1 / T1 | Output tokens B0 / B1 / T1 |
|---|---:|---:|---:|---:|
| Retail 0 | 1 / 1 / 0 | 9 / 9 / 9 | 44,590 / 44,737 / 64,379 | 645 / 632 / 671 |
| Retail 1 | 1 / 1 / 0 | 9 / 8 / 9 | 44,729 / 39,842 / 68,948 | 559 / 460 / 804 |
| Airline 0 | 1 / 1 / 1 | 6 / 6 / 7 | 22,111 / 22,122 / 44,430 | 291 / 361 / 441 |
| Airline 1 | 1 / 1 / 1 | 9 / 10 / 14 | 40,416 / 46,081 / 119,990 | 516 / 634 / 1,123 |
| Telecom first | 1 / 1 / 1 | 8 / 8 / 7 | 54,870 / 54,872 / 61,370 | 481 / 450 / 337 |
| Telecom second | 1 / 1 / 1 | 8 / 9 / 6 | 54,442 / 62,037 / 51,937 | 390 / 490 / 333 |
| **Total** | **6/6 / 6/6 / 4/6** | **49 / 50 / 52** | **261,158 / 269,691 / 411,054** | **2,882 / 3,027 / 3,709** |

Aggregate elapsed times were 198.9 / 203.8 / 220.8 seconds, but separate concurrent runs and different progress make these unsuitable for a controlled latency claim. T1 input usage is about 57% greater than B0 in these six runs, but the conditions did not achieve equivalent work on both retail tasks. Summed provider-estimated agent costs were $0.3402 for B0 and $0.3603 for B1; T1 agent cost is unavailable, not zero. Reported user-simulator costs were $0.0146 / $0.0134 / $0.0122, respectively; evaluator expense is not included. T1 recorded 964 reasoning tokens; the baseline call records do not consistently expose that component. Independent correctness beyond official evaluation was not performed.

Agent external tool calls by task, in the same row order, were 5/5/6, 5/5/7, 3/3/3, 7/7/10, 4/4/3 and 4/5/3 for B0/B1/T1. No composite skills were invoked in the T1 reactive runs. These counts exclude user-simulator tools and host provisioning. Corrected T1 runs had no recorded invalid model decisions; the initial failed T1 had four recorded decision errors and was not scored. The corrected adapter permits up to three recovery decisions per turn; no claim is made that all semantic recovery opportunities were exercised.

All corrected T1 runs ended with their created per-user-turn roots marked completed, including both retail handoffs. This is **turn completion**, not proof that the benchmark task was completed; the official reward remains 0 for those tasks. B0 and B1 do not expose an equivalent TULGA runtime-completion state.

The initial retail T1 failed before scoring with `new user turn arrived while an action is pending` after three malformed decisions. Its delegation contract exposed an irrelevant intention-binding instruction, and its adapter left the root active when yielding a failure message. Both adapter defects were corrected and unit-tested; no v0.1 runtime change was made, and the first failed run remains separately recorded. In both corrected T1 retail trajectories, the original product result appeared in a partial projected observation and no inspection capability was available through the τ² adapter. The model repeated lookups and transferred to a human, explicitly reporting missing variant details. This is evidence of a context-access/interface failure on these traces, not proof that all retail failures are caused by the model or that scoped state is generally inadequate.

## AppWorld: official evaluator and context overhead

All first-task conditions used the same documented 473 APIs, task, model and eight-call inference budget; official B0 is not yet integrated. Official results below are boolean `success`. Action and prompt formats differ, including TULGA bindings and procedural composition versus B1 history. T2 also sees the framework's registered skills; B1 does not have the same skill interface. Thus underlying benchmark APIs are matched, but the full interfaces are not identical. T2 executed fewer actions, so its lower token use is not an efficiency result for equivalent completed work. Costs were not captured for any condition.

The second task uses a separate 473-API task context and the same limits. No independent end-to-end correctness review was performed; official scores, execution status and provider failures are the available outcomes.

| Dev task | Condition | Official success | Runtime | Calls | Known input / output / reasoning tokens | World interactions |
|---|---|---|---|---:|---:|---:|
| 50e1ac9_1 | B1 | False | completed | 8 | 714,756 / 608 / 23 | 7 |
| 50e1ac9_1 | T1 | False | blocked | 8 | 712,791 / 1,018 / 207 | 8 |
| 50e1ac9_1 | T2 | False | completed | 3 | 299,645 / 1,256 / 383 | 2 |
| 50e1ac9_2 | B1, concurrent attempt | not evaluated | provider 429 | 5 completed calls plus failed request | 436,682 / 307 / 36 known | unavailable |
| 50e1ac9_2 | T1, concurrent attempt | False | blocked | 8 attempts, 4 with usage | 347,260 / 228 / 0 known | 4 |
| 50e1ac9_2 | T2, concurrent attempt | False | blocked | 3 attempts, 1 with usage | 90,170 / 771 / 189 known | 0 |
| 50e1ac9_2 | B1, sequential retest | False | blocked | 8 | 719,735 / 709 / 19 | 8 |
| 50e1ac9_2 | T1, sequential retest | False | blocked | 8 | 711,920 / 973 / 274 | 8 |
| 50e1ac9_2 | T2, sequential retest | False | completed | 4 | 416,472 / 1,799 / 690 | 2 |

The second-task concurrent attempts were affected by provider token-per-minute 429 responses; T1 recorded four and T2 recorded two. Failed attempts do not provide complete token/cost data and must not be interpreted as semantic-agent failures. The predeclared sequential retests retain all originals and recorded no 429 errors; all three still failed the official task. B1/T1 ended blocked at their inference budget, while T2 completed its plan after two world actions and five skill errors.

For the first task, B1 and T1 accessed the supervisor profile and account-password APIs, logged in to Spotify and inspected libraries, but neither met the official condition. T2 attempted API calls without a required access token, recorded validation errors, and later executed `supervisor__complete_task`; runtime completion and a benchmark task-completion flag did not imply evaluator success. The full task-specific evaluator evidence remains in local dev traces, not in prompts. The roughly 90k input tokens per call, mainly the full repeated API catalog, indicate a capability-discovery/context cost; a controlled ablation is required before assigning it to TULGA rather than the experiment interface.

As a diagnostic, `cl100k_base` estimates the first prompt's action-catalog field at approximately 88,320 / 87,848 / 91,159 tokens for B1/T1/T2; provider-reported total first-call input was 86,379 / 85,911 / 90,172. These are different tokenizers applied to saved/redacted JSON; field estimates are non-additive and cannot be subtracted from billed usage. They support identifying a large repeated catalog, not a precise amount of removable input.

First-task T2 recorded two executed `native_action` steps and four skill errors; it did not invoke a collection skill or a deterministic table operation. No special deterministic data-processing capability was registered in these AppWorld conditions because the history baseline was matched to the documented AppWorld APIs. T1 and B1 also made no separate TULGA data-processing calls. The second-task concurrent T2 stopped before executing any world action after provider errors.

## ToolSandbox: similarity, not binary success

The official evaluator reports milestone similarity and minefield similarity, not a direct comparable pass rate. The official B0 attempted Sol twice but its Chat Completions transport rejected function tools both with default reasoning and with `reasoning_effort=none`; no official score was produced. The separately predeclared B0 diagnostic uses `gpt-4.1-mini`, whereas T1 uses Sol/medium; their scores, tokens and latency are not a matched model comparison. Both use the same official user role and scenario evaluator.

| Scenario | Condition and model | Official similarity | Milestone similarity | Minefield | Agent calls | Agent input / output | Runtime |
|---|---|---:|---:|---:|---:|---:|---|
| cellular_off | B0, gpt-4.1-mini | 0.86246 | 0.86246 | 0 | 5 | 739 / 105 | not applicable |
| cellular_off | T1, Sol | 0.96416 | 0.96416 | 0 | 3 | 1,373 / 62 | completed |
| get_cellular | B0, gpt-4.1-mini | 0.94964 | 0.94964 | 0 | 4 | 438 / 71 | not applicable |
| get_cellular | T1, Sol | 0.96416 | 0.96416 | 0 | 4 | 1,618 / 79 | completed |

T1 agent reasoning tokens were reported as zero in these tiny calls; B0's alternate-model reasoning detail is provider-reported in the saved records. Agent costs are unknown; user simulator calls and usage are recorded separately. These two simple cellular scenarios do not cover all requested state-dependency, canonicalization and insufficient-information cases. They establish a minimal live tool/evaluator path, not generalization on those categories. The initial same-model baseline failures and every retest are preserved.

Recorded agent tool-call counts for `cellular_off` were 2 for alternate B0 and 1 for T1; for `get_cellular`, both made 1. Elapsed times were 12.1 / 15.2 seconds and 8.9 / 15.5 seconds, respectively, but the model and API differences prevent a matched latency comparison. No T1 composite skills were invoked. Official user-role calls and usage are retained in each run record; user/evaluator cost was not independently calculated.

The official B0 records include the benchmark conversation, tool trajectory and usage, but do not capture the complete raw provider input for every model call. Thus those baseline traces are not complete prompt-level records.

## What this pilot supports

The adapters can connect the frozen framework to real benchmark-controlled execution, but they do not demonstrate an architectural advantage. The most consequential observed limitation is the τ² adapter's inability to retrieve omitted product details, which directly preceded both retail handoffs. AppWorld's full API catalog creates substantial prompt overhead for all tested controllers, and completion semantics can diverge from evaluator success. The provider 429s demonstrate that infrastructure capacity and concurrency affect measured outcomes. ToolSandbox demonstrates a stateful milestone-evaluated path, with a material model/API mismatch for the official baseline.

The pilot is below the proposed 20–30 tasks: setup, interface integration, explicit provider incompatibility, and repeated very large AppWorld prompts made a wider run premature. A credible larger comparison needs matched official baselines, action and budget accounting, preserved full-information access under bounded projections, and a predeclared rate-safe schedule. T2 is only evaluated on AppWorld; configured scripts are not presented as autonomous performance. No OCHS integration, automatic skill learning or runtime redesign was introduced.

## Reproduction and accounting

The frozen TULGA source is also archived at `results/cross_benchmark/frozen/tulga-c840ef5.tar`. The initial and corrected τ² adapters and ToolSandbox runners are retained there alongside the manifests. Saved metrics can be regenerated with `python -m experiments.report_cross_benchmark`; the script reports missing usage rather than converting it to zero.

* With the pinned τ² checkout installed in the TULGA environment, run `python -m unittest tests.test_tau2_v01 tests.test_tau2_skill_adapter -v` and `python -m experiments.tau2_deterministic_smoke`. The latter uses a scripted user and model and the official ENV component, not an agent score. `experiments.cross_tau2_pilot` runs the model-backed official orchestrator and evaluator; its output argument must point to a new file.
* Install the pinned AppWorld source in a separate environment, run `appworld install --repo` and `appworld download data`, and supply `APPWORLD_ROOT`. This checkout required Pydantic 2.12.5 and FastAPI 0.121.3; install `jsonschema` and the frozen TULGA wheel too. With the TULGA checkout on `PYTHONPATH`, run `python -m experiments.appworld_deterministic_smoke <new-output.json>`. The pilot runners write records only after execution and use the official `world.evaluate()`; failed setup attempts are preserved separately. Each world starts from its own official task database.
* Install the pinned ToolSandbox source in Python 3.11, with `httpx==0.27.2` for its legacy OpenAI client, and install `openpyxl` for the imported TULGA runtime. With the TULGA checkout on `PYTHONPATH`, run `python -m experiments.toolsandbox_deterministic_smoke <new-output-directory>`. The official scenario, execution environment and evaluator are unchanged. The experimental model sidecar currently assumes `/home/shui/OCHS4/.venv/bin/python`; make that path configurable before attempting a portable deployment. The benchmark's old `openai==1.17.0` conflicts with TULGA's OpenAI 3 client, which is why the model bridge is in a separate process.

All paid-model records remain under Git-ignored `results/cross_benchmark/`; use appropriate access controls for observations and any service credentials. Provider usage, reasoning, user-simulator cost and action counts are reported only where available. `runtime_status`, official scores, model-call count, external actions and setup/host intervention are distinct fields; where they are missing, the metrics script leaves them unknown. Agent prices and simulator/evaluator expenses must not be inferred from incomplete records.

## Follow-up: selective information access

A scoped τ² result-inspection adapter, an AppWorld capability-directory prototype and an experimental ToolSandbox Responses transport are documented in [SELECTIVE_INFORMATION_ACCESS.md](../context/SELECTIVE_INFORMATION_ACCESS.md). After correcting an interactive-shell credential loading issue, two τ² retail retests succeeded, the four-condition AppWorld development comparison ran, and the adapted same-model ToolSandbox baseline ran. See the follow-up report for scores, conditions, limitations and preserved authentication failures.

The separate [discovery and inspection follow-up](../context/DISCOVERY_AND_INSPECTION_EXPERIMENT.md) reports 20-call AppWorld tests, a combined semantic-search/batch-cache prototype and forced-bounded τ² tests. Both forced-view retail runs inspected a full binding and achieved reward 1.0; neither AppWorld discovery condition achieved official success.

The [binding-transfer and context-lifecycle follow-up](../bindings/BINDING_CONTEXT_LIFECYCLE_EXPERIMENT.md) records a deterministic artifact-reference transfer, an offline inspection of a large saved workplace observation, and a small synthetic four-policy model probe. None is an official benchmark success comparison.

A further [information-access evaluation](INFORMATION_ACCESS_EVALUATION.md) reports model-selected τ² references with independent hydration checks, synthetic transfer and large-object inspection, an expanded lifecycle probe and a one-task AppWorld action-presentation comparison. Official scores and synthetic results are kept separate.
