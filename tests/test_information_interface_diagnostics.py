"""Regression checks for recoverable structural errors and executable tool contracts."""

import json
from types import SimpleNamespace

import pytest

from tulga.adapters.appworld.backend import AppWorldBackend
from tulga.core.information_manager.paths import get_path
from tulga.capabilities.collections import transform_collection
from tulga.core.information_manager import InformationView
from tulga.core import FinishGoal, ExecuteProgram, Plan
from tulga import TulgaAgent


def test_wrong_wrapper_reports_binding_segment_and_available_structure():
    records = [
        {"value": {"parsed_output": {"path": "notes/a.md", "content": "exact text"}}}
    ]
    view = InformationView(
        bound_values={"reads": {"status": "completed", "value": {"reads": records}}}
    )
    with pytest.raises(ValueError) as exc:
        view.resolve("$reads.value.value.reads")
    message = str(exc.value)
    assert "binding $reads" in message and "path segment 1" in message
    assert 'object fields ["reads"]' in message
    assert "exact text" not in message and "notes/a.md" not in message
    assert view.resolve("$reads.value.reads") == records


def test_file_input_name_is_not_the_returned_field_name():
    view = InformationView(
        bound_values={
            "read": {
                "value": {
                    "parsed_output": {
                        "path": "notes/a.md",
                        "content": "private file contents",
                    }
                }
            }
        }
    )
    with pytest.raises(ValueError) as exc:
        view.resolve("$read.value.parsed_output.file_path")
    assert 'object fields ["path", "content"]' in str(exc.value)
    assert "path segment 2" in str(exc.value)
    assert "private file contents" not in str(exc.value)
    assert view.resolve("$read.value.parsed_output.path") == "notes/a.md"


@pytest.mark.parametrize("part", [-1, 2, True, "0"])
def test_bad_list_selector_reports_bound_without_changing_index_rules(part):
    with pytest.raises(ValueError, match="path segment 0.*list length 2"):
        get_path(["secret-one", "secret-two"], [part])
    assert get_path(["secret-one", "secret-two"], [0]) == "secret-one"


def test_scalar_and_unknown_binding_errors_do_not_echo_credential_values():
    view = InformationView(bound_values={"credentials": {"password": "short-secret"}})
    for reference in ("$credentials.password.missing", "$short_secret"):
        with pytest.raises(ValueError) as exc:
            view.resolve(reference)
        assert "short-secret" not in str(exc.value)
        assert "short_secret" not in str(exc.value)
    with pytest.raises(ValueError) as exc:
        get_path({"password": "short-secret"}, ["short-secret"])
    assert "short-secret" not in str(exc.value)


def test_structural_error_has_bounded_fields_and_does_not_echo_large_keys():
    value = {f"field_{i}": f"private-value-{i}" for i in range(1000)}
    value["x" * 1000] = "private-value"
    with pytest.raises(ValueError) as exc:
        get_path(value, ["missing"])
    assert len(str(exc.value)) < 500
    assert "other fields omitted" in str(exc.value)
    assert "private-value" not in str(exc.value)
    assert "x" * 1000 not in str(exc.value)


@pytest.mark.parametrize(
    "selector",
    ['row["value"]["parsed_output"]["file_path"]', "row.value.parsed_output.file_path"],
)
def test_failed_plan_exposes_structural_feedback_and_can_reuse_exact_input(selector):
    class Model:
        error = None

        def decide(self, context):
            count = context["execution_state"]["decision_count"]
            if count == 0:
                return ExecuteProgram(
                    Plan(
                        f"return {selector}",
                        inputs={
                            "row": {
                                "value": {
                                    "parsed_output": {
                                        "path": "notes/a.md",
                                        "content": "private text",
                                    }
                                }
                            },
                        },
                    )
                )
            if count == 1:
                self.error = context["execution_records"][-1]["error"]["message"]
                return ExecuteProgram(
                    Plan(
                        'return row["value"]["parsed_output"]["path"]',
                        inputs={
                            "row": {"value": {"parsed_output": {"path": "notes/a.md"}}},
                        },
                    )
                )
            return FinishGoal({})

    model = Model()
    agent = TulgaAgent(model, backend())
    root = agent.submit("Read a stored file path")
    agent.advance()
    assert agent.inspect(root)["status"] == "completed"
    assert "binding row" in model.error and "path segment 2" in model.error
    assert 'object fields ["path", "content"]' in model.error
    assert "private text" not in model.error and "notes/a.md" not in model.error
    children = agent._controller.children(root)
    assert children[-1].outputs["result"] == "notes/a.md"


