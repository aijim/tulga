# Lossless context deduplication: offline results

Condition B is implemented **only at the τ² experimental context boundary**. It uses the existing full-history reactive agent, action registry, scoped binding store, artifact store, inspection interface and reference resolver. It does not change task lifetimes, cache external reads or add bounded views. No paid-model evaluation was run. The full-history and compact task-0 trajectories, scores and previous manifests remain intact.

## What B changes

[lossless_context_dedup.py](../experiments/lossless_context_dedup.py) examines the already constructed A prompt and produces a copy. It replaces a duplicate payload in local action history when the identical complete result view exists as a visible, currently authorized, resolved and valid binding. It can also replace an external-observation payload when its execution ID uniquely matches the visible binding's provenance and its original JSON text can be reproduced **byte-for-byte** from that binding. Distinct event records, timestamps, status, action arguments, errors, binding metadata and provenance are retained. Failed results, partial views, unknown/ambiguous provenance, inaccessible scopes, stale versions, non-identical encodings and replacements that do not save bytes are left as they are.

The replacement is an explicit prompt-local `$context_payload_ref` with binding ID, version and encoding. It indicates where the complete value is visible; it is **not** a new executable action argument or a replacement for the existing runtime `$ref` syntax. Binding values stay fully visible according to A's ordinary rendering. If an input already contains that marker, deduplication fails closed and leaves the prompt unchanged. The adapter restores every proposed replacement and checks that the serialized prompt matches the original exactly before use; if restoration or authorization fails, it sends the original context. Raw runtime state is never edited.

This proves deterministic recoverability under the tested conditions, not that a model will interpret the changed ordering or reference notation identically. It also does not prove all other forms of duplication are removed. The binding version in the reference is checked against the current store; capability contracts, user text, task constraints and history structure remain unchanged. The optional scoped references exposed to the model and runtime argument hydration are the same in A and B. See [tau2_lossless_ab.py](../experiments/tau2_lossless_ab.py) and [controlled driver](../experiments/controlled_tau2_smoke.py).

## Offline replay

The [per-call replay CSV](LOSSLESS_CONTEXT_REPLAY.csv) records every prompt, token estimate, byte count and number/type of removed payloads. `experiments.replay_lossless_context` reconstructs each input prompt from the saved immutable, sanitized `actual_prompt` and uses the frozen snapshot's binding IDs, original scope, values and provenance as historical visibility evidence. A final snapshot has archived many old bindings; it is not treated as proof those bindings are currently accessible to another root. Each transformed prompt was reversed and its serialized JSON compared exactly with its original. All 36 checks passed. `o200k_base` counts are local estimates, not provider-billed component usage, and no model decision was replayed.

| Saved trajectory | Calls | Local tokens before → after | Reduction | UTF-8 bytes before → after | Payload copies removed |
|---|---:|---:|---:|---:|---:|
| Full history, task 0 | 11 | 97,789 → 95,961 | 1,828 (1.87%) | 374,212 → 368,006 | 4 event-payload occurrences |
| Earlier aggressive compact, task 0 | 25 | 247,603 → 226,709 | 20,894 (8.44%) | 930,917 → 869,806 | 36 action-result occurrences |

The full-history replay is the relevant A/B estimate. Its four replacements occurred in calls 4, 7, 8 and 11, saving respectively 477, 421, 421 and 509 estimated tokens; the other seven prompts saved nothing. All four are exact, provenance-matched event payload copies; one event was present in two prompts, so these are not four independent observations. The compact replay shows that the same *deduplicator* could remove inspection-result duplication from those already compact prompts; it does **not** restore information that aggressive compact projection had previously hidden, and is not condition B's A/B result. The existing 0 versus 1 official score remains unchanged.

The source logs report 97,855 provider input tokens for full history and 247,753 for compact; differences from replay estimates come from provider framing and local tokenization of sanitized snapshots. Repeated action schemas and policy dominate baseline prompt size and are intentionally unchanged. A 1.87% gross fixed-trajectory estimate is not a forecast of live savings, semantic equivalence, fewer calls or improved task success.

Reproduce locally, with the ignored frozen archive present:

```bash
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.replay_lossless_context \
  --source results/controlled_tau2_smoke_20261205_revised \
  --output /tmp/tulga-lossless-replay.csv
```

The script refuses to overwrite an existing output. Raw requests, full event contents and operational snapshots remain ignored and are not published in the CSV.

## Scope and future policy, separate from B

As shown in the [inspection timeline](COMPACT_CONTEXT_FAILURE_DIAGNOSIS.md), the τ² adapter creates a new root for each user message. Completed roots archive non-output local bindings; the next root cannot retrieve those archived values through its ordinary `ScopedStore`. In the observed compact run, one order and two products were read again across roots, yielding identical saved results. That does not establish those mutable external reads were unnecessary.

A possible later condition C would maintain a session-level authorized task scope across related user observations, retaining historical versions and explicit fresh-observation operations. It must distinguish new user evidence from a new task, prevent cross-customer access, preserve change/freshness requirements and allow cancellation or goal replacement. This is a proposal, not part of B and not implemented or evaluated here. A later condition D could show small scalars and manageable structured values directly while using bounded views for explicitly large data. References can remain available in both presentations. A size threshold and value-sufficiency tests must be preregistered; this is not an intelligent relevance selector.

## Verification and proposed live experiment

Deterministic checks cover byte-for-byte restoration, distinct event retention, unauthorized scope rejection, binding versions, ambiguous/partial and error preservation, unchanged action contracts, exact reference hydration and the experimental budget-stop path. The live agent's reference availability is unchanged, but the reference notation's influence on model behavior and any effect on task accuracy remain untested.

The [executable-source manifest](../benchmarks/manifests/lossless_context_ab_executable_20261205.json) defines a small two-task, two-condition run using the same model, tools, controller, simulator settings and limits. It identifies the current source by hashes and specifies sequential runs and stopping rules. It is a **prepared experiment, not a completed result** and no paid run was initiated. The historical full-history task-0 agent plus simulator cost estimate was $0.241; B has no observed live cost, and simulator trajectories can differ. A planning range of $1–$4 for four runs is illustrative rather than a provider quote or guarantee. Record agent and simulator input/output/reasoning/cache usage and reconcile actual billing. Compare official score, termination, independently observed effects and semantic grounding before interpreting tokens as efficiency.

The final deterministic regression suite ran **303 tests**, with one opt-in paid-model test skipped. Source hashes were frozen after verification; the existing source tree is uncommitted, so the manifest hashes—not Git HEAD alone—identify the executable candidate.

The subsequently requested [two-task live A/B smoke](LOSSLESS_CONTEXT_AB_SMOKE.md) completed after this offline study. All four runs received official reward 1.0; recorded agent input decreased by 4,956 tokens across the two B runs, with the same number of calls. This single-run development comparison is not a general or causal efficiency claim.
