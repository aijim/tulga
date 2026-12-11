"""Canonical native scripts reuse existing interpreter and Call contracts."""

import ast
from copy import deepcopy
import json
from types import SimpleNamespace
import pytest
from jsonschema import Draft202012Validator
from tulga import TulgaAgent
from tulga.adapters.appworld.backend import AppWorldBackend
from tulga.core.context_constructor import native_tools
from tulga.core.information_manager import InformationView
from tulga.core.executor.script_interpreter import ScriptInterpreter
from tulga.contracts.models import ModelResponse


class World:
    def __init__(self):
        self.calls = []
        functions = [
            {
                "function": {
                    "name": name,
                    "description": name,
                    "parameters": {"type": "object", "properties": fields},
                }
            }
            for name, fields in {
                "service__read": {"id": {"type": "integer"}},
                "service__login": {"password": {"type": "string"}},
                "supervisor__complete_task": {},
            }.items()
        ]
        self.task = SimpleNamespace(
            api_docs=SimpleNamespace(function_calling=lambda: functions)
        )

    def execute(self, code):
        call = ast.parse(code).body[0].value.args[0]
        args = ast.literal_eval(call.keywords[0].value)
        self.calls.append((call.func.value.attr + "__" + call.func.attr, args))
        return json.dumps({"record_id": args.get("id", 0)})


def schema(backend):
    return next(
        t["parameters"]
        for t in native_tools(backend.list_capabilities(), backend.native_parameters)
        if t["name"] == "execute_plan"
    )


def read_plan():
    return {
        "script": 'read = call("service__read", arguments_json=json_encode({"id": 7}))\nreturn read.value.parsed_output'
    }


def test_plan_schema_covers_scoped_loop_inputs_outputs_and_recovery():
    adapter = AppWorldBackend(World())
    contract = schema(adapter)
    Draft202012Validator.check_schema(contract)
    arguments = {
        "inputs": {"items": [7, 8]},
        "recovery_bindings": ["reads"],
        "script": """reads = []
for item in items:
    row = call("service__read", arguments_json=json_encode({"id": item}))
    reads = append(reads, row)
return reads""",
    }
    Draft202012Validator(contract).validate(arguments)
    lowered = adapter.lower_operation("execute_plan", arguments, InformationView())
    assert lowered.recovery_bindings == ("reads",)
    assert "for item in items" in lowered.script
    assert schema(adapter)["required"] == ["script"]


@pytest.mark.parametrize(
    "arguments",
    [
        {"plan": {"steps": []}},
        {"script": ""},
        {"script": "return 1", "inputs": []},
        {"script": "return 1", "outputs": {}},
        {"script": "return 1", "return_step_ids": []},
        {"script": "return 1", "recover": []},
        {"script": "return 1", "recovery_bindings": "x"},
        {"script": "return 1", "recovery_bindings": ["for"]},
    ],
)
def test_native_schema_rejects_malformed_or_forbidden_plan_forms(arguments):
    adapter = AppWorldBackend(World())
    assert not Draft202012Validator(schema(adapter)).is_valid(arguments)
    with pytest.raises(ValueError):
        adapter.lower_operation("execute_plan", arguments, InformationView())
    assert not adapter.world.calls


@pytest.mark.parametrize(
    "script",
    [
        'call("service__undocumented", arguments_json="{}")\nreturn None',
        'call("supervisor__complete_task", arguments_json="{}")\nreturn None',
        'call("execute_plan", script="return 1")\nreturn None',
        'call("service__read", id=7)\nreturn None',
        'call("service__read", arguments_json=json_encode({"unexpected": 7}))\nreturn None',
        'call("service__read", arguments_json="{}")\nwhile True:\n    pass\nreturn None',
        "for item in [1]:\n    break\nreturn None",
        'call("service__read", arguments_json="{}")',
        'goal("new work")\nreturn None',
    ],
)
def test_presentation_schema_does_not_replace_execution_authorization(script):
    adapter = AppWorldBackend(World())
    arguments = {"script": script}
    Draft202012Validator(schema(adapter)).validate(arguments)
    with pytest.raises(ValueError, match="script: executable admission rejected"):
        adapter.lower_operation("execute_plan", arguments, InformationView())
    assert not adapter.world.calls