class Docs(dict):
    def function_calling(self):
        return [
            {
                "function": {
                    "name": "file_system__show_file",
                    "description": "Read a file.",
                    "parameters": {
                        "type": "object",
                        "properties": {"file_path": {"type": "string"}},
                    },
                }
            }
        ]


def backend():
    docs = Docs(
        file_system={
            "show_file": {
                "response_schemas": {
                    "success": {
                        "path": "PLACEHOLDER_PATH",
                        "content": "PLACEHOLDER_CONTENT",
                        "file_id": 1,
                    },
                    "failure": {"message": "PLACEHOLDER_FAILURE"},
                }
            }
        }
    )
    return AppWorldBackend(SimpleNamespace(task=SimpleNamespace(api_docs=docs)))


def test_published_response_contract_is_derived_from_authorized_api_documentation():
    adapter = backend()
    capability = next(
        c for c in adapter.list_capabilities() if c["name"] == "file_system__show_file"
    )
    description = capability["description"]
    shape = json.JSONDecoder().raw_decode(
        description.split("(illustrative, not observed data): ", 1)[1]
    )[0]
    assert shape == {"path": "string", "content": "string", "file_id": "integer"}
    assert "PLACEHOLDER_" not in description
    assert adapter.validate(
        "file_system__show_file", {"arguments_json": '{"file_path":"a.md"}'}
    )
    with pytest.raises(ValueError, match="unsupported API arguments: path"):
        adapter.validate(
            "file_system__show_file", {"arguments_json": '{"path":"a.md"}'}
        )


def test_documented_collection_forms_execute_with_declared_semantics():
    description = next(
        c for c in backend().list_capabilities() if c["name"] == "transform_collection"
    )["description"]
    text = description.split("Accepted forms: ", 1)[1].split(
        "Set-operation path defaults", 1
    )[0]
    decoder = json.JSONDecoder()
    examples = []
    while "{" in text:
        text = text[text.index("{") :]
        value, end = decoder.raw_decode(text)
        examples.append(value)
        text = text[end:]
    inputs = {
        "pluck": ([{"ids": [1, 2]}, {"ids": [2, 3]}], [], [1, 2, 2, 3]),
        "unique": ([2, 1, 2], [], [2, 1]),
        "union": ([1, 2], [[2, 3]], [1, 2, 3]),
        "intersection": ([{"id": 1}, {"id": 2}], [[2]], [{"id": 2}]),
        "difference": ([{"id": 1}, {"id": 2}], [[2]], [{"id": 1}]),
        "filter": ([{"liked": True}, {"liked": False}], [], [{"liked": True}]),
        "sort": ([3, 1, 2], [], [1, 2, 3]),
        "take": ([1, 2, 3, 4, 5, 6], [], [1, 2, 3, 4, 5]),
        "select": (
            [{"id": 1, "title": "A", "extra": True}],
            [],
            [{"id": 1, "title": "A"}],
        ),
        "count": ([1, 2, 3], [], 3),
    }
    assert {example["op"] for example in examples} == inputs.keys()
    for example in examples:
        data, others, expected = inputs[example["op"]]
        assert transform_collection(data, others, [example]) == expected
