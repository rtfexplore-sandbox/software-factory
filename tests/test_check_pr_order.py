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


# Waiting: a PR Order that is ready but still blocked waits for its blockers.

WAITING = "sf:pr-order:status:waiting"


def test_a_ready_pr_order_whose_only_problem_is_open_blockers_waits():
    blockers = [blocker(11, "closed"), blocker(15, "open")]
    assert check_pr_order.waiting_on(issue(), blockers) == [blocker(15, "open")]


def test_a_pr_order_that_can_be_built_does_not_wait():
    assert check_pr_order.waiting_on(issue(), [blocker(11, "closed")]) == []


def test_a_blocked_issue_with_another_problem_is_refused_not_waiting():
    # Not a PR Order, or not ready, or closed: those are refusals, said as now.
    blockers = [blocker(15, "open")]
    assert check_pr_order.waiting_on(issue(labels=(READY,)), blockers) == []
    assert check_pr_order.waiting_on(issue(labels=(TYPE,)), blockers) == []
    assert check_pr_order.waiting_on(issue(state="closed"), blockers) == []


def test_the_waiting_message_names_each_open_blocker():
    message = check_pr_order.waiting_message(
        21, [blocker(15, "open"), blocker(18, "open")]
    )
    assert message == (
        "PR Order #21 is waiting for #15 (Issue 15) and #18 (Issue 18). "
        "It starts by itself when they are closed as done. "
        "Nothing to do now."
    )


def test_the_waiting_message_for_one_blocker():
    message = check_pr_order.waiting_message(21, [blocker(15, "open")])
    assert message == (
        "PR Order #21 is waiting for #15 (Issue 15). "
        "It starts by itself when it is closed as done. "
        "Nothing to do now."
    )


def run_main(monkeypatch, tmp_path, the_issue, blockers):
    """Run main() against made-up GitHub answers; return (code, labels set, output)."""
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    def github(path):
        return blockers if "blocked_by" in path else the_issue

    statuses = []
    monkeypatch.setattr(check_pr_order, "github", github)
    monkeypatch.setattr(
        check_pr_order, "set_status", lambda repo, n, label: statuses.append(label)
    )
    code = check_pr_order.main(["check_pr_order.py", "21"])
    return code, statuses, output.read_text()


def test_main_says_go_for_a_buildable_pr_order(monkeypatch, tmp_path):
    code, statuses, output = run_main(monkeypatch, tmp_path, issue(), [])
    assert (code, statuses, output) == (0, [], "outcome=go\n")


def test_main_moves_a_blocked_ready_pr_order_to_waiting(monkeypatch, tmp_path):
    code, statuses, output = run_main(
        monkeypatch, tmp_path, issue(), [blocker(15, "open")]
    )
    assert (code, statuses, output) == (0, [WAITING], "outcome=wait\n")


def test_main_refuses_anything_else(monkeypatch, tmp_path):
    code, statuses, output = run_main(
        monkeypatch, tmp_path, issue(labels=(READY,)), [blocker(15, "open")]
    )
    assert (code, statuses, output) == (1, [], "outcome=refuse\n")
