"""Offline regressions for the confirmed dev10 defects; no paid model calls."""

import ast
from copy import deepcopy
import json
import os
from pathlib import Path
import pytest

from tulga.contracts import Call, Goal, Plan, FrozenMap, thaw
from tulga.contracts.models import ModelResponse
from tulga.core import (
    Controller,
    Operation,
    OperationExecutor,
    OperationRegistry,
    ScriptInterpreter,
)
from tulga.core.executor.native_python import NativePythonExecutor
from tulga.adapters.python import SandboxedPythonProcess
from tulga.core.information_manager import (
    DataStore,
    InformationView,
    normalize_coverage,
    normalize_sources,
    project_coverage,
    unknown_metadata,
)
from tulga.storage.redaction import redact, diagnostic_record
from tulga.storage.inference import GuardedClient
from tulga.storage.snapshots import write_snapshot


def source(identity="value:one", path=None, **extra):
    return {"value_id": identity, "path": [] if path is None else path, **extra}


def annotation(status="partial", path=None, scope="query:records", sources=None):
    return {
        "path": [] if path is None else path,
        "status": status,
        "scope": scope,
        "sources": [source()] if sources is None else sources,
    }


def append_replay(size):
    interpreter = ScriptInterpreter()
    env = {"items": [], "row": None}
    metadata = {
        "items": {
            "value_id": "value:empty",
            "coverage": [annotation("unknown", scope=None, sources=[])],
            "provenance": {"sources": []},
        }
    }
    expression = ast.parse("append(items, row)", mode="eval").body
    for index in range(size):
        origin = source("value:observations", [index], version=1)
        env["row"] = index
        metadata["row"] = {
            "coverage": [annotation("unknown", sources=[origin])],
            "provenance": {"sources": [origin]},
        }
        derived = interpreter._metadata(expression, env, metadata)
        env["items"] = interpreter._expression(expression, env)
        metadata["items"] = derived
    return env, metadata["items"]


def test_full_source_records_preserve_versions_paths_and_scopes():
    facts = [
        source(version=1),
        source(version=2),
        source(path=[0]),
        source(scope="left"),
        source(scope="right"),
        source(version=True),
        source(version=1.0),
    ]
    original = deepcopy(facts)
    assert normalize_sources(facts + facts) == facts
    assert facts == original
    assert normalize_sources([{"value_id": "value:one"}, source()]) == [source()]
    claims = [
        annotation(status, path, scope, facts + facts)
        for status in ["complete", "partial", "unknown", "not_applicable"]
        for path in [[], ["rows", 0]]
        for scope in ["query:left", "query:right"]
    ]
    result = normalize_coverage(claims + claims)
    assert len(result) == len(claims)
    assert all(len(c["sources"]) == len(facts) for c in result)
    assert (
        len(
            normalize_coverage(
                [annotation(sources=facts), annotation(sources=list(reversed(facts)))]
            )
        )
        == 1
    )


def test_nested_compound_coverage_projection_preserves_meaning_and_immutability():
    payload = {"rows": [{"amount": 5}, {"amount": 8}]}
    coverage = [
        annotation("partial", ["rows"], "query:rows", [source(version=1)] * 4),
        annotation(
            "unknown",
            ["rows", 1, "amount"],
            "query:amount",
            [source("value:other", version=2)] * 3,
        ),
    ]
    original = deepcopy(coverage)
    store = DataStore()
    identity = store.add(payload, {"sources": [source()] * 3}, coverage=coverage)
    assert coverage == original
    entry = store.entries[identity]
    assert len(entry["provenance"]["sources"]) == 1
    selected = project_coverage(entry["coverage"], ["rows", 1, "amount"])
    assert {(c["status"], c["scope"]) for c in selected} == {
        ("partial", "query:rows"),
        ("unknown", "query:amount"),
    }
    with pytest.raises(TypeError):
        entry["coverage"][0]["status"] = "complete"
    assert thaw(store.value(identity)) == payload


def test_append_has_no_cubic_duplicate_reference_growth():
    counts = []
    for size in (12, 24, 48):
        env, metadata = append_replay(size)
        assert env["items"] == list(range(size))
        references = 0
        for claim in metadata["coverage"]:
            assert len(claim["sources"]) == len(normalize_sources(claim["sources"]))
            references += len(claim["sources"])
        assert len(metadata["provenance"]["sources"]) == len(
            normalize_sources(metadata["provenance"]["sources"])
        )
        assert references <= (size + 1) ** 2
        counts.append(references)
    assert counts[-1] < 4.2 * counts[-2]  # cubic duplication would approach 8x.


