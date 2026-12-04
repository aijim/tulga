# Repository inventory and cleanup plan

This inventory records tracked and non-ignored untracked files before cleanup. Results, credentials, environments and other ignored files are described by category, not listed or published. Classification is based on paths and followed by source review; historical code remains in place where moving it would break reproducibility.

## Cleanup plan

1. Preserve uncommitted targeted-validation work separately after a credential scan; retain incomplete and failed runs under ignored results/.
2. Keep README at the root. Move existing unique reports into topic-based research directories and version/security material into docs; update relative Markdown links and check benchmark script path dependencies.
3. Write current, source-backed guides under docs and a research summary, retaining detailed legacy guides when they contain useful information.
4. Do not remove source, frozen results, the local virtual environment, or any user data. Remove only regenerable ignored package-build outputs if verified; do not delete caches merely because they are ignored.
5. Verify deterministic tests, a wheel and installation outside the repository, documented examples and local Markdown links. Commit cleanup only after verification.

## Ignored/generated categories

- `.venv/`: local dependency environment; retained.
- `results/`: raw experiment traces, snapshots, benchmark outputs and frozen source copies; retained and not published.
- `build/`, `dist/`, `*.egg-info/`: generated packaging outputs; candidate for removal after checking that they are untracked and reproducible.
- `__pycache__/`, `*.pyc`, `.pytest_cache/`: generated caches; retained unless specifically justified.
- `.env*`, `*.snapshot.json`: possible secrets and operational snapshots; kept outside Git.

## File inventory

### Benchmark adapters and experimental integrations (23 files)

- `adapters/appworld/__init__.py`
- `adapters/appworld/backend.py`
- `adapters/appworld/directory.py`
- `adapters/appworld/persistent_directory.py`
- `adapters/appworld/semantic_directory.py`
- `adapters/tau2/__init__.py`
- `adapters/tau2/adaptive_agent.py`
- `adapters/tau2/agents.py`
- `adapters/tau2/context_agent.py`
- `adapters/tau2/execution_agent.py`
- `adapters/tau2/forced_views.py`
- `adapters/tau2/hierarchical_agent.py`
- `adapters/tau2/hybrid_agent.py`
- `adapters/tau2/inspectable_reactive.py`
- `adapters/tau2/python_agent.py`
- `adapters/tau2/python_context_agent.py`
- `adapters/tau2/reference_reactive.py`
- `adapters/tau2/required_reactive.py (untracked)`
- `adapters/tau2/skill_agent.py`
- `adapters/tau2/v01_reactive.py`
- `adapters/toolsandbox/__init__.py`
- `adapters/toolsandbox/reference_role.py (untracked)`
- `adapters/toolsandbox/role.py`

### Benchmark implementations, configurations and frozen manifests (45 files)

- `benchmark/binding_selection.py`
- `benchmark/context_sufficiency.py`
- `benchmark/distraction.py`
- `benchmark/evaluator.py`
- `benchmark/scenario_generator.py`
- `benchmarks/manifests/appworld_action_representation_v01.json`
- `benchmarks/manifests/appworld_full_catalog_baseline_v01.json`
- `benchmarks/manifests/appworld_full_catalog_twenty_v01.json`
- `benchmarks/manifests/autonomous_baseline.json`
- `benchmarks/manifests/autonomous_binding_tau2_v01.json`
- `benchmarks/manifests/autonomous_inspection_synthetic_v01.json`
- `benchmarks/manifests/autonomous_inspection_tau2_v01.json`
- `benchmarks/manifests/autonomous_transfer_v01.json`
- `benchmarks/manifests/context_lifecycle_extended_v01.json`
- `benchmarks/manifests/context_lifecycle_probe_v01.json`
- `benchmarks/manifests/cross_appworld_b1_v01.json`
- `benchmarks/manifests/cross_appworld_context_v01.json`
- `benchmarks/manifests/cross_appworld_rate_retest_v01.json`
- `benchmarks/manifests/cross_appworld_smoke_v01.json`
- `benchmarks/manifests/cross_benchmark_v01.json`
- `benchmarks/manifests/cross_discovery_budget_v01.json`
- `benchmarks/manifests/cross_second_task_v01.json`
- `benchmarks/manifests/cross_semantic_discovery_v01.json`
- `benchmarks/manifests/cross_tau2_adapter_retest_v01.json`
- `benchmarks/manifests/cross_tau2_domains_v01.json`
- `benchmarks/manifests/cross_tau2_forced_views_v01.json`
- `benchmarks/manifests/cross_tau2_inspection_v01.json`
- `benchmarks/manifests/cross_toolsandbox_b0_alternate_v01.json`
- `benchmarks/manifests/cross_toolsandbox_b0_retest_v01.json`
- `benchmarks/manifests/cross_toolsandbox_responses_v01.json`
- `benchmarks/manifests/cross_toolsandbox_smoke_v01.json`
- `benchmarks/manifests/heldout_workplace.json`
- `benchmarks/manifests/rocketchat_reference_transfer_v01.json (untracked)`
- `benchmarks/manifests/task_correctness_suite.json`
- `benchmarks/manifests/tau2_targeted_reference_v01.json (untracked)`
- `benchmarks/manifests/toolsandbox_reference_policy_v01.json (untracked)`
- `configs/.gitkeep`
- `configs/a3.json`
- `configs/skill_models.json`
- `configs/tau2_pilot.json`
- `configs/workplace/conditional_contract.json`
- `configs/workplace/drinks_contract.json`
- `configs/workplace/hello_contract.json`
- `configs/workplace/meeting_contract.json`
- `configs/workplace/requests_contract.json`

