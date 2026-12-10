"""Tests for scripts/check_pr_order.py, the check that runs before a build starts."""

import check_pr_order

TYPE = "sf:type:pr-order"
READY = "sf:pr-order:status:ready"


def issue(state="open", labels=(TYPE, READY)):
    """An issue shaped like the GitHub REST API returns it (only the fields used)."""
    return {"number": 21, "state": state, "labels": [{"name": n} for n in labels]}


def blocker(number, state):
    return {"number": number, "state": state, "title": f"Issue {number}"}


def test_a_ready_open_pr_order_with_no_blockers_can_be_built():
    assert check_pr_order.problems(issue(), []) == []


def test_closed_blockers_do_not_stop_the_build():
    blockers = [blocker(11, "closed"), blocker(15, "closed")]
    assert check_pr_order.problems(issue(), blockers) == []


def test_an_issue_without_the_pr_order_label_is_not_built():
    result = check_pr_order.problems(issue(labels=(READY,)), [])
    assert result == [
        f"`not_pr_order`: It is not a PR Order: it has no `{TYPE}` label."
    ]


def test_an_issue_without_the_ready_label_is_not_built():
    # The label can be taken off again before the run reads the issue.
    result = check_pr_order.problems(issue(labels=(TYPE,)), [])
    assert result == [f"`not_ready`: It doesn't have the `{READY}` label."]


def test_a_closed_issue_is_not_built():
    result = check_pr_order.problems(issue(state="closed"), [])
    assert result == ["`issue_closed`: It is closed."]


def test_each_open_blocker_is_named():
    blockers = [blocker(11, "closed"), blocker(15, "open"), blocker(18, "open")]
    result = check_pr_order.problems(issue(), blockers)
    assert result == [
        "`blocked_by_issue`: It is blocked by #15 (Issue 15), which is still open.",
        "`blocked_by_issue`: It is blocked by #18 (Issue 18), which is still open.",
    ]


def test_every_problem_is_reported_at_once():
    result = check_pr_order.problems(
        issue(state="closed", labels=()), [blocker(15, "open")]
    )
    assert len(result) == 4


def test_the_message_for_a_build_that_can_start():
    message = check_pr_order.message(21, [])
    assert message == (
        "PR Order #21 can be built: it is open, labelled ready, "
        "and every issue blocking it is closed."
    )


def test_the_message_for_a_build_that_cannot_start_lists_each_problem():
    message = check_pr_order.message(21, ["It is closed.", "It is blocked by #15."])
    assert message == (
        "The build for #21 did not start:\n"
        "\n"
        "- It is closed.\n"
        "- It is blocked by #15.\n"
        "\n"
        f"Fix this, then take the `{READY}` label off and put it back on "
        "to try again."
    )