def test_collection_derivation_keeps_partial_unknown_scopes_and_distinct_versions():
    facts = {
        "left": {
            "value_id": "value:left:v1",
            "coverage": [annotation("partial", scope="query:left")],
            "provenance": {"sources": [source(version=1)] * 3},
        },
        "right": {
            "value_id": "value:right:v2",
            "coverage": [annotation("unknown", scope="query:right")],
            "provenance": {"sources": [source(version=2)] * 3},
        },
    }
    derived = unknown_metadata(facts)
    assert {c["scope"] for c in derived["coverage"]} == {"query:left", "query:right"}
    assert all(c["status"] == "unknown" for c in derived["coverage"])
    assert {
        s.get("version") for s in derived["provenance"]["sources"] if "version" in s
    } == {1, 2}


def test_single_reference_never_visits_unrelated_metadata_or_payload():
    class Unrelated(dict):
        def items(self):
            raise AssertionError("unrelated metadata reconstructed")

        def get(self, *a):
            raise AssertionError("unrelated metadata inspected")

    class UnrelatedPayload(list):
        def __iter__(self):
            raise AssertionError("unrelated payload traversed")

    metadata = {
        "small": {"value_id": "value:small", "coverage": [annotation("unknown")]},
        "large": Unrelated({"coverage": "sentinel"}),
    }
    result = ScriptInterpreter()._metadata(
        ast.Name("small", ast.Load()),
        {"small": 7, "large": UnrelatedPayload([1] * 10000)},
        metadata,
    )
    assert result["provenance"]["sources"] == [source("value:small")]


def test_canonical_metadata_survives_controller_snapshot_restoration(tmp_path):
    registry = OperationRegistry()
    registry.register(
        Operation(
            "rows",
            lambda args, ident: [1, 2],
            {},
            "list",
            output_metadata=lambda *args: {
                "coverage": [annotation(sources=[source(version=1)] * 5)]
            },
        )
    )
    mechanisms = {Call: OperationExecutor(registry), Plan: ScriptInterpreter()}
    c = Controller(mechanisms)
    root = c.submit(
        Plan(
            'rows = call("rows")\nresult = []\nfor row in rows:\n    result = append(result, row)\nreturn result'
        )
    )
    c.run(50)
    snapshot = c.snapshot()
    restored = Controller.from_snapshot(json.loads(json.dumps(snapshot)), mechanisms)
    assert restored.snapshot() == snapshot
    assert restored.frames[root].outputs["result"] == (1, 2)
    for entry in restored.data_store.entries.values():
        for claim in entry.get("coverage", ()):
            assert len(claim["sources"]) == len(normalize_sources(claim["sources"]))
    path = tmp_path / "snapshot.json"
    restored.save(path)
    assert path.stat().st_mode & 0o777 == 0o600


def hybrid():
    mechanism = ScriptInterpreter(
        native_python=NativePythonExecutor(SandboxedPythonProcess())
    )
    probe = SandboxedPythonProcess()("x = 1", {}, ("x",))
    if probe.get("error"):
        pytest.skip(
            "filtered worker unavailable; separate fail-closed tests remain active"
        )
    return mechanism


def execute(script, mechanism, inputs=None):
    registry = OperationRegistry()
    calls = []

    def echo(args, ident):
        calls.append(args["arguments_json"])
        return json.loads(args["arguments_json"])

    registry.register(Operation("echo", echo, {"arguments_json": "str"}, "json"))
    c = Controller({Plan: mechanism, Call: OperationExecutor(registry)})
    root = c.submit(Plan(script, inputs or {}))
    c.run(100)
    return c.frames[root], calls


@pytest.mark.parametrize(
    "expression",
    [
        'json_encode({"n": len(items)})',
        'json_encode({"n": items[0].get("n", 0)})',
        "json_encode(append([], len(items)))",
        'json_encode({"s": concat_text("n=", "3"), "n": len(items)})',
        'json_encode({"s": replace_text("A", "A", "B"), "n": len(items)})',
    ],
)
def test_native_expressions_compose_inside_existing_managed_helpers(expression):
    interpreter = hybrid()
    script = f'result = call("echo", arguments_json={expression})\nreturn result'
    interpreter.validate(script)
    frame, calls = execute(script, interpreter, {"items": [{"n": 3}]})
    assert frame.status == "completed", frame.error
    assert len(calls) == 1


