"""Offline, non-workplace reactive example using a supplied local CSV file.

The canned model decisions demonstrate execution and exact reference transfer;
no model service is contacted and no autonomous accuracy is claimed.
"""

import csv
import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from tulga import TulgaAgent
from tulga.core.information_manager import reference_expression


class CSVBackend:
    def __init__(self, source):
        self.source = Path(source).resolve()
        self.total = None

    def list_capabilities(self):
        return [
            {
                "name": "read_csv",
                "description": "Read authorized amount values from the configured CSV.",
                "inputs": {"path": "str"},
                "execution_type": "immutable_read",
            },
            {
                "name": "sum_amounts",
                "description": "Sum decimal amount strings exactly.",
                "inputs": {"amounts": "list[str]"},
                "output_type": "str",
            },
        ]

    def validate(self, name, args):
        if name == "sum_amounts" and set(args) == {"amounts"}:
            return dict(args)
        if (
            name != "read_csv"
            or set(args) != {"path"}
            or Path(args["path"]).resolve() != self.source
        ):
            raise PermissionError("only the configured CSV can be read")
        return dict(args)

    def execute(self, name, args, execution_id):
        self.validate(name, args)
        if name == "sum_amounts":
            self.total = str(
                sum((Decimal(value) for value in args["amounts"]), Decimal(0))
            )
            return self.total
        with self.source.open(newline="", encoding="utf-8") as stream:
            values = [row["amount"] for row in csv.DictReader(stream)]
        return values


class RecordedModel:
    def __init__(self, source):
        self.source = source
        self.calls = 0

    def complete(self, prompt):
        context = json.loads(prompt)
        self.calls += 1
        if self.calls == 1:
            decision = {
                "kind": "tool",
                "name": "read_csv",
                "arguments": {"path": str(self.source)},
            }
        elif self.calls == 2:
            name = next(iter(context["information"]))
            decision = {
                "kind": "tool",
                "name": "sum_amounts",
                "arguments": {"amounts": reference_expression(name)},
            }
        else:
            decision = {"kind": "respond", "text": "Total: 3.30"}
        return SimpleNamespace(
            text=json.dumps(decision),
            input_tokens=None,
            output_tokens=None,
            latency_seconds=0.0,
            raw=None,
        )


def main():
    with TemporaryDirectory() as directory:
        source = Path(directory) / "amounts.csv"
        source.write_text("amount\n1.10\n2.20\n", encoding="utf-8")
        backend = CSVBackend(source)
        agent = TulgaAgent(RecordedModel(source), backend)
        task = agent.submit("Read the CSV and calculate the total.", task_id="example")
        agent.advance()
        assert agent.inspect(task)["status"] == "completed"
        assert backend.total == "3.30"
        assert agent.outputs(task)["result"] == "Total: 3.30"
        print(agent.outputs(task)["result"])


if __name__ == "__main__":
    main()
