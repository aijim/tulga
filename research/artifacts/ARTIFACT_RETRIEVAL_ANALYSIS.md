# W2 artifact inspection and context-sufficiency review

This is a retrospective review of the frozen five W2 traces in `results/workplace_w2`. It concerns observed decisions, not an experimental estimate of detection recall. The 13 inspection calls comprise ten successful calls and the three failures below. A success means the requested inspection executed, not that it contained everything needed for the task.

| Task | Decision | Result | Diagnosis |
|---|---|---|---|
| Drink survey | `field` on `body`, limit 4500 | rejected | The actual maximum was 4000; the model chose an invalid limit, but the exposed contract did not state the limit. |
| Spreadsheet merge | `search` with query but no path | rejected | The binding was an object, not a string; selecting `body` was necessary. The action description did not explain this requirement. |
| Spreadsheet merge | `field` on `body`, limit 15000 | rejected | The same undisclosed 4000-character maximum. |

All three targeted relevant service observations. The subsequent calls used the relevant `body` path and succeeded; this does not establish that the returned content was sufficient for every subsequent decision. There is no evidence in these three failures of wrong binding selection, a valid request being rejected, or data corruption. They are invalid requests against an underspecified interface, not unambiguously model-only errors.

## All inspection attempts

Call numbers identify model invocations within each frozen task trace. Binding IDs and full arguments remain in those traces.

| Task | Calls | Operation and target | Outcome |
|---|---:|---|---|
| Drink survey | 7–8 | Browser `accessibility`, initial and offset slice | Both returned |
| Drink survey | 9 | Browser `text` | Returned |
| Drink survey | 11 | Service `body`, limit 4500 | Rejected: invalid slice |
| Drink survey | 12 | Search service `body` for filename | Returned |
| Drink survey | 15 | Search later service `body` for filename | Returned |
| Drink survey | 19 | Search service `body` for survey | Returned |
| Drink survey | 21 | Search service `body` for PDF subtype | Returned |
| Drink survey | 23 | Service `body`, offset slice | Returned |
| Spreadsheet merge | 3 | Service `body`, initial slice | Returned |
| Spreadsheet merge | 4 | Search object without path | Rejected: text and query required |
| Spreadsheet merge | 5 | Service `body`, limit 15000 | Rejected: invalid slice |
| Spreadsheet merge | 6 | Search service `body` | Returned |

These grouped entries cover all 13 decisions. A returned search may return zero matches; execution success alone is not evidence that the requested information was found.

## Consequential bounded-view decisions

* **Drink survey:** the agent inspected the listing and opened the PDF, but PDF text extraction could not interpret handwriting; after further searches, its last action wrote a CSV with drink names and blank quantities; the run then exhausted its budget and scored 0/5. The searches indicate continued information acquisition, but do not prove the model explicitly understood that visual information was missing. The artifact was present; a visual interpretation capability was missing. The failed slice is not shown to be the cause of the incorrect spreadsheet.
* **Spreadsheet merge:** missing content was recognized and additional inspections were attempted. Two requests failed, later searches and workbook inspections succeeded, and the official evaluator awarded 3/3. This supports recovery on this trajectory, not universal sufficiency.
* **Channel message and meeting feedback:** both passed the official evaluator; that establishes the final checkpoints, not that each intermediate view was sufficient in isolation.
* **Equipment requests:** the official evaluator awarded 1/4. The agent contacted four people, read the catalog, wrote an itemized $3,252 estimate and declared completion without semantic assessment. A projection-induced omission is not established by artifact integrity or the score alone; the score does not identify which individual items or prices were wrong.

There is no independent per-decision ground truth for omitted information in these records. Therefore silent context misses, their recognition rate, and counterfactual recovery rates remain unknown. Artifact hashes establish byte integrity, not semantic sufficiency. Raw prompts, actions and results remain in the frozen traces.

## Waiting and scheduling

The existing workplace timeout is opt-in (`wait_timeout_seconds`); when configured, it emits a timer, resumes the waiting action with a bounded fallback instruction, retains late observations, and persists the budget. Existing timeout, restore and reply-race tests pass. The frozen W0+/W2+ scripts retain the prior benchmark waiting settings rather than silently changing that policy. The planner must still choose the fallback; the runtime does not inventory or rank alternative sources.

The general event scheduler has a regression test where one sibling waits, another executes an action and completes, and waiting does not cause extra model calls. The workplace adapter currently advances one active interaction at a time; this test is not evidence that parallel workplace siblings are scheduled independently. Supporting that behavior in the workplace path remains outstanding.

The working inspection capability description now states the slice bounds, nested path convention and search-text requirement. This is an interface clarification, not evidence that future decisions will be correct. The W0+/W2+ comparison was frozen before this description change, and uses the earlier W2 inspection description.

## Initial W0+ visual-document result

In the capability-matched drink-survey run, the conventional agent rendered one page and called the vision model once. The model reported uncertainty over two tally groups. The agent wrote specific quantities including those uncertain counts; the official evaluator returned 1/5. This is an observed end-to-end failure despite successful use of visual inspection. The official score alone does not establish which individual tally or output requirement caused each failed checkpoint. The full prompt, page reference and model response are preserved under `results/workplace_plus/W0plus/admin-make-spreadsheet/`.

An additional offline index, `results/workplace_plus/w2_context_decision_index.csv`, identifies 48 invocations that contained at least one partial or identity-only binding view. It is an audit aid, not a claim that all 48 had a context miss or that the remaining calls were necessarily sufficient. The index does not alter the frozen W2 traces.

The paired W2+ survey run invoked binding inspection six times, rendered a PDF page and made two vision calls before writing its CSV. The official result was also 1/5. As with W0+, vision calls and intact image artifacts establish access and use, not correct transcription or task satisfaction. The two runs' complete images and inference records are retained separately.

## W2+ follow-up

In the frozen W2+ comparison, 10 inspection actions were attempted and seven succeeded. The three failures repeat the W2 contract problem: two `search` requests omitted the path to the text field, and one `field` request specified a 5,000-character limit rather than the 4,000 maximum. The frozen W2+ capability description predates the working-tree clarification, so this comparison does not evaluate whether that clarification prevents the failures.