### Current and component documentation (13 files)

- `docs/README.md`
- `docs/actions-and-skills.md`
- `docs/architecture.md`
- `docs/context-management.md`
- `docs/events.md`
- `docs/inspection-and-tracing.md`
- `docs/integrations-and-evaluation.md`
- `docs/persistence-and-operations.md`
- `docs/planning-and-models.md`
- `docs/public-api.md`
- `docs/shared-information.md`
- `docs/state-management.md`
- `docs/workflow-control.md`

### Current documentation (1 files)

- `README.md`

### Examples and configured workflows (5 files)

- `examples/project_app.py`
- `examples/project_reporting.py`
- `workflows/demo_feedback.py`
- `workflows/meeting_feedback.py`
- `workflows/neural_meeting.py`

### External adapters (1 files)

- `adapters/__init__.py`

### External adapters (workplace and supporting prototypes) (16 files)

- `adapters/workplace/__init__.py`
- `adapters/workplace/agent.py`
- `adapters/workplace/artifact_agent.py`
- `adapters/workplace/broker.py`
- `adapters/workplace/browser_backend.py`
- `adapters/workplace/decision_client.py`
- `adapters/workplace/docker_backend.py`
- `adapters/workplace/event_agent.py`
- `adapters/workplace/inspection.py`
- `adapters/workplace/pdf_edit.py`
- `adapters/workplace/replies.py`
- `adapters/workplace/state_context.py`
- `adapters/workplace/table_processing.py`
- `adapters/workplace/verification.py`
- `adapters/workplace/visual_documents.py`
- `adapters/workplace/workbook_edit.py`

### Historical experiments, diagnostics and supporting implementations (185 files)

