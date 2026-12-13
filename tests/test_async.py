import asyncio
import gc
import inspect
import weakref

import pytest

from tulga import GoalBudgetExceeded, context, goal

from test_invocation import cell, done, script


def async_script(*actions):
    adapter = script(*actions)

    async def model(prompt):
        return adapter(prompt)

    return model


def test_async_future_suspends_without_model_calls():
    async def host():
        loop = asyncio.get_running_loop()
        response = loop.create_future()
        waiting = asyncio.Event()
        prompts = []

        async def request_approval(description):
            assert description == "send request"
            waiting.set()
            return await response

        @goal(namespace={"request_approval": request_approval})
        async def investigate() -> dict:
            """Obtain approval."""

        async def model(prompt):
            prompts.append(prompt)
            if len(prompts) == 1:
                return cell(
                    "marker = 'open'; approved = await request_approval('send request')"
                )
            if len(prompts) == 2:
                assert prompt["variables"]["approved"] is True
                return cell("result = {'status': marker, 'approved': approved}")
            return done("result")

        assert inspect.iscoroutinefunction(investigate)
        with context(model=model):
            work = asyncio.create_task(investigate())
            await asyncio.wait_for(waiting.wait(), 2)
            await asyncio.sleep(0)
            assert len(prompts) == 1 and not work.done()
            response.set_result(True)
            assert await asyncio.wait_for(work, 2) == {
                "status": "open",
                "approved": True,
            }

    asyncio.run(host())


def test_nested_async_goals_with_queue_and_parent_locals():
    async def host():
        queue = asyncio.Queue()
        await queue.put(8)

        @goal(namespace={"queue": queue})
        async def read() -> int:
            """Read an event."""

        @goal(namespace={"read": read})
        async def f(start: int) -> int:
            """Combine an event."""

        model = async_script(
            cell("local = start; event = await read()"),
            cell("assert 'local' not in globals(); value = await queue.get()"),
            done("value"),
            cell("result = event + local"),
            done("result"),
        )
        with context(model=model):
            assert await f(4) == 12

    asyncio.run(host())


def test_mixed_calls_follow_normal_python_and_preserve_configuration_scope():
    @goal
    def sync(value: int) -> int:
        """Synchronous."""

    def resolve_sync(value):
        with context(model=script(done("value"))):
            return sync(value)

    @goal(namespace={"resolve_sync": resolve_sync, "offload": asyncio.to_thread})
    async def f(value: int) -> int:
        """Asynchronous."""

    def host_returns_coroutine():
        return f(8)

    async def host():
        with context(
            model=async_script(
                cell("result = await offload(resolve_sync, value)"), done("result")
            )
        ):
            assert await host_returns_coroutine() == 8

    asyncio.run(host())


def test_mode_mismatch_is_explicit():
    @goal
    def sync(value: int) -> int:
        """Synchronous."""

    @goal
    async def async_goal(value: int) -> int:
        """Asynchronous."""

    with (
        context(model=async_script(done("value"))),
        pytest.raises(TypeError, match="synchronous model"),
    ):
        sync(1)

    async def host():
        with (
            context(model=script(done("value"))),
            pytest.raises(TypeError, match="awaitable model"),
        ):
            await async_goal(1)

    asyncio.run(host())


def test_concurrent_goals_keep_separate_namespaces_and_share_budget():
    async def host():
        both_requested = asyncio.Event()
        requests = []

        @goal
        async def f(value: int) -> int:
            """Produce a number."""

        async def model(prompt):
            local = prompt["variables"]
            if "result" in local:
                return done("result")
            requests.append(local["value"])
            if len(requests) == 2:
                both_requested.set()
            await both_requested.wait()
            return cell("result = value * 2")

        with context(max_steps=3, model=model):
            results = await asyncio.wait_for(
                asyncio.gather(f(2), f(5), return_exceptions=True), 2
            )
        assert sorted(requests) == [2, 5]
        returned = [item for item in results if type(item) is int]
        assert returned in ([4], [10])
        error = next(item for item in results if isinstance(item, GoalBudgetExceeded))
        assert error.scope == "shared"

        with context(max_steps=4, model=model):
            assert await asyncio.gather(f(7), f(9)) == [14, 18]

    asyncio.run(host())


@pytest.mark.parametrize("timeout", [None, 0.05])
def test_cancellation_and_timeout_propagate_and_clean_up(timeout):
    class Item:
        pass

    refs = []

    async def host():
        waiting = asyncio.Event()
        cleaned = asyncio.Event()
        traces = []

        def make():
            item = Item()
            refs.append(weakref.ref(item))
            return item

        async def suspend():
            waiting.set()
            try:
                await asyncio.Future()
            finally:
                cleaned.set()

        @goal(namespace={"make": make, "suspend": suspend})
        async def f() -> int:
            """Wait for an event."""

        async def invoke():
            with context(
                model=async_script(cell("resource = make(); await suspend()")),
                timeout=timeout,
                trace=traces.append,
            ):
                task = asyncio.create_task(f())
                await asyncio.wait_for(waiting.wait(), 2)
                if timeout is None:
                    task.cancel()
                    expected = asyncio.CancelledError
                else:
                    expected = asyncio.TimeoutError
                with pytest.raises(expected):
                    await task

        await invoke()
        assert cleaned.is_set()
        assert traces[-1]["event"] == (
            "invocation_cancelled" if timeout is None else "invocation_failed"
        )

    asyncio.run(host())
    gc.collect()
    assert refs[0]() is None


def test_async_executor_hook_is_awaited():
    async def host():
        executed = []

        async def executor(code, namespace):
            await asyncio.sleep(0)
            executed.append(code)
            exec(code, namespace, namespace)

        @goal
        async def f() -> int:
            """Produce a number."""

        with context(
            model=async_script(cell("answer = 8"), done("answer")), executor=executor
        ):
            assert await f() == 8
        assert executed == ["answer = 8"]

    asyncio.run(host())
