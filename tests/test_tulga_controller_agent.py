import json
import sys
import tempfile
import unittest
from pathlib import Path
from tulga.contracts.models import ModelResponse

from tulga.core import Call, ExecuteProgram, FinishGoal, OperationRegistry, Operation
from tulga import TulgaAgent
from tulga.core.controller.goal_solver import ModelDecisions
from tulga.core.information_manager import output_binding_id


class ScriptedModel:
    def __init__(self, *decisions):
        self.decisions = list(decisions)

    def decide(self, context):
        return self.decisions.pop(0)


class TextModel:
    def __init__(self, text):
        self.text = text

    def complete(self, prompt):
        return ModelResponse(
            self.text,
            input_tokens=1,
            output_tokens=1,
            raw={"usage": {"input_tokens": 1, "output_tokens": 1}},
        )


class NativeModel:
    def __init__(self, calls):
        self.calls = calls

    def complete_tools(self, prompt, tools):
        self.prompt = json.loads(prompt)
        return ModelResponse(
            "",
            input_tokens=1,
            output_tokens=1,
            raw={"usage": {"input_tokens": 1, "output_tokens": 1}},
            tool_calls=self.calls,
        )


class TulgaControllerAgentTests(unittest.TestCase):
    def test_published_result_is_scoped_and_round_trips_without_copying_evidence(self):
        received = []
        registry = OperationRegistry()
        registry.register(
            Operation(
                "read",
                lambda args, execution_id: {
                    "marker": "canonical-evidence-marker",
                    "count": 7,
                },
                {},
                "dict",
            )
        )
        registry.register(
            Operation(
                "consume",
                lambda args, execution_id: received.append(args["x"]),
                {"x": "int"},
            )
        )
        agent = TulgaAgent(ScriptedModel(ExecuteProgram(Call("read"))), registry)
        agent.submit("read and reuse", task_id="root")
        agent.advance(max_steps=2)
        before = agent.evidence("root")["controller"]
        child_id = before["frames"]["root"]["execution_records"][0]["id"]
        binding = output_binding_id(child_id, "result")
        reference = f"${binding}.count"
        self.assertEqual(json.dumps(before).count("canonical-evidence-marker"), 1)

        class ReuseModel:
            def decide(self, context):
                descriptor = context["information"][binding]
                assert descriptor["type"] == "dict"
                assert descriptor["provenance"]["operation"] == "read"
                assert descriptor["provenance"]["result_id"] == f"call:{child_id}:1"
                return ExecuteProgram(Call("consume", {"x": reference}))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "controller.json"
            # Also exercise the former inline record and event serialization.
            before["version"] = 1
            output_id = before["frames"][child_id].pop("output_refs")["result"]
            legacy_outputs = {"result": before.pop("data_store")[output_id]["value"]}
            before["frames"][child_id]["outputs"] = legacy_outputs
            before["frames"][child_id].pop("output_types")
            before["frames"]["root"]["execution_records"][0]["output"] = legacy_outputs
            before["pending_resume_events"]["root"]["outputs"] = legacy_outputs
            path.write_text(json.dumps(before))
            legacy = TulgaAgent.resume(path, ScriptedModel(FinishGoal({})), registry)
            legacy.advance()
            self.assertEqual(legacy.inspect("root")["status"], "completed")

            agent.save(path)
            restored = TulgaAgent.resume(path, ReuseModel(), registry)
            restored.advance(max_steps=2)
            self.assertEqual(received, [7])
            self.assertEqual(restored.inspect("root")["decision_count"], 2)
            saved = restored.evidence("root")["controller"]
            self.assertEqual(json.dumps(saved).count("canonical-evidence-marker"), 1)
            self.assertIn(binding, saved["frames"]["root"]["bindings"])
            bound_ref = saved["frames"]["root"]["bindings"][binding]
            saved["data_store"][bound_ref]["provenance"]["result_id"] = "different-call"
            path.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError, "provenance does not match"):
                TulgaAgent.resume(path, ScriptedModel(), registry)
            restored.save(path)
            copy = TulgaAgent.resume(
                path,
                ScriptedModel(
                    FinishGoal({}),
                    ExecuteProgram(Call("consume", {"x": reference})),
                ),
                registry,
            )
            copy.submit("unrelated root", task_id="unrelated")
            copy.advance(max_steps=2)
            self.assertEqual(copy.inspect("unrelated")["status"], "ready")
            self.assertIn(
                "unknown or invalid information binding",
                copy._controller.frames["unrelated"].execution_state.preparation_error,
            )
            self.assertEqual(received, [7])

    def test_unconfirmed_result_stays_in_execution_history_only(self):
        class InspectModel:
            def decide(self, context):
                if not context["execution_records"]:
                    return ExecuteProgram(Call("write"))
                assert (
                    context["execution_records"][0]["error"]["code"]
                    == "unconfirmed_operation"
                )
                assert context["information"] == {}
                return FinishGoal({})

        registry = OperationRegistry()
        registry.register(
            Operation(
                "write",
                lambda args, execution_id: {"status": "failed"},
                confirms_result=lambda result: result["status"] == "completed",
            )
        )
        agent = TulgaAgent(InspectModel(), registry)
        root = agent.submit("write")
        agent.advance()
        self.assertEqual(agent.inspect(root)["status"], "completed")
        self.assertFalse(agent._controller.snapshot()["frames"][root]["bindings"])

    def registry(self):
        registry = OperationRegistry()
        registry.register(
            Operation(
                "add", lambda args, execution_id: args["x"] + 1, {"x": "int"}, "int"
            )
        )
        return registry

    def test_public_agent_uses_one_controller_hierarchy(self):
        agent = TulgaAgent(
            ScriptedModel(
                ExecuteProgram(Call("add", {"x": 2})),
                FinishGoal({"result": 3}),
            ),
            self.registry(),
        )
        task = agent.submit("compute", task_id="task")
        agent.advance()
        self.assertEqual(agent.inspect(task)["status"], "completed")
        self.assertEqual(agent.outputs(task), {"result": 3})
        self.assertNotIn("runtime.unified.core", sys.modules)
        self.assertNotIn("runtime.unified.execution_host", sys.modules)

    def test_nested_plan_persists_and_restores(self):
        agent = TulgaAgent(ScriptedModel(), self.registry())
        task = agent.execute("compute", "return 7", task_id="plan")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "controller.json"
            agent.advance()
            agent.save(path)
            restored = TulgaAgent.resume(path, ScriptedModel(), self.registry())
        self.assertEqual(restored.inspect(task)["status"], "completed")
        self.assertEqual(restored.outputs(task), {"result": 7})

    def test_text_model_response_and_decision_mapper(self):
        seen = []

        def mapper(response, context):
            seen.append(context["instruction"])
            return response

        agent = TulgaAgent(
            TextModel('{"kind":"respond","text":"done"}'),
            self.registry(),
            decision_mapper=mapper,
        )
        task = agent.submit("complete the task", task_id="text-task")
        agent.advance()
        self.assertEqual(agent.inspect(task)["status"], "completed")
        self.assertEqual(agent.outputs(task), {"result": "done"})
        self.assertEqual(seen, ["complete the task"])

    def test_bare_answer_object_is_not_a_goal_decision(self):
        agent = TulgaAgent(TextModel('{"answer": 0}'), self.registry())
        task = agent.submit("complete the task", task_id="bare-answer", budget=2)
        agent.advance()
        inspected = agent.inspect(task)
        self.assertEqual(inspected["status"], "failed")
        self.assertEqual(inspected["error"].code, "decision_budget_exhausted")

    def test_generic_string_argument_uses_explicit_decision_structure(self):
        registry = OperationRegistry()
        registry.register(
            Operation(
                "add",
                lambda args, execution_id: json.loads(args["arguments_json"])["x"] + 1,
                {"arguments_json": "str"},
                "int",
            )
        )
        decision = ModelDecisions(
            TextModel(
                '{"kind":"tool","name":"add","arguments":{"arguments_json":"{\\"x\\":2}"}}'
            ),
            registry,
        ).decide({})
        self.assertEqual(decision.program.operation, "add")
        self.assertEqual(
            decision.program.arguments.to_dict(),
            {"arguments_json": '{"x":2}'},
        )

    def test_native_tool_call_is_grounded_as_controller_call(self):
        registry = self.registry()
        model = NativeModel([{"name": "add", "arguments": {"x": 2}}])
        decision = ModelDecisions(
            model,
            registry,
            interface="native",
        ).decide({})
        self.assertEqual(decision.program.operation, "add")
        self.assertEqual(decision.program.arguments.to_dict(), {"x": 2})
        self.assertEqual(
            model.prompt["decision_protocol"]["format"],
            "native_tool_call_or_final_text",
        )

    def test_structured_call_arguments_validate_after_thawing(self):
        registry = OperationRegistry()
        received = []
        registry.register(
            Operation(
                "transform",
                lambda args, execution_id: received.append(args),
                {"data": "dict", "steps": "list"},
            )
        )
        arguments = {"data": {"items": [1]}, "steps": [{"kind": "count"}]}
        agent = TulgaAgent(
            ScriptedModel(ExecuteProgram(Call("transform", arguments)), FinishGoal({})),
            registry,
        )
        agent.submit("transform")
        agent.advance()
        self.assertEqual(received, [arguments])


if __name__ == "__main__":
    unittest.main()