- `actions/action_schema.py`
- `actions/information_query.py`
- `actions/messaging.py`
- `actions/reporting.py`
- `context/belief_retriever.py`
- `context/context_manager.py`
- `context/history_retriever.py`
- `context/prompt_renderer.py`
- `context/semantic_selector.py`
- `context/structural_selector.py`
- `datasets/state_sufficiency/REVIEW.md`
- `datasets/state_sufficiency/cases.jsonl`
- `datasets/symbolic_selection/README.md`
- `datasets/symbolic_selection/computation_case.json`
- `datasets/symbolic_selection/reference_cases.jsonl`
- `datasets/symbolic_selection/refund_case.json`
- `diagnostics/__init__.py`
- `diagnostics/python_interface/experiment.py`
- `diagnostics/python_interface/offline_replay.py`
- `diagnostics/symbolic/__init__.py`
- `diagnostics/symbolic/candidate_grounding.py`
- `diagnostics/symbolic/computation_experiment.py`
- `diagnostics/symbolic/context_study.py`
- `diagnostics/symbolic/dataset.py`
- `diagnostics/symbolic/expression_probe.py`
- `diagnostics/symbolic/history_report.py`
- `diagnostics/symbolic/pin.py`
- `diagnostics/symbolic/reference_experiment.py`
- `diagnostics/symbolic/refund_experiment.py`
- `diagnostics/symbolic/report.py`
- `diagnostics/symbolic/serializers.py`
- `experiments/a31_regression.py`
- `experiments/a3_overhead_audit.py`
- `experiments/a3_regression.py`
- `experiments/appworld_deterministic_smoke.py`
- `experiments/audit_acquisition_reuse.py`
- `experiments/audit_appworld_prompts.py`
- `experiments/audit_income_sources.py`
- `experiments/audit_tau2_result_sizes.py`
- `experiments/audit_w2plus_state.py`
- `experiments/audit_workplace_decisions.py`
- `experiments/autonomous_inspection.py`
- `experiments/autonomous_transfer.py`
- `experiments/binding_transfer_diagnostic.py`
- `experiments/concurrent_live.py`
- `experiments/context_lifecycle_extended.py`
- `experiments/context_lifecycle_probe.py`
- `experiments/context_overhead.py`
- `experiments/context_regression.py`
- `experiments/create_autonomous_baseline_manifest.py`
- `experiments/cross_appworld_compact.py`
- `experiments/cross_appworld_compact_20.py`
- `experiments/cross_appworld_context.py`
- `experiments/cross_appworld_context_20.py`
- `experiments/cross_appworld_history.py`
- `experiments/cross_appworld_pilot.py`
- `experiments/cross_appworld_semantic.py`
- `experiments/cross_appworld_semantic_full_20.py`
- `experiments/cross_tau2_binding_selection.py`
- `experiments/cross_tau2_forced_views.py`
- `experiments/cross_tau2_inspection.py`
- `experiments/cross_tau2_inspection_comparison.py`
- `experiments/cross_tau2_pilot.py`
- `experiments/cross_tau2_required_refs.py (untracked)`
- `experiments/cross_toolsandbox_pilot.py`
- `experiments/cross_toolsandbox_reference.py (untracked)`
- `experiments/cross_toolsandbox_responses.py`
- `experiments/e01_binding_semantics.py`
- `experiments/e02_state_vs_history.py`
- `experiments/e03_context_projection.py`
- `experiments/e04_information_planning.py`
- `experiments/e05_end_to_end.py`
- `experiments/e06_invalidation.py`
- `experiments/execution_binding_offline.py`
- `experiments/execution_binding_pilot.py`
- `experiments/execution_binding_report.py`
- `experiments/focused_capability_acceptance.py`
- `experiments/heldout_context_audit.py`
- `experiments/history_bindings.py`
- `experiments/hybrid_lifecycle_probe.py`
- `experiments/hybrid_model_smoke.py`
- `experiments/index_w2_context_review.py`
- `experiments/isolated_model_bridge.py`
- `experiments/large_observation_inspection.py`
- `experiments/operation_selection_probe.py`
- `experiments/python_regression.py`
- `experiments/reactive_table_acceptance.py`
- `experiments/reference_selection_probe.py`
- `experiments/replay_action_contract.py`
- `experiments/replay_inspection_contract.py`
- `experiments/replay_state_context.py`
- `experiments/report_a3.py`
- `experiments/report_a31.py`
- `experiments/report_broad_retail.py`
- `experiments/report_cross_benchmark.py`
- `experiments/report_frozen_matrix.py`
- `experiments/report_python_a4.py`
- `experiments/report_python_context_comparison.py`
- `experiments/report_shared_information.py`
- `experiments/report_workplace_autonomous.py`
- `experiments/report_workplace_baseline.py`
- `experiments/report_workplace_broader.py`
- `experiments/report_workplace_event_live.py`
- `experiments/report_workplace_five.py`
- `experiments/report_workplace_heldout.py`
- `experiments/report_workplace_plus.py`
- `experiments/report_workplace_recovery.py`
- `experiments/report_workplace_state.py`
- `experiments/report_workplace_task_correctness.py`
- `experiments/report_workplace_w2.py`
- `experiments/rocketchat_reference_transfer.py (untracked)`
- `experiments/run_broad_retail.py`
- `experiments/run_frozen_matrix.py`
- `experiments/run_python_context_comparison.py`
- `experiments/shared_info_simulation.py`
- `experiments/shared_info_workplace_runner.sh`
- `experiments/skill_live.py`
- `experiments/state_sufficiency.py`
- `experiments/state_sufficiency_report.py`
- `experiments/tau2_analysis.py`
- `experiments/tau2_capability_audit.py`
- `experiments/tau2_deterministic_smoke.py`
- `experiments/tau2_pilot.py`
- `experiments/tau2_report.py`
- `experiments/tau2_skill_smoke.py`
- `experiments/tau2_table.py`
- `experiments/temporal_prototype/__init__.py`
- `experiments/temporal_prototype/activities.py`
- `experiments/temporal_prototype/workflows.py`
- `experiments/toolsandbox_deterministic_smoke.py`
- `experiments/toolsandbox_reference_contract_smoke.py (untracked)`
- `experiments/toolsandbox_responses_bridge.py`
- `experiments/verify_tau2_references.py`
- `experiments/verify_toolsandbox_references.py (untracked)`
- `experiments/workplace_artifact_offline.py`
- `experiments/workplace_autonomous_broader.sh`
- `experiments/workplace_autonomous_comparison.sh`
- `experiments/workplace_autonomous_hr_runner.sh`
- `experiments/workplace_autonomous_hr_v2_runner.sh`
- `experiments/workplace_autonomous_interviewer_runner.sh`
- `experiments/workplace_autonomous_live.py`
- `experiments/workplace_baseline.py`
- `experiments/workplace_baseline_runner.sh`
- `experiments/workplace_benchmark.py`
- `experiments/workplace_capability_comparison.sh`
- `experiments/workplace_capability_readiness.py`
- `experiments/workplace_configured_budget_live.py`
- `experiments/workplace_configured_file_check.py`
- `experiments/workplace_context_audit.py`
- `experiments/workplace_event_live.py`
- `experiments/workplace_event_live_runner.sh`
- `experiments/workplace_event_live_v2_runner.sh`
- `experiments/workplace_event_live_v3_runner.sh`
- `experiments/workplace_event_live_v4_runner.sh`
- `experiments/workplace_event_live_v5_runner.sh`
- `experiments/workplace_event_live_v6_runner.sh`
- `experiments/workplace_event_live_v7_runner.sh`
- `experiments/workplace_event_live_v8_runner.sh`
- `experiments/workplace_five_runner.sh`
- `experiments/workplace_heldout_runner.sh`
- `experiments/workplace_history_matched.py`
- `experiments/workplace_meeting_live.py`
- `experiments/workplace_plus_runner.sh`
- `experiments/workplace_plus_w0.py`
- `experiments/workplace_plus_w2.py`
- `experiments/workplace_recovery_attendance_v2.sh`
- `experiments/workplace_recovery_runner.sh`
- `experiments/workplace_restart_demo.py`
- `experiments/workplace_sdk_hr_runner.sh`
- `experiments/workplace_secure_npc_launcher.py`
- `experiments/workplace_skill_hr_runner.sh`
- `experiments/workplace_skill_live.py`
- `experiments/workplace_state_context.py`
- `experiments/workplace_state_heldout_runner.sh`
- `experiments/workplace_state_runner.sh`
- `experiments/workplace_task_correctness_runner.sh`
- `experiments/workplace_timeout_live.py`
- `experiments/workplace_w2.py`
- `experiments/workplace_w2_runner.sh`
- `experiments/write_frozen_report.py`
- `simulator/environment.py`
- `simulator/event_queue.py`
- `simulator/meeting_feedback.py`
- `simulator/project_reporting.py`
- `simulator/purchase_approval.py`

