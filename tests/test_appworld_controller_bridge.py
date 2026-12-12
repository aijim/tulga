import ast
import json
import unittest

from tulga.adapters.appworld.backend import AppWorldBackend, _page_datetime
from tulga.adapters.appworld.directory import CapabilityDirectory
from tulga.core import Call, Controller, ExecuteProgram, FinishGoal
from tulga import TulgaAgent
from tulga.core import Plan


class _Docs:
    def function_calling(self):
        return [
            {
                "function": {
                    "name": "api_docs__show_app_descriptions",
                    "description": "Show app descriptions.",
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "additionalProperties": False,
                    },
                }
            },
            {
                "function": {
                    "name": "supervisor__complete_task",
                    "description": "Complete the active task.",
                    "parameters": {
                        "type": "object",
                        "properties": {"answer": {}},
                        "additionalProperties": False,
                    },
                }
            },
        ]


class _Task:
    api_docs = _Docs()


class _World:
    task = _Task()

    def __init__(self):
        self.completed = False

    def execute(self, code):
        if "supervisor.complete_task" in code:
            self.completed = True
        return '{"message":"ok"}'

    def task_completed(self):
        return self.completed


def _dispatch_plan(backend, arguments):
    class Model:
        def decide(self, context):
            if not context["execution_records"]:
                return ExecuteProgram(Call("execute_plan", arguments))
            return FinishGoal({})

    for doc in backend.docs.values():
        doc.setdefault("description", "")
    agent = TulgaAgent(Model(), backend)
    task = agent.submit("execute a plan")
    agent.advance()
    (child,) = agent._controller.children(task)
    assert isinstance(agent._controller.programs[child.program_id], Plan)
    return agent, child


