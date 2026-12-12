from __future__ import annotations
import json
from dataclasses import replace
from typing import Callable
from tulga.contracts import *
from tulga.contracts.validation import (
    validate_value,
    OperationPreparationError,
    InferenceLimitError,
)
from tulga.core.information_manager import *
from tulga.core.context_constructor import (
    DefaultContextConstructor,
    native_tools,
    render_prompt,
)
from tulga.core.context_constructor.renderer import render_model_input
from tulga.core.response_grounding import IdentityGrounding, ground_response
from tulga.core.response_grounding.validator import (
    validate_decision,
    validate_completion,
)
from tulga.core.response_grounding.preparation import resolve_child
from tulga.core.response_grounding.parser import normalize_native_reply


class GoalSolver:
    """Advance Goal programs without directly invoking child mechanisms."""

    def __init__(
        self,
        model: LLMInterface,
        *,
        context_constructor: ContextConstructor | None = None,
        grounding: ResponseGrounding | None = None,
        encoded_arguments: Callable | None = None,
        lower_operation: Callable | None = None,
        operations=None,
        plan_validator=None,
    ) -> None:
        self.model = model
        self.context_constructor = context_constructor or DefaultContextConstructor()
        self.grounding = grounding or IdentityGrounding()
        self.encoded_arguments = encoded_arguments
        self.lower_operation = lower_operation
        self.operations = operations
        self.plan_validator = plan_validator

    def advance(self, frame, state, resume_event, information):
        goal = frame.program
        if not isinstance(goal, Goal):
            raise TypeError("GoalSolver requires a Goal program")
        budget = getattr(getattr(frame, "frame", frame), "budget", None)
        information, updates = self._publish_child(frame, information, resume_event)
        if (
            budget is not None
            and budget.decisions is not None
            and state.decision_count >= budget.decisions
        ):
            return Transition(
                state,
                _failure("decision_budget_exhausted", "Goal decision budget exhausted"),
                updates,
            )
        try:
            context = self.context_constructor.build(frame, information, resume_event)
            response = self.model.decide(context)
            decision = self.grounding.ground(response, goal, context)
            validate_decision(decision, goal)
            validate_completion(decision, goal, frame)
            if isinstance(decision, ExecuteProgram):
                child, input_refs, input_metadata = resolve_child(
                    decision, information, self.encoded_arguments, self.lower_operation
                )
                if isinstance(child, Call) and self.operations is not None:
                    operation = self.operations.operations.get(child.operation)
                    if operation is None:
                        raise OperationPreparationError(
                            f"unknown capability {child.operation!r}; choose a registered operation"
                        )
                    from tulga.contracts.validation import validate_arguments

                    validate_arguments(operation.inputs, child.arguments.to_dict())
                if isinstance(child, Plan) and self.plan_validator is not None:
                    from tulga.core.executor.script_interpreter import (
                        ScriptValidationError,
                    )

                    try:
                        self.plan_validator(child.script)
                    except (ScriptValidationError, SyntaxError) as exc:
                        raise OperationPreparationError(
                            f"Plan preparation: {exc}"
                        ) from exc

        except InferenceLimitError as exc:
            from tulga.contracts.transitions import Fail

            return Transition(
                state,
                Fail(
                    ExecutionError(
                        "context_limit_exceeded", str(exc), effect_status="none"
                    )
                ),
                updates,
            )
        except OperationPreparationError as exc:
            message = str(exc)
            return Transition(
                GoalState(state.decision_count + 1, preparation_error=message),
                Continue(),
                updates,
                FrozenMap({"kind": "rejected", "error": message}),
            )

        next_state = GoalState(
            decision_count=state.decision_count + 1,
            last_outcome_ref=f"decision:{state.decision_count + 1}",
        )
        if isinstance(decision, ExecuteProgram):
            return Transition(
                next_state,
                Spawn(child, input_refs=input_refs, input_metadata=input_metadata),
                updates,
                FrozenMap({"kind": "invoke"}),
            )
        output_types = {
            name: goal.output_contract.fields.get(
                name,
                goal.output_contract.output_type if name == "result" else "json",
            )
            for name in decision.outputs
        }
        from tulga.core.information_manager import unknown_metadata

        return Transition(
            next_state,
            Complete(
                decision.outputs,
                output_types,
                output_metadata={
                    name: unknown_metadata({}) for name in decision.outputs
                },
            ),
            updates,
            FrozenMap({"kind": "finish"}),
        )

    @staticmethod
    def _publish_child(frame, information, event):
        partial = isinstance(event, ChildFailed)
        if partial:
            outputs, output_refs = event.partial_outputs, event.partial_output_refs
            metadata = event.partial_metadata
            output_types = {
                name: inferred_type(value) for name, value in outputs.items()
            }
        elif isinstance(event, ChildCompleted):
            outputs, output_refs, output_types = (
                event.outputs,
                event.output_refs,
                event.output_types,
            )
            metadata = event.output_metadata
        else:
            return information, ()
        if not output_refs:
            return information, ()
        records = getattr(getattr(frame, "frame", frame), "execution_records", ())
        record = next(
            (item for item in records if item.get("id") == event.child_id), None
        )
        if record is None or record.get("status") != (
            "failed" if partial else "succeeded"
        ):
            return information, ()
        descriptors = dict(information.values)
        bound_values = dict(information.bound_values)
        refs = dict(information.refs)
        updates = []
        for name, output_type in output_types.items():
            key = output_binding_id(event.child_id, name)
            if name not in output_refs:
                continue
            transfer = {"child_id": event.child_id, "output": name}
            if partial:
                transfer["partial"] = True
            descriptor = {
                **transfer,
                "value_id": output_refs[name],
                "type": output_type,
                "provenance": {
                    "operation": record["operation"],
                    "result_id": record.get("result_id"),
                },
            }
            if name in metadata:
                descriptor.update(
                    metadata[name].to_dict()
                    if isinstance(metadata[name], FrozenMap)
                    else metadata[name]
                )
            descriptors[key] = descriptor
            bound_values[key] = outputs[name]
            refs[key] = output_refs[name]
            updates.append(InformationUpdate(key, transfer))
        return InformationView(
            descriptors, bound_values, refs, max_collection=information.max_collection
        ), tuple(updates)


