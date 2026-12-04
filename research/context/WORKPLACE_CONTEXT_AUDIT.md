# Workplace prompt context audit

This offline audit reads all **93 actual saved W1 model-call prompts** from `results/workplace_five/`; it makes no model calls. `experiments/workplace_context_audit.py` writes per-invocation estimates to `results/workplace_context_audit/invocations.csv`, per-task totals to `summary.json`, and [prompt-growth plot](../../results/workplace_context_audit/prompt_growth.png). The renderer serialized a single JSON prompt; “instruction” below is a prompt field, not a separate system-message charge.

Token counts use local `o200k_base` tokenization of serialized values. Provider-reported total input was 1,854,914; tokenizing whole locally serialized prompts estimates 1,859,106. Field estimates are independently tokenized and are **not additive exact billed charges**: separators, context and token boundaries differ. Counts attributed to action types are based on binding provenance, not content inspection. Repetition is counted across successive prompts and is not automatically unnecessary.

| Prompt component | Estimated tokens across invocations |
|---|---:|
| Service-response binding values | 917,616 |
| Browser-result binding values | 326,801 |
| Local conversation and action history | 205,492 |
| Other active task context, including runtime events | 170,113 |
| Capability definitions | 130,851 |
| Binding metadata | 37,609 |
| Instructions | 23,157 |
| User interactions | 19,235 |
| Root goal | 11,652 |
| Policy | 5,022 |
| Extracted document text bindings | 4,211 |
| File-action results, archive index and task contract | 1,547 |

The largest measured contributor is **retained service results**. In the drink-survey run, a single root WebDAV listing was about 37,444 tokens in a binding and appeared in 13 prompts: roughly 487,000 repeated binding-value tokens. That run alone had about 568,536 estimated service-binding tokens and 210,111 browser-binding tokens. Its locally estimated prompt size rose from 2,102 to 77,100 tokens. In the spreadsheet-merge run, a binary XLSX was also returned through the text-oriented service request, producing a roughly 9,650-token binding that did not make the spreadsheet readable to the model.

Active task context contains about 162,561 tokens of repeated runtime event history, including suspension, resumption and binding-resolution events. Local history includes about 28,856 estimated tokens of tool-result content: 799 occurrences of successful-result binding-reference placeholders and 34 occurrences of other tool results, largely failures, counted across prompts. The adapter already replaces many successful raw outputs with binding references in local history; the dominant issue is therefore not simply identical full output in both history and bindings. Identical serialized values repeated within the same binding set account for an estimated 46,365 tokens across all invocations; this is a conservative exact-value check, not a measure of semantic redundancy.

| Task | First / last prompt estimate | Maximum visible bindings | Service / browser binding-value estimates |
|---|---:|---:|---:|
| Channel message | 2,128 / 2,779 | 13 | 2,550 / 50,201 |
| Drink survey | 2,102 / 77,100 | 21 | 568,536 / 210,111 |
| Meeting feedback | 2,344 / 23,212 | 18 | 113,189 / 441 |
| Equipment requests | 2,189 / 16,650 | 13 | 49,622 / 0 |
| Spreadsheet merge | 2,286 / 39,927 | 17 | 183,719 / 66,048 |

## Targeted proposal

Keep complete service responses, files, page snapshots and provenance in runtime storage. Present a bounded, explicitly labeled observation view: status, type, source, size, relevant schema and a small preview, plus operations to retrieve a specific raw observation, inspect fields, paginate collection members, and query or aggregate tables. Use deterministic limits and preserve authorization, user constraints, identifiers and exact raw values. A runtime-owned artifact reference should carry stable identity and provenance rather than a reconstructed summary. XLSX needs native sheet/column/row inspection; scanned or handwritten PDF content needs a visual or OCR capability, not just text extraction. Browser output should expose a bounded relevant view and allow refresh or targeted retrieval. None of these projections is implemented or evaluated by this audit.

Any future experiment must measure **total** model tokens and calls, official outcome, retrieval usage and context misses. A smaller projection can hide a required fact, so keep bounded raw retrieval and test that recovery. The same source result may matter in later steps; neither age nor size alone proves it is safe to omit.

## Offline artifact-view replay

`experiments/workplace_artifact_offline.py` re-rendered the same 93 saved prompts locally, without model calls, using the new 4,096-byte threshold, explicit partial previews, content-addressed reference metadata and the additional inspection/workbook/page tool schemas. Original whole-prompt local estimates total **1,859,106 tokens**; projected estimates total **1,007,561**, a gross reduction of 851,545 tokens (45.8%). These estimates hold the old trajectories fixed and exclude all retrieval calls, altered model decisions, context misses and new runtime costs. They are not end-to-end savings and cannot predict task accuracy. Per-invocation values are in `results/workplace_artifact_offline/invocations.csv`; per-task estimates are in `summary.json`.

The current implementation can externalize losslessly JSON-serializable large binding values into immutable SHA-256-addressed files, keep small values inline, and hydrate exact values for execution. W2 uses explicitly partial previews and can inspect visible bindings with bounded operations. `inspect_workbook` supports worksheet names and bounded cell ranges; `read_pdf_page` extracts one page's text. Neither interprets handwritten marks or images, and there is no claim that workbook/PDF capability alone solves a benchmark task. Artifact references currently depend on the configured local filesystem location surviving restart; snapshots are not self-contained and missing or corrupted files cause an error.

## Live W2 evaluation

The five-task W2 run used 1,074,172 input tokens and 98 model calls, including retrieval costs, compared with W1's 1,854,914 and 93 and W0's 774,596 and 88. W2's official task scores were 5/5, 0/5, 6/6, 1/4 and 3/3. W2 had additional workbook/PDF-page tools, so this is not a clean context-only ablation. See `WORKPLACE_W2_EVALUATION.md` for task-level outcomes, view adoption, integrity checks and limits.

## Retrieval failures and visual content

The W2 inspection review is in `ARTIFACT_RETRIEVAL_ANALYSIS.md`. Two over-limit requests and one missing search path were invalid, while the exposed action description omitted the relevant option constraints. Subsequent successful calls demonstrate recovery in those traces; they do not measure the rate of silent context misses. W2's PDF text extraction did not interpret handwritten material. The new separate visual-document backend retains the PDF and rendered images as artifacts and records model invocations; correctness on handwritten or visual-table tasks requires official evaluation, not a hash check.
