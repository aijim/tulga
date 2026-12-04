# Candidate grounding and history pilot

The candidate grounding pilot uses ten saved retail decision points from five tasks. The recorded successful action is a retrospective reference, not a uniquely correct answer. All cases, including the two parallel-action cases, still need independent human review. No candidate is constructed from a recorded future argument: candidates come from prior observed tool outputs and native parameter types, with identifier-shaped parameters restricted to fields whose final path component contains `id`. Consequently array elements with numeric final paths can be omitted. Literal fallback remains available.

| Condition | Equivalent to recorded | Locally accepted | Candidate selections | Mean prompt tokens | Mean wall seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| G1 literal | 10/10 | 10/10 | — | 4,763 | 1.83 |
| G2 free reference | 10/10 | 10/10 | — | 4,782 | 1.86 |
| G3 candidate IDs | 10/10 | 10/10 | 0 | 8,729 | 2.00 |
| G4 IDs + source name | 9/10 | 9/10 | 0 | 9,836 | 2.15 |

G4's remaining response was malformed JSON. No invalid candidate IDs occurred because none were selected. The candidate set contained the recorded value for 25 of 28 scalar argument elements, including values that might be user-supplied and legitimately require no candidate; this is a recorded-value coverage proxy, not independently adjudicated candidate recall. Candidate lists averaged 100.6 entries across parameters per decision. Candidate selection accuracy and resolved candidate correctness have no denominator. No locally accepted proposal differed from the recorded action under the comparison rule, so incorrect-but-executable semantic actions cannot be assessed from this sample. G3/G4 still show full visible bindings and candidate values, and allow literal fallback; the results show the model bypassed this specific interface, not that candidate selection cannot work. G4 adds the binding's automatically generated source name, not independently authored or verified semantic descriptions. No metadata effect can be inferred when IDs were not selected.

The local replay validates schema and reports tool acceptance, which does not establish user intent or policy correctness. Each raw record includes prompts, output, usage, candidate counts, recorded-value coverage, and replay results in `results/candidate_grounding/`. Source values are not a substitute for review of ambiguous candidates. Model: `openai/gpt-4.1-mini`, temperature zero, pinned τ² retail environment. The decision comparisons are diagnostics and are not official task-success scores.

The separate H1–H3 pilot uses one planner, native schema validation, automatic exact capture of each successful structured tool output, and a shared simulation budget. H1 exposes full history, H2 adds captured bindings to full history, and H3 retains all user messages and the six latest interactions alongside captured bindings. Raw observations are removed from provenance in prompts; values remain visible. All user messages are preserved, but earlier assistant confirmations or other unstructured observations can still be lost in H3. H4 remains deferred until the first three conditions are validated. See `results/history_bindings/` for completed records and `EXPRESSION_INTERFACE.md` for the refund failure analysis and new grammar.

## H1–H3 official retail pilot

Five tasks per condition used `openai/gpt-4.1-mini` for the planner and simulated user, temperature 0 and seed 42, with a 30-step limit. These are official evaluator outcomes, distinct from the decision-level metrics above. One run per task/condition is too small to establish a general improvement; user and planner trajectories diverged between conditions despite matching settings.

| Condition | Official success | Database match | Mean agent input tokens | Mean agent output tokens | Mean planner calls | Mean simulator seconds | Exact captured outputs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H1 full history | 1/5 | 2/5 | 93,147 | 1,095 | 13.2 | 43.7 | 33/33 |
| H2 full history + bindings | 1/5 | 1/5 | 119,376 | 1,062 | 13.4 | 42.9 | 34/34 |
| H3 recent history + bindings | 2/5 | 2/5 | 101,296 | 994 | 13.0 | 43.4 | 33/33 |

For H1, H2, H3 respectively, the per-task natural-language reward components were `[1, 1, null, 0, null]`, `[1, 1, null, null, null]`, and `[1, 1, null, null, 0]`; `null` means no reported component, not a passing score. The evaluator's task-level reward and DB results, assertions, termination reason, full trajectories, prompts and usage are retained in each run. All 755 occurrences in identifier-named fields across exactly captured outputs were preserved; occurrences are not independent identifiers, and exact capture does not establish that a planner selected the right identifier for an action. Context misses and ambiguous actions need independent review and have not been scored.

H3's mean input use exceeded H1's by about 8.7% in this pilot. This is measured across whole diverging simulations, not a matched-prefix serialization comparison; it does not establish that history replacement is intrinsically more expensive. H2 duplicated binding values alongside history; H3 retained all user messages and every binding, so its state can continue to grow. The different outcomes are not evidence of a causal advantage without more tasks and controlled repeated trajectories. H4 is not implemented: validating which history and unstructured observations are safe to remove remains unresolved, and the requested H1–H3-first gate therefore has not been met.
