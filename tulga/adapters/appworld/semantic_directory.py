"""Experimental embedding search and batched contracts over authorized APIs."""

from tulga.contracts.validation import OperationPreparationError

import json, math, time
from tulga.adapters.appworld.directory import CapabilityDirectory


class SemanticDirectory(CapabilityDirectory):
    def __init__(self, world, client):
        super().__init__(world)
        self.client = client
        self.names = sorted(self.source.docs)
        self.discovered = {}
        self.embedding_calls = []
        texts = [
            name + " " + self.source.docs[name]["description"] for name in self.names
        ]
        self.vectors = self._embed(texts, "index")

    def _embed(self, texts, purpose):
        start = time.monotonic()
        r = self.client.embeddings.create(
            model="text-embedding-3-small", input=texts, encoding_format="float"
        )
        usage = r.usage.model_dump() if r.usage else None
        self.embedding_calls.append(
            {
                "purpose": purpose,
                "usage": usage,
                "latency_seconds": time.monotonic() - start,
            }
        )
        return [v.embedding for v in sorted(r.data, key=lambda x: x.index)]

    def list_capabilities(self):
        return super().list_capabilities() + [
            {
                "name": "search_actions",
                "description": "Search authorized action names and descriptions by meaning; returns up to eight candidates. Use multiple queries if needed.",
                "inputs": {"query": "str"},
            },
            {
                "name": "describe_actions",
                "description": "Retrieve complete contracts for one to five authorized actions. actions_json is a JSON array of exact action names.",
                "inputs": {"actions_json": "str"},
            },
        ]

    def validate(self, name, args):
        if name == "search_actions":
            if (
                not isinstance(args, dict)
                or set(args) != {"query"}
                or not isinstance(args["query"], str)
                or not 1 <= len(args["query"]) <= 1000
            ):
                raise OperationPreparationError("query must contain 1..1000 characters")
            return dict(args)
        if name == "describe_actions":
            if (
                not isinstance(args, dict)
                or set(args) != {"actions_json"}
                or not isinstance(args["actions_json"], str)
            ):
                raise OperationPreparationError("actions_json required")
            from tulga.core.response_grounding.parser import parse_json

            names = parse_json(args["actions_json"], "arguments.actions_json")
            if (
                not isinstance(names, list)
                or not 1 <= len(names) <= 5
                or any(
                    not isinstance(n, str) or n not in self.source.docs for n in names
                )
                or len(set(names)) != len(names)
            ):
                raise OperationPreparationError(
                    "one to five distinct authorized actions required"
                )
            return dict(args)
        return super().validate(name, args)

    def execute(self, name, args, execution_id):
        if name == "search_actions":
            self.validate(name, args)
            query = self._embed([args["query"]], "query")[0]
            norm = math.sqrt(sum(x * x for x in query))
            scores = []
            for name_, v in zip(self.names, self.vectors):
                denominator = norm * math.sqrt(sum(x * x for x in v))
                scores.append(
                    (
                        (
                            sum(x * y for x, y in zip(query, v)) / denominator
                            if denominator
                            else 0
                        ),
                        name_,
                    )
                )
            best = sorted(scores, key=lambda x: (-x[0], x[1]))[:8]
            return {
                "status": "completed",
                "value": {
                    "candidates": [
                        {
                            "name": n,
                            "description": self.source.docs[n]["description"],
                            "score": round(s, 5),
                        }
                        for s, n in best
                    ],
                    "complete": False,
                    "notice": "Ranked candidates; all authorized actions remain discoverable.",
                },
            }
        if name == "describe_actions":
            self.validate(name, args)
            from tulga.core.response_grounding.parser import parse_json

            names = parse_json(args["actions_json"], "arguments.actions_json")
            self.discovered.update({n: self.source.docs[n] for n in names})
            return {
                "status": "completed",
                "value": {"contracts": {n: self.source.docs[n] for n in names}},
            }
        result = super().execute(name, args, execution_id)
        if name == "describe_action":
            self.discovered[args["action"]] = self.source.docs[args["action"]]
        return result
