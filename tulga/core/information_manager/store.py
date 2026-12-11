from dataclasses import dataclass, field
import json, re
from tulga.contracts import FrozenMap, thaw
from tulga.contracts.validation import DEFAULT_MAX_COLLECTION, validate_collection
from .coverage import validate_coverage, normalize_sources


def inferred_type(value):
    if isinstance(value, FrozenMap) or isinstance(value, dict):
        return "dict"
    if isinstance(value, (list, tuple)):
        return "list"
    return {str: "str", bool: "bool", int: "int", float: "number"}.get(
        type(value), "json"
    )


class DataStore:
    def __init__(self, *, max_collection=DEFAULT_MAX_COLLECTION):
        validate_collection([], max_collection)
        self.max_collection = max_collection
        self.entries = {}

    def validate(self, value, *, location="value"):
        validate_collection(value, self.max_collection, location=location)

    def add(self, value, provenance, data_type=None, coverage=()):
        self.validate(value)
        identity = f"value:{len(self.entries) + 1}"
        while identity in self.entries:
            identity = f"value:{int(identity.split(':')[1]) + 1}"
        provenance = thaw(provenance)
        if "sources" in provenance:
            provenance = {
                **provenance,
                "sources": normalize_sources(provenance["sources"]),
            }
        entry = {
            "value": value,
            "type": data_type or inferred_type(value),
            "provenance": provenance,
        }
        if coverage:
            entry["coverage"] = validate_coverage(value, coverage)
        self.entries[identity] = FrozenMap(entry)
        return identity

    def value(self, identity):
        return self.entries[identity]["value"]

    @classmethod
    def from_snapshot(cls, entries, *, max_collection=DEFAULT_MAX_COLLECTION):
        """Canonicalize metadata on restore without changing stored identities."""
        store = cls(max_collection=max_collection)
        for identity, raw in entries.items():
            entry = dict(raw)
            store.validate(entry["value"], location=f"snapshot value {identity}")
            provenance = thaw(entry["provenance"])
            if "sources" in provenance:
                provenance = {
                    **provenance,
                    "sources": normalize_sources(provenance["sources"]),
                }
            entry["provenance"] = provenance
            if "coverage" in entry:
                entry["coverage"] = validate_coverage(entry["value"], entry["coverage"])
            store.entries[identity] = FrozenMap(entry)
        return store

    def snapshot(self):
        return {identity: entry.to_dict() for identity, entry in self.entries.items()}


__all__ = ["inferred_type", "DataStore"]
