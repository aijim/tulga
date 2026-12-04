# W2 artifact-backed context evaluation

W2 uses the existing adaptive JSON planner and unified runtime, with losslessly JSON-serializable large bindings stored as content-addressed files and rendered as bounded partial views. Small values remain inline. Explicit `inspect_binding` operations retrieve scoped data; workbook and PDF-page inspection are additional native actions. Original observations remain stored, and executor value access hydrates exact artifacts. W2's source snapshot is `results/workplace_w2/frozen_source/` with manifest SHA-256 `3ea4612cff27661621d7e5e2c2784d432afc450f515a180587a17ed70a531b0d`. W0 and W1 remain frozen separately.

## Offline estimate

Re-rendering the 93 saved W1 prompts with W2's views and extra action schemas, without model calls, reduced locally estimated whole-prompt tokens from 1,859,106 to 1,007,561 (45.8% gross). This holds old decisions and calls fixed; it excludes inspection calls, new decisions, context misses and latency. The per-call calculation is in `results/workplace_artifact_offline/` and does not substitute for live usage.

## Five official workplace tasks

The same existing task images, GPT-6.2 Sol medium configuration, environment model, evaluator and 25-advance/180-second wait limits were used as in W0/W1. W2 adds inspection, workbook and PDF-page capabilities, so the result combines the context interface and new capabilities; it does not isolate a context-only causal effect. Model trajectories and NPC replies varied. This is a small, partly reused development set, one run per task, not a held-out or statistically conclusive comparison.

| Task | W0 official | W1 official | W2 official | W2 input tokens | W2 calls | W2 inspection attempts |
|---|---:|---:|---:|---:|---:|---:|
| Channel message | 5/5 | 5/5 | 5/5 | 179,871 | 18 | 0 |
| Drink-survey CSV | 0/5 | 0/5 | 0/5 | 284,815 | 25 | 9 |
| Meeting feedback | 6/6 | 6/6 | 6/6 | 263,565 | 20 | 0 |
| Equipment requests and total | 1/4 | 1/4 | 1/4 | 153,520 | 15 | 0 |
| Compare and merge spreadsheets | 1/3 | 1/3 | 3/3 | 192,401 | 20 | 4 |
| **Total** | **13/23** | **13/23** | **15/23** | **1,074,172** | **98** | **13** |

Full-credit tasks were 2/5, 2/5 and 3/5 for W0, W1 and W2. W2 used 42.1% fewer input tokens than W1, including all inspection and subsequent planner calls, but 38.7% more than W0. W0/W1/W2 respectively used 8,150 / 10,186 / 10,494 output tokens; mean input per model call was approximately 8,802 / 19,945 / 10,961. Reported reasoning tokens were 1,013 / 2,140 / 912. Agent execution elapsed time totaled 535.7 / 598.8 / 520.3 seconds, excluding setup and evaluator time. Estimated uncached agent-only cost at the previously assumed Sol rates was $1.631 / $3.812 / $2.253, excluding NPC/evaluator costs and caching. Different trajectories, conditional waits and small sample size limit causal interpretation.

The merged-spreadsheet W2 run invoked `inspect_workbook` five times and received 3/3 official points; W0 and W1 lacked that capability. This is evidence of capability use, not evidence that bounded context alone produced the improvement. The drink-survey run made nine binding-inspection attempts (eight successful, one failed), exhausted its step budget and scored 0/5; text extraction still cannot interpret handwritten marks. The merge run made four binding-inspection attempts, two failed and two succeeded. In each task, a failed inspection was followed by a successful inspection of the same binding; this demonstrates action-level retry, not that all semantically needed information was recovered. Context misses were not independently annotated and cannot be counted as zero.

Across the five W2 runs, prompts contained 749 full and 101 preview binding-view occurrences. Seven distinct artifact references occupied 169,169 bytes on disk. All seven referenced artifacts passed hash verification; reloading each task snapshot and comparing the retained result binding to the original captured structured tool result yielded **87/87 exact matches**, with no missing bindings in that check. These checks cover captured results and same-filesystem restoration, not semantic selection or external side effects. No composite skill use was recorded. Full prompts, outcomes, runtime snapshots, artifacts, inspection records and official scores are in `results/workplace_w2/`; `experiments/report_workplace_w2.py` generates the comparison and integrity checks. Raw traces may contain temporary benchmark credentials.

## Limits

Snapshots point to an absolute local artifact directory and are not self-contained; moving or deleting it breaks restoration. Large values that cannot be round-tripped losslessly as JSON remain inline. Captured raw observations and pending-action records can still duplicate data in storage, though the W2 default prompt bounds large binding values. `inspect_binding` is scoped and bounded, but does not provide arbitrary code execution or advanced semantic retrieval. PDF-page access returns extracted text, not rendered image understanding; handwritten-document interpretation remains unsupported. The action executor can resolve artifact-backed bindings through existing runtime references, but the native workplace tool argument schema still does not automatically substitute binding references for all model-generated literals. Context-miss accuracy, recovery completeness and long-term storage durability remain unverified.

After the frozen W2 run, the working inspection code received a small Unicode search-offset fix: it now reports offsets in the original string rather than the case-folded string. The frozen W2 scores above predate that fix; no new benchmark run is claimed for it.

A second post-evaluation correction makes the working service/PDF tools explicitly report when a response body or extracted text exceeds their output cap, and indicates that PDF visual content has not been interpreted. The frozen W2 run predates this correction: its older service/PDF tool could truncate at 100,000 characters without that tool-level completeness flag. The W2 binding previews themselves were labeled partial, but that label does not recover bytes already truncated by an upstream tool. No benchmark has been rerun with the correction.

The working service/PDF adapter subsequently replaced silent truncation with complete text responses up to an explicit one-million-character limit; larger results fail explicitly and direct the caller to file download or page-level access. `download_file` itself rejects files over its explicit ten-megabyte bound. These post-evaluation changes preserve complete returned text within the bound but were not part of the frozen W2 run.

The working `service_request` adapter also now rejects known binary responses explicitly and directs the caller to `download_file`, which preserves bytes instead of decoding them as text. A local HTTP/container smoke check confirmed rejection and a 16-byte file download. This correction also postdates the frozen W2 evaluation.

The stored artifact preserves the captured structured tool result exactly. It is not a packet-level HTTP archive: text responses are decoded, and the adapter now rejects decoding errors and known binary payloads; callers needing original file bytes must use `download_file`. These current-adapter checks were added after the W2 run.
