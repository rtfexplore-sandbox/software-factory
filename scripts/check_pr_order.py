"""PR Order check: the first job of build-pr.yml, before any build starts.

A build may start only if the issue is open, is a PR Order, still has the ready
label, and every issue it is "blocked by" is closed. This is a plain script, not
an agent, so the decision to start a build is always the same for the same issue.

Usage: python3 scripts/check_pr_order.py ISSUE_NUMBER
Reads the issue through the `gh` command, using GH_TOKEN and GITHUB_REPOSITORY
from the environment. Prints a message in Markdown. Exits 0 if the build can
start, 1 if it can't.
Standard library only, so it runs before anything is installed.
"""

import json
import os
import subprocess
import sys

# Each problem starts with a reason code, in the same style as the codes the
# rest of the build run uses (scripts/build_result.py).
TYPE_LABEL = "sf:type:pr-order"
READY_LABEL = "sf:pr-order:status:ready"


def problems(issue: dict, blockers: list[dict]) -> list[str]:
    """Every reason the build can't start. An empty list means it can."""
    found = []
    labels = {label["name"] for label in issue["labels"]}
    if issue["state"] != "open":
        found.append("`issue_closed`: It is closed.")
    if TYPE_LABEL not in labels:
        found.append(
            f"`not_pr_order`: It is not a PR Order: it has no `{TYPE_LABEL}` label."
        )
    if READY_LABEL not in labels:
        found.append(f"`not_ready`: It doesn't have the `{READY_LABEL}` label.")
    for blocker in blockers:
        if blocker["state"] != "closed":
            found.append(
                f"`blocked_by_issue`: It is blocked by #{blocker['number']} "
                f"({blocker['title']}), "
                "which is still open."
            )
    return found


def message(number: int, found: list[str]) -> str:
    """What the run says, on the run's summary page and, on failure, on the issue."""
    if not found:
        return (
            f"PR Order #{number} can be built: it is open, labelled ready, "
            "and every issue blocking it is closed."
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
    blockers = github(blocked_by)
    found = problems(issue, blockers)
    print(message(number, found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