@pytest.mark.parametrize(
    "script",
    [
        "x = 1 + 2\nreturn x",
        "x = (1, 2)\nreturn x",
        "x = (1, 2)\nother = 3\nreturn x == (1, 2)",
        "xs = [(1, 2)]\nother = 3\nreturn xs[0] == (1, 2)",
        "total = 0\nfor item in (1, 2):\n    total = total + item\nreturn total",
        'x = {"n": 7}\nreturn x.n',
        "xs = []\nfor x in items:\n    xs = append(xs, x)\nreturn xs",
        'return json_encode({"x": append(items, 3)})',
        'x = call("echo", arguments_json=json_encode({"n": 3}))\nreturn x',
        'if True:\n    return replace_text("abc", "b", "d")\nreturn "never"',
    ],
)
def test_managed_hybrid_differential_admission_and_outcomes(script):
    managed, filtered = ScriptInterpreter(), hybrid()
    managed.validate(script)
    filtered.validate(script)
    a, ac = execute(script, managed, {"items": [1, 2]})
    b, bc = execute(script, filtered, {"items": [1, 2]})
    assert a.status == b.status == "completed"
    assert a.outputs == b.outputs and ac == bc


@pytest.mark.parametrize(
    "script",
    [
        'x = json_encode(call("echo", arguments_json="{}"))\nreturn x',
        'x = json_encode({"n": open("/etc/passwd")})\nreturn x',
        'x = json_encode({"n": items.append(1)})\nreturn x',
        "alias = call\nreturn alias",
        "import os\nreturn 1",
    ],
)
def test_composition_does_not_weaken_unsafe_or_invocation_checks(script):
    with pytest.raises((ValueError, SyntaxError)):
        hybrid().validate(script)


@pytest.mark.parametrize(
    "script",
    [
        'r = json_encode({"access_token": login.get("value", {}).get("parsed_output", {}).get("access_token")})\nreturn r',
        "password = source['password']\nreturn password",
        'r = json_encode({"x": {"access_token": login["value"]["parsed_output"]["access_token"]}})\nreturn r',
    ],
)
def test_expression_references_are_preserved_exactly_in_diagnostic_source(script):
    assert redact({"script": script}) == {"script": script}
    assert (
        diagnostic_record({"script": script})["_record_evidence"]["exact_copy"] is True
    )


@pytest.mark.parametrize(
    "script",
    [
        'password = "tiny"\nreturn password',
        "r = {'password': 'a\\\"b', 'safe': 'ok'}\nreturn r",
        'r = {"password": "pre" + "tiny"}\nreturn r',
        'password = f"pre-{x}-tiny"\nreturn password',
        'password: str = "tiny"\nreturn password',
        "# password=tiny\nreturn 1",
        "x = plan('password = \"tiny\"\\nreturn password')\nreturn x",
        'x = {"arguments_json": \'{"password":"tiny"}\'}\nreturn x',
    ],
)
def test_secret_source_remains_valid_but_marked_non_replayable(script):
    ast.parse(script)
    result = diagnostic_record({"script": script})
    assert "tiny" not in result["script"] and 'a\\"b' not in result["script"]
    ast.parse(result["script"])
    assert result["_record_evidence"]["exact_replay"] is False
    assert result["_record_evidence"]["limitations"]
    assert result["script"] != script


def test_quoting_escaping_nested_serialization_and_no_request_mutation():
    original = {
        "arguments": json.dumps(
            {"script": 'x = {"password": "tiny", "safe": "\\\\\\""}\nreturn x'}
        )
    }
    before = deepcopy(original)
    cleaned = diagnostic_record(original)
    ast.parse(json.loads(cleaned["arguments"])["script"])
    assert "tiny" not in json.dumps(cleaned)
    assert original == before


def test_private_exact_replay_is_opt_in_and_byte_faithful(tmp_path):
    prompt = " " + json.dumps({"script": 'password = "tiny"\nreturn password'}) + " \n"
    assert json.loads(prompt)["script"] == 'password = "tiny"\nreturn password'
    args = json.dumps({"script": 'password = "tiny"\nreturn password'})

    class Model:
        def complete_tools(self, received, tools):
            assert received == prompt
            return ModelResponse(
                "",
                raw={"output": [{"arguments": args}]},
                tool_calls=[{"name": "execute_plan", "arguments": args}],
            )

    client = GuardedClient(
        Model(),
        record_dir=tmp_path / "diagnostic",
        replay_record_dir=tmp_path / "private",
    )
    client.complete_tools(prompt, [])
    diagnostic = [json.loads(line) for line in client.path.read_text().splitlines()]
    raw = [json.loads(line) for line in client.replay_path.read_text().splitlines()]
    assert raw[0]["request"]["prompt"] == prompt
    assert raw[1]["tool_calls"][0]["arguments"] == args
    assert "tiny" not in client.path.read_text()
    assert all(r["_record_evidence"]["private_replay_available"] for r in diagnostic)
    assert client.replay_path.stat().st_mode & 0o777 == 0o600
    assert client.replay_path.parent.stat().st_mode & 0o777 == 0o700
    assert GuardedClient(Model(), record_dir=tmp_path / "default").replay_path is None


