"""Tests for scripts/check_pr_order.py, the check that runs before a build starts."""

import check_pr_order

TYPE = "sf:type:pr-order"
READY = "sf:pr-order:status:ready"


def issue(state="open", labels=(TYPE, READY)):
    """An issue shaped like the GitHub REST API returns it (only the fields used)."""
    return {
        "number": 21,
        "state": state,
        "labels": [{"name": n} for n in labels],
        "user": {"login": "dana"},
    }


def dependency(number, state, reason=None):
    return {
        "number": number,
        "state": state,
        "state_reason": reason or ("completed" if state == "closed" else None),
        "title": f"Issue {number}",
    }


def test_a_ready_open_pr_order_with_no_dependencies_can_be_built():
    assert check_pr_order.problems(issue(), []) == []


def test_closed_dependencies_do_not_stop_the_build():
    dependencies = [dependency(11, "closed"), dependency(15, "closed")]
    assert check_pr_order.problems(issue(), dependencies) == []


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


def test_each_open_dependency_is_named():
    dependencies = [
        dependency(11, "closed"),
        dependency(15, "open"),
        dependency(18, "open"),
    ]
    result = check_pr_order.problems(issue(), dependencies)
    assert result == [
        "`open_dependency`: It depends on #15 (Issue 15), which is still open.",
        "`open_dependency`: It depends on #18 (Issue 18), which is still open.",
    ]


def test_every_problem_is_reported_at_once():
    result = check_pr_order.problems(
        issue(state="closed", labels=()), [dependency(15, "open")]
    )
    assert len(result) == 4


def test_the_message_for_a_build_that_can_start():
    message = check_pr_order.message(21, [])
    assert message == (
        "PR Order #21 can be built: it is open, labelled ready, "
        "and every issue it depends on is closed."
    )


def test_the_message_for_a_build_that_cannot_start_lists_each_problem():
    message = check_pr_order.message(21, ["It is closed.", "It depends on #15."])
    assert message == (
        "The build for #21 did not start:\n"
        "\n"
        "- It is closed.\n"
        "- It depends on #15.\n"
        "\n"
        f"Fix this, then take the `{READY}` label off and put it back on "
        "to try again."
    )


# Waiting: a ready PR Order with an open dependency waits for it.

WAITING = "sf:pr-order:status:waiting"


def test_a_ready_pr_order_whose_only_problem_is_open_dependencies_waits():
    dependencies = [dependency(11, "closed"), dependency(15, "open")]
    assert check_pr_order.waiting_on(issue(), dependencies) == [dependency(15, "open")]


def test_a_pr_order_that_can_be_built_does_not_wait():
    assert check_pr_order.waiting_on(issue(), [dependency(11, "closed")]) == []


def test_an_issue_with_another_problem_is_refused_not_waiting():
    # Not a PR Order, or not ready, or closed: those are refusals, said as now.
    dependencies = [dependency(15, "open")]
    assert check_pr_order.waiting_on(issue(labels=(READY,)), dependencies) == []
    assert check_pr_order.waiting_on(issue(labels=(TYPE,)), dependencies) == []
    assert check_pr_order.waiting_on(issue(state="closed"), dependencies) == []


def test_the_waiting_message_names_each_open_dependency():
    message = check_pr_order.waiting_message(
        21, [dependency(15, "open"), dependency(18, "open")]
    )
    assert message == (
        "PR Order #21 is waiting for #15 (Issue 15) and #18 (Issue 18). "
        "It starts by itself when they are closed as done. "
        "Nothing to do now."
    )


def test_the_waiting_message_for_one_dependency():
    message = check_pr_order.waiting_message(21, [dependency(15, "open")])
    assert message == (
        "PR Order #21 is waiting for #15 (Issue 15). "
        "It starts by itself when it is closed as done. "
        "Nothing to do now."
    )


def run_main(monkeypatch, tmp_path, the_issue, dependencies, pauses=(), roles=None):
    """Run main() against made-up GitHub answers; return (code, labels set, output)."""
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    def github(path):
        return dependencies if "blocked_by" in path else the_issue

    statuses = []
    monkeypatch.setattr(check_pr_order, "github", github)
    monkeypatch.setattr(check_pr_order, "open_pauses", lambda repo: list(pauses))
    trusted = {"dana"} if roles is None else roles
    monkeypatch.setattr(
        check_pr_order, "can_label", lambda repo, login: login in trusted
    )
    monkeypatch.setattr(
        check_pr_order, "set_status", lambda repo, n, label: statuses.append(label)
    )
    code = check_pr_order.main(["check_pr_order.py", "21"])
    return code, statuses, output.read_text()


