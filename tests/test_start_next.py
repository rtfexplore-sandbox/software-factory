"""Tests for scripts/start_next.py, the cascade that starts waiting PR Orders."""

import start_next

TYPE = "sf:type:pr-order"
STATUS = "sf:pr-order:status:"


def issue(number, state="open", labels=(), reason=None, title=None):
    """An issue shaped like the GitHub REST API returns it (only the fields used)."""
    return {
        "number": number,
        "state": state,
        "state_reason": reason,
        "title": title or f"Issue {number}",
        "labels": [{"name": n} for n in labels],
    }


DONE = issue(2, state="closed", reason="completed", title="Set up")


def pr_order(number, status, state="open"):
    return issue(number, state=state, labels=(TYPE, STATUS + status))


def test_a_waiting_pr_order_with_no_other_open_dependency_starts():
    actions = start_next.plan(DONE, [(pr_order(3, "waiting"), [DONE])])
    assert actions == [
        ("start", 3, "#2 (Set up) is done, so this PR Order starts now."),
    ]


def test_a_waiting_pr_order_with_another_open_dependency_keeps_waiting():
    other = issue(9)
    assert start_next.plan(DONE, [(pr_order(3, "waiting"), [DONE, other])]) == []


def test_a_draft_pr_order_is_never_started_but_is_told_it_is_free():
    actions = start_next.plan(DONE, [(pr_order(4, "draft"), [DONE])])
    assert actions == [
        (
            "note",
            4,
            "#2 (Set up) is done, and everything this PR Order depends on is done now. "
            "It is a draft, so the chain stops here: add the "
            "`sf:pr-order:status:ready` label when you want it built.",
        ),
    ]


def test_a_draft_with_an_open_dependency_gets_no_note():
    assert start_next.plan(DONE, [(pr_order(4, "draft"), [DONE, issue(9)])]) == []


def test_other_statuses_closed_issues_and_non_pr_orders_are_left_alone():
    dependents = [
        (pr_order(5, "failed"), [DONE]),
        (pr_order(6, "building"), [DONE]),
        (pr_order(7, "waiting", state="closed"), [DONE]),
        (issue(8, labels=("sf:type:input-doc-change",)), [DONE]),
    ]
    assert start_next.plan(DONE, dependents) == []


# Gates: a plain issue (no sf:type: label) that PR Orders depend on. A
# person closes it as completed to let them go on.


def test_a_gate_with_no_open_dependency_left_tells_the_person_it_is_their_turn():
    actions = start_next.plan(DONE, [(issue(10, title="Start milestone 2"), [DONE])])
    assert actions == [
        (
            "note",
            10,
            "#2 (Set up) is done, and everything this issue depends on is done now. "
            "Close it as completed when you are ready to go on: "
            "that starts the PR Orders waiting on it.",
        ),
    ]


def test_a_gate_with_another_open_dependency_gets_no_note():
    assert start_next.plan(DONE, [(issue(10), [DONE, issue(9)])]) == []


def test_a_closed_gate_gets_no_note():
    assert start_next.plan(DONE, [(issue(10, state="closed"), [DONE])]) == []


def test_an_issue_closed_as_not_planned_starts_nothing():
    cancelled = issue(2, state="closed", reason="not_planned")
    assert start_next.plan(cancelled, [(pr_order(3, "waiting"), [cancelled])]) == []


# Held back: dropped work, or a pause


def test_a_waiting_pr_order_that_also_depends_on_dropped_work_is_not_started():
    dropped = issue(7, state="closed", reason="not_planned", title="Old idea")
    actions = start_next.plan(DONE, [(pr_order(3, "waiting"), [DONE, dropped])])
    assert actions == [
        (
            "note",
            3,
            "#2 (Set up) is done, but this PR Order also depends on #7 (Old idea), "
            "closed as not planned, so it does not start. Remove that link, or "
            "link it to the work that replaces it, then add the "
            "`sf:pr-order:status:ready` label again.",
        ),
    ]


def test_while_paused_a_free_waiting_pr_order_stays_waiting():
    pauses = [issue(40, title="New plan")]
    actions = start_next.plan(DONE, [(pr_order(3, "waiting"), [DONE])], pauses)
    assert actions == [
        (
            "note",
            3,
            "#2 (Set up) is done. The build is paused by #40 (New plan). This PR "
            "Order stays waiting and starts by itself when every pause issue is "
            "closed.",
        ),
    ]


def test_main_comments_then_sets_ready(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    answers = {
        "repos/o/r/issues/2": DONE,
        "repos/o/r/issues/2/dependencies/blocking?per_page=100": [
            pr_order(3, "waiting"),
            pr_order(4, "draft"),
        ],
        "repos/o/r/issues/3/dependencies/blocked_by?per_page=100": [DONE],
        "repos/o/r/issues/4/dependencies/blocked_by?per_page=100": [DONE, issue(9)],
    }
    done = []
    monkeypatch.setattr(
        start_next, "gh_api", lambda method, path, payload=None: answers[path]
    )
    monkeypatch.setattr(start_next, "open_pauses", lambda repo: [])
    monkeypatch.setattr(
        start_next, "comment", lambda repo, n, body: done.append(("comment", n))
    )
    monkeypatch.setattr(
        start_next, "set_status", lambda repo, n, label: done.append((label, n))
    )

    assert start_next.main(["2"]) == 0
    assert done == [("comment", 3), (STATUS + "ready", 3)]
    assert "Started #3" in capsys.readouterr().out
