"""Credential literals remain redacted under ordinary local binding names."""

import ast
from copy import deepcopy
import json
from tulga.storage.redaction import redact

TOKEN = "eyJhbGciOiJub25lIn0.eyJzdWIiOiJzeW50aGV0aWMifQ.c3ludGhldGlj"


def test_jwt_aliases_in_structured_and_serialized_arguments():
    request = {
        "inputs": {"tok": TOKEN},
        "arguments_json": json.dumps({"ordinary_name": TOKEN}),
    }
    original = deepcopy(request)
    diagnostic = redact(request)
    assert request == original
    assert TOKEN not in json.dumps(diagnostic)
    assert json.loads(diagnostic["arguments_json"])["ordinary_name"] == "[REDACTED]"


def test_source_remains_parseable_and_reference_paths_are_not_rewritten():
    request = {"script": f'tok = {TOKEN!r}\nresult = inputs["tok"]\nreturn result'}
    original = deepcopy(request)
    diagnostic = redact(request)
    ast.parse(diagnostic["script"])
    assert TOKEN not in diagnostic["script"]
    assert (
        "inputs['tok']" in diagnostic["script"]
        or 'inputs["tok"]' in diagnostic["script"]
    )
    assert request == original


def test_noncredential_paths_and_identifiers_are_unchanged():
    value = {
        "reference": "$records[0].field",
        "value_id": "value:11",
        "url": "https://example.test/a.b.c",
    }
    assert redact(value) == value


def test_loop_and_remaining_sources_preserve_executable_references():
    source = "row = call('read', arguments_json=json_encode({'access_token': tok}))"
    value = {
        "loop": {"kind": "loop", "body": [source, "password = 'short'"]},
        "pending": {"kind": "statements", "remaining": [source]},
        "ordinary": "short",
    }
    original = deepcopy(value)
    diagnostic = redact(value)
    for fragment in [*diagnostic["loop"]["body"], *diagnostic["pending"]["remaining"]]:
        tree = ast.parse(fragment)
        assert not any(
            isinstance(node, ast.Name) and node.id == "REDACTED"
            for node in ast.walk(tree)
        )
    assert "'access_token': tok" in diagnostic["loop"]["body"][0]
    assert "short" not in json.dumps(diagnostic)
    assert value == original


def test_sensitive_result_name_does_not_make_operation_identifier_a_secret():
    source = "token = call('service__read', arguments_json=json_encode({'access_token': tok}))"
    value = {"kind": "loop", "body": [source], "operation": "service__read"}
    diagnostic = redact(value)
    assert diagnostic["operation"] == "service__read"
    tree = ast.parse(diagnostic["body"][0])
    invocation = tree.body[0].value
    assert invocation.args[0].value == "service__read"
    assert not any(
        isinstance(node, ast.Name) and node.id == "REDACTED" for node in ast.walk(tree)
    )
