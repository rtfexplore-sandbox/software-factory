"""The pause switch and the restart.

A pause is an open issue labelled sf:type:pause (the "Pause the build" form
adds the label), opened by someone who can label issues in the repo (triage,
write, maintain or admin role): the same people who can press the go-button.
While any such issue is open:

  - the go-button check (check_pr_order.py) starts no build. It says so on the
    PR Order and leaves its status label as it is;
  - the cascade (start_next.py) starts nothing: a PR Order whose dependencies
    are all done stays waiting;
  - open build PRs get a "paused" comment (`started`, below). Merging is not
    blocked;
  - builds already running finish on their own.

Closing the last open pause issue is the restart (`ended`, below). First it
looks for open PR Orders that still depend on an issue closed as not planned.
If there are any, it reopens the pause issue and lists them, because those
links have to be fixed before the build can run. Otherwise it presses the
go-button again for every PR Order that is due: each one at ready, and each
one at waiting whose dependencies are all done.

Usage: python3 pause.py started|ended ISSUE_NUMBER
Needs GH_TOKEN (issues and pull requests: write) and GITHUB_REPOSITORY.
Standard library only, so it runs before anything is installed.
"""

import os
import subprocess
import sys
from urllib.parse import quote

from github_api import STATUS_PREFIX, gh_api, set_status

PAUSE_LABEL = "sf:type:pause"
PR_ORDER_LABEL = "sf:type:pr-order"
READY_LABEL = STATUS_PREFIX + "ready"
WAITING_LABEL = STATUS_PREFIX + "waiting"
BUILD_BRANCH_PREFIX = "cc/pr-order-"
# Repo roles that can add labels, so can press the go-button. A pause issue
# from anyone else (for example a stranger on a public repo) doesn't count.
# The issue's author_association can't be used: an App sees a person whose
# organization membership is private as CONTRIBUTOR, not MEMBER.
ROLES = {"admin", "maintain", "write", "triage"}


# Reading the state of things


def is_pause(issue: dict) -> bool:
    """Whether this is an open pause issue (who opened it is checked apart)."""
    labels = {label["name"] for label in issue["labels"]}
    return (
        issue["state"] == "open"
        and "pull_request" not in issue
        and PAUSE_LABEL in labels
    )


def can_label(repo: str, login: str) -> bool:
    """Whether this person has a repo role that can add labels."""
    try:
        answer = gh_api("GET", f"repos/{repo}/collaborators/{quote(login)}/permission")
    except subprocess.CalledProcessError as error:
        if "HTTP 404" in (error.stderr or ""):
            return False  # not a collaborator at all
        raise  # anything else: fail loudly rather than ignore a pause
    return answer.get("role_name") in ROLES


def counts(repo: str, issue: dict) -> bool:
    """Whether this issue is an open pause from someone who can label issues."""
    return is_pause(issue) and can_label(repo, issue["user"]["login"])


def open_pauses(repo: str) -> list[dict]:
    """Every open pause issue that counts, oldest first."""
    found = gh_api(
        "GET",
        f"repos/{repo}/issues?labels={quote(PAUSE_LABEL)}&state=open"
        "&sort=created&direction=asc&per_page=100",
    )
    return [issue for issue in found if counts(repo, issue)]


def dropped(dependencies: list[dict]) -> list[dict]:
    """The dependencies closed as not planned.

    GitHub keeps the "blocked by" link when an issue is closed as not planned,
    but no longer counts it as blocking. The factory does count it: a PR Order
    that depends on dropped work has to be looked at by a person first.
    """
    return [
        d
        for d in dependencies
        if d["state"] == "closed" and d.get("state_reason") == "not_planned"
    ]


def named(issues: list[dict]) -> str:
    """'#3 (Title)', '#3 (A) and #4 (B)', '#3 (A), #4 (B) and #5 (C)'."""
    names = [f"#{i['number']} ({i['title']})" for i in issues]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def paused_message(pauses: list[dict]) -> str:
    """One sentence naming the pause, for the go-button and the cascade."""
    return f"The build is paused by {named(pauses)}."


# Pause started: comment on open build PRs


def marker(pause_number: int) -> str:
    """Hidden text in the comment, so one pause comments on each PR only once."""
    return f"<!-- sf:paused:{pause_number} -->"


def paused_pr_comment(pause: dict) -> str:
    return (
        f"{marker(pause['number'])}\n"
        f"The build is paused by #{pause['number']} ({pause['title']}). "
        "You can still review and merge this PR. While the pause lasts, "
        "merging it starts no next PR Order; that happens when the pause ends."
    )


