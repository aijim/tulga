"""Run with python -m examples.approval, without an API key."""

import asyncio

from tulga import context, goal


async def main():
    approval = asyncio.get_running_loop().create_future()
    requests = asyncio.Queue()

    async def request_approval(description: str) -> bool:
        await requests.put(description)
        return await approval

    async def refund() -> str:
        if not await request_approval("Refund the order"):
            raise PermissionError("Approval denied")
        return "Refund submitted"

    @goal(namespace={"refund": refund})
    async def handle_request(message: str) -> str:
        """Resolve a refund request."""

    actions = iter(
        [
            {"kind": "execute", "code": "response = await refund()"},
            {"kind": "return", "name": "response"},
        ]
    )

    async def model(prompt):
        return next(actions)

    with context(model=model):
        pending = asyncio.create_task(handle_request("Please refund my order."))
        description = await requests.get()
        assert description == "Refund the order"
        approval.set_result(True)
        result = await pending
    assert result == "Refund submitted"
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