def test_raw_replay_rejects_public_directories_and_snapshot_files_are_private(tmp_path):
    public = tmp_path / "public"
    public.mkdir(mode=0o755)
    with pytest.raises(ValueError, match="private"):
        GuardedClient(
            object(), record_dir=tmp_path / "diagnostic", replay_record_dir=public
        )
    path = tmp_path / "sensitive.json"
    path.write_text("old")
    path.chmod(0o644)
    write_snapshot(path, {"password": "synthetic-sensitive"})
    assert json.loads(path.read_text()) == {"password": "synthetic-sensitive"}
    assert path.stat().st_mode & 0o777 == 0o600


def test_source_literals_are_redacted_when_repeated_in_sibling_diagnostics():
    result = diagnostic_record(
        {"script": 'password = "tiny"\nreturn password', "error": "password was tiny"}
    )
    assert "tiny" not in json.dumps(result)
    ast.parse(result["script"])


def test_existing_reserved_name_restriction_has_explicit_safety_reason():
    script = "len = 3\nreturn len"
    ScriptInterpreter().validate(script)
    with pytest.raises(ValueError, match="shadows a reserved function"):
        hybrid().validate(script)


def test_new_helper_admission_keeps_short_circuit_semantics():
    frame, calls = execute(
        'return json_encode({"n": False and len(missing)})', hybrid()
    )
    assert frame.status == "completed" and frame.outputs["result"] == '{"n": false}'
    assert calls == []


def test_public_diagnostic_marks_previously_redacted_sources_non_replayable():
    result = diagnostic_record({"script": 'password = "[REDACTED]"\nreturn password'})
    assert result["_record_evidence"]["exact_replay"] is False


def test_changed_snapshot_provenance_does_not_alias_old_value():
    store = DataStore()
    coverage = [annotation(sources=[source(version=1)] * 3)]
    first = store.add([1], {"sources": [source(version=1)] * 3}, coverage=coverage)
    prior = store.snapshot()[first]
    second = store.add(
        [1, 2], {"sources": [source(first, version=2)]}, coverage=coverage
    )
    assert first != second and store.snapshot()[first] == prior
    coverage[0]["sources"][0]["version"] = 99
    assert store.entries[first]["coverage"][0]["sources"][0]["version"] == 1


@pytest.mark.parametrize(
    "expression,expected_keys",
    [
        ("r", {"status", "value"}),
        ('r["value"]', {"api", "execution_id", "output", "parsed_output"}),
        ('r["value"]["parsed_output"]', {"record_id"}),
    ],
)
def test_call_plan_information_python_and_context_representations(
    expression, expected_keys
):
    from types import SimpleNamespace
    from tulga import TulgaAgent
    from tulga.contracts import ExecuteProgram, FinishGoal
    from tulga.adapters.appworld.backend import AppWorldBackend

    class World:
        def __init__(self):
            self.task = SimpleNamespace(
                api_docs=SimpleNamespace(
                    function_calling=lambda: [
                        {
                            "function": {
                                "name": "service__read",
                                "description": "Read",
                                "parameters": {"type": "object", "properties": {}},
                            }
                        }
                    ]
                )
            )

        def execute(self, code):
            return '{"record_id":7}'

    class Model:
        def __init__(self):
            self.contexts = []

        def decide(self, context):
            self.contexts.append(context)
            if context["execution_records"]:
                return FinishGoal({"result": "done"})
            return ExecuteProgram(
                Plan(
                    'r = call("service__read", arguments_json="{}")\nreturn '
                    + expression
                )
            )

    model = Model()
    agent = TulgaAgent(model, AppWorldBackend(World()))
    root = agent.submit("Inspect logical shapes")
    agent.advance(max_steps=20)
    c = agent._controller
    plan = c.children(root)[0]
    call = c.children(plan.id)[0]
    original = thaw(c.data_store.value(call.output_refs["result"]))
    assert set(original) == {"status", "value"}
    result = thaw(c.data_store.value(plan.output_refs["result"]))
    assert set(result) == expected_keys
    binding = next(
        name
        for name, identity in c.frames[root].bindings.items()
        if identity == plan.output_refs["result"]
    )
    assert c._information_view(root).resolve("$" + binding) == result
    assert model.contexts[-1]["information"][binding]["value"] == result
    assert result == (
        original
        if expression == "r"
        else original["value"] if expression == 'r["value"]' else {"record_id": 7}
    )


