"""Resource display is read-only and does not conflate API requests with cells."""

from types import SimpleNamespace
from copy import deepcopy
from tulga.adapters.appworld.context import AppWorldContextConstructor, resource_usage
from tulga.contracts import Goal
from tulga.core import Controller


def test_distinct_resource_units_and_live_refresh_without_retaining_payloads():
    world = SimpleNamespace(
        num_interactions=5,
        max_interactions=60,
        max_api_calls_per_interaction=1000,
        requester=SimpleNamespace(requests=[{"secret": "never expose"}] * 12),
    )
    usage = resource_usage(world)
    assert usage["environment_cells"]["remaining"] == 55
    assert usage["external_api_requests"]["used"] == 12
    assert usage["external_api_requests"]["limit"] is None
    assert usage["api_requests_per_cell"]["limit"] == 1000
    assert "never expose" not in str(usage)
    world.num_interactions += 1
    world.requester.requests.append({})
    assert resource_usage(world)["external_api_requests"]["used"] == 13
    assert resource_usage(world)["environment_cells"]["remaining"] == 54


def test_unavailable_request_counts_are_unknown_and_not_an_inferred_budget():
    usage = resource_usage(SimpleNamespace(num_interactions=60, max_interactions=60))
    assert usage["environment_cells"]["remaining"] == 0
    assert usage["external_api_requests"]["used"] is None
    assert usage["external_api_requests"]["source"] == "unavailable"
    remote = SimpleNamespace(
        num_interactions=4,
        max_interactions=60,
        remote_environment_url="https://example.invalid",
        requester=SimpleNamespace(requests=[]),
    )
    assert resource_usage(remote)["external_api_requests"]["used"] is None


def test_resource_context_does_not_mutate_information_and_keeps_copy_injection():
    world = SimpleNamespace(num_interactions=2, max_interactions=60)
    controller = Controller()
    root = controller.submit(Goal("Inspect resource display"))
    before = deepcopy(controller.snapshot())
    constructor = AppWorldContextConstructor(world).with_execution_history(
        controller.snapshot
    )
    context = constructor.build(
        controller.frame_view(controller.frames[root]),
        controller._information_view(root),
        None,
    )
    assert context["resources"]["environment_cells"]["remaining"] == 58
    assert context["decision_budget"]["remaining"] is None
    assert controller.snapshot() == before
    assert constructor.world is world


def test_request_bounding_retains_resource_counters_and_persistent_inputs():
    import json

    controller = Controller()
    root = controller.submit(Goal("Bound the display", inputs={"rows": ["x" * 10000]}))
    constructor = AppWorldContextConstructor(
        SimpleNamespace(num_interactions=8, max_interactions=60)
    )
    context = constructor.build(
        controller.frame_view(controller.frames[root]),
        controller._information_view(root),
        None,
    )
    original = deepcopy(controller.snapshot())
    bounded = constructor.bound(context, lambda value: len(json.dumps(value)) < 4000)
    assert bounded["resources"] == context["resources"]
    assert bounded["resources"]["environment_cells"]["remaining"] == 52
    assert bounded["context_omissions"]
    assert controller.snapshot() == original


def test_execution_accounting_distinguishes_rejections_from_actual_calls():
    from tulga import TulgaAgent
    from tulga.adapters.appworld.backend import AppWorldBackend
    from tulga.adapters.appworld.context import execution_usage
    from tulga.contracts import Call, ExecuteProgram, FinishGoal

    world = SimpleNamespace(
        task=SimpleNamespace(api_docs=SimpleNamespace(function_calling=lambda: []))
    )

    class Model:
        def decide(self, context):
            count = context["execution_state"]["decision_count"]
            if count == 0:
                return ExecuteProgram(Call("execute_plan", {"plan": {"steps": []}}))
            if count == 1:
                return ExecuteProgram(
                    Call(
                        "execute_plan",
                        {
                            "script": 'value = call("calculate_exact", spec={"operation":"sum","values":[1,2],"places":0})\nreturn value'
                        },
                    )
                )
            return FinishGoal({})

    agent = TulgaAgent(Model(), AppWorldBackend(world))
    agent.submit("Measure admitted versus rejected work")
    agent.advance()
    assert execution_usage(agent._controller) == {
        "logical_operation_calls": 1,
        "decision_rejections": 1,
        "plan_preparation_rejections": 1,
        "plan_selections": 2,
    }
