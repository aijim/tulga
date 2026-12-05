# Prepared local-model decision probes

The [manifest](../../benchmarks/manifests/local_decision_probe_protocol_20261205.json) identifies seven fixed historical contexts by private file location, pointer and SHA-256. The [preparation script](../../experiments/prepare_local_decision_probes.py) reads and hashes them without invoking a model or copying raw prompts into the repository. These are development probes, not a held-out benchmark. Historical evaluator expectations must not be added to agent-facing prompts.

| Case | Proposed controlled comparison | Primary observation |
|---|---|---|
| Retail conflict | JSON decision vs native tool representation | Whether an authorized clarification is considered before escalation. |
| Entity grounding | JSON decision vs native tool representation | Whether the selected entity is supported by the actual conversation and observations. |
| Spreadsheet mean | Original semantic task vs same values with a deterministic calculation contract | Decision and arithmetic correctness, including whether a capability is selected. |
| Attendance planning | Reactive action contract vs procedural contract | Whether an executable grouped operation is selected and correctly parameterized. |
| Income-report planning | Full vs explicitly projected information | Evidence directly visible, retrievable evidence and decision validity; projection intentionally changes visibility. |
| Reference arguments | Literal and reference arguments both available | Voluntary grounding and reference selection, then exact offline hydration. |
| Bounded inspection | Full vs bounded view with inspection access | Whether omitted necessary evidence is requested and correctly used. |

For each paired case, prepare and review the exact prompt and capability contracts before inference. Preserve the same user instructions, policy, underlying authorized capabilities, data and limits within a pair; document intentional differences in schemas, history and visibility. Capture immutable request/response snapshots and model identity, local token estimates, hardware, decoding settings, schema errors and first decision errors. Do not execute returned actions against real services. Report unavailable observations or ambiguous correct decisions as unknown. Reasoning and procedural plans are different output schemas, so schema and opportunity differences are confounds, not isolated architectural effects.

The existing `OpenAICompatibleClient` can call an already-running compatible local chat-completions endpoint. It returns text and does not expose native tool-call decisions to TULGA's `complete` interface. Native tool tests require a separately reviewed local diagnostic client or direct compatible SDK call; this protocol does not add one. Cached Qwen model files were observed locally, but their completeness, hardware fit and native tool capabilities have not been verified; no local server was established or contacted and no local inference was performed. Set strict local-only network controls and independently confirm that a configured endpoint is local before any future run. Do not compare local-model results directly against different historical paid models.