class AppWorldControllerBridgeTests(unittest.TestCase):
    def test_datetime_rejects_malformed_utc_suffixes(self):
        for value in ("2023-05-17Z", "invalidZ"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(
                    ValueError, "cutoff: must be an ISO datetime string"
                ):
                    _page_datetime(value, "cutoff")

    def test_plan_completion_summary_is_scoped_bounded_and_ablatable(self):
        from pathlib import Path
        import tempfile
        from tulga.adapters.appworld.context import AppWorldContextConstructor

        name = "phone__send_text_message"

        def backend():
            adapter = AppWorldBackend(_World())
            adapter.docs[name] = {"schema": {"type": "object"}, "description": ""}
            return adapter

        class Model:
            observed = None

            def decide(self, context):
                if not context["execution_records"]:
                    lines = []
                    for index, phone in enumerate(("555-0101", "555-0102")):
                        fields = {
                            "phone_number": phone,
                            "message": "x" * 200,
                            "access_token": "private-token",
                        }
                        lines.append(
                            f"send_{index} = call({name!r}, arguments_json={json.dumps(fields)!r})"
                        )
                    return ExecuteProgram(
                        Call(
                            "execute_plan", {"script": "\n".join(lines) + "\nreturn {}"}
                        )
                    )
                self.observed = context
                return FinishGoal({})

        agent = TulgaAgent(
            Model(), backend(), context_constructor=AppWorldContextConstructor(_World())
        )
        task = agent.submit("send the messages")
        agent.advance(max_steps=6)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "controller.json"
            agent.save(path)
            full = Model()
            omitted = Model()
            TulgaAgent.resume(
                path,
                full,
                backend(),
                context_constructor=AppWorldContextConstructor(_World()),
            ).advance()
            TulgaAgent.resume(
                path,
                omitted,
                backend(),
                context_constructor=AppWorldContextConstructor(
                    _World(), include_plan_summary=False
                ),
            ).advance()
        record = full.observed["execution_records"][0]
        self.assertIn("trace_ref", record)
        summary = record.pop("execution_summary")
        for entry in summary:
            self.assertIn(entry.pop("trace_ref"), agent._controller.frames)
            self.assertEqual(set(entry.pop("result_refs")), {"result"})
            entry.pop("result_identifiers", None)
        self.assertEqual(
            summary,
            [
                {
                    "operation": name,
                    "status": "succeeded",
                    "arguments": {
                        "phone_number": phone,
                        "message": {"type": "str", "length": 200},
                    },
                }
                for phone in ("555-0101", "555-0102")
            ],
        )
        self.assertEqual(full.observed, omitted.observed)
        (plan,) = agent._controller.children(task)
        self.assertEqual(len(plan.execution_records), 2)

    def test_published_reference_grounds_inside_appworld_json_arguments(self):
        issued = "opaque-test-issued-value"

        class ReferenceWorld(_World):
            def execute(self, code):
                if "spotify.login" in code:
                    return json.dumps({"access_token": issued})
                if f"'access_token': '{issued}'" not in code:
                    raise AssertionError(
                        "AppWorld did not receive the exact issued value"
                    )
                return '{"ok":true}'

        class Model:
            def decide(self, context):
                records = context["execution_records"]
                if not records:
                    return ExecuteProgram(
                        Call("spotify__login", {"arguments_json": "{}"})
                    )
                if len(records) == 1:
                    binding = next(iter(context["information"]))
                    arguments = {
                        "access_token": "$"
                        + binding
                        + ".value.parsed_output.access_token"
                    }
                    return ExecuteProgram(
                        Call("spotify__read", {"arguments_json": json.dumps(arguments)})
                    )
                assert records[-1]["status"] == "succeeded"
                return FinishGoal({})

        backend = AppWorldBackend(ReferenceWorld())
        for name in ("spotify__login", "spotify__read"):
            backend.docs[name] = {"schema": {"type": "object"}, "description": name}
        agent = TulgaAgent(Model(), backend)
        task = agent.submit("reuse the issued value")
        agent.advance()
        self.assertEqual(agent.inspect(task)["status"], "completed")

    def test_plan_and_direct_api_calls_transfer_exact_results(self):
        class World(_World):
            def execute(self, code):
                if "spotify.login" in code:
                    assert "'username': 'example'" in code
                    return '{"access_token":"opaque-test-value"}'
                assert "'access_token': 'opaque-test-value'" in code
                return '{"ok":true}'

        backend = AppWorldBackend(World())
        for name in ("spotify__login", "spotify__read"):
            backend.docs[name] = {"schema": {"type": "object"}, "description": ""}
        _, child = _dispatch_plan(
            backend,
            {
                "script": "\n".join(
                    [
                        'login = call("spotify__login", arguments_json=json_encode({"username": "example"}))',
                        'read = call("spotify__read", arguments_json=json_encode({"access_token": login.value.parsed_output.access_token}))',
                        'return {"available": read.value.parsed_output.ok}',
                    ]
                )
            },
        )
        self.assertEqual(child.outputs.to_dict()["result"], {"available": True})
        self.assertTrue({"login", "read"} <= set(child.bindings))

    def test_plan_failure_names_step_and_preserves_prior_effects(self):
        class World(_World):
            calls = 0

            def execute(self, code):
                self.calls += 1
                return (
                    '{"ok":true}'
                    if self.calls == 1
                    else "Execution failed. Traceback:\n401 invalid token"
                )

        world = World()
        backend = AppWorldBackend(world)
        script = (
            "\n".join(
                f'{name} = call("api_docs__show_app_descriptions", arguments_json="{{}}")'
                for name in ("first", "failed", "never")
            )
            + "\nreturn None"
        )
        agent, child = _dispatch_plan(backend, {"script": script})
        self.assertEqual(child.status.value, "failed")
        self.assertIn("401", child.error.message)
        self.assertEqual(world.calls, 2)
        self.assertEqual(
            [c.status.value for c in agent._controller.children(child.id)],
            ["completed", "failed"],
        )
        self.assertIn("first", child.bindings)

    def test_appworld_json_auth_error_stops_loop_and_publishes_no_result(self):
        class World(_World):
            calls = 0

            def execute(self, code):
                self.calls += 1
                return '{"message":"The access_token must be an ASCII string."}'

        world = World()
        backend = AppWorldBackend(world)
        backend.docs["spotify__like_song"] = {
            "schema": {"type": "object"},
            "description": "",
        }
        agent, plan = _dispatch_plan(
            backend,
            {
                "script": 'for song_id in [1, 2, 3]:\n    like = call("spotify__like_song", arguments_json=json_encode({"song_id": song_id}))\nreturn None'
            },
        )
        self.assertEqual(world.calls, 1)
        self.assertEqual(plan.status.value, "failed")
        self.assertIn("400", plan.error.message)
        self.assertFalse(plan.outputs)
        (operation,) = agent._controller.children(plan.id)
        self.assertFalse(operation.outputs)

    def test_social_feed_pagination_keeps_items_and_reports_failed_page(self):
        class PagedWorld(_World):
            pages = ()

            def execute(self, code):
                assert "venmo.show_social_feed" in code
                assert "'page_limit': 20" in code
                call = ast.parse(code).body[0].value.args[0]
                args = ast.literal_eval(call.keywords[0].value)
                page = args["page_index"]
                self.pages = (*self.pages, page)
                if self.pages == (0,):
                    return json.dumps(list(range(20)))
                if self.pages == (0, 1):
                    return '{"message":"The access_token must be an ASCII string."}'
                assert self.pages == (0, 1, 1)
                return json.dumps([20])

        world = PagedWorld()
        backend = AppWorldBackend(world)
        backend.docs["venmo__show_social_feed"] = {"schema": {"type": "object"}}
        result = backend.execute(
            "collect_pages",
            {
                "action": "venmo__show_social_feed",
                "arguments": {},
                "max_pages": 5,
            },
            "feed",
        )
        self.assertEqual(world.pages, (0, 1))
        self.assertEqual(result["value"]["items"], list(range(20)))
        self.assertEqual(result["value"]["pages_completed"], 1)
        self.assertFalse(result["value"]["complete"])
        self.assertEqual(result["value"]["stop_reason"], "page_error")
        self.assertIn("400", result["value"]["page_error"])
        continuation = result["value"]["continuation"]
        self.assertEqual(continuation["next_page"], 1)
        with self.assertRaisesRegex(ValueError, "original query"):
            backend.execute(
                "collect_pages",
                {
                    "action": "venmo__show_social_feed",
                    "arguments": {
                        "access_token": "different",
                        "$continuation": continuation,
                    },
                    "max_pages": 5,
                },
                "different",
            )
        resumed = backend.execute(
            "collect_pages",
            {
                "action": "venmo__show_social_feed",
                "arguments": {"$continuation": continuation},
                "max_pages": 5,
            },
            "resume",
        )
        self.assertEqual(world.pages, (0, 1, 1))
        self.assertEqual(resumed["value"]["items"], [20])
        self.assertTrue(resumed["value"]["reached_end"])
        self.assertFalse(resumed["value"]["complete"])
        self.assertNotIn("continuation", resumed["value"])

    def test_collect_pages_reads_the_complete_operation_envelope(self):
        class World(_World):
            def execute(self, code):
                return json.dumps(
                    list(range(20)) if "'page_index': 0" in code else [20]
                )

        backend = AppWorldBackend(World())
        backend.docs["spotify__show_liked_songs"] = {
            "schema": {"type": "object"},
            "description": "",
        }
        batch = backend.execute(
            "collect_pages",
            {"action": "spotify__show_liked_songs", "arguments": {}, "max_pages": 1},
            "first",
        )["value"]
        self.assertEqual(batch["items"], list(range(20)))
        self.assertFalse(batch["complete"])
        self.assertEqual(batch["continuation"]["next_page"], 1)
        _, child = _dispatch_plan(
            backend,
            {
                "script": 'pages = call("collect_pages", action="spotify__show_liked_songs", arguments={}, max_pages=3)\nreturn pages.value.items'
            },
        )
        self.assertEqual(child.outputs.to_dict()["result"], list(range(21)))

    def test_collected_items_preserve_source_coverage_through_plan_exports(self):
        class World(_World):
            def execute(self, code):
                if "spotify.show_song_library" in code:
                    return "[]"
                if (
                    "spotify.show_playlist_library" in code
                    and "'page_index': 0" in code
                ):
                    return json.dumps(list(range(20)))
                return "Execution failed. Traceback:\n401 invalid token"

        backend = AppWorldBackend(World())
        for kind in ("song", "album", "playlist"):
            backend.docs[f"spotify__show_{kind}_library"] = {
                "schema": {"type": "object"},
                "description": "",
            }
        script = "\n".join(
            f'{kind} = call("collect_pages", action="spotify__show_{kind}_library", arguments={{}}, max_pages=2)'
            for kind in ("song", "album", "playlist")
        )
        script += '\nreturn {"libraries": {"songs": song.value.items, "albums": album.value.items, "playlists": playlist.value.items}}'
        agent, plan = _dispatch_plan(backend, {"script": script})
        self.assertEqual(
            plan.outputs.to_dict()["result"],
            {"libraries": {"songs": [], "albums": [], "playlists": list(range(20))}},
        )
        entry = agent._controller.data_store.entries[plan.output_refs["result"]]
        reports = {tuple(a["path"]): a["status"] for a in entry["coverage"]}
        self.assertEqual(reports[("libraries", "songs")], "complete")
        self.assertEqual(reports[("libraries", "albums")], "unknown")
        self.assertEqual(reports[("libraries", "playlists")], "partial")

    def test_direct_page_reports_unknown_more_until_short_page(self):
        class PagedWorld(_World):
            def execute(self, code):
                return json.dumps([1] if "'page_index': 1" in code else [1, 2])

        backend = AppWorldBackend(PagedWorld())
        action = "venmo__show_social_feed"
        backend.docs[action] = {
            "description": "",
            "schema": {
                "type": "object",
                "properties": {
                    "page_index": {"default": 0},
                    "page_limit": {"default": 2},
                },
            },
        }
        first = backend.execute(action, {"arguments_json": "{}"}, "first")["value"]
        self.assertEqual(first["parsed_output"], [1, 2])
        self.assertIsNone(first["page"]["has_more"])
        self.assertEqual(first["page"]["page_index"], 0)
        self.assertEqual(first["page"]["ordering"]["field"], "created_at")
        self.assertEqual(
            first["page"]["continuation"], {"page_index": 1, "page_limit": 2}
        )
        last = backend.execute(
            action,
            {
                "arguments_json": json.dumps(first["page"]["continuation"]),
            },
            "last",
        )["value"]
        self.assertIs(last["page"]["has_more"], False)
        self.assertIsNone(last["page"]["continuation"])

    def test_collect_pages_rejects_manual_page_fields_before_reading(self):
        class NoReadWorld(_World):
            def execute(self, code):
                raise AssertionError(
                    "invalid pagination arguments must not reach AppWorld"
                )

        backend = AppWorldBackend(NoReadWorld())
        action = "venmo__show_social_feed"
        backend.docs[action] = {"description": "", "schema": {"type": "object"}}
        for key, value in (("page_index", 0), ("page_index", 1), ("page_limit", 20)):
            with (
                self.subTest(key=key, value=value),
                self.assertRaisesRegex(
                    ValueError,
                    "collect_pages manages pagination arguments",
                ),
            ):
                backend.execute(
                    "collect_pages",
                    {
                        "action": action,
                        "arguments": {key: value},
                        "max_pages": 2,
                    },
                    "invalid-pagination",
                )

    def test_ordered_collection_rejects_incompatible_cutoffs_at_admission(self):
        class NoReadWorld(_World):
            def execute(self, code):
                raise AssertionError(
                    "invalid cutoffs must not consume an environment interaction"
                )

        backend = AppWorldBackend(NoReadWorld())
        action = "venmo__show_social_feed"
        backend.docs[action] = {"description": "", "schema": {"type": "object"}}
        for cutoff in (
            "2023-05-17T00:00:00Z",
            "2023-05-17T00:00:00+00:00",
            "2023-05-17T00:00:00+09:00",
            "2023-05-17T00:00:00-05:00",
        ):
            arguments = {
                "action": action,
                "arguments": {"$stop_at_or_before": cutoff},
                "max_pages": 5,
            }
            for entry in (
                lambda: backend.validate("collect_pages", arguments),
                lambda: backend.execute("collect_pages", arguments, "invalid-cutoff"),
            ):
                with (
                    self.subTest(cutoff=cutoff),
                    self.assertRaisesRegex(
                        ValueError,
                        r"arguments\.\$stop_at_or_before: must be a timezone-free ISO datetime",
                    ),
                ):
                    entry()
        description = next(
            c for c in backend.list_capabilities() if c["name"] == "collect_pages"
        )["description"]
        self.assertIn("timezone-free ISO datetime", description)

    def test_ordered_collection_rejects_malformed_cutoffs_at_admission(self):
        backend = AppWorldBackend(_World())
        action = "venmo__show_social_feed"
        backend.docs[action] = {"description": "", "schema": {"type": "object"}}
        for cutoff in ("not-a-datetime", 123, [], {}):
            with (
                self.subTest(cutoff=cutoff),
                self.assertRaisesRegex(
                    ValueError,
                    r"arguments\.\$stop_at_or_before: must be an ISO datetime string",
                ),
            ):
                backend.validate(
                    "collect_pages",
                    {
                        "action": action,
                        "arguments": {"$stop_at_or_before": cutoff},
                        "max_pages": 5,
                    },
                )

    def test_ordered_collection_preserves_progress_with_precise_timestamp_errors(self):
        class PagedWorld(_World):
            def __init__(self, bad_item):
                self.bad_item = bad_item
                self.pages = []

            def execute(self, code):
                call = ast.parse(code).body[0].value.args[0]
                page = ast.literal_eval(call.keywords[0].value)["page_index"]
                self.pages.append(page)
                assert page in (0, 1)
                if page == 0:
                    return json.dumps([{"created_at": "2023-05-18T00:00:00"}] * 20)
                return json.dumps(
                    [{"created_at": "2023-05-17T02:00:00"}] * 19 + [self.bad_item]
                )

        cases = [
            (None, "required datetime field"),
            ({}, "required datetime field"),
            ({"created_at": None}, "must be an ISO datetime string"),
            ({"created_at": "invalid"}, "must be an ISO datetime string"),
        ]
        cases.extend(
            (
                {"created_at": "2023-05-17T00:00:00" + offset},
                "must be a timezone-free ISO datetime",
            )
            for offset in ("Z", "+00:00", "+09:00", "-05:00")
        )
        for bad_item, message in cases:
            with self.subTest(bad_item=bad_item):
                world = PagedWorld(bad_item)
                backend = AppWorldBackend(world)
                backend.docs["venmo__show_social_feed"] = {
                    "description": "",
                    "schema": {"type": "object"},
                }
                result = backend.execute(
                    "collect_pages",
                    {
                        "action": "venmo__show_social_feed",
                        "arguments": {"$stop_at_or_before": "2023-05-17T00:00:00"},
                        "max_pages": 5,
                    },
                    "invalid-page",
                )
                value = result["value"]
                self.assertEqual(world.pages, [0, 1])
                self.assertEqual(len(value["items"]), 20)
                self.assertEqual(value["pages_completed"], 1)
                self.assertEqual(value["continuation"]["next_page"], 1)
                self.assertEqual(value["stop_reason"], "page_error")
                self.assertTrue(
                    value["page_error"].startswith("page[19].created_at: " + message)
                )
                self.assertFalse(value["stop_condition_met"])
                self.assertFalse(value["complete"])
                self.assertEqual(result["coverage"]["state"], "partial")
                self.assertEqual(result["coverage"]["lookup_status"], "failed")

    def test_ordered_collection_stops_at_boundary_without_claiming_full_feed(self):
        class PagedWorld(_World):
            def __init__(self):
                self.pages = []
                self.reverse_second_page = False

            def execute(self, code):
                call = ast.parse(code).body[0].value.args[0]
                args = ast.literal_eval(call.keywords[0].value)
                assert set(args) == {"page_index", "page_limit"}
                page = args["page_index"]
                self.pages.append(page)
                assert page in (0, 1)
                if page == 0:
                    dates = ["2023-05-18T00:00:00"] * 20
                else:
                    dates = ["2023-05-17T02:00:00"] * 19 + ["2023-05-16T23:00:00"]
                    if self.reverse_second_page:
                        dates.reverse()
                return json.dumps([{"created_at": date} for date in dates])

        world = PagedWorld()
        backend = AppWorldBackend(world)
        for action in ("venmo__show_social_feed", "venmo__show_transactions"):
            backend.docs[action] = {"description": "", "schema": {"type": "object"}}
        arguments = {"$stop_at_or_before": "2023-05-17T00:00:00"}
        with self.assertRaisesRegex(ValueError, "trusted descending"):
            backend.execute(
                "collect_pages",
                {
                    "action": "venmo__show_transactions",
                    "arguments": arguments,
                    "max_pages": 5,
                },
                "unordered",
            )
        self.assertEqual(world.pages, [])
        plan = {
            "script": 'feed = call("collect_pages", action="venmo__show_social_feed", arguments={"$stop_at_or_before":"2023-05-17T00:00:00"}, max_pages=5)\nreturn {"value": {"feed": feed.value}}'
        }
        _, child = _dispatch_plan(backend, plan)
        result = child.outputs.to_dict()["result"]["value"]["feed"]
        self.assertEqual(world.pages, [0, 1])
        self.assertEqual(len(result["items"]), 40)
        self.assertTrue(result["stop_condition_met"])
        self.assertFalse(result["complete"])
        self.assertFalse(result["reached_end"])
        self.assertEqual(result["stop_reason"], "stop_condition")
        self.assertEqual(result["continuation"]["next_page"], 2)
        world.pages.clear()
        world.reverse_second_page = True
        invalid = backend.execute(
            "collect_pages",
            {
                "action": "venmo__show_social_feed",
                "arguments": arguments,
                "max_pages": 5,
            },
            "invalid_order",
        )["value"]
        self.assertEqual(world.pages, [0, 1])
        self.assertEqual(len(invalid["items"]), 20)
        self.assertFalse(invalid["stop_condition_met"])
        self.assertEqual(invalid["stop_reason"], "page_error")
        self.assertEqual(invalid["continuation"]["next_page"], 1)
        self.assertIn(
            "descending datetime contract for created_at", invalid["page_error"]
        )

    def test_script_returns_one_structured_value_and_rejects_output_aliases(self):
        backend = AppWorldBackend(_World())
        for result in ("None", "{}", "[]", '{"rows": [1, 2], "label": "exact"}'):
            with self.subTest(result=result):
                _, plan = _dispatch_plan(backend, {"script": "return " + result})
                self.assertEqual(
                    plan.outputs.to_dict()["result"], ast.literal_eval(result)
                )
        for obsolete in ("outputs", "return_step_ids"):
            with self.assertRaises(ValueError):
                backend.validate(
                    "execute_plan", {"script": "return None", obsolete: []}
                )

    def test_collect_pages_stops_at_the_world_limit(self):
        class LimitedWorld(_World):
            max_interactions = 1
            num_interactions = 0

            def execute(self, code):
                assert self.num_interactions < self.max_interactions
                self.num_interactions += 1
                return json.dumps(list(range(20)))

        backend = AppWorldBackend(LimitedWorld())
        backend.docs["spotify__show_following_artists"] = {"schema": {"type": "object"}}
        result = backend.execute(
            "collect_pages",
            {
                "action": "spotify__show_following_artists",
                "arguments": {},
                "max_pages": 3,
            },
            "pages",
        )
        self.assertEqual(
            {k: v for k, v in result["value"].items() if k != "continuation"},
            {
                "items": list(range(20)),
                "complete": False,
                "pages_completed": 1,
                "reached_end": False,
                "start_page": 0,
                "page_size": 20,
                "stop_reason": "world_interaction_limit",
            },
        )
        self.assertEqual(result["value"]["continuation"]["next_page"], 1)

    def test_failed_plan_reuses_declared_loop_progress_after_snapshot_restore(self):
        class RecoveryWorld(_World):
            def __init__(self):
                self.calls = []

            def execute(self, code):
                call = ast.parse(code).body[0].value.args[0]
                args = ast.literal_eval(call.keywords[0].value)
                self.calls.append((call.func.attr, args))
                if args.get("note_id") == 2:
                    return "Execution failed. Traceback:\nUnavailable"
                return '{"content":"first note"}'

        class RecoveryModel:
            def decide(self, context):
                records = context["execution_records"]
                if not records:
                    return ExecuteProgram(
                        Call(
                            "execute_plan",
                            {
                                "script": 'reads = []\nfor note in [1, 2, 3]:\n    row = call("simple_note__show_note", arguments_json=json_encode({"note_id": note}))\n    reads = append(reads, row)\nreturn reads',
                                "recovery_bindings": ["reads"],
                            },
                        )
                    )
                if len(records) == 1:
                    assert records[0]["status"] == "failed"
                    reference = records[0]["recovery_bindings"]["reads"]
                    return ExecuteProgram(
                        Call(
                            "execute_plan",
                            {
                                "inputs": {"saved": reference},
                                "script": 'write = call("file_system__create_file", arguments_json=json_encode({"content": saved[0].value.parsed_output.content}))\nreturn write',
                            },
                        )
                    )
                return FinishGoal({})

        world = RecoveryWorld()
        backend = AppWorldBackend(world)
        for name in ("simple_note__show_note", "file_system__create_file"):
            backend.docs[name] = {"schema": {"type": "object"}, "description": ""}
        agent = TulgaAgent(RecoveryModel(), backend)
        goal = agent.submit("Recover the successful reads")
        for _ in range(6):
            agent._controller.step()
        (failed,) = agent._controller.children(goal)
        self.assertEqual(failed.status.value, "failed")
        self.assertFalse(failed.outputs)
        self.assertEqual(set(failed.partial_output_refs), {"reads"})
        self.assertEqual(failed.partial_output_refs["reads"], failed.bindings["reads"])
        controller = agent._controller
        agent._controller = Controller.from_snapshot(
            controller.snapshot(), controller.mechanisms
        )
        agent.advance()
        failed, recovered = agent._controller.children(goal)
        self.assertEqual(recovered.status.value, "completed")
        self.assertEqual(
            recovered.input_refs["saved"], failed.partial_output_refs["reads"]
        )
        self.assertEqual(
            world.calls,
            [
                ("show_note", {"note_id": 1}),
                ("show_note", {"note_id": 2}),
                ("create_file", {"content": "first note"}),
            ],
        )

    def test_failed_plan_context_renders_large_values_once_and_preserves_binding(self):
        rows = [{"content": f"full-row-{i}-" + "x" * 700} for i in range(12)]

        class FeedWorld(_World):
            def execute(self, code):
                assert "venmo.show_social_feed" in code
                return json.dumps(rows)

        class Model:
            observed = None

            def decide(self, context):
                records = context["execution_records"]
                if not records:
                    return ExecuteProgram(
                        Call(
                            "execute_plan",
                            {
                                "script": 'feed = call("collect_pages", action="venmo__show_social_feed", arguments={}, max_pages=1)\nbad = call("transform_collection", data=feed.value.items, others=[], operations=[{"op":"pluck","path":["missing"]}])\nreturn bad',
                                "recovery_bindings": ["feed"],
                            },
                        )
                    )
                if len(records) == 1:
                    self.observed = context
                    reference = records[0]["recovery_bindings"]["feed"]
                    return ExecuteProgram(
                        Call(
                            "transform_collection",
                            {
                                "data": reference + ".value.items",
                                "others": [],
                                "operations": [{"op": "count"}],
                            },
                        )
                    )
                return FinishGoal({"answer": records[-1]["output"]["result"]["value"]})

        model = Model()
        backend = AppWorldBackend(FeedWorld())
        backend.docs["venmo__show_social_feed"] = {
            "schema": {"type": "object"},
            "description": "",
        }
        agent = TulgaAgent(model, backend)
        goal = agent.submit("Count the observations after a failed projection")
        agent.advance()
        context = model.observed
        self.assertEqual(json.dumps(context).count(rows[0]["content"]), 1)
        record = context["execution_records"][0]
        steps = record["execution_history"]["execution_records"]
        self.assertEqual(steps[0]["status"], "succeeded")
        self.assertEqual(steps[1]["status"], "failed")
        self.assertIn("missing", steps[1]["error"]["message"])
        pointer = steps[1]["execution_history"]["inputs"]["data"]["shown_at"]
        value = context
        for part in pointer.removeprefix("#/").split("/"):
            value = value[int(part)] if isinstance(value, list) else value[part]
        self.assertEqual(value, rows)
        self.assertEqual(agent._controller.frames[goal].outputs["answer"], len(rows))

    def test_plan_foreach_consumes_stored_rows_in_order(self):
        class World(_World):
            def __init__(self):
                self.calls = []

            def execute(self, code):
                args = ast.literal_eval(
                    ast.parse(code).body[0].value.args[0].keywords[0].value
                )
                self.calls.append(args["id"])
                return json.dumps({"index": len(self.calls)})

        world = World()
        backend = AppWorldBackend(world)
        backend.docs["api_docs__show_app_descriptions"]["schema"]["properties"] = {
            "id": {"type": "integer"}
        }
        script = 'results = []\nfor row in rows:\n    result = call("api_docs__show_app_descriptions", arguments_json=json_encode({"id": row.id}))\n    results = append(results, result.value.parsed_output)\nreturn results'
        _, plan = _dispatch_plan(
            backend, {"script": script, "inputs": {"rows": [{"id": 9}, {"id": 2}]}}
        )
        self.assertEqual(plan.outputs.to_dict()["result"], [{"index": 1}, {"index": 2}])
        self.assertEqual(world.calls, [9, 2])
        world.calls.clear()
        _, plan = _dispatch_plan(
            backend, {"script": script, "inputs": {"rows": [{"id": 9}] * 101}}
        )
        self.assertEqual(plan.status.value, "failed")
        self.assertIn("for iteration limit exceeded", plan.error.message)
        self.assertFalse(world.calls)

    def test_plan_reuses_read_loop_results_to_derive_write_arguments(self):
        class World(_World):
            def __init__(self):
                self.reads = []
                self.writes = []

            def execute(self, code):
                call = ast.parse(code).body[0].value.args[0]
                args = ast.literal_eval(call.keywords[0].value)
                if call.func.attr == "show_note":
                    self.reads.append(args["note_id"])
                    return json.dumps(
                        {
                            "title": f"Note {args['note_id']}",
                            "content": f"Body {args['note_id']}\n",
                        }
                    )
                self.writes.append(args)
                return '{"message":"created"}'

        world = World()
        backend = AppWorldBackend(world)
        for name in ("simple_note__show_note", "file_system__create_file"):
            backend.docs[name] = {"schema": {"type": "object"}, "description": ""}
        script = 'reads = []\nfor note_id in note_ids:\n    row = call("simple_note__show_note", arguments_json=json_encode({"note_id": note_id}))\n    reads = append(reads, row)\nfor row in reads:\n    write = call("file_system__create_file", arguments_json=json_encode({"file_path": concat_text(directory, replace_text(row.value.parsed_output.title, " ", "_"), ".md"), "content": row.value.parsed_output.content}))\nreturn None'
        _, plan = _dispatch_plan(
            backend,
            {
                "script": script,
                "inputs": {"note_ids": [9, 2], "directory": "~/backups/"},
            },
        )
        self.assertEqual(plan.status.value, "completed")
        self.assertEqual(world.reads, [9, 2])
        self.assertEqual(
            world.writes,
            [
                {"file_path": f"~/backups/Note_{i}.md", "content": f"Body {i}\n"}
                for i in (9, 2)
            ],
        )

    def test_deterministic_primitives_are_registered_and_resolve_results(self):
        backend = AppWorldBackend(_World())
        capabilities = {item["name"]: item for item in backend.list_capabilities()}
        self.assertTrue(
            {"transform_collection", "calculate_exact", "collect_pages", "execute_plan"}
            <= set(capabilities)
        )
        self.assertIn("if/else and return", capabilities["execute_plan"]["description"])
        for legacy in ('"$step"', '"$ref"', '"$binding"', '"steps"'):
            self.assertNotIn(legacy, capabilities["execute_plan"]["description"])
        _, child = _dispatch_plan(
            backend,
            {
                "script": 'unique = call("transform_collection", data=rows, others=[], operations=[{"op":"unique"}])\ncount = call("transform_collection", data=unique.value, others=[], operations=[{"op":"count"}])\nreturn count.value',
                "inputs": {"rows": [1, 1, 2]},
            },
        )
        self.assertEqual(child.outputs["result"], 2)

    def test_plan_only_receives_explicit_inputs_and_preserves_data_identity(self):
        class World(_World):
            def execute(self, code):
                if "spotify.login" in code:
                    return '{"access_token":"issued-to-parent"}'
                if "'access_token': 'issued-to-parent'" not in code:
                    raise AssertionError("expected the exact stored token")
                return '{"ok":true}'

        class Model:
            def decide(self, context):
                records = context["execution_records"]
                if not records:
                    return ExecuteProgram(
                        Call("spotify__login", {"arguments_json": "{}"})
                    )
                if len(records) == 1:
                    binding = next(iter(context["information"]))
                    return ExecuteProgram(
                        Call(
                            "execute_plan",
                            {
                                "inputs": {"credentials": "$" + binding},
                                "script": 'read = call("spotify__read", arguments_json=json_encode({"access_token": credentials.value.parsed_output.access_token}))\nreturn {"value": {"available": read.value.parsed_output.ok}}',
                            },
                        )
                    )
                assert context["execution_records"][-1]["status"] == "succeeded"
                return FinishGoal({})

        backend = AppWorldBackend(World())
        for name in ("spotify__login", "spotify__read"):
            backend.docs[name] = {"schema": {"type": "object"}, "description": ""}
        agent = TulgaAgent(Model(), backend)
        task = agent.submit("explicit transfer")
        agent.advance()
        login, plan = agent._controller.children(task)
        self.assertEqual(agent.inspect(task)["status"], "completed")
        self.assertEqual(plan.input_refs["credentials"], login.output_refs["result"])
        self.assertEqual(set(plan.bindings), {"credentials", "read"})
        self.assertEqual(plan.outputs.to_dict()["result"]["value"], {"available": True})

    def test_plan_step_reference_survives_restoring_with_a_fresh_backend(self):
        class World(_World):
            def execute(self, code):
                if "spotify.login" in code:
                    return '{"access_token":"persisted-token"}'
                if "'access_token': 'persisted-token'" not in code:
                    raise AssertionError(
                        "the restored Plan must read its local binding"
                    )
                return '{"ok":true}'

        def backend():
            instance = AppWorldBackend(World())
            for name in ("spotify__login", "spotify__read"):
                instance.docs[name] = {"schema": {"type": "object"}, "description": ""}
            return instance

        class Model:
            def decide(self, context):
                if not context["execution_records"]:
                    return ExecuteProgram(
                        Call(
                            "execute_plan",
                            {
                                "script": 'login = call("spotify__login", arguments_json="{}")\nread = call("spotify__read", arguments_json=json_encode({"access_token": login.value.parsed_output.access_token}))\nreturn {"value": {"ok": read.value.parsed_output.ok}}'
                            },
                        )
                    )
                return FinishGoal({})

        import tempfile
        from pathlib import Path

        agent = TulgaAgent(Model(), backend())
        task = agent.submit("resume a partial plan")
        agent.advance(max_steps=3)
        (plan,) = agent._controller.children(task)
        self.assertEqual(plan.status.value, "ready")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "controller.json"
            agent.save(path)
            restored = TulgaAgent.resume(path, Model(), backend())
            restored.advance()
        (plan,) = restored._controller.children(task)
        self.assertEqual(plan.outputs.to_dict()["result"]["value"], {"ok": True})
        self.assertEqual(len(restored._controller.children(plan.id)), 2)

    def test_invalid_plan_is_rejected_without_dispatch_and_can_be_corrected(self):
        class Model:
            def decide(self, context):
                number = context["execution_state"]["decision_count"]
                if number == 0:
                    assert not context["execution_records"]
                    return ExecuteProgram(
                        Call(
                            "execute_plan",
                            {"script": "return 1", "inputs": {"value": "$undeclared"}},
                        )
                    )
                if number == 1:
                    assert not context["execution_records"]
                    assert (
                        "unknown or invalid information binding"
                        in context["execution_state"]["preparation_error"]
                    )
                    return ExecuteProgram(
                        Call(
                            "api_docs__show_app_descriptions",
                            {
                                "arguments_json": '{"value":"$missing"}',
                            },
                        )
                    )
                if number == 2:
                    assert not context["execution_records"]
                    assert (
                        "unknown or invalid information binding"
                        in context["execution_state"]["preparation_error"]
                    )
                    return ExecuteProgram(
                        Call(
                            "api_docs__show_app_descriptions", {"arguments_json": "{}"}
                        )
                    )
                assert len(context["execution_records"]) == 1
                return FinishGoal({})

        backend = AppWorldBackend(_World())
        backend.docs["api_docs__show_app_descriptions"]["schema"]["properties"][
            "value"
        ] = {}
        agent = TulgaAgent(Model(), backend)
        task = agent.submit("recover from invalid plan")
        agent.advance()
        self.assertEqual(agent.inspect(task)["status"], "completed")
        self.assertEqual(agent.inspect(task)["decision_count"], 4)
        self.assertEqual(len(agent._controller.children(task)), 1)

    def test_retired_step_form_is_rejected_and_scoped_references_remain_authorized(
        self,
    ):
        from tulga.core.information_manager import InformationView

        backend = AppWorldBackend(_World())
        with self.assertRaises(ValueError):
            backend.lower_operation(
                "execute_plan", {"plan": {"steps": []}, "inputs": {}}, InformationView()
            )
        view = InformationView(bound_values={"prior_result": {"value": "exact"}})
        self.assertEqual(view.resolve("$prior_result.value"), "exact")
        with self.assertRaisesRegex(
            ValueError, "unknown or invalid information binding"
        ):
            view.resolve("$other_frame.value")

    def test_exact_arithmetic_is_deterministic(self):
        result = AppWorldBackend(_World()).execute(
            "calculate_exact",
            {"spec": {"operation": "sum", "values": ["46", "40", "-5"], "places": 0}},
            "sum",
        )
        self.assertEqual(result["value"]["value"], "81")

    def test_native_collection_pipeline_grounds_structured_arguments(self):
        from jsonschema import Draft202012Validator
        from tulga.contracts.models import ModelResponse

        class Model:
            decisions = iter(
                [
                    {
                        "data": "$rows",
                        "others": ["$accepted"],
                        "operations": [
                            {
                                "op": "filter",
                                "path": ["score"],
                                "comparison": "gt",
                                "value": "$threshold",
                            },
                            {
                                "op": "intersection",
                                "path": ["id"],
                                "other": 0,
                                "other_path": [],
                            },
                            {"op": "sort", "path": ["score"], "order": "descending"},
                            {"op": "pluck", "path": ["score"]},
                        ],
                    },
                    {
                        "data": [12, 7, 12],
                        "others": [],
                        "operations": [{"op": "count"}],
                    },
                ]
            )

            def complete_tools(self, prompt, tools):
                args = next(self.decisions, None)
                if args is None:
                    return ModelResponse("done")
                name = "transform_collection"
                schema = next(
                    tool["parameters"] for tool in tools if tool["name"] == name
                )
                Draft202012Validator(schema).validate(args)
                return ModelResponse(
                    "", tool_calls=[{"name": name, "arguments": json.dumps(args)}]
                )

        agent = TulgaAgent(
            Model(), AppWorldBackend(_World()), reactive_interface="native"
        )
        task = agent.submit(
            "Select and sort scores",
            inputs={
                "rows": [
                    {"id": 1, "score": 7},
                    {"id": 2, "score": 12},
                    {"id": 3, "score": 20},
                ],
                "accepted": [1, 2],
                "threshold": 6,
            },
        )
        agent.advance()
        first, second = agent._controller.children(task)
        self.assertEqual(first.outputs.to_dict()["result"]["value"], [12, 7])
        self.assertEqual(second.outputs.to_dict()["result"]["value"], 3)

    def test_plan_resolves_calculator_array_reference_and_completes(self):
        _, child = _dispatch_plan(
            AppWorldBackend(_World()),
            {
                "script": 'total = call("calculate_exact", spec={"operation":"sum","values":likes,"places":0})\nreturn total.value.value',
                "inputs": {"likes": [46, 40, -5]},
            },
        )
        self.assertEqual(child.status.value, "completed")
        self.assertEqual(child.outputs["result"], "81")

    def test_plain_response_does_not_become_supervisor_submission(self):
        world = _World()
        with self.assertRaisesRegex(ValueError, "Call supervisor__complete_task"):
            AppWorldBackend(world).map_reactive_output(
                {"kind": "respond", "text": "the answer"}, {}
            )

    def test_native_supervisor_arguments_are_wrapped_at_adapter_boundary(self):
        world = _World()
        decision = AppWorldBackend(world).map_reactive_output(
            {
                "kind": "tool",
                "name": "supervisor__complete_task",
                "arguments": {"answer": 81, "status": "fail"},
            },
            {},
        )
        self.assertEqual(
            json.loads(decision["arguments"]["arguments_json"]),
            {"answer": 81, "status": "fail"},
        )

    def test_directory_maps_submission_to_invoke_action(self):
        world = _World()
        decision = CapabilityDirectory(world).map_reactive_output(
            {
                "kind": "tool",
                "name": "supervisor__complete_task",
                "arguments": {"arguments_json": '{"answer":"the answer"}'},
            },
            {},
        )
        self.assertEqual(decision["name"], "invoke_action")
        self.assertEqual(decision["arguments"]["action"], "supervisor__complete_task")


if __name__ == "__main__":
    unittest.main()
