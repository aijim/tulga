"""Public-interface admission regressions; no model service or external API."""

import ast
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from tulga import TulgaAgent
from tulga.contracts import Call, Plan
from tulga.contracts.models import ModelResponse
from tulga.contracts.validation import OperationPreparationError
from tulga.core import ScriptInterpreter, ScriptValidationError
from tulga.core.executor.native_python import NativePythonExecutor
from tulga.core.executor import execution_partition
from tulga.adapters.appworld.backend import AppWorldBackend
from tulga.adapters.appworld.plan_workframe import lower_operation

INVALID = [
    "for n in range(2):\n    pass\nreturn None",
    "for n in enumerate([1]):\n    pass\nreturn None",
    "for n in zip([1], [2]):\n    pass\nreturn None",
    "for n in reversed([1]):\n    pass\nreturn None",
    "for n in records.keys():\n    pass\nreturn None",
    "for n in records.items():\n    pass\nreturn None",
    "return records.values()",
    "return range(2)",
    "len = 1\nreturn len",
    "saved = call\nreturn None",
    "items = [1]\nresult = items.append(2)\nreturn result",
    'x = "text".unsupported()\nreturn x',
    "x = lambda n: n\nreturn None",
    "x = 1\nx[0] += 1\nreturn x",
    "return (",
]


def interpreter():
    def prohibited(*args):
        raise AssertionError("admission must not execute native computation")

    return ScriptInterpreter(
        native_python=NativePythonExecutor(prohibited, trusted_offline=True)
    )


class Tools:
    def __init__(self):
        self.calls = []

    def list_capabilities(self):
        return [
            {"name": "execute_plan", "inputs": {"script": "str", "inputs": "dict"}},
            {"name": "effect", "inputs": {"n": "int"}},
        ]

    def lower_operation(self, name, args, information):
        return (
            Plan(args["script"], args["inputs"])
            if name == "execute_plan"
            else Call(name, args)
        )

    def validate(self, name, args):
        assert name == "effect"
        return args

    def execute(self, name, args, ident):
        self.calls.append(args["n"])
        return args["n"]


class World:
    def __init__(self):
        self.calls = []
        schema = {
            "type": "object",
            "properties": {"n": {"type": "integer"}},
            "required": ["n"],
            "additionalProperties": False,
        }
        self.task = SimpleNamespace(
            api_docs=SimpleNamespace(
                function_calling=lambda: [
                    {
                        "function": {
                            "name": "service__effect",
                            "description": "Track an operation",
                            "parameters": schema,
                        }
                    }
                ]
            )
        )

    def execute(self, code):
        expr = ast.parse(code).body[0].value.args[0]
        value = ast.literal_eval(expr.keywords[0].value)["n"]
        self.calls.append(value)
        return json.dumps(value)


class HybridAppWorld(AppWorldBackend):
    def __init__(self, world):
        super().__init__(world)
        self.plan_executor = interpreter()

    def lower_operation(self, name, args, information):
        return lower_operation(
            self, name, args, information, interpreter=self.plan_executor
        )


class Model:
    def __init__(self, mode, script, application=False, repeated=False):
        self.mode = mode
        self.script = script
        self.application = application
        self.contexts = []
        self.repeated = repeated

    def complete(self, prompt):
        ctx = json.loads(prompt)
        self.contexts.append(ctx)
        if len(self.contexts) == 1 or self.repeated:
            args = {"script": self.script, "inputs": {"records": {"n": 1}}}
            name = "execute_plan"
        elif len(self.contexts) == 2:
            name = "service__effect" if self.application else "effect"
            args = {"arguments_json": '{"n":7}'} if self.application else {"n": 7}
        else:
            return ModelResponse(
                "done" if self.mode == "native" else '{"kind":"respond","text":"done"}'
            )
        return (
            ModelResponse("", tool_calls=[{"name": name, "arguments": args}])
            if self.mode == "native"
            else ModelResponse(
                json.dumps({"kind": "tool", "name": name, "arguments": args})
            )
        )

    def complete_tools(self, prompt, tools):
        return self.complete(prompt)


@pytest.mark.parametrize("mode", ["json", "native"])
@pytest.mark.parametrize("application", [False, True])
@pytest.mark.parametrize("invalid", INVALID)
def test_invalid_hybrid_plan_rejects_before_effect_then_valid_call_completes(
    mode, application, invalid
):
    world = World()
    tools = HybridAppWorld(world) if application else Tools()
    effect = (
        'call("service__effect", arguments_json="{\\"n\\":999}")'
        if application
        else 'call("effect", n=999)'
    )
    model = Model(mode, effect + "\n" + invalid, application)
    agent = TulgaAgent(
        model, tools, reactive_interface=mode, plan_executor=interpreter()
    )
    root = agent.submit("Do work", inputs={"committed": {"n": 11}}, budget=4)
    before = deepcopy(agent._controller.data_store.snapshot())
    agent.advance(max_steps=1)
    f = agent._controller.frames[root]
    assert f.status.value == "ready" and f.execution_state.decision_count == 1
    assert not agent._controller.children(root)
    assert (world.calls if application else tools.calls) == []
    assert agent._controller.data_store.snapshot() == before
    assert f.execution_state.preparation_error
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    assert (world.calls if application else tools.calls) == [7]
    context = model.contexts[1]
    assert context["execution_state"]["preparation_error"]
    assert context["preparation_feedback"]["records"]