### Historical or research runtime implementations (imports retained) (8 files)

- `runtime/execution_binding/__init__.py`
- `runtime/execution_binding/expression.py`
- `runtime/execution_binding/operations.py`
- `runtime/execution_binding/references.py`
- `runtime/execution_binding/store.py`
- `runtime/execution_binding/tool_results.py`
- `runtime/python_interface/context_renderer.py`
- `runtime/python_interface/core.py`

### Maintained runtime code (27 files)

- `runtime/artifacts/__init__.py`
- `runtime/artifacts/store.py`
- `runtime/artifacts/views.py`
- `runtime/belief_store.py`
- `runtime/binding.py`
- `runtime/binding_store.py`
- `runtime/controller.py`
- `runtime/data_processing/__init__.py`
- `runtime/data_processing/table.py`
- `runtime/dependency_graph.py`
- `runtime/memory.py`
- `runtime/task_frame.py`
- `runtime/task_state.py`
- `runtime/unified/__init__.py`
- `runtime/unified/agent.py`
- `runtime/unified/application.py`
- `runtime/unified/completion_contract.py`
- `runtime/unified/composite.py`
- `runtime/unified/core.py`
- `runtime/unified/events.py`
- `runtime/unified/information.py`
- `runtime/unified/inspect.py`
- `runtime/unified/planner.py`
- `runtime/unified/reactive.py`
- `runtime/unified/redaction.py`
- `runtime/unified/skills.py`
- `runtime/unified/storage.py`

