"""No accumulation of unrelated collection-version facts in element paths."""

import ast
from copy import deepcopy
import json
from tulga.core.executor.script_interpreter import ScriptInterpreter
from tulga.core.information_manager import InformationView


def repeated(count):
    interpreter = ScriptInterpreter()
    values = []
    metadata = {"value_id": "list:0", "coverage": [], "provenance": {"sources": []}}
    histories = []
    for index in range(count):
        item = {
            "value_id": f"item:{index}",
            "coverage": [
                {
                    "path": ["n"],
                    "status": "partial" if index % 2 else "unknown",
                    "scope": {"query": "rows", "version": index},
                    "sources": [
                        {"value_id": "source", "version": index, "path": [index]}
                    ],
                }
            ],
        }
        before = deepcopy((metadata, item))
        updated = interpreter._metadata(
            ast.parse("append(rows, item)", mode="eval").body,
            {"rows": values, "item": {"n": index}},
            {"rows": metadata, "item": item},
        )
        assert (metadata, item) == before
        for old, new in zip(metadata["coverage"], updated["coverage"]):
            assert old == new
        values = [*values, {"n": index}]
        metadata = {**updated, "value_id": f"list:{index+1}"}
        histories.append(metadata)
    return metadata, histories


def test_append_coverage_growth_is_linear_and_preserves_distinct_sources():
    small, _ = repeated(32)
    large, _ = repeated(64)
    assert len(json.dumps(large)) < 2.5 * len(json.dumps(small))
    assert len(large["coverage"]) == 64
    assert {item["scope"]["version"] for item in large["coverage"]} == set(range(64))
    assert {item["status"] for item in large["coverage"]} == {"partial", "unknown"}
    # Every accumulator version is retained globally, not replicated per item.
    sources = large["provenance"]["sources"]
    assert {s["value_id"] for s in sources if s["value_id"].startswith("list:")} == {
        f"list:{i}" for i in range(64)
    }
    assert max(len(annotation["sources"]) for annotation in large["coverage"]) == 2


def test_append_path_sources_do_not_gain_later_versions_or_unrelated_items():
    final, histories = repeated(8)
    assert final["coverage"][0] == histories[0]["coverage"][0]
    assert final["coverage"][0]["path"] == [0, "n"]
    assert final["coverage"][-1]["path"] == [7, "n"]


def test_append_to_a_selected_compound_path_keeps_element_annotations():
    interpreter = ScriptInterpreter()
    metadata = {
        "container": {
            "value_id": "container:7",
            "coverage": [
                {
                    "path": ["rows", 0, "n"],
                    "status": "partial",
                    "scope": "query",
                    "sources": [{"value_id": "source:1", "version": 1, "path": [0]}],
                }
            ],
        },
        "item": {"value_id": "item:2", "coverage": []},
    }
    result = interpreter._metadata(
        ast.parse('append(container["rows"], item)', mode="eval").body,
        {"container": {"rows": [{"n": 1}]}, "item": {"n": 2}},
        metadata,
    )
    assert result["coverage"][0] == {
        **metadata["container"]["coverage"][0],
        "path": [0, "n"],
    }
    assert {"value_id": "container:7", "path": ["rows"]} in result["provenance"][
        "sources"
    ]


def projected_accumulator(count):
    metadata, _ = repeated(count)
    # Pending local assignments have metadata but no published identity yet.
    metadata.pop("value_id")
    view = InformationView(
        {"rows": metadata}, {"rows": [{"n": i} for i in range(count)]}
    )
    before = deepcopy(metadata)
    projected = view.metadata({"result": "$rows"})
    assert metadata == before
    assert projected["provenance"]["sources"] == metadata["provenance"]["sources"]
    assert projected["coverage"] == [
        {**a, "path": ["result", *a["path"]]} for a in metadata["coverage"]
    ]
    return projected


def test_packaging_unpublished_append_results_keeps_linear_metadata_growth():
    small, large = projected_accumulator(32), projected_accumulator(64)
    assert len(json.dumps(large)) < 2.5 * len(json.dumps(small))
    assert max(len(a["sources"]) for a in large["coverage"]) == 2


def test_nested_path_projection_preserves_versions_scopes_and_unknown_coverage():
    sources = [{"value_id": "source", "version": v, "path": [v]} for v in (1, 2)]
    descriptor = {
        "provenance": {"sources": sources},
        "coverage": [
            {
                "path": ["rows", i],
                "status": status,
                "scope": {"query": "q", "version": i},
                "sources": [sources[i]],
            }
            for i, status in enumerate(("partial", "unknown"))
        ],
    }
    # Include unrelated descriptors to catch accidental whole-frame fallback.
    descriptors = {
        f"unrelated_{i}": {
            "provenance": {"sources": [{"value_id": f"unrelated:{i}", "path": []}]}
        }
        for i in range(100)
    }
    descriptors["local"] = descriptor
    view = InformationView(descriptors, {"local": {"rows": [10, 20]}})
    result = view.metadata("$local.rows")
    assert result["provenance"]["sources"] == sources
    assert result["coverage"] == [
        {**a, "path": [i]} for i, a in enumerate(descriptor["coverage"])
    ]
    # Serialized/restored descriptors produce exactly the same projection.
    restored = InformationView(
        json.loads(json.dumps(descriptors)), {"local": {"rows": [10, 20]}}
    )
    assert restored.metadata("$local.rows") == result


def test_identity_projection_and_unknown_fallback_retain_source_evidence():
    source = {"value_id": "origin", "version": 7, "path": ["rows"]}
    descriptor = {"provenance": {"sources": [source]}, "coverage": []}
    view = InformationView({"rows": descriptor}, {"rows": [1]})
    result = view.metadata("$rows")
    assert result["coverage"] == [
        {"path": [], "status": "unknown", "scope": None, "sources": [source]}
    ]
    descriptor = {
        **descriptor,
        "value_id": "stored:1",
        "coverage": [
            {"path": [0], "status": "partial", "scope": "query", "sources": [source]}
        ],
    }
    stored = InformationView({"rows": descriptor}, {"rows": [1]}).metadata("$rows")
    assert stored["coverage"][0]["sources"] == [
        source,
        {"value_id": "stored:1", "path": []},
    ]
