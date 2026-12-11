from dataclasses import dataclass, field
import json, re
from tulga.contracts import FrozenMap, thaw
from .paths import get_path


def _key(value):
    # Full JSON records: do not collapse different versions, scopes, bool/int
    # payloads or optional source attributes merely because identities match.
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=thaw
    )


def normalize_sources(sources):
    """Stable set semantics for source facts; inputs are never mutated."""
    if not isinstance(sources, (list, tuple)):
        raise ValueError("coverage sources must identify stored values and paths")
    result, seen = [], set()
    for raw in sources:
        source = thaw(raw)
        if (
            not isinstance(source, dict)
            or not isinstance(source.get("value_id"), str)
            or not isinstance(source.get("path", []), list)
        ):
            raise ValueError("coverage sources must identify stored values and paths")
        source = {**source, "path": source.get("path", [])}
        key = _key(source)
        if key not in seen:
            seen.add(key)
            result.append(source)
    return result


def normalize_coverage(annotations):
    """Canonical immutable facts, with no merging of different coverage claims."""
    result, seen = [], set()
    for raw in annotations or ():
        item = thaw(raw)
        if not isinstance(item, dict) or set(item) - {
            "path",
            "status",
            "scope",
            "sources",
        }:
            raise ValueError("invalid coverage annotation")
        path = item.get("path", [])
        if not isinstance(path, list) or any(
            not (isinstance(key, str) or type(key) is int and key >= 0) for key in path
        ):
            raise ValueError("invalid coverage path")
        if item.get("status") not in {
            "complete",
            "partial",
            "unknown",
            "not_applicable",
        }:
            raise ValueError("invalid coverage status")
        if item["status"] in {"complete", "partial"} and not item.get("scope"):
            raise ValueError(
                "complete/partial coverage requires an explicit source scope"
            )
        item = {
            "path": path,
            "status": item["status"],
            "scope": item.get("scope"),
            "sources": normalize_sources(item.get("sources", [])),
        }
        # Source ordering is presentation, not a different dependency claim.
        key = _key({**item, "sources": sorted(item["sources"], key=_key)})
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def validate_coverage(value, annotations):
    annotations = normalize_coverage(annotations)
    for item in annotations:
        try:
            get_path(thaw(value), item["path"])
        except ValueError as exc:
            raise ValueError(f"coverage.path: {exc}") from exc
    return annotations


def project_coverage(annotations, path):
    result = []
    path = list(path)
    for item in normalize_coverage(annotations):
        origin = item["path"]
        if path[: len(origin)] == origin:
            result.append({**item, "path": []})
        elif origin[: len(path)] == path:
            result.append({**item, "path": origin[len(path) :]})
    return normalize_coverage(result)


def unknown_metadata(metadata):
    """An unsupported derivation retains source facts without claiming completeness."""
    sources, annotations = [], []
    for entry in metadata.values():
        entry = thaw(entry)
        if entry.get("value_id") is not None:
            sources.append({"value_id": entry["value_id"], "path": []})
        sources.extend(entry.get("provenance", {}).get("sources", []))
        annotations.extend(
            {**a, "path": [], "status": "unknown"} for a in entry.get("coverage", [])
        )
    return {
        "provenance": {"sources": normalize_sources(sources)},
        "coverage": normalize_coverage(
            annotations
            or [
                {"path": [], "status": "unknown", "scope": None},
            ]
        ),
    }


__all__ = [
    "normalize_sources",
    "normalize_coverage",
    "validate_coverage",
    "project_coverage",
    "unknown_metadata",
]