@pytest.mark.parametrize("status", ["completed", "failed", "domain_status"])
def test_arbitrary_application_dictionary_is_never_implicitly_unwrapped(status):
    registry = OperationRegistry()
    payload = {"status": status, "value": {"keep": "payload"}}
    registry.register(Operation("domain", lambda args, ident: payload, {}, "dict"))
    c = Controller({Call: OperationExecutor(registry), Plan: ScriptInterpreter()})
    root = c.submit(Plan('r = call("domain")\nreturn r'))
    c.run(10)
    assert thaw(c.frames[root].outputs["result"]) == payload


def test_old_snapshot_duplicate_metadata_is_canonicalized_without_identity_changes():
    c = Controller()
    root = c.submit(Goal("Restore", inputs={"items": [1, 2]}))
    snapshot = c.snapshot()
    identity = snapshot["frames"][root]["bindings"]["items"]
    source_facts = [source(version=1), source(version=2), source(version=1)]
    snapshot["data_store"][identity]["coverage"] = [
        annotation(sources=source_facts)
    ] * 3
    snapshot["data_store"][identity]["provenance"]["sources"] = source_facts
    raw = deepcopy(snapshot)
    restored = Controller.from_snapshot(snapshot)
    assert snapshot == raw
    entry = restored.data_store.entries[identity]
    assert restored.frames[root].bindings["items"] == identity
    assert thaw(entry["value"]) == [1, 2]
    assert len(entry["coverage"]) == 1 and len(entry["coverage"][0]["sources"]) == 2
    assert len(entry["provenance"]["sources"]) == 2
    assert (
        Controller.from_snapshot(restored.snapshot()).snapshot() == restored.snapshot()
    )


def test_private_replay_never_follows_symlinks_or_appends_public_files(tmp_path):
    class Model:
        called = False

        def complete(self, prompt):
            self.called = True
            return ModelResponse("unused")

    model = Model()
    client = GuardedClient(
        model, record_dir=tmp_path / "diag", replay_record_dir=tmp_path / "raw"
    )
    target = tmp_path / "public.txt"
    target.write_text("sentinel")
    client.replay_path.symlink_to(target)
    with pytest.raises(OSError):
        client.complete("private request")
    assert target.read_text() == "sentinel" and not model.called
    client.replay_path.unlink()
    client.replay_path.write_text("sentinel")
    client.replay_path.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        client.complete("private request")
    assert client.replay_path.read_text() == "sentinel" and not model.called


def test_unparseable_secret_bearing_source_is_omitted_not_misrepresented():
    result = diagnostic_record({"script": 'password = "tiny'})
    assert "tiny" not in result["script"]
    assert "source omitted" in result["script"]
    assert result["_record_evidence"]["exact_replay"] is False


def test_fidelity_distinguishes_unchanged_copy_from_attested_execution_replay():
    result = diagnostic_record({"value": "[REDACTED]"})
    assert result["_record_evidence"]["exact_copy"] is True
    assert result["_record_evidence"]["exact_replay"] is False
    assert "existing_redaction_marker" in result["_record_evidence"]["limitations"][0]


def test_secret_outside_literal_is_omitted_instead_of_leaked_or_rewritten(monkeypatch):
    secret = "sk-" + "x" * 24
    script = "password = " + secret + "\nreturn password"
    ast.parse(script)  # Python parses the unquoted key as subtraction/names.
    result = diagnostic_record({"script": script})
    assert secret not in result["script"] and "source omitted" in result["script"]
    assert result["_record_evidence"]["exact_replay"] is False


def test_canonicalization_accepts_nested_immutable_scope_and_source_attributes():
    scope = FrozenMap({"query": "all records", "version": 2})
    fact = source(version=2, query=scope)
    claims = [annotation("partial", scope=scope, sources=[fact, fact])]
    store = DataStore()
    identity = store.add([1], {"sources": [fact, fact]}, coverage=claims)
    entry = store.entries[identity]
    assert entry["coverage"][0]["scope"] == scope
    assert len(entry["coverage"][0]["sources"]) == 1
    assert entry["coverage"][0]["sources"][0]["query"] == scope
    assert len(entry["provenance"]["sources"]) == 1
