# Experimental results

## AppWorld test-normal (December 2026)

Model: GPT-5.6 Luna (`gpt-5.6-luna`), medium reasoning. Runtime source: `ba4929d449dada0746f6b8f6380b51d2217fd826`. Each configuration was evaluated twice on the same 168 tasks, with a 477-tool catalog, 60 Goal decisions, 60 environment cells, a 4,096-token output cap and a 1,800-second host deadline per case.

| Configuration | Run 1 | Run 2 | Successful attempts | Success rate |
| --- | ---: | ---: | ---: | ---: |
| Full Tulga | 116/168 | 114/168 | 230/336 | 68.5% |
| History-oriented context | 101/168 | 104/168 | 205/336 | 61.0% |
| Literal transfer | 114/168 | 105/168 | 219/336 | 65.2% |
| Hidden framework coverage | 115/168 | 109/168 | 224/336 | 66.7% |

Of 1,344 attempts, 1,341 received official scores. Two history-oriented attempts and one literal-transfer attempt reached the host deadline without an official score. Rates retain all attempts in the denominator; no synthetic evaluator scores were assigned.

## Ablations

- History-oriented context: chronological execution history replaces the constructed current-value presentation; reference access remains available. This is not a standard ReAct baseline.
- Literal transfer: model-selected WorkFrame references are rejected at admission; persistent information and Python-local variables remain available.
- Hidden framework coverage: framework coverage annotations are hidden from the model; metadata propagation and API-owned pagination information remain intact.

The history condition had 37 context-limit terminations versus zero for full Tulga. Literal transfer used 6.8% more input tokens and 22.6% more output tokens than full Tulga. The full-vs-hidden-coverage gap (1.8 percentage points) is smaller than the largest observed run-to-run variation (9 tasks out of 168, or 5.4 percentage points). This descriptive comparison does not establish a reliable coverage effect.

## Limitations

These are descriptive within-runtime comparisons, not comparisons against independent frameworks. Two repetitions, task-level variability, shared scenarios, prior use of the split during development, uncontrolled caching and execution order limit attribution. The second full run was a fresh replacement after an interrupted credit-exhaustion run; the partial run is excluded. No statistical significance or unseen-task generalization is claimed.

Earlier configurations scored 109/168 (64.9%) and 108/168 (64.3%); these are separate historical results and are not pooled with the current evaluation.

See the [December evaluation aggregate tables](https://github.com/aijim/tulga/blob/b124d3a513ff5360f923a7c616f6397293786ac4/docs/december_2026_evaluation_summary.md) for the reported token counts and outcome distribution. The linked extract is not the raw evaluator data.

## Python-native prototype comparison

The prototype at commit `9e11d0d` was evaluated once per AppWorld test-normal task using GPT-5.6 Luna at medium reasoning, with a 60-decision budget, 60 environment cells and a 4,096 output-token cap per decision. The 168 tasks were run in two disjoint campaigns. The first selected the 43 cases that had failed in at least one prior persistent-Python arm. The second ran the other 125. Each Python-native attempt used one top-level Goal, one cell capability and a persistent AppWorld session.

| Arm | Passed | Accuracy |
| --- | ---: | ---: |
| Standalone persistent Python | 140/168 | 83.3% |
| Python-native Goal prototype | 139/168 | 82.7% |
| Managed Tulga with persistent Python | 133/168 | 79.2% |

The prototype passed 17/43 in the historical failure cohort and 122/125 in the complement. It recovered three cases that both previous arms had failed. The runs use one attempt per arm per task and cannot distinguish architecture effects from run-to-run variability. The prototype authoring APIs, context construction, and execution handling have since changed. No AppWorld results are available for the refactored package.
