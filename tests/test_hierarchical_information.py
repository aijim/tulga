from tulga.core import (
    Call,
    ExecuteProgram,
    FinishGoal,
    Goal,
    Operation,
    OperationRegistry,
    Plan,
)
from tulga.contracts.models import ModelResponse
from tulga import TulgaAgent
from tulga.core.context_constructor import DefaultContextConstructor
from tulga.core.information_manager import (
    InformationView,
    parse_reference,
    reference_expression,
)
import pytest


def test_failed_plan_exposes_successful_step_result_after_restore(tmp_path):
    registry = OperationRegistry()
    registry.register(
        Operation("previous_song", lambda args, ident: {"song_id": 158}, {})
    )

    def failed_read(args, ident):
        raise ValueError("access token expired")

    registry.register(Operation("show_current_song", failed_read, {}))

    class Model:
        def decide(self, context):
            if not context["execution_records"]:
                return ExecuteProgram(
                    Plan(
                        'move = call("previous_song")\nreturn call("show_current_song")',
                        objective="Move and verify",
                    )
                )
            record = context["execution_records"][-1]
            assert record["status"] == "failed"
            assert record.get("output_bindings", {}) == {}
            history = record["execution_history"]
            move, verify = history["execution_records"]
            assert move["status"] == "succeeded"
            assert move["execution_history"]["results"] == {"result": {"song_id": 158}}
            assert verify["status"] == "failed"
            assert (
                verify["execution_history"]["error"]["message"]
                == "access token expired"
            )
            assert not context["information"]
            return FinishGoal({})

    agent = TulgaAgent(Model(), registry)
    root = agent.submit("Go back until the target song")
    agent.advance(max_steps=6)
    assert agent.inspect(root)["status"] == "ready"
    path = tmp_path / "controller.json"
    agent.save(path)
    restored = TulgaAgent.resume(path, Model(), registry)
    restored.advance()
    assert restored.inspect(root)["status"] == "completed"


def test_cancelled_plan_history_stays_visible_without_sibling_history():
    registry = OperationRegistry()
    registry.register(
        Operation("write", lambda args, ident: {"receipt": "confirmed"}, {})
    )
    registry.register(
        Operation(
            "wait",
            lambda args, ident: {
                "status": "waiting",
                "execution_id": ident,
            },
            {},
            reply_event_type="reply",
        )
    )

    class Model:
        def decide(self, context):
            return ExecuteProgram(Plan('first = call("write")\nreturn call("wait")'))

    agent = TulgaAgent(Model(), registry)
    root = agent.submit("work", task_id="owner")
    agent.submit("unrelated-secret-objective", task_id="other")
    agent.advance()
    controller = agent._controller
    (plan,) = controller.children(root)
    constructor = DefaultContextConstructor().with_execution_history(
        controller.snapshot
    )
    frame = controller.frame_view(controller.frames[root])
    waiting = constructor.build(frame, controller._information_view(root), None)
    assert waiting["execution_records"][0]["execution_history"]["status"] == "waiting"
    controller.cancel(plan.id, "stop")
    context = constructor.build(frame, controller._information_view(root), None)
    history = context["execution_records"][0]["execution_history"]
    assert history["status"] == "cancelled"
    assert history["error"]["message"] == "stop"
    assert history["execution_records"][0]["execution_history"]["results"] == {
        "result": {"receipt": "confirmed"}
    }
    assert "unrelated-secret-objective" not in str(context)
    assert not context["information"]


def test_reference_expression_is_whole_typed_and_scoped():
    view = InformationView(
        bound_values={"contacts": [{"e-mail": "alice@example.test"}]},
        refs={"contacts": "value:1"},
    )
    expr = reference_expression("contacts", [0, "e-mail"])
    assert expr == '$contacts[0]["e-mail"]'
    assert parse_reference(expr) == ("contacts", [0, "e-mail"])
    assert view.resolve(expr) == "alice@example.test"
    assert view.transfer({"people": "$contacts"}) == (
        {"people": [{"e-mail": "alice@example.test"}]},
        {"people": "contacts"},
    )
    assert view.resolve("prefix $contacts") == "prefix $contacts"
    assert view.resolve("$$contacts") == "$contacts"
    assert view.resolve("$5") == "$5"
    with pytest.raises(ValueError, match="unknown"):
        view.resolve("$other")
    with pytest.raises(ValueError, match="invalid binding path"):
        view.resolve("$contacts[-1]")


