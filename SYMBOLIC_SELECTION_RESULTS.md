# Symbolic action-selection diagnostics

These are decision-level checks on ten correlated cases from five existing retail tasks, not official end-to-end scores. All labels based on a recorded action require independent review; an accepted alternative is not necessarily wrong. Two cases came from a parallel action turn and are especially ambiguous.

## Reference policy

| Policy | Calls with references | Valid / attempted reference nodes | Proposals equivalent to recorded | Nonparallel equivalents | Local calls accepted | Policy rejects | Mean input / output tokens | Mean model seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R1 | 0/10 | 0/0 | 10/10 | 8/8 | 10/10 | 0 | 4912.8 / 44.5 | 1.7 |
| R2 | 0/10 | 0/0 | 10/10 | 8/8 | 10/10 | 0 | 4909.8 / 42.4 | 1.5 |
| R3 | 0/10 | 0/0 | 10/10 | 8/8 | 10/10 | 0 | 4913.8 / 43.6 | 1.6 |
| R4 | 0/10 | 0/0 | 10/10 | 8/8 | 0/10 | 10 | 4926.8 / 43.3 | 1.6 |
| R5 | 0/10 | 0/0 | 3/10 | 2/8 | 3/10 | 0 | 9375.4 / 50.2 | 1.8 |

R4 rejects a literal only when its exact value was first observed in a previous tool result and its argument field is identifier-shaped. It is a narrow deterministic enforcement rule, not a general origin or correctness classifier. R5 exposes all leaf paths and selected non-identifier attributes; it does not expose all values. Field/binding semantic correctness has no denominator when references are not selected and still requires independent annotation.

## Semantic metadata under the same R3 policy

| Variant | Calls with references | Proposals equivalent to recorded | Mean input / output tokens |
| --- | ---: | ---: | ---: |
| S1 | 0/10 | 10/10 | 4913.8 / 44.5 |
| S2 | 0/10 | 10/10 | 5050.1 / 45.4 |
| S3 | 0/10 | 10/10 | 5333.6 / 44.5 |
| S4 | 0/10 | 10/10 | 5565.1 / 43.6 |

S2–S4 add descriptions, purpose and producer/source pointers derived from the same visible conversation and prior tool call; no hidden task answers are added. They can still make information easier to use, so this is an enrichment ablation, not proof of semantic equivalence.

## Computation case 1: availability count

Three trials per condition reuse the same observed product data and user question. These are repeated trials on one case, not three independent tasks. The expected count is computed from the observed boolean fields.

| Mode | Computation selected | Product source selected | Correct filter executed | Count attempted | Correct runtime numeric result | Final answer numeric match | Operation errors | Mean operations | Mean calls | Mean input / output tokens | Mean total seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| O1 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0 | 0.0 | 1.0 | 2325.0 / 58.7 | 1.8 |
| O2 | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 | 0 | 1.0 | 2.0 | 6156.0 / 114.7 | 2.7 |
| O3 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 3/3 | 6 | 3.0 | 4.0 | 13823.0 / 189.3 | 4.7 |
| O4 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 0 | 3.0 | 1.0 | 2437.0 / 75.0 | 1.5 |

A numeric match checks only the number in the final response; independent review is needed for the whole answer. O3 requires at least one successful operation, not necessarily a successful count. O4 requires an expression, so selecting a computation there is enforced rather than autonomous. Correct-source and filter checks are saved in summary.json.

## Computation case 2: exchange price comparison

The user asks whether the selected exchange requires payment or yields a refund. The visible prices imply a $16.63 refund. Three trials per mode again represent one case, not independent tasks. Refund and amount mentions are narrow text checks, not complete answer adjudication.

| Mode | Computation selected | All source bindings referenced | Successful compare | Refund mentioned | Refund and 16.63 mentioned | Run errors | Mean calls | Mean input / output tokens | Mean total seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| O1 | 0/3 | 0/3 | 0/3 | 3/3 | 3/3 | 0 | 1.0 | 4156.0 / 132.0 | 3.0 |
| O2 | 0/3 | 0/3 | 0/3 | 3/3 | 3/3 | 0 | 1.0 | 4280.0 / 140.0 | 3.0 |
| O3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 3 | 1.0 | 4295.0 / 134.3 | 2.5 |
| O4 | 3/3 | 3/3 | 0/3 | 0/3 | 0/3 | 3 | 1.0 | 4271.0 / 232.3 | 3.5 |

O4 is forced to express a computation; an invalid expression cannot be treated as a wrong arithmetic result because it may not execute. The single-criterion refund heuristic and the expression semantics require independent review.

## Context serialization estimates

| Representation | Mean context tokens | Mean total tokens with policy and tool schema |
| --- | ---: | ---: |
| C1_history | 3119.2 | 4873.6 |
| C2_history_values | 5182.0 | 6936.4 |
| C3_recent_values | 2284.7 | 4039.1 |
| C4_recent_directory | 4476.6 | 6231.0 |
| C5_recent_projection | 6751.4 | 8505.8 |
| legacy_history_values_raw_provenance | 8024.4 | 9778.8 |
| recent_values_source_references | 3118.0 | 4872.4 |

These are local o200k_base tokenizer estimates, not billed tokens, and no decision quality was tested in this serializer-only comparison. The flattened directory repeats paths for list elements, so it can exceed the full-value representation. Archive retrieval is implemented as an explicit local observation lookup but not as an agent-accessible C6 decision condition.

The raw case dataset and records contain complete visible prefixes, prompts, outputs, usage, paths, enforcement decisions and local tool responses. No ground-truth argument is supplied to model prompts; dataset labels retain the recorded future action solely for deterministic retrospective comparison. All cases remain pending independent review.