def _failure(code: str, message: str) -> "Fail":
    from tulga.contracts.transitions import Fail

    return Fail(ExecutionError(code, message, effect_status="none"))


class ModelDecisions:
    def __init__(
        self,
        model,
        operations,
        decision_mapper=None,
        interface="json",
        prompt_renderer=None,
        native_parameters=None,
        context_bound=None,
    ):
        self.model = model
        self.operations = operations
        self.decision_mapper = decision_mapper
        if interface not in ("json", "native"):
            raise ValueError("interface must be json or native")
        self.interface = interface
        self.prompt_renderer = prompt_renderer
        self.native_parameters = native_parameters
        self.context_bound = context_bound

    def decide(self, context):
        if hasattr(self.model, "decide"):
            return self.model.decide(context)
        operations = self.operations.describe()
        payload = render_model_input(
            context,
            operations,
            interface=self.interface,
            prompt_renderer=self.prompt_renderer,
        )
        tools = (
            native_tools(operations, self.native_parameters)
            if self.interface == "native"
            else None
        )
        check = getattr(self.model, "request_fits", None)
        if callable(check):
            fits = lambda candidate: check(
                json.dumps(candidate, ensure_ascii=False, default=str), tools
            )
            if self.context_bound is not None:
                payload = self.context_bound(payload, fits)
            elif not fits(payload):
                from tulga.contracts.validation import InferenceLimitError

                raise InferenceLimitError(
                    "context_limit_exceeded: custom context does not fit declared request limits"
                )
        prompt = json.dumps(payload, ensure_ascii=False, default=str)
        return ground_response(
            self._request(prompt, operations, tools),
            context,
            self.operations,
            self.decision_mapper,
        )

    def _request(self, prompt, operations, tools=None):
        if self.interface == "native":
            response = self.model.complete_tools(
                prompt,
                (
                    tools
                    if tools is not None
                    else native_tools(operations, self.native_parameters)
                ),
            )
            response = normalize_native_reply(response)
        else:
            response = self.model.complete(prompt)
        return response
