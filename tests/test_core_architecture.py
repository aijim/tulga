"""Architectural boundaries and matched offline behavior of the installed core."""

import ast
from pathlib import Path
import subprocess
import sys

from tulga.contracts import Call, ExecuteProgram, Goal
from tulga.core import Controller, Operation, OperationRegistry
from tulga.core.context_constructor import DefaultContextConstructor
from tulga.core.response_grounding.grounding import ground_response
from tulga.core.response_grounding.preparation import resolve_child

ROOT = Path(__file__).resolve().parents[1]


def imports(path):
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                owner = (
                    str(path.relative_to(ROOT).with_suffix(""))
                    .replace("/", ".")
                    .removesuffix(".__init__")
                )
                base = (
                    owner.split(".")
                    if path.name == "__init__.py"
                    else owner.split(".")[:-1]
                )
                module = ".".join(
                    base[: len(base) - node.level + 1] + ([module] if module else [])
                )
            yield module


def test_package_dependency_directions():
    forbidden = (
        "experiments",
        "benchmarks",
        "benchmark",
        "workflows",
        "examples",
        "diagnostics",
        "simulator",
        "runtime",
        "agent",
        "actions",
        "context",
        "adapters",
    )
    for path in (ROOT / "tulga").rglob("*.py"):
        for module in imports(path):
            assert module.split(".")[0] not in forbidden, (path, module)
            if "core" in path.relative_to(ROOT / "tulga").parts:
                assert not module.startswith(
                    (
                        "tulga.adapters",
                        "tulga.capabilities",
                        "openai",
                        "appworld",
                        "pandas",
                    )
                ), (path, module)
            if "contracts" in path.relative_to(ROOT / "tulga").parts:
                assert not module.startswith(
                    (
                        "tulga.core",
                        "tulga.adapters",
                        "tulga.capabilities",
                        "tulga.storage",
                    )
                ), (path, module)
    for path in (ROOT / "tulga/core/response_grounding").glob("*.py"):
        assert all(
            not name.startswith(("tulga.core.executor", "tulga.core.controller"))
            for name in imports(path)
        )


def test_context_construction_does_not_mutate_persistent_information():
    controller = Controller()
    root = controller.submit(
        Goal("Inspect only", inputs={"records": [{"count": 7}]}), frame_id="root"
    )
    before = controller.snapshot()
    context = (
        DefaultContextConstructor()
        .with_execution_history(controller.snapshot)
        .build(
            controller.frame_view(controller.frames[root]),
            controller._information_view(root),
            None,
        )
    )
    context["inputs"]["records"][0]["count"] = 99
    assert controller.snapshot() == before


def test_grounding_and_reference_preparation_do_not_execute_operations():
    calls = []
    registry = OperationRegistry()
    registry.register(
        Operation(
            "consume", lambda args, ident: calls.append(args), {"data": "list[int]"}
        )
    )
    decision = ground_response(
        {"kind": "tool", "name": "consume", "arguments": {"data": "$records"}},
        {},
        registry,
    )
    controller = Controller()
    root = controller.submit(
        Goal("Ground only", inputs={"records": [2, 3]}), frame_id="root"
    )
    program, refs, metadata = resolve_child(
        decision, controller._information_view(root)
    )
    assert isinstance(decision, ExecuteProgram) and isinstance(program, Call)
    assert program.arguments["data"] == (2, 3)
    assert calls == []


def test_core_works_without_provider_benchmark_or_optional_sdks():
    script = """
import importlib.abc, sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'openai','appworld','tau2','pandas','pydantic','jsonschema','benchmarks','experiments','workflows','diagnostics'}:
            raise AssertionError('unexpected dependency: '+fullname)
sys.meta_path.insert(0, Block())
from tulga import TulgaAgent
from tulga.contracts import Call, ExecuteProgram, FinishGoal
from tulga.core import Operation, OperationRegistry
class Model:
    def decide(self, context):
        return FinishGoal({'result': 7}) if context['execution_records'] else ExecuteProgram(Call('value'))
registry=OperationRegistry()
registry.register(Operation('value',lambda args, ident: 7,{},'int'))
agent=TulgaAgent(Model(),registry)
root=agent.submit('Return seven',task_id='root')
agent.advance(max_steps=10)
assert agent.outputs(root)=={'result':7}
"""
    subprocess.run([sys.executable, "-c", script], cwd=ROOT, check=True)


def test_single_installable_package_and_no_obsolete_source_roots():
    try:
        import tomllib
    except ModuleNotFoundError:
        import tomli as tomllib

    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert config["tool"]["setuptools"]["packages"]["find"]["include"] == [
        "tulga",
        "tulga.*",
    ]
    assert config["project"]["dependencies"] == []
    from tulga import __version__

    assert config["project"]["version"] == __version__
    for old in ["runtime", "agent", "context", "actions", "adapters", "benchmark"]:
        assert not list((ROOT / old).rglob("*.py")), old
    assert not list((ROOT / "tulga").rglob("*.snapshot.json"))