@pytest.mark.parametrize("operation", ["supervisor__complete_task", "service__finish"])
def test_terminal_diagnostic_uses_adapter_contract_without_dispatch(operation):
    adapter = AppWorldBackend(World())
    # A different application lifecycle operation receives the same guidance.
    adapter.control_forbidden_action_names = lambda: (operation,)
    with pytest.raises(ValueError) as error:
        adapter.lower_operation(
            "execute_plan",
            {
                "script": f'call("{operation}", arguments_json="{{}}")\nreturn None',
            },
            InformationView(),
        )
    message = str(error.value)
    assert f"Operation '{operation}' cannot be invoked inside a Plan" in message
    assert "directly as a native tool call after the Plan has completed" in message
    assert "task requirements have been satisfied" in message
    assert "script line 1" in message
    assert not adapter.world.calls


def test_unknown_operation_does_not_receive_terminal_guidance_or_echo_input():
    adapter = AppWorldBackend(World())
    with pytest.raises(ValueError) as error:
        adapter.lower_operation(
            "execute_plan",
            {
                "script": 'call("untrusted_secret_text", arguments_json="{}")\nreturn None',
            },
            InformationView(),
        )
    assert "unauthorized operation" in str(error.value)
    assert "untrusted_secret_text" not in str(error.value)
    assert "native tool call" not in str(error.value)
    assert not adapter.world.calls


def test_native_plan_schema_reaches_model_and_wrong_wrapper_is_repairable():
    world = World()
    adapter = AppWorldBackend(world)

    class Model:
        count = 0

        def complete_tools(self, prompt, tools):
            self.count += 1
            if self.count == 1:
                arguments = {"plan": {"steps": []}}
            elif self.count == 2:
                assert (
                    "script: required field"
                    in json.loads(prompt)["execution_state"]["preparation_error"]
                )
                assert not world.calls
                arguments = read_plan()
            else:
                return ModelResponse("done")
            assert (
                "script"
                in next(t for t in tools if t["name"] == "execute_plan")["parameters"][
                    "properties"
                ]
            )
            return ModelResponse(
                "",
                tool_calls=[
                    {"name": "execute_plan", "arguments": json.dumps(arguments)}
                ],
            )

    agent = TulgaAgent(Model(), adapter, reactive_interface="native")
    root = agent.submit("Read a record")
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    assert world.calls == [("service__read", {"id": 7})]
    assert agent._controller.children(root)[0].outputs["result"].to_dict() == {
        "record_id": 7
    }


def test_scope_transfer_error_locates_nested_input_and_preserves_escape_semantics():
    view = InformationView(
        bound_values={"credentials": {"password": "$literal_secret"}}
    )
    with pytest.raises(ValueError) as error:
        view.transfer({"accounts": [{"password": "$unknown_secret"}]})
    assert "inputs.accounts[0].password" in str(
        error.value
    ) and "unknown_secret" not in str(error.value)
    assert view.transfer({"password": "$credentials.password"})[0] == {
        "password": "$literal_secret"
    }
    assert view.resolve("$$literal_secret") == "$literal_secret"


def test_native_renderer_retains_default_contracts_and_detaches_adapter_schema():
    adapter = AppWorldBackend(World())
    ordinary = native_tools(adapter.list_capabilities())
    rendered = native_tools(adapter.list_capabilities(), adapter.native_parameters)
    assert [t for t in ordinary if t["name"] != "execute_plan"] == [
        t for t in rendered if t["name"] != "execute_plan"
    ]
    shared = adapter.native_parameters("execute_plan")
    result = native_tools(
        adapter.list_capabilities(),
        lambda name: shared if name == "execute_plan" else None,
    )
    next(t for t in result if t["name"] == "execute_plan")["parameters"][
        "properties"
    ].clear()
    assert "script" in shared["properties"]


def test_interpreter_limits_are_the_source_for_plan_admission_and_descriptions():
    import inspect
    from tulga.adapters.appworld.plan_workframe import (
        MAX_SCRIPT_CHARACTERS,
        plan_admission_description,
    )

    executor = ScriptInterpreter()
    for name, value in executor.DEFAULT_LIMITS.items():
        assert (
            getattr(executor, name)
            == inspect.signature(ScriptInterpreter).parameters[name].default
            == value
        )
        assert str(value) in plan_admission_description()
    adapter = AppWorldBackend(World())
    assert schema(adapter)["properties"]["script"]["maxLength"] == MAX_SCRIPT_CHARACTERS
    assert plan_admission_description() in next(
        c["description"]
        for c in adapter.list_capabilities()
        if c["name"] == "execute_plan"
    )


