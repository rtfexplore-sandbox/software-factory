"""The cascade: when an issue is closed as done, start the PR Orders waiting on it.

A PR Order that was set ready while a dependency was open is moved to waiting
by the go-button check (check_pr_order.py). When one of its dependencies is
closed as done (state reason "completed", as when a merged PR closes its PR
Order), this script looks at every issue that depends on the closed one:

  waiting, no open dependency left  -> comment, then set ready. Adding the
                                       ready label is the go-button, so the
                                       build starts.
  draft, no open dependency left    -> comment only. A draft is never
                                       started: it is the person's waypoint.
  gate, no open dependency left     -> comment only, telling the person it is
                                       their turn. A gate is a plain issue (no
                                       sf:type: label), such as "Start
                                       milestone 2", that PR Orders depend on;
                                       closing it as completed lets them go on.
  anything else                     -> left alone.

Two things hold a PR Order back even when nothing open blocks it:
  - a dependency closed as not planned: the PR Order gets a comment asking a
    person to fix the link, and is not started;
  - an open pause issue (see pause.py): a waiting PR Order gets a comment and
    stays waiting; closing the last pause issue starts it.

An issue closed as not planned starts nothing. This is a plain script, not an
agent, so the same closed issue always starts the same PR Orders.

Usage: python3 start_next.py ISSUE_NUMBER
Needs GH_TOKEN (issues: write) and GITHUB_REPOSITORY.
Standard library only, so it runs before anything is installed.
"""

import os
import sys

from github_api import STATUS_PREFIX, gh_api, set_status
from pause import dropped, named, open_pauses, paused_message

TYPE_PREFIX = "sf:type:"
TYPE_LABEL = TYPE_PREFIX + "pr-order"
READY_LABEL = STATUS_PREFIX + "ready"
WAITING_LABEL = STATUS_PREFIX + "waiting"
DRAFT_LABEL = STATUS_PREFIX + "draft"


def plan(
    closed: dict,
    dependents: list[tuple[dict, list[dict]]],
    pauses: list[dict] | None = None,
) -> list[tuple]:
    """What to do for each issue that depends on the closed one.

    dependents: each dependent issue with every issue it depends on.
    pauses: the open pause issues that count (none: the build is running).
    Returns (action, issue number, comment) with action "start" or "note".
    """
    if closed.get("state_reason") != "completed":
        return []
    done = f"#{closed['number']} ({closed['title']}) is done"
    actions = []
    for issue, dependencies in dependents:
        labels = {label["name"] for label in issue["labels"]}
        if issue["state"] != "open":
            continue
        if any(b["state"] != "closed" for b in dependencies):
            continue
        if not any(name.startswith(TYPE_PREFIX) for name in labels):
            actions.append(
                (
                    "note",
                    issue["number"],
                    f"{done}, and everything this issue depends on is done now. "
                    "Close it as completed when you are ready to go on: "
                    "that starts the PR Orders waiting on it.",
                )
            )
            continue
        if TYPE_LABEL not in labels:
            continue
        lost = dropped(dependencies)
        if lost and (WAITING_LABEL in labels or DRAFT_LABEL in labels):
            actions.append(
                (
                    "note",
                    issue["number"],
                    f"{done}, but this PR Order also depends on {named(lost)}, "
                    "closed as not planned, so it does not start. Remove that "
                    "link, or link it to the work that replaces it, then add the "
                    f"`{READY_LABEL}` label again.",
                )
            )
            continue
        if WAITING_LABEL in labels and pauses:
            actions.append(
                (
                    "note",
                    issue["number"],
                    f"{done}. {paused_message(pauses)} This PR Order stays "
                    "waiting and starts by itself when every pause issue is closed.",
                )
            )
        elif WAITING_LABEL in labels:
            actions.append(
                ("start", issue["number"], f"{done}, so this PR Order starts now.")
            )
        elif DRAFT_LABEL in labels:
            actions.append(
                (
                    "note",
                    issue["number"],
                    f"{done}, and everything this PR Order depends on is done now. "
                    "It is a draft, so the chain stops here: add the "
                    f"`{READY_LABEL}` label when you want it built.",
                )
            )
    return actions


def comment(repo: str, issue: int, body: str) -> None:
    gh_api("POST", f"repos/{repo}/issues/{issue}/comments", {"body": body})


def main(argv: list[str]) -> int:
    repo, number = os.environ["GITHUB_REPOSITORY"], int(argv[0])
    closed = gh_api("GET", f"repos/{repo}/issues/{number}")
    # GitHub allows at most 50 "blocked by" links per issue, so one page is enough.
    dependents_found = gh_api(
        "GET", f"repos/{repo}/issues/{number}/dependencies/blocking?per_page=100"
    )
    dependents = [
        (
            issue,
            gh_api(
                "GET",
                f"repos/{repo}/issues/{issue['number']}"
                "/dependencies/blocked_by?per_page=100",
            ),
        )
        for issue in dependents_found
    ]
    pauses = open_pauses(repo) if dependents else []
    actions = plan(closed, dependents, pauses)
    for action, issue, body in actions:
        comment(repo, issue, body)
        if action == "start":
            set_status(repo, issue, READY_LABEL)
            print(f"Started #{issue}.")
        else:
            print(f"Told #{issue} that its dependencies are done.")
    if not actions:
        print(f"#{number} closed; no PR Order to start.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
