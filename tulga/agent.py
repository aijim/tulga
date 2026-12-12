"""Thin public facade over the Program/Frame/Controller runtime."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from tulga.core.context_constructor import DefaultContextConstructor
from tulga.core.controller.goal_solver import ModelDecisions
from tulga.core import (
    Call,
    Controller,
    ControllerEventManager,
    ExecuteProgram,
    FinishGoal,
    Goal,
    GoalSolver,
    OperationExecutor,
    OutputContract,
    Plan,
    ScriptInterpreter,
    registry_from_backend,
)
from tulga.contracts.frames import FrameStatus
from tulga.contracts.frames import BudgetState
from tulga.contracts.programs import CompletionContract
from tulga.core.executor.registry import OperationRegistry


class TulgaAgent:
    """Minimal host API: every request is one Controller Goal frame."""

    def __init__(
        self,
        model,
        tools,
        *,
        inference_limits=None,
        inference_record_dir=None,
        decision_mapper=None,
        reactive_interface="json",
        context_constructor=None,
        prompt_renderer=None,
        plan_executor=None,
    ):
        from tulga.storage.inference import GuardedClient

        self.model = (
            model
            if hasattr(model, "decide")
            else GuardedClient(
                model, limits=inference_limits, record_dir=inference_record_dir
            )
        )
        self.tools = tools
        self.decision_mapper = decision_mapper
        self.reactive_interface = reactive_interface
        self.context_constructor = context_constructor
        self.prompt_renderer = prompt_renderer
        self.plan_executor = (
            plan_executor if plan_executor is not None else ScriptInterpreter()
        )
        self.operations = (
            tools
            if isinstance(tools, OperationRegistry)
            else registry_from_backend(tools)
        )
        self._controller = self._make_controller()
        self._events = ControllerEventManager(self._controller)

    def _make_controller(self):
        controller = Controller()
        controller.register_mechanism(Call, OperationExecutor(self.operations))
        controller.register_mechanism(
            Goal,
            self._goal_solver(),
        )
        controller.register_mechanism(Plan, self.plan_executor)
        return controller

    def _goal_solver(self):
        constructor = self.context_constructor or DefaultContextConstructor()
        if isinstance(constructor, DefaultContextConstructor):
            constructor = constructor.with_execution_history(
                lambda: self._controller.snapshot()
            )
        return GoalSolver(
            ModelDecisions(
                self.model,
                self.operations,
                self.decision_mapper,
                self.reactive_interface,
                self.prompt_renderer,
                getattr(self.tools, "native_parameters", None),
                getattr(constructor, "bound", None),
            ),
            context_constructor=constructor,
            encoded_arguments=getattr(self.tools, "compact_json_argument_names", None),
            lower_operation=getattr(self.tools, "lower_operation", None),
            operations=self.operations,
            plan_validator=getattr(self.plan_executor, "validate", None),
        )

    @classmethod
    def resume(cls, snapshot, model, tools, **options):
        instance = cls(model, tools, **options)
        instance._controller = Controller.load(
            snapshot,
            {
                Call: OperationExecutor(instance.operations),
                Goal: instance._goal_solver(),
                Plan: instance.plan_executor,
            },
        )
        instance._events = ControllerEventManager(instance._controller)
        instance._events.restore(
            json.loads(Path(snapshot).read_text()).get("event_inbox", {})
        )
        return instance

    def submit(
        self,
        goal,
        *,
        task_id=None,
        inputs=None,
        constraints=(),
        completion_contract=None,
        budget=None,
        execution_mode=None,
        **unsupported,
    ):
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("nonempty goal required")
        if unsupported:
            raise TypeError(
                "unsupported submit arguments: " + ", ".join(sorted(unsupported))
            )
        if execution_mode not in (None, "reactive"):
            raise ValueError("Controller Goals support only reactive execution")
        if budget is not None and (type(budget) is not int or budget < 1):
            raise ValueError("budget must be a positive integer")
        contract = completion_contract or CompletionContract()
        return self._controller.submit(
            Goal(
                goal,
                inputs or {},
                OutputContract("json"),
                tuple(constraints or ()),
                contract,
            ),
            frame_id=task_id,
            budget=BudgetState(decisions=budget),
        )

    def execute(self, goal, workflow, *, inputs=None, task_id=None):
        if isinstance(workflow, Plan):
            program = (
                workflow if workflow.objective else replace(workflow, objective=goal)
            )
        elif isinstance(workflow, str):
            program = Plan(workflow, inputs or {}, objective=goal)
        else:
            raise TypeError("workflow must be a Plan or script")
        return self._controller.submit(program, frame_id=task_id, inputs=inputs or {})

    def advance(self, *, max_steps=50):
        results = self._controller.run(max_steps)
        return {
            "steps": len(results),
            "tasks": {
                fid: frame.status.value
                for fid, frame in self._controller.frames.items()
            },
            "waiting": sum(
                frame.status == FrameStatus.WAITING
                for frame in self._controller.frames.values()
            ),
        }

    def observe(self, execution_id, result):
        self._events.receive(
            {
                "id": "result:" + execution_id,
                "type": "tool_result",
                "execution_id": execution_id,
                "result": result,
            }
        )
        return bool(self._events.process_pending())

    def observe_event(self, event):
        self._events.receive(event)
        return self._events.process_pending()

    def inspect(self, task_id):
        frame = self._controller.frames[task_id]
        return {
            "id": task_id,
            "status": frame.status.value,
            "decision_count": getattr(frame.execution_state, "decision_count", 0),
            "outputs": frame.outputs.to_dict(),
            "error": frame.error,
            "frames": {
                fid: child.status.value
                for fid, child in self._controller.frames.items()
                if fid == task_id or child.parent_id == task_id
            },
        }

    def outputs(self, task_id):
        return deepcopy(self._controller.frames[task_id].outputs.to_dict())

    def evidence(self, task_id):
        return {
            "controller": self._controller.snapshot(),
            "event_inbox": self._events.snapshot(),
            "task_id": task_id,
        }

    def cancel(self, task_id, reason="cancelled"):
        self._controller.cancel(task_id, reason)

    def save(self, path):
        from tulga.storage.snapshots import write_snapshot

        write_snapshot(
            path,
            {**self._controller.snapshot(), "event_inbox": self._events.snapshot()},
        )
