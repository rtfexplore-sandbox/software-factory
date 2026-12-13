"""PR Order check: the first job of build-pr.yml, before any build starts.

A build may start only if the issue is open, is a PR Order opened by someone
with a triage role or above on the repo (the people who can press the
go-button), still has the ready label, every issue it depends on (GitHub's
"blocked by" link) is closed as done, and the build is not paused. This is a
plain script, not an agent, so the decision to start a build is always the
same for the same issue.

One of four outcomes, written to GITHUB_OUTPUT as `outcome`:
  go       the build starts.
  paused   the PR Order could otherwise start or wait, but a pause issue is
           open (see pause.py). The issue gets a comment and keeps its status
           label; closing the last pause issue starts it.
  wait     the PR Order is ready and its only problem is open dependencies. Its
           status label changes from ready to waiting, and the cascade
           (start_next.py) sets it ready again once every dependency is closed
           as done.
  refuse   anything else, including a dependency closed as not planned. The
           issue gets a comment saying why.

Usage: python3 scripts/check_pr_order.py ISSUE_NUMBER
Reads the issue through the `gh` command, using GH_TOKEN and GITHUB_REPOSITORY
from the environment. Prints a message in Markdown. Exits 0 for go, paused
and wait, 1 for refuse.
Standard library only, so it runs before anything is installed.
"""

import json
import os
import subprocess
import sys

from github_api import STATUS_PREFIX, set_status
from pause import can_label, dropped, open_pauses, paused_message

# Each problem starts with a reason code, in the same style as the codes the
# rest of the build run uses (scripts/build_result.py).
TYPE_LABEL = "sf:type:pr-order"
READY_LABEL = STATUS_PREFIX + "ready"
WAITING_LABEL = STATUS_PREFIX + "waiting"


def problems(
    issue: dict, dependencies: list[dict], opener_trusted: bool = True
) -> list[str]:
    """Every reason the build can't start. An empty list means it can."""
    found = []
    labels = {label["name"] for label in issue["labels"]}
    if issue["state"] != "open":
        found.append("`issue_closed`: It is closed.")
    if not opener_trusted:
        found.append(
            f"`untrusted_author`: It was opened by @{issue['user']['login']}, who "
            "has no triage role or above on this repo, so the factory ignores it. "
            "To build this work, someone with a role opens a new PR Order with "
            "content they have checked."
        )
    if TYPE_LABEL not in labels:
        found.append(
            f"`not_pr_order`: It is not a PR Order: it has no `{TYPE_LABEL}` label."
        )
    if READY_LABEL not in labels:
        found.append(f"`not_ready`: It doesn't have the `{READY_LABEL}` label.")
    for dependency in dropped(dependencies):
        found.append(
            f"`dropped_dependency`: It depends on #{dependency['number']} "
            f"({dependency['title']}), which was closed as not planned. Remove "
            "that link, or link this PR Order to the work that replaces it."
        )
    for dependency in dependencies:
        if dependency["state"] != "closed":
            found.append(
                f"`open_dependency`: It depends on #{dependency['number']} "
                f"({dependency['title']}), "
                "which is still open."
            )
    return found


def waiting_on(
    issue: dict, dependencies: list[dict], opener_trusted: bool = True
) -> list[dict]:
    """The open dependencies, if they are the only reason the build can't start."""
    open_deps = [b for b in dependencies if b["state"] != "closed"]
    other = [b for b in dependencies if b["state"] == "closed"]
    return [] if problems(issue, other, opener_trusted) else open_deps


def paused_check_message(number: int, pauses: list[dict]) -> str:
    """What the run says when a pause stops a build that could otherwise go."""
    return (
        f"The build for #{number} did not start. {paused_message(pauses)} "
        "This PR Order keeps its status and starts by itself when every pause "
        "issue is closed."
    )


def names(dependencies: list[dict]) -> str:
    named = [f"#{b['number']} ({b['title']})" for b in dependencies]
    return named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]


def waiting_message(number: int, dependencies: list[dict]) -> str:
    """What the run says, on the summary page and the issue, when it waits."""
    them = "it is" if len(dependencies) == 1 else "they are"
    return (
        f"PR Order #{number} is waiting for {names(dependencies)}. "
        f"It starts by itself when {them} closed as done. "
        "Nothing to do now."
    )


def message(number: int, found: list[str]) -> str:
    """What the run says, on the run's summary page and, on failure, on the issue."""
    if not found:
        return (
            f"PR Order #{number} can be built: it is open, labelled ready, "
            "and every issue it depends on is closed."
        )
    lines = [f"The build for #{number} did not start:", ""]
    lines += [f"- {problem}" for problem in found]
    lines += [
        "",
        f"Fix this, then take the `{READY_LABEL}` label off and put it back on "
        "to try again.",
    ]
    return "\n".join(lines)


def github(path: str):
    """GET one GitHub REST API path through the gh command."""
    output = subprocess.run(
        ["gh", "api", path], check=True, capture_output=True, text=True
    ).stdout
    return json.loads(output)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[1].isdigit():
        print("usage: check_pr_order.py ISSUE_NUMBER", file=sys.stderr)
        return 2
    number = int(argv[1])
    repo = os.environ["GITHUB_REPOSITORY"]
    issue = github(f"repos/{repo}/issues/{number}")
    # GitHub allows at most 50 "blocked by" links per issue, so one page is enough.
    blocked_by = f"repos/{repo}/issues/{number}/dependencies/blocked_by?per_page=100"
    dependencies = github(blocked_by)
    # The issue's author can still edit its text, so who opened it decides
    # whether it is trusted, not who pressed the go-button.
    trusted = can_label(repo, issue["user"]["login"])
    found = problems(issue, dependencies, trusted)
    waiting = waiting_on(issue, dependencies, trusted)
    # Only look for a pause when the PR Order could otherwise go or wait.
    pauses = open_pauses(repo) if (waiting or not found) else []
    if pauses:
        outcome, text = "paused", paused_check_message(number, pauses)
    elif waiting:
        set_status(repo, number, WAITING_LABEL)
        outcome, text = "wait", waiting_message(number, waiting)
    else:
        outcome, text = ("refuse" if found else "go"), message(number, found)
    print(text)
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        output.write(f"outcome={outcome}\n")
    return 1 if outcome == "refuse" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