def test_meetings_transfer_bindings_and_resume_in_reverse_order(tmp_path):
    sheets = []
    registry = OperationRegistry()

    def request(args, invocation_id):
        return {"status": "waiting", "execution_id": invocation_id}

    registry.register(
        Operation(
            "ask_mary", request, {"meeting": "str"}, "list", reply_event_type="reply"
        )
    )
    registry.register(
        Operation(
            "ask_attendee",
            request,
            {"attendee": "str"},
            "str",
            reply_event_type="reply",
        )
    )

    def spreadsheet(args, execution_id):
        sheets.append(args["data"])
        return {"sheet": f"sheet-{len(sheets)}"}

    registry.register(
        Operation(
            "create_spreadsheet",
            spreadsheet,
            {"data": "list"},
            "dict",
            confirmed_effects=lambda args, result: (
                {"kind": "spreadsheet_created", "sheet": result["sheet"]},
            ),
        )
    )

    class Model:
        def decide(self, context):
            assert len(context["ancestors"]) == 1
            ancestor = context["ancestors"][0]
            assert ancestor["objective"] in {"Collect meeting A", "Collect meeting B"}
            assert "inputs" not in ancestor and "history" not in ancestor
            if context["execution_records"]:
                record = context["execution_records"][0]
                return FinishGoal({"result": record["output"]["result"]})
            if context["goal"] == "Ask Mary for attendees":
                assert set(context["inputs"]) == {"meeting"}
                return ExecuteProgram(Call("ask_mary", {"meeting": "$meeting"}))
            assert set(context["inputs"]) == {"attendee"}
            assert set(context["information"]) == {"attendee"}
            assert ancestor["progress"]["completed_children"] >= 1
            assert "ask_mary" not in str(context)
            return ExecuteProgram(Call("ask_attendee", {"attendee": "$attendee"}))

    workflow = """Attendees = goal("Ask Mary for attendees", inputs={"meeting": meeting}, output_type="list")
Feedback = []
for attendee in Attendees:
    response = goal("Ask attendee for feedback", inputs={"attendee": attendee}, output_type="str")
    Feedback = append(Feedback, response)
return call("create_spreadsheet", data=Feedback)
"""
    agent = TulgaAgent(Model(), registry)
    for meeting in ("A", "B"):
        agent.execute(
            f"Collect meeting {meeting}",
            workflow,
            inputs={"meeting": meeting},
            task_id=meeting,
        )
    agent.advance()

    def waiting(agent, operation, key, expected):
        for frame in agent._controller.frames.values():
            program = agent._controller.programs[frame.program_id]
            if (
                isinstance(program, Call)
                and program.operation == operation
                and program.arguments[key] == expected
                and frame.wait_condition is not None
            ):
                return frame.wait_condition.details["execution_id"]
        raise AssertionError(f"expected {operation} to be waiting for {expected}")

    path = tmp_path / "controller.json"
    agent.save(path)
    agent = TulgaAgent.resume(path, Model(), registry)
    mary_a = waiting(agent, "ask_mary", "meeting", "A")
    mary_b = waiting(agent, "ask_mary", "meeting", "B")
    assert agent.observe(mary_b, ["Bob"])
    agent.advance()
    assert agent.observe(mary_a, ["Alice", "Avery"])
    agent.advance()

    for attendee, reply in [
        ("Alice", "clear"),
        ("Bob", "useful"),
        ("Avery", "too long"),
    ]:
        invocation = waiting(agent, "ask_attendee", "attendee", attendee)
        assert agent.observe(invocation, reply)
        agent.advance()
        assert not agent.observe(invocation, reply)

    controller = agent._controller
    assert [agent.inspect(mid)["status"] for mid in ("A", "B")] == [
        "completed",
        "completed",
    ]
    assert sheets == [["useful"], ["clear", "too long"]]
    assert (
        controller.frames["A"].bindings["Attendees"]
        != controller.frames["B"].bindings["Attendees"]
    )
    snapshot = controller.snapshot()
    for meeting in ("A", "B"):
        frame = controller.frames[meeting]
        discovery, *_, sheet = controller.children(meeting)
        assert frame.bindings["Attendees"] == discovery.output_refs["result"]
        assert frame.bindings["Feedback"] == sheet.input_refs["data"]
        for child in controller.children(meeting)[1:-1]:
            only_input = child.input_refs["attendee"]
            assert child.bindings["attendee"] == only_input
            (call,) = controller.children(child.id)
            assert call.input_refs["attendee"] == only_input
        assert all(
            "outputs" not in record or not record["outputs"]
            for record in snapshot["frames"].values()
        )
    assert sum(bool(event.get("effects")) for event in snapshot["execution_trace"]) == 2