@pytest.mark.parametrize("mode", ["json", "native"])
def test_repeated_hybrid_rejection_exhausts_existing_budget(mode):
    tools = Tools()
    model = Model(mode, INVALID[0], repeated=True)
    agent = TulgaAgent(
        model, tools, reactive_interface=mode, plan_executor=interpreter()
    )
    root = agent.submit("Work", budget=3)
    agent.advance()
    assert agent.inspect(root)["error"].code == "decision_budget_exhausted"
    assert (
        len(model.contexts) == 3
        and not tools.calls
        and not agent._controller.children(root)
    )
    assert (
        model.contexts[2]["preparation_feedback"]["records"][0]["occurrence_count"] == 2
    )


@pytest.mark.parametrize("invalid", INVALID)
def test_expected_hybrid_validation_uses_shared_explicit_exception(invalid):
    with pytest.raises(ScriptValidationError):
        interpreter().validate(invalid)


@pytest.mark.parametrize("boundary", ["hybrid", "native", "region"])
def test_internal_value_errors_are_not_normalized(monkeypatch, boundary):
    def broken(*args):
        raise ValueError("internal validator defect")

    if boundary == "hybrid":
        monkeypatch.setattr(execution_partition, "validate_hybrid", broken)
        call = lambda: interpreter().validate("return 1")
    elif boundary == "native":
        monkeypatch.setattr(execution_partition, "_normalize_python", broken)
        call = lambda: interpreter().validate("x = sum([1])\nreturn x")
    else:
        monkeypatch.setattr(execution_partition, "validate_python", broken)
        call = lambda: execution_partition.region_at(["x = sum([1])"], 0)
    with pytest.raises(ValueError, match="internal validator defect") as error:
        call()
    assert type(error.value) is ValueError


def test_valid_materialization_keeps_existing_execution_semantics():
    from tulga.adapters.python import SandboxedPythonProcess
    from tulga.core import OperationRegistry
    from tulga.contracts import FinishGoal

    class Unused:
        def decide(self, context):
            return FinishGoal({})

    agent = TulgaAgent(
        Unused(),
        OperationRegistry(),
        plan_executor=ScriptInterpreter(
            native_python=NativePythonExecutor(SandboxedPythonProcess())
        ),
    )
    root = agent.execute(
        "Compute",
        "result = 0\nfor n in list(range(3)):\n    result = result + n\nreturn result",
    )
    agent.advance()
    assert agent.outputs(root) == {"result": 3}, agent.inspect(root)


def test_collect_pages_bad_datetime_rejects_in_preparation():
    from tulga.core.information_manager import InformationView

    tools = HybridAppWorld(World())
    tools.docs["venmo__show_social_feed"] = {
        "description": "",
        "schema": {"type": "object"},
    }
    with pytest.raises(OperationPreparationError, match="timezone-free"):
        tools.lower_operation(
            "collect_pages",
            {
                "action": "venmo__show_social_feed",
                "arguments": {"$stop_at_or_before": "2023-05-17T00:00:00Z"},
                "max_pages": 2,
            },
            InformationView(),
        )
    assert tools.world.calls == []


def test_appworld_inner_payload_parser_limits_are_expected_rejections():
    from tulga.core.information_manager import InformationView

    tools = HybridAppWorld(World())
    with pytest.raises(OperationPreparationError):
        tools.lower_operation(
            "service__effect",
            {"arguments_json": "[" * 10000 + "0" + "]" * 10000},
            InformationView(),
        )
    assert tools.world.calls == []


@pytest.mark.parametrize("mode", ["json", "native"])
def test_internal_hybrid_error_surfaces_through_public_agent(monkeypatch, mode):
    def broken(*args):
        raise ValueError("internal hybrid bug")

    monkeypatch.setattr(execution_partition, "validate_hybrid", broken)
    tools = Tools()
    model = Model(mode, "return 1")
    agent = TulgaAgent(
        model, tools, reactive_interface=mode, plan_executor=interpreter()
    )
    root = agent.submit("Work", budget=3)
    with pytest.raises(ValueError, match="internal hybrid bug") as error:
        agent.advance(max_steps=1)
    assert type(error.value) is ValueError
    assert not tools.calls and not agent._controller.children(root)
    assert not any(
        e.get("decision", {}).get("kind") == "rejected"
        for e in agent._controller.execution_trace
    )


def test_native_validation_and_partition_share_the_expected_exception_contract():
    for source in ["import os", "x = (lambda n: n)(1)", "x = [1]\nx[0] += 1"]:
        with pytest.raises(ScriptValidationError):
            execution_partition.validate_python(source)
    for source in ["if True:\n    x = 1", "for n in [1]:\n    x = n"]:
        with pytest.raises(ScriptValidationError):
            execution_partition.dependencies(ast.parse(source))


def test_application_serialized_input_errors_use_explicit_rejections():
    from tulga.adapters.appworld.directory import CapabilityDirectory
    from tulga.adapters.appworld.semantic_directory import SemanticDirectory

    directory = CapabilityDirectory(World())
    with pytest.raises(OperationPreparationError):
        directory.validate(
            "discover_actions", {"application": "missing", "offset": "0"}
        )
    # Avoid embedding/network initialization; only validate the explicit input contract.
    semantic = SemanticDirectory.__new__(SemanticDirectory)
    semantic.source = directory.source
    with pytest.raises(OperationPreparationError):
        semantic.validate("describe_actions", {"actions_json": "{broken"})
    with pytest.raises(OperationPreparationError):
        directory.source.map_reactive_output("{broken", {})