def started(repo: str, number: int) -> list[str]:
    """Comment once on every open build PR. Returns what was done, line by line."""
    pause = gh_api("GET", f"repos/{repo}/issues/{number}")
    if not counts(repo, pause):
        return [f"#{number} is not an open pause from someone in the repo: no change."]
    pulls = gh_api("GET", f"repos/{repo}/pulls?state=open&per_page=100")
    done = []
    for pull in pulls:
        if not pull["head"]["ref"].startswith(BUILD_BRANCH_PREFIX):
            continue
        comments = gh_api(
            "GET", f"repos/{repo}/issues/{pull['number']}/comments?per_page=100"
        )
        if any(marker(number) in (c.get("body") or "") for c in comments):
            continue
        comment(repo, pull["number"], paused_pr_comment(pause))
        done.append(f"Told PR #{pull['number']} the build is paused.")
    return done or ["No open build PR to tell."]


# Pause ended: the restart


def plan_restart(
    pr_orders: list[tuple[dict, list[dict]]],
) -> tuple[list[tuple[dict, list[dict]]], list[dict]]:
    """Split the open PR Orders into dead links and those to start.

    pr_orders: each open PR Order with every issue it depends on.
    Returns (each PR Order with its dropped dependencies, the PR Orders to start).
    A PR Order is started when it is at ready, or at waiting with every
    dependency closed. The go-button check sorts out the rest: a ready one
    with an open dependency goes to waiting.
    """
    dead, due = [], []
    for issue, dependencies in pr_orders:
        if issue["state"] != "open":
            continue
        lost = dropped(dependencies)
        if lost:
            dead.append((issue, lost))
            continue
        labels = {label["name"] for label in issue["labels"]}
        if READY_LABEL in labels:
            due.append(issue)
        elif WAITING_LABEL in labels and all(
            d["state"] == "closed" for d in dependencies
        ):
            due.append(issue)
    return dead, due


def dead_links_comment(dead: list[tuple[dict, list[dict]]]) -> str:
    lines = [
        "The build stays paused: these open PR Orders still depend on work "
        "that was closed as not planned.",
        "",
    ]
    for issue, lost in dead:
        lines.append(
            f"- #{issue['number']} ({issue['title']}) depends on {named(lost)}"
        )
    lines += [
        "",
        "For each one, remove that dependency link, link it to the work that "
        "replaces it, or close the PR Order as not planned too. Then close this "
        "issue again to restart the build.",
    ]
    return "\n".join(lines)


def press_go(repo: str, issue: dict) -> None:
    """Add the ready label again, which runs the go-button.

    A label that is already on an issue can't be added again, so take it off
    first. The App's label changes start workflows, so the build runs.
    """
    labels = {label["name"] for label in issue["labels"]}
    if READY_LABEL in labels:
        gh_api(
            "DELETE",
            f"repos/{repo}/issues/{issue['number']}/labels/{quote(READY_LABEL)}",
        )
    set_status(repo, issue["number"], READY_LABEL)


def ended(repo: str, number: int) -> list[str]:
    """Restart the build if no other pause is open. Returns what was done."""
    still = [p for p in open_pauses(repo) if p["number"] != number]
    if still:
        comment(
            repo,
            number,
            f"The build is still paused by {named(still)}. "
            "It restarts when every pause issue is closed.",
        )
        return [f"Still paused by {named(still)}."]
    found = gh_api(
        "GET",
        f"repos/{repo}/issues?labels={quote(PR_ORDER_LABEL)}&state=open&per_page=100",
    )
    pr_orders = [
        (
            issue,
            gh_api(
                "GET",
                f"repos/{repo}/issues/{issue['number']}"
                "/dependencies/blocked_by?per_page=100",
            ),
        )
        for issue in found
        if "pull_request" not in issue
    ]
    dead, due = plan_restart(pr_orders)
    if dead:
        gh_api("PATCH", f"repos/{repo}/issues/{number}", {"state": "open"})
        comment(repo, number, dead_links_comment(dead))
        return [f"Reopened #{number}: {len(dead)} PR Order(s) depend on dropped work."]
    for issue in due:
        press_go(repo, issue)
    if due:
        text = f"The build restarts: started {named(due)}."
    else:
        text = "The build restarts. No PR Order is due to start now."
    comment(repo, number, text)
    return [text]


def comment(repo: str, issue: int, body: str) -> None:
    gh_api("POST", f"repos/{repo}/issues/{issue}/comments", {"body": body})


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("started", "ended") or not argv[1].isdigit():
        print("usage: pause.py started|ended ISSUE_NUMBER", file=sys.stderr)
        return 2
    repo = os.environ["GITHUB_REPOSITORY"]
    action = started if argv[0] == "started" else ended
    for line in action(repo, int(argv[1])):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
