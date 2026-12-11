"""Diagnostic masking must preserve snapshot identities, not secret payloads."""

from copy import deepcopy
import json
import pytest
from tulga.storage.redaction import redact, diagnostic_record


def snapshot():
    return {
        "version": 1,
        "programs": {"p": {}},
        "frames": {
            "f": {
                "program_id": "p",
                "bindings": {"token": "value:11"},
                "input_refs": {"token": "value:11"},
                "output_refs": {"token": "value:11"},
                "partial_output_refs": {"token": "value:11"},
                "inputs": {"token": "genuine-secret"},
                "execution_records": [{"output_refs": {"token": "value:11"}}],
            }
        },
        "data_store": {
            "value:11": {"value": "genuine-secret", "type": "str"},
            "value:118": {
                "value": {
                    "kind": "descriptive_failure_evidence",
                    "executable": False,
                    "frame_id": "f",
                    "program_ref": "p",
                    "completed": [{"output_refs": {"token": "value:11"}}],
                },
                "provenance": {
                    "computation": {"inputs": {"token": "value:11"}},
                    "sources": [{"value_id": "value:11"}],
                },
            },
        },
        "execution_trace": [
            {
                "frame_id": "f",
                "kind": "failed",
                "partial_outputs": {
                    "__failure_evidence": "value:118",
                    "token": "value:11",
                },
            },
            {"frame_id": "f", "kind": "completed", "outputs": {"token": "value:11"}},
        ],
        "pending_resume_events": {
            "f": {
                "output_refs": {"token": "value:11"},
                "outputs": {"token": "genuine-secret"},
            }
        },
    }


@pytest.mark.parametrize("wrapper", ["root", "record", "serialized"])
def test_snapshot_reference_graph_survives_masking_without_collecting_ids(wrapper):
    original = snapshot()
    payload = original if wrapper == "root" else {"runtime_snapshot": original}
    if wrapper == "serialized":
        payload = {"arguments_json": json.dumps(payload)}
    before = deepcopy(payload)
    result = redact(payload)
    assert payload == before
    assert "genuine-secret" not in json.dumps(result)
    if wrapper == "serialized":
        result = json.loads(result["arguments_json"])
    if wrapper != "root":
        result = result["runtime_snapshot"]
    assert result["frames"]["f"]["bindings"]["token"] == "value:11"
    assert result["frames"]["f"]["input_refs"]["token"] == "value:11"
    assert result["frames"]["f"]["output_refs"]["token"] == "value:11"
    assert result["frames"]["f"]["partial_output_refs"]["token"] == "value:11"
    assert (
        result["execution_trace"][0]["partial_outputs"]["__failure_evidence"]
        == "value:118"
    )
    assert result["execution_trace"][1]["outputs"]["token"] == "value:11"
    assert result["pending_resume_events"]["f"]["output_refs"]["token"] == "value:11"
    evidence = result["data_store"][
        result["execution_trace"][0]["partial_outputs"]["__failure_evidence"]
    ]["value"]
    assert evidence["completed"][0]["output_refs"]["token"] == "value:11"
    assert (
        result["data_store"]["value:118"]["provenance"]["computation"]["inputs"][
            "token"
        ]
        == "value:11"
    )
    assert (
        result["data_store"]["value:118"]["provenance"]["sources"][0]["value_id"]
        == "value:11"
    )


def test_id_shaped_actual_credentials_are_not_globally_exempt():
    source = snapshot()
    source["frames"]["f"]["inputs"]["token"] = "value:11"
    source["data_store"]["value:11"]["value"] = {"token": "value:11"}
    source["data_store"]["application"] = {"value": {"bindings": {"token": "value:11"}}}
    source["pending_resume_events"]["f"]["partial_outputs"] = {"token": "value:11"}
    result = redact(source)
    assert result["frames"]["f"]["bindings"]["token"] == "value:11"
    assert result["frames"]["f"]["inputs"]["token"] == "[REDACTED]"
    assert result["data_store"]["value:11"]["value"]["token"] == "[REDACTED]"
    assert (
        result["data_store"]["application"]["value"]["bindings"]["token"]
        == "[REDACTED]"
    )
    assert (
        result["pending_resume_events"]["f"]["partial_outputs"]["token"] == "[REDACTED]"
    )
    assert (
        redact({"bindings": {"token": "value:11"}})["bindings"]["token"] == "[REDACTED]"
    )


def test_sensitive_payload_changes_still_mark_diagnostic_nonreplayable():
    record = diagnostic_record({"runtime_snapshot": snapshot()})
    assert record["_record_evidence"]["exact_replay"] is False
    assert record["_record_evidence"]["exact_copy"] is False


def test_unknown_identity_in_reference_map_is_not_exempted():
    source = snapshot()
    source["frames"]["f"]["bindings"]["token"] = "not-a-known-store-id"
    assert redact(source)["frames"]["f"]["bindings"]["token"] == "[REDACTED]"
