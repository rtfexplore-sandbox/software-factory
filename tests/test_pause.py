"""Tests for scripts/pause.py, the pause switch and the restart."""

import subprocess

import pause
import pytest

PAUSE = "sf:type:pause"
TYPE = "sf:type:pr-order"
STATUS = "sf:pr-order:status:"


def issue(number, state="open", labels=(), reason=None, title=None, who="dana"):
    """An issue shaped like the GitHub REST API returns it (only the fields used)."""
    return {
        "number": number,
        "state": state,
        "state_reason": reason,
        "title": title or f"Issue {number}",
        "labels": [{"name": n} for n in labels],
        "user": {"login": who},
    }


def role(who):
    """The permission lookup for a person, as GitHub answers it."""
    return f"repos/o/r/collaborators/{who}/permission"


def pr_order(number, status, state="open"):
    return issue(number, state=state, labels=(TYPE, STATUS + status))


DONE = issue(2, state="closed", reason="completed")
DROPPED = issue(7, state="closed", reason="not_planned", title="Old idea")


class FakeGitHub:
    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def __call__(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if method == "GET":
            if path not in self.answers:
                raise subprocess.CalledProcessError(
                    1, ["gh", "api", path], stderr="gh: Not Found (HTTP 404)"
                )
            return self.answers[path]
        return {}

    def writes(self):
        return [(m, p) for m, p, _ in self.calls if m != "GET"]


# Which issues count as a pause


def test_people_who_can_label_issues_can_pause(monkeypatch):
    for name in ("admin", "maintain", "write", "triage"):
        fake = FakeGitHub({role("dana"): {"role_name": name}})
        monkeypatch.setattr(pause, "gh_api", fake)
        assert pause.counts("o/r", issue(40, labels=(PAUSE,)))


def test_a_reader_or_a_stranger_cannot_pause(monkeypatch):
    fake = FakeGitHub({role("dana"): {"role_name": "read"}})
    monkeypatch.setattr(pause, "gh_api", fake)
    assert not pause.counts("o/r", issue(40, labels=(PAUSE,)))
    # GitHub answers 404 for someone who is not a collaborator at all.
    fake = FakeGitHub({})
    monkeypatch.setattr(pause, "gh_api", fake)
    assert not pause.counts("o/r", issue(40, labels=(PAUSE,), who="stranger"))


def test_a_closed_pause_issue_or_another_issue_is_not_a_pause():
    assert not pause.is_pause(issue(40, state="closed", labels=(PAUSE,)))
    assert not pause.is_pause(issue(40, labels=(TYPE,)))


def test_a_pull_request_with_the_label_is_not_a_pause():
    pull = issue(40, labels=(PAUSE,)) | {"pull_request": {}}
    assert not pause.is_pause(pull)


def test_only_dependencies_closed_as_not_planned_are_dropped():
    assert pause.dropped([DONE, DROPPED, issue(9)]) == [DROPPED]


def test_the_paused_message_names_each_pause():
    pauses = [issue(40, title="New plan"), issue(41, title="Holiday")]
    assert pause.paused_message(pauses) == (
        "The build is paused by #40 (New plan) and #41 (Holiday)."
    )


# The restart plan


def test_the_restart_starts_ready_and_free_waiting_pr_orders():
    ready = pr_order(3, "ready")
    free = pr_order(4, "waiting")
    dead, due = pause.plan_restart([(ready, [issue(9)]), (free, [DONE])])
    assert (dead, due) == ([], [ready, free])


def test_the_restart_leaves_a_waiting_pr_order_with_an_open_dependency():
    dead, due = pause.plan_restart([(pr_order(4, "waiting"), [DONE, issue(9)])])
    assert (dead, due) == ([], [])


def test_the_restart_leaves_drafts_and_other_statuses():
    pr_orders = [
        (pr_order(5, "draft"), [DONE]),
        (pr_order(6, "building"), []),
        (pr_order(8, "pr-open"), []),
        (pr_order(9, "failed"), []),
    ]
    assert pause.plan_restart(pr_orders) == ([], [])


def test_a_pr_order_depending_on_dropped_work_is_a_dead_link():
    stuck = pr_order(4, "waiting")
    draft = pr_order(5, "draft")
    dead, due = pause.plan_restart(
        [(stuck, [DONE, DROPPED]), (draft, [DROPPED]), (pr_order(3, "ready"), [])]
    )
    assert dead == [(stuck, [DROPPED]), (draft, [DROPPED])]
    assert [i["number"] for i in due] == [3]


def test_the_dead_links_comment_lists_each_pr_order_and_what_to_do():
    text = pause.dead_links_comment([(issue(4, title="Save a note"), [DROPPED])])
    assert "- #4 (Save a note) depends on #7 (Old idea)" in text
    assert text.endswith("Then close this issue again to restart the build.")


# Running against made-up GitHub answers


PAUSES = f"repos/o/r/issues?labels={PAUSE.replace(':', '%3A')}&state=open"
PAUSES += "&sort=created&direction=asc&per_page=100"
PR_ORDERS = f"repos/o/r/issues?labels={TYPE.replace(':', '%3A')}&state=open"
PR_ORDERS += "&per_page=100"


def blocked_by(n):
    return f"repos/o/r/issues/{n}/dependencies/blocked_by?per_page=100"


def run(monkeypatch, answers):
    fake = FakeGitHub(answers)
    monkeypatch.setattr(pause, "gh_api", fake)
    labels = []
    monkeypatch.setattr(
        pause, "set_status", lambda repo, n, label: labels.append((n, label))
    )
    return fake, labels


def test_pause_started_comments_once_on_each_open_build_pr(monkeypatch):
    the_pause = issue(40, labels=(PAUSE,), title="New plan")
    fake, _ = run(
        monkeypatch,
        {
            "repos/o/r/issues/40": the_pause,
            role("dana"): {"role_name": "admin"},
            "repos/o/r/pulls?state=open&per_page=100": [
                {"number": 11, "head": {"ref": "cc/pr-order-3"}},
                {"number": 12, "head": {"ref": "claude/docs"}},
                {"number": 14, "head": {"ref": "cc/pr-order-4"}},
            ],
            "repos/o/r/issues/11/comments?per_page=100": [],
            "repos/o/r/issues/14/comments?per_page=100": [
                {"body": pause.marker(40) + "\nalready told"}
            ],
        },
    )
    assert pause.started("o/r", 40) == ["Told PR #11 the build is paused."]
    assert fake.writes() == [("POST", "repos/o/r/issues/11/comments")]
    body = next(payload for m, _, payload in fake.calls if m == "POST")["body"]
    assert "paused by #40 (New plan)" in body
    assert "still review and merge" in body


def test_a_pause_from_outside_the_repo_changes_nothing(monkeypatch):
    fake, _ = run(
        monkeypatch,
        {"repos/o/r/issues/40": issue(40, labels=(PAUSE,), who="stranger")},
    )
    pause.started("o/r", 40)
    assert fake.writes() == []


def test_closing_one_of_two_pauses_does_not_restart(monkeypatch):
    fake, labels = run(
        monkeypatch,
        {
            PAUSES: [issue(41, labels=(PAUSE,), title="Holiday")],
            role("dana"): {"role_name": "write"},
        },
    )
    assert pause.ended("o/r", 40) == ["Still paused by #41 (Holiday)."]
    assert labels == []
    assert fake.writes() == [("POST", "repos/o/r/issues/40/comments")]


def test_closing_the_last_pause_starts_every_due_pr_order(monkeypatch):
    ready, free = pr_order(3, "ready"), pr_order(4, "waiting")
    fake, labels = run(
        monkeypatch,
        {
            PAUSES: [],
            PR_ORDERS: [ready, free, pr_order(5, "draft")],
            blocked_by(3): [],
            blocked_by(4): [DONE],
            blocked_by(5): [DONE],
        },
    )
    result = pause.ended("o/r", 40)
    assert result == ["The build restarts: started #3 (Issue 3) and #4 (Issue 4)."]
    assert labels == [(3, STATUS + "ready"), (4, STATUS + "ready")]
    # The ready label is taken off #3 first, so adding it again runs the go-button.
    assert fake.writes() == [
        ("DELETE", "repos/o/r/issues/3/labels/sf%3Apr-order%3Astatus%3Aready"),
        ("POST", "repos/o/r/issues/40/comments"),
    ]


def test_a_dead_link_reopens_the_pause_and_starts_nothing(monkeypatch):
    fake, labels = run(
        monkeypatch,
        {
            PAUSES: [],
            PR_ORDERS: [pr_order(3, "ready"), pr_order(4, "waiting")],
            blocked_by(3): [],
            blocked_by(4): [DONE, DROPPED],
        },
    )
    pause.ended("o/r", 40)
    assert labels == []
    assert fake.writes() == [
        ("PATCH", "repos/o/r/issues/40"),
        ("POST", "repos/o/r/issues/40/comments"),
    ]
    assert fake.calls[-2][2] == {"state": "open"}
    assert "#4 (Issue 4) depends on #7 (Old idea)" in fake.calls[-1][2]["body"]


def test_a_restart_with_nothing_due_says_so(monkeypatch):
    fake, labels = run(monkeypatch, {PAUSES: [], PR_ORDERS: []})
    assert pause.ended("o/r", 40) == [
        "The build restarts. No PR Order is due to start now."
    ]
    assert labels == []


def test_a_failed_permission_lookup_is_not_taken_as_no_pause(monkeypatch):
    def broken(method, path, payload=None):
        raise subprocess.CalledProcessError(1, [], stderr="gh: Forbidden (HTTP 403)")

    monkeypatch.setattr(pause, "gh_api", broken)
    with pytest.raises(subprocess.CalledProcessError):
        pause.can_label("o/r", "dana")