def test_oversized_plan_rejected_before_child_execution_and_can_be_corrected():
    adapter = AppWorldBackend(World())
    arguments = {
        "script": "\n".join(
            'x = call("service__read", arguments_json="{}")' for _ in range(100)
        )
        + "\nreturn x"
    }
    with pytest.raises(ValueError, match="AST size limit exceeded"):
        adapter.lower_operation("execute_plan", arguments, InformationView())
    assert not adapter.world.calls
    assert (
        adapter.lower_operation("execute_plan", read_plan(), InformationView()).script
        == read_plan()["script"]
    )


def test_native_conditional_return_stops_before_later_reads_without_extra_decision():
    world = World()

    class Model:
        calls = 0

        def complete_tools(self, prompt, tools):
            self.calls += 1
            if self.calls == 2:
                return ModelResponse("done")
            return ModelResponse(
                "",
                tool_calls=[
                    {
                        "name": "execute_plan",
                        "arguments": {
                            "script": """for item in items:
    row = call("service__read", arguments_json=json_encode({"id": item}))
    if row.value.parsed_output.record_id == 7:
        result = call("service__read", arguments_json=json_encode({"id": 99}))
        return result.value.parsed_output
return None""",
                            "inputs": {"items": [7, 8, 9]},
                        },
                    }
                ],
            )

    model = Model()
    agent = TulgaAgent(model, AppWorldBackend(world), reactive_interface="native")
    root = agent.submit("Find the first exact match")
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    assert world.calls == [("service__read", {"id": 7}), ("service__read", {"id": 99})]
    assert model.calls == 2
    assert agent._controller.children(root)[0].outputs["result"].to_dict() == {
        "record_id": 99
    }


def test_same_registered_call_arguments_work_directly_and_inside_native_plan():
    adapter = AppWorldBackend(World())
    direct = adapter.execute("service__read", {"arguments_json": '{"id":7}'}, "direct")
    plan = adapter.lower_operation(
        "execute_plan",
        {"script": 'return call("service__read", arguments_json="{\\"id\\":7}")'},
        InformationView(),
    )
    agent = TulgaAgent(SimpleNamespace(decide=lambda context: None), adapter)
    root = agent.execute("Same contract", plan)
    agent.advance()
    assert (
        agent.outputs(root)["result"]["value"]["parsed_output"]
        == direct["value"]["parsed_output"]
    )


@pytest.mark.parametrize(
    "value,path",
    [
        ("$unknown_secret", "inputs.credentials"),
        ({"password": "$unknown_secret"}, "inputs.credentials.password"),
    ],
)
def test_plan_reference_error_names_argument_path_without_echoing_secret(value, path):
    from tulga.contracts import Call, ExecuteProgram, FinishGoal

    world = World()

    class Model:
        error = None

        def decide(self, context):
            if context["execution_state"]["decision_count"] == 0:
                return ExecuteProgram(
                    Call(
                        "execute_plan",
                        {
                            "script": "return credentials",
                            "inputs": {"credentials": value},
                        },
                    )
                )
            self.error = context["execution_state"]["preparation_error"]
            return FinishGoal({})

    model = Model()
    agent = TulgaAgent(model, AppWorldBackend(world))
    agent.submit("Reject unauthorized input")
    agent.advance()
    assert path in model.error and "unknown_secret" not in model.error
    assert not world.calls


@pytest.mark.parametrize(
    "arguments,path",
    [
        ({"script": "return 1", "inputs": ["short-private"]}, "arguments.inputs"),
        (
            {"script": "return 1", "recovery_bindings": "short-private"},
            "arguments.recovery_bindings",
        ),
        ({"script": "return 1", "outputs": "short-private"}, "unsupported fields"),
        ({"inputs": {"private": "short-private"}}, "arguments.script"),
    ],
)
def test_shared_plan_structure_reports_fields_without_echoing_values(arguments, path):
    adapter = AppWorldBackend(World())
    with pytest.raises(ValueError) as error:
        adapter.lower_operation("execute_plan", arguments, InformationView())
    assert path in str(error.value) and "short-private" not in str(error.value)
    assert not adapter.world.calls