### Packaging, dependencies or repository configuration (8 files)

- `.gitignore`
- `pyproject.toml`
- `requirements-analysis.txt`
- `requirements-cross-appworld.txt`
- `requirements-cross-toolsandbox.txt`
- `requirements-runtime.txt`
- `requirements-temporal.txt`
- `requirements-workplace.txt`

### Public interface and supporting agent code (6 files)

- `agent/interpreter.py`
- `agent/model_client.py`
- `agent/planner.py`
- `agent/validator.py`
- `tulga/__init__.py`
- `tulga/agent.py`

### Root reports and documentation requiring triage (66 files)

- `A3_EXECUTION_REPORT.md`
- `A3_OVERHEAD_ANALYSIS.md`
- `ACQUISITION_REUSE_AUDIT.md`
- `ACTION_CONTRACT_ANALYSIS.md`
- `APPWORLD_CHECKPOINT_DIAGNOSIS.md (untracked)`
- `ARCHITECTURAL_REVISIONS.md`
- `ARCHITECTURE_STRATEGY_ANALYSIS.md`
- `ARTIFACT_RETRIEVAL_ANALYSIS.md`
- `ATTENDANCE_PLAN_GROWTH.md`
- `BINDING_CONTEXT_LIFECYCLE_EXPERIMENT.md`
- `BROAD_RETAIL_REPORT.md`
- `BROAD_WORKPLACE_AUTONOMOUS_EVALUATION.md`
- `BUDGET_CHECKPOINT_DIAGNOSIS.md`
- `CANDIDATE_GROUNDING_RESULTS.md`
- `CONTEXT_OVERHEAD_ANALYSIS.md`
- `CROSS_BENCHMARK_EVALUATION.md`
- `DIAGNOSTIC_REVIEW.md`
- `DISCOVERY_AND_INSPECTION_EXPERIMENT.md`
- `ENGINEERING_CONSOLIDATION.md`
- `EQUIPMENT_CHECKPOINT_ANALYSIS.md`
- `EXECUTION_BINDINGS.md`
- `EXECUTION_BINDING_ANALYSIS.md`
- `EXPRESSION_INTERFACE.md`
- `FAILURE_ANALYSIS.md`
- `FRAMEWORK_CONSOLIDATION_REPORT.md`
- `FRAMEWORK_MIGRATION_ASSESSMENT.md`
- `FROZEN_BENCHMARK_REPORT.md`
- `HELDOUT_FAILURE_ANALYSIS.md`
- `IMPLEMENTATION_AUDIT.md`
- `INFORMATION_ACCESS_EVALUATION.md`
- `INTEGRATED_BENCHMARK_REPORT.md`
- `PROJECT_MANAGEMENT_EXAMPLE.md`
- `PYTHON_CONTEXT_COMPARISON.md`
- `PYTHON_INTERFACE_REPORT.md`
- `RELEASE_NOTES_v0.1.0.md`
- `REVIEW.md`
- `SECURITY_REMEDIATION.md`
- `SELECTIVE_INFORMATION_ACCESS.md`
- `SHARED_INFORMATION_DESIGN.md`
- `SHARED_INFORMATION_EVALUATION.md`
- `STATE_SUFFICIENCY_RESULTS.md`
- `SYMBOLIC_SELECTION_ANALYSIS.md`
- `SYMBOLIC_SELECTION_RESULTS.md`
- `SYSTEM_DESIGN.md`
- `TASK_COMPLETION_AUDIT.md`
- `THEAGENTCOMPANY_PLAN.md`
- `VERSION_0_1.md`
- `WORKPLACE_AUTONOMOUS_EVALUATION.md`
- `WORKPLACE_BASELINE_COMPARISON.md`
- `WORKPLACE_BENCHMARK_REPORT.md`
- `WORKPLACE_CAPABILITY_AUDIT.md`
- `WORKPLACE_CAPABILITY_COMPARISON.md`
- `WORKPLACE_CONTEXT_AUDIT.md`
- `WORKPLACE_DECISION_AUDIT.md`
- `WORKPLACE_EVENT_SCHEDULING.md`
- `WORKPLACE_FAILURE_ANALYSIS.md`
- `WORKPLACE_HELDOUT_EVALUATION.md`
- `WORKPLACE_PLUS_COMPARISON.md`
- `WORKPLACE_RECOVERY_ANALYSIS.md`
- `WORKPLACE_RECOVERY_EVALUATION.md`
- `WORKPLACE_REPLY_DIAGNOSIS.md`
- `WORKPLACE_SKILL_EXECUTION_REPORT.md`
- `WORKPLACE_STATE_AUDIT.md`
- `WORKPLACE_STATE_EVALUATION.md`
- `WORKPLACE_TASK_CORRECTNESS_EVALUATION.md`
- `WORKPLACE_W2_EVALUATION.md`

