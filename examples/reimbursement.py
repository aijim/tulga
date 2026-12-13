"""Run with python -m examples.reimbursement, without an API key."""

from tulga import context, goal


@goal
def select_expenses(expenses: list[dict], limit: int) -> list[int]:
    """Return the IDs of expenses at or below the reimbursement limit."""


def reimbursement_total(expenses: list[dict], limit: int) -> int:
    eligible = set(select_expenses(expenses, limit))
    return sum(expense["amount"] for expense in expenses if expense["id"] in eligible)


@goal(namespace={"reimbursement_total": reimbursement_total})
def report(expenses: list[dict], limit: int) -> dict:
    """Prepare a reimbursement report."""


def main():
    actions = iter(
        [
            {
                "kind": "execute",
                "code": "total = reimbursement_total(expenses, limit)",
            },
            {
                "kind": "execute",
                "code": "ids = [item['id'] for item in expenses if item['amount'] <= limit]",
            },
            {"kind": "return", "name": "ids"},
            {"kind": "execute", "code": "result = {'reimbursement': total}"},
            {"kind": "return", "name": "result"},
        ]
    )
    expenses = [
        {"id": 1, "amount": 12},
        {"id": 2, "amount": 40},
        {"id": 3, "amount": 8},
    ]
    with context(model=lambda prompt: next(actions)):
        result = report(expenses, 20)
    assert result == {"reimbursement": 20}
    print(result)


if __name__ == "__main__":
    main()
