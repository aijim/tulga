# Experimental results

## Python execution and native Goals (December 13, 2026)

| Configuration | Passed tasks | Fully passed scenarios |
| --- | ---: | ---: |
| Standalone persistent Python | 140/168 (83.3%) | 40/56 |
| Python-native Goals | 139/168 (82.7%) | Not reported |
| Managed Tulga + persistent Python | 133/168 (79.2%) | 32/56 |
| Managed Tulga + stateless Python | 133/168 (79.2%) | 33/56 |

### Guidance and source identity

| Configuration or batch | Reported guidance |
| --- | --- |
| Standalone persistent Python | Hand-written task guidance |
| Managed Tulga + stateless Python | Hand-written task guidance |
| Managed Tulga + persistent Python (original run) | Not independently verified |
| Native Goals, first 43 tasks | No learned guidance reported; hand-written guidance unspecified |
| Native Goals, remaining 125 tasks | Not documented in the available summary |

Absence of learned guidance does not establish absence of hand-written guidance. The refactor branch's evaluation notes identify the earlier evaluated native prototype as commit `9e11d0d`; correspondence to the published prototype and external harness has not been independently verified. The published source is [runtime.py](https://github.com/aijim/tulga/blob/8f0c14878a8552ac021329f873690136721d1fdb/experiments/python_goals/python_goals/runtime.py), pinned to the merge commit; this is a source reference, not an evaluation revision claim. The external harness is not included. Treat the rows as descriptive results, not controlled architecture-only comparisons.

### Outcomes

The Python-native result combines two disjoint batches: 17/43 tasks that failed in at least one prior persistent-Python run, and 122/125 remaining tasks. All 168 received official scores. Three tasks restarted after a request-pacing fix in the first batch; one provider-interrupted case in the second batch was scored from saved state without rerunning. Conservative budget accounting recorded $3.91 and $5.99 respectively.

The standalone control gained seven net passes over managed persistent Tulga (15 gains, eight losses). Context presentation differs, so the Controller's independent effect is not isolated. Stateless managed Tulga gained and lost 13 tasks each and used 20.5% more underlying API requests than persistent managed Tulga. This suggests an efficiency benefit from persistence in that comparison, not an accuracy gain.

The native prototype used one top-level Goal per task, GPT-5.6 Luna at medium reasoning, original decision and interaction limits, and no learned guidance in the first batch. These results do not test nested Goal composition, prove equivalence, or establish statistical significance. Historical managed runs used a different interface and revision. The test split was used during development. Evaluation harnesses, raw traces and per-task scores are external to the repository; the figures here are reported aggregates.

## Preliminary refactored-package result (December 13, 2026)

The reported full test-normal run passed 143/168 tasks (85.1%), all officially scored. Relative to the earlier native prototype, nine tasks recovered and five regressed (net +4). Standalone persistent Python passed 140/168. One run per configuration does not establish an accuracy advantage. Conservative cost accounting was $9.13 for the refactor run and $19.02 cumulatively.

Published refactor source: [f04c5f1](https://github.com/aijim/tulga/commit/f04c5f1abb5d34ce74e4b1b50b6ea21a43295511). Exact evaluated source identity, guidance and external harness configuration remain unverified here. The raw artifacts are outside the repository. The evaluation does not establish the benefit of nested calls or asynchronous composition.

## Earlier managed-runtime evaluation (December 2026, ba4929d)

### AppWorld test-normal

Model: GPT-5.6 Luna (`gpt-5.6-luna`), medium reasoning. Runtime source: `ba4929d449dada0746f6b8f6380b51d2217fd826`. Each configuration was evaluated twice on the same 168 tasks, with a 477-tool catalog, 60 Goal decisions, 60 environment cells, a 4,096-token output cap and a 1,800-second host deadline per case.

| Configuration | Run 1 | Run 2 | Successful attempts | Success rate |
| --- | ---: | ---: | ---: | ---: |
| Full Tulga | 116/168 | 114/168 | 230/336 | 68.5% |
| History-oriented context | 101/168 | 104/168 | 205/336 | 61.0% |
| Literal transfer | 114/168 | 105/168 | 219/336 | 65.2% |
| Hidden framework coverage | 115/168 | 109/168 | 224/336 | 66.7% |

Of 1,344 attempts, 1,341 received official scores. Two history-oriented attempts and one literal-transfer attempt reached the host deadline without an official score. Rates retain all attempts in the denominator; no synthetic evaluator scores were assigned.

### Ablations

- History-oriented context: chronological execution history replaces the constructed current-value presentation; reference access remains available. This is not a standard ReAct baseline.
- Literal transfer: model-selected WorkFrame references are rejected at admission; persistent information and Python-local variables remain available.
- Hidden framework coverage: framework coverage annotations are hidden from the model; metadata propagation and API-owned pagination information remain intact.

The history condition had 37 context-limit terminations versus zero for full Tulga. Literal transfer used 6.8% more input tokens and 22.6% more output tokens than full Tulga. The full-vs-hidden-coverage gap (1.8 percentage points) is smaller than the largest observed run-to-run variation (9 tasks out of 168, or 5.4 percentage points). This descriptive comparison does not establish a reliable coverage effect.

### Limitations

These are descriptive within-runtime comparisons, not comparisons against independent frameworks. Two repetitions, task-level variability, shared scenarios, prior use of the split during development, uncontrolled caching and execution order limit attribution. The second full run was a fresh replacement after an interrupted credit-exhaustion run; the partial run is excluded. No statistical significance or unseen-task generalization is claimed.

Earlier configurations scored 109/168 (64.9%) and 108/168 (64.3%); these are separate historical results and are not pooled with the current evaluation.

See the [December evaluation aggregate tables](https://github.com/aijim/tulga/blob/b124d3a513ff5360f923a7c616f6397293786ac4/docs/december_2026_evaluation_summary.md) for the reported token counts and outcome distribution. The linked extract is not the raw evaluator data.