### Tests and test fixtures (65 files)

- `tests/.gitkeep`
- `tests/project_session_helper.py`
- `tests/test_action_stabilization.py`
- `tests/test_adaptive_agent.py`
- `tests/test_agent_application.py`
- `tests/test_appworld_adapter.py`
- `tests/test_appworld_directory.py`
- `tests/test_appworld_directory_snapshot.py`
- `tests/test_appworld_semantic_directory.py`
- `tests/test_artifact_bindings.py`
- `tests/test_autonomous_inspection.py`
- `tests/test_autonomous_transfer.py`
- `tests/test_autonomous_workplace_skills.py`
- `tests/test_binding_transfer_diagnostic.py`
- `tests/test_candidate_expression.py`
- `tests/test_composite_continuation.py`
- `tests/test_context_agent.py`
- `tests/test_context_lifecycle_extended.py`
- `tests/test_context_lifecycle_probe.py`
- `tests/test_cross_appworld_context.py`
- `tests/test_events.py`
- `tests/test_execution_agent.py`
- `tests/test_execution_binding.py`
- `tests/test_flat_reactive.py`
- `tests/test_hierarchical_tau.py`
- `tests/test_hybrid_agent.py`
- `tests/test_hybrid_tau.py`
- `tests/test_information_resolver.py`
- `tests/test_live_hybrid.py`
- `tests/test_pdf_edit.py`
- `tests/test_project_app.py`
- `tests/test_project_example.py`
- `tests/test_prototype.py`
- `tests/test_public_api.py`
- `tests/test_python_context_renderer.py`
- `tests/test_python_interface.py`
- `tests/test_python_tau.py`
- `tests/test_redaction.py`
- `tests/test_responses_client.py`
- `tests/test_rocketchat_reference_transfer.py (untracked)`
- `tests/test_skills.py`
- `tests/test_state_context.py`
- `tests/test_state_sufficiency.py`
- `tests/test_symbolic_selection.py`
- `tests/test_table_processing.py`
- `tests/test_tau2_adapter.py`
- `tests/test_tau2_forced_views.py`
- `tests/test_tau2_inspection.py`
- `tests/test_tau2_inspection_comparison.py`
- `tests/test_tau2_reference_reactive.py`
- `tests/test_tau2_reference_views.py`
- `tests/test_tau2_required_reactive.py (untracked)`
- `tests/test_tau2_skill_adapter.py`
- `tests/test_tau2_v01.py`
- `tests/test_temporal_prototype.py`
- `tests/test_toolsandbox_responses_bridge.py`
- `tests/test_unified_runtime.py`
- `tests/test_verify_tau2_references.py`
- `tests/test_visual_documents.py`
- `tests/test_workbook_modification.py`
- `tests/test_workplace_broker.py`
- `tests/test_workplace_capabilities.py`
- `tests/test_workplace_event_agent.py`
- `tests/test_workplace_restart_process.py`
- `tests/test_workplace_skill_collection.py`
