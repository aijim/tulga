# Changelog

## Unreleased

- Added an independent Python-native Goals prototype under `experiments/python_goals`,
  with invocation-local namespaces, nested calls, type validation and shared decision budgets.
- Updated the README and architecture guide to describe the native prototype and its
  execution boundary; the repository-root package remains the managed runtime.
- Documented reported AppWorld Python controls and native Goal results, with guidance
  and source-revision uncertainties explicitly identified.

### Managed runtime

- Invalid model proposals now produce bounded, recoverable grounding rejections
  instead of terminating Goals or becoming implicit final responses.
- JSON decisions require explicit structure; missing fields and multiple native
  calls reject the entire proposal before child execution.
- Capability argument and Plan admission checks run before spawning proposed work;
  unexpected runtime/provider errors remain visible to the host.
- AppWorld owns its JSON payload encoding and summary presentation. Generic string
  arguments are not decoded by name. Application task-solving guidance is supplied
  through existing host constraints rather than core prompts.
- Deeply nested malformed responses cannot bypass grounding through diagnostic
  recording failures; omitted diagnostics carry explicit fidelity limitations.

These changes alter admission and prompt semantics. Historical benchmark scores
are not measurements of this candidate; no paid evaluation was run for these changes.

## 0.2.0 — prepared for release

- One Program–WorkFrame–Controller execution architecture for Goals, Calls and Plans.
- Scoped immutable values, explicit input/output transfer, provenance and optional coverage.
- Hierarchical context construction, bounded presentation and actionable preparation feedback.
- Grounded references, capability validation and explicit completion requirements.
- Optional isolated pure-Python computation with binding-local copy-on-write,
  atomic region publication and managed child operations.
- Explicit failure evidence, declared recovery bindings and mutation retry checks.
- Corrected native admission, computation provenance, collection publication limits
  and coverage-source amplification.
- Consistent timezone-validation diagnostics on Python 3.10 and 3.12, including
  UTC timestamps ending in `Z`; timezone-bearing inputs remain rejected.
- Updated user guides, working offline examples and standalone regression tests.

Prepared from research repository revision
`70c97fd189fbc5550b25458932170942c30c75f5` on
`refactor/hybrid-python-stage-a`. Research data, evaluations, analysis, obsolete
tests and generated runtime/build files are excluded from this repository.

This is a research prototype. The optional sandbox requires verified Linux x86_64
facilities; external effects are not guaranteed exactly once. Historical benchmark
scores are measurements of their recorded configurations, not guarantees for this
release. See the README and component guides for supported behavior and limitations.