def test_main_says_go_for_a_buildable_pr_order(monkeypatch, tmp_path):
    code, statuses, output = run_main(monkeypatch, tmp_path, issue(), [])
    assert (code, statuses, output) == (0, [], "outcome=go\n")


def test_main_moves_a_ready_pr_order_with_an_open_dependency_to_waiting(
    monkeypatch, tmp_path
):
    code, statuses, output = run_main(
        monkeypatch, tmp_path, issue(), [dependency(15, "open")]
    )
    assert (code, statuses, output) == (0, [WAITING], "outcome=wait\n")


def test_main_refuses_anything_else(monkeypatch, tmp_path):
    code, statuses, output = run_main(
        monkeypatch, tmp_path, issue(labels=(READY,)), [dependency(15, "open")]
    )
    assert (code, statuses, output) == (1, [], "outcome=refuse\n")


# Dropped work: a dependency closed as not planned


def test_a_dependency_closed_as_not_planned_stops_the_build():
    result = check_pr_order.problems(issue(), [dependency(7, "closed", "not_planned")])
    assert result == [
        "`dropped_dependency`: It depends on #7 (Issue 7), which was closed as "
        "not planned. Remove that link, or link this PR Order to the work that "
        "replaces it."
    ]


def test_a_pr_order_with_dropped_work_is_refused_not_waiting():
    dependencies = [dependency(7, "closed", "not_planned"), dependency(15, "open")]
    assert check_pr_order.waiting_on(issue(), dependencies) == []


def test_main_refuses_a_pr_order_with_dropped_work(monkeypatch, tmp_path):
    code, statuses, output = run_main(
        monkeypatch, tmp_path, issue(), [dependency(7, "closed", "not_planned")]
    )
    assert (code, statuses, output) == (1, [], "outcome=refuse\n")


# Pause: an open pause issue stops every build start


PAUSE = {"number": 40, "title": "New plan"}


def test_main_starts_no_build_while_paused_and_keeps_the_status(
    monkeypatch, tmp_path, capsys
):
    code, statuses, output = run_main(monkeypatch, tmp_path, issue(), [], [PAUSE])
    assert (code, statuses, output) == (0, [], "outcome=paused\n")
    assert capsys.readouterr().out.strip() == (
        "The build for #21 did not start. The build is paused by #40 (New plan). "
        "This PR Order keeps its status and starts by itself when every pause "
        "issue is closed."
    )


def test_a_paused_pr_order_with_an_open_dependency_is_not_moved_to_waiting(
    monkeypatch, tmp_path
):
    code, statuses, output = run_main(
        monkeypatch, tmp_path, issue(), [dependency(15, "open")], [PAUSE]
    )
    assert (code, statuses, output) == (0, [], "outcome=paused\n")


def test_a_refusal_is_still_a_refusal_while_paused(monkeypatch, tmp_path):
    code, statuses, output = run_main(
        monkeypatch, tmp_path, issue(labels=(READY,)), [], [PAUSE]
    )
    assert (code, statuses, output) == (1, [], "outcome=refuse\n")


# Trust: only PR Orders opened by someone with a role on the repo are built


UNTRUSTED = (
    "`untrusted_author`: It was opened by @dana, who has no triage role or "
    "above on this repo, so the factory ignores it. To build this work, someone "
    "with a role opens a new PR Order with content they have checked."
)


def test_a_pr_order_opened_by_someone_without_a_role_is_not_built():
    result = check_pr_order.problems(issue(), [], opener_trusted=False)
    assert result == [UNTRUSTED]


def test_main_refuses_a_pr_order_from_someone_without_a_role(
    monkeypatch, tmp_path, capsys
):
    # Even with an open dependency it is refused, not moved to waiting, so the
    # cascade never starts it later.
    code, statuses, output = run_main(
        monkeypatch, tmp_path, issue(), [dependency(15, "open")], roles=set()
    )
    assert (code, statuses, output) == (1, [], "outcome=refuse\n")
    assert UNTRUSTED in capsys.readouterr().out
