"""Bounded discovery facade over the authorized AppWorld capability registry."""

from tulga.contracts.validation import OperationPreparationError

import json
from tulga.adapters.appworld.backend import AppWorldBackend


class CapabilityDirectory:
    def __init__(self, world):
        self.source = AppWorldBackend(world)

    def list_capabilities(self):
        return [
            {
                "name": "discover_applications",
                "description": "List all authorized applications.",
                "inputs": {},
            },
            {
                "name": "discover_actions",
                "description": "List authorized actions in an application, 25 at a time; use offset to paginate.",
                "inputs": {"application": "str", "offset": "str"},
            },
            {
                "name": "describe_action",
                "description": "Get the complete input contract of an authorized action.",
                "inputs": {"action": "str"},
            },
            {
                "name": "invoke_action",
                "description": "Invoke an authorized action using its exact name and a JSON object string satisfying its contract.",
                "inputs": {"action": "str", "arguments_json": "str"},
            },
        ]

    def validate(self, name, args):
        spec = {x["name"]: x["inputs"] for x in self.list_capabilities()}
        if (
            name not in spec
            or not isinstance(args, dict)
            or set(args) != set(spec[name])
            or any(not isinstance(x, str) for x in args.values())
        ):
            raise OperationPreparationError("invalid directory arguments")
        if name == "discover_actions":
            if args["application"] not in {
                x.split("__", 1)[0] for x in self.source.docs
            }:
                raise OperationPreparationError("unknown or unauthorized application")
            if not args["offset"].isdigit() or len(args["offset"]) > 6:
                raise OperationPreparationError("offset must be a nonnegative integer")
        if (
            name in ("describe_action", "invoke_action")
            and args["action"] not in self.source.docs
        ):
            raise OperationPreparationError("unknown or unauthorized action")
        if name == "invoke_action":
            self.source.validate(
                args["action"], {"arguments_json": args["arguments_json"]}
            )
        return dict(args)

    def execute(self, name, args, execution_id):
        self.validate(name, args)
        if name == "discover_applications":
            value = {
                "applications": sorted({x.split("__", 1)[0] for x in self.source.docs}),
                "complete": True,
            }
        elif name == "discover_actions":
            names = sorted(
                x
                for x in self.source.docs
                if x.split("__", 1)[0] == args["application"]
            )
            offset = int(args["offset"])
            batch = names[offset : offset + 25]
            value = {
                "actions": [
                    {"name": n, "description": self.source.docs[n]["description"]}
                    for n in batch
                ],
                "offset": offset,
                "total": len(names),
                "complete": offset + len(batch) >= len(names),
            }
        elif name == "describe_action":
            value = {"name": args["action"], **self.source.docs[args["action"]]}
        else:
            return self.source.execute(
                args["action"], {"arguments_json": args["arguments_json"]}, execution_id
            )
        return {"status": "completed", "value": value}

    def map_reactive_output(self, response, context):
        decision = self.source.map_reactive_output(response, context)
        if (
            decision.get("kind") == "tool"
            and decision.get("name") == "supervisor__complete_task"
        ):
            return {
                "kind": "tool",
                "name": "invoke_action",
                "arguments": {
                    "action": decision["name"],
                    "arguments_json": decision["arguments"]["arguments_json"],
                },
            }
        return decision


class SelectableDirectory(CapabilityDirectory):
    """Selection controls prompt exposure, not authorization in the source registry."""

    def __init__(self, world):
        super().__init__(world)
        self.selected = set()

    def list_capabilities(self):
        return super().list_capabilities() + [
            {
                "name": "select_application",
                "description": "Expose the complete authorized action catalog for this application in later decisions; other applications remain discoverable.",
                "inputs": {"application": "str"},
            }
        ]

    def validate(self, name, args):
        if name == "select_application":
            if (
                not isinstance(args, dict)
                or set(args) != {"application"}
                or args["application"]
                not in {x.split("__", 1)[0] for x in self.source.docs}
            ):
                raise OperationPreparationError("unknown or unauthorized application")
            return dict(args)
        return super().validate(name, args)

    def execute(self, name, args, execution_id):
        if name == "select_application":
            self.validate(name, args)
            self.selected.add(args["application"])
            return {"status": "completed", "value": {"selected": sorted(self.selected)}}
        return super().execute(name, args, execution_id)