def test_completed_goal_is_compact_and_sibling_cannot_ground_parent_reference():
    registry = OperationRegistry()
    registry.register(
        Operation("read", lambda args, invocation_id: {"attendees": ["Alice"]}, {})
    )

    class Model:
        prior = None

        def decide(self, context):
            goal = context["goal"]
            if goal == "Discover":
                if not context["execution_records"]:
                    return ExecuteProgram(Call("read"))
                return FinishGoal({"result": ["Alice"]})
            if goal == "Feedback":
                assert context["inputs"] == {"attendees": ["Alice"]}
                assert set(context["information"]) == {"attendees"}
                assert context["ancestors"][0]["objective"] == "Parent"
                # This name was visible to the parent, but not to this child.
                if not context["execution_state"]["preparation_error"]:
                    return ExecuteProgram(Call("read", {"x": self.prior}))
                assert (
                    "unknown or invalid information binding"
                    in context["execution_state"]["preparation_error"]
                )
                return FinishGoal({"result": "recovered"})
            records = context["execution_records"]
            if not records:
                return ExecuteProgram(Goal("Discover"))
            if len(records) == 1:
                compact = records[0]
                assert compact["goal"] == "Discover" and "trace_ref" in compact
                assert "output" not in compact and "read" not in str(compact)
                self.prior = compact["output_bindings"]["result"]
                assert context["information"][self.prior[1:]]["value"] == ["Alice"]
                return ExecuteProgram(Goal("Feedback", {"attendees": self.prior}))
            assert context["resume_event"]["status"] == "completed"
            return FinishGoal({})

    agent = TulgaAgent(Model(), registry)
    task = agent.submit("Parent")
    agent.advance()
    parent = agent._controller.frames[task]
    discovery, feedback = agent._controller.children(task)
    assert discovery.output_refs["result"] == feedback.input_refs["attendees"]
    assert parent.status.value == "completed"
    assert feedback.status.value == "completed"
    assert feedback.outputs["result"] == "recovered"
    assert not agent._controller.children(feedback.id)
    assert agent._controller.children(discovery.id)[0].outputs["result"][
        "attendees"
    ] == ("Alice",)


def test_native_final_values_match_the_child_output_contract():
    class NativeModel:
        def complete_tools(self, prompt, tools):
            assert "final_output_format" in prompt
            return ModelResponse('["Alice", "Bob"]')

    agent = TulgaAgent(NativeModel(), OperationRegistry(), reactive_interface="native")
    task = agent.execute(
        "Discover attendees",
        'Attendees = goal("Return attendees", output_type="list")\nreturn Attendees',
    )
    agent.advance()
    assert agent.outputs(task) == {"result": ["Alice", "Bob"]}
