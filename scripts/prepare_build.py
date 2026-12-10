"""Check the factory branch before the agent starts (and before any Claude use).

The build's branch is cc/pr-order-N. If it is already on GitHub:
  its PR is open       refuse (branch_exists): a PR is waiting for review,
                       so the PR Order stays on pr-open
  its PR was merged    refuse (branch_exists): this PR Order was already built
  its PR was closed    delete the leftover branch and build: closing the PR,
    without merging    unmerged, is the signal the earlier build was rejected
                       (the closed PR stays as the record and can restore it)
  it has no PR         delete the leftover branch and build: a run pushed but
                       never opened its PR, so there is nothing to review

When the build goes ahead, sets the PR Order's status label to building.
Writes go=true|false, reason, detail and status (the status label a refusal
should leave, if not failed) to GITHUB_OUTPUT (or prints them).

Usage: python3 prepare_build.py ISSUE_NUMBER
Needs GH_TOKEN (contents: write, issues: write, pull requests: read) and
GITHUB_REPOSITORY.
"""

import os
import sys
from urllib.parse import quote

from build_result import BUILDING_LABEL, factory_branch
from github_api import gh_api, set_status


def plan(branch: str, exists: bool, prs: list[dict]) -> dict:
    """What to do about the branch, from the PRs whose head it is."""
    if not exists:
        return go(delete=False)
    for pr in prs:
        if pr.get("state") == "open":
            return refuse(
                f"PR #{pr['number']} from an earlier build of this PR Order is"
                f" still open on {branch}. Review it, or close it and set the"
                " PR Order ready again.",
                status="pr-open",
            )
    for pr in prs:
        if pr.get("merged_at"):
            return refuse(
                f"PR #{pr['number']} from {branch} was already merged, so this"
                " PR Order has been built."
            )
    return go(delete=True)


def go(delete: bool) -> dict:
    return {"go": True, "delete": delete, "reason": "", "detail": "", "status": ""}


def refuse(detail: str, status: str = "") -> dict:
    return {
        "go": False,
        "delete": False,
        "reason": "branch_exists",
        "detail": detail,
        "status": status,
    }


def branch_on_github(repo: str, branch: str) -> bool:
    # matching-refs matches by prefix (cc/pr-order-2 matches cc/pr-order-24),
    # so look for the exact ref.
    refs = gh_api("GET", f"repos/{repo}/git/matching-refs/heads/{branch}")
    return any(ref["ref"] == f"refs/heads/{branch}" for ref in refs)


def prs_from(repo: str, branch: str) -> list[dict]:
    owner = repo.split("/")[0]
    head = quote(f"{owner}:{branch}", safe="")
    return gh_api("GET", f"repos/{repo}/pulls?head={head}&state=all&per_page=100")


def write_outputs(values: dict) -> None:
    lines = [f"{key}={value}" for key, value in values.items()]
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main() -> int:
    repo, issue = os.environ["GITHUB_REPOSITORY"], int(sys.argv[1])
    branch = factory_branch(issue)
    exists = branch_on_github(repo, branch)
    decision = plan(branch, exists, prs_from(repo, branch) if exists else [])
    if decision["delete"]:
        gh_api("DELETE", f"repos/{repo}/git/refs/heads/{branch}")
        print(f"Deleted the leftover branch {branch}.")
    if decision["go"]:
        set_status(repo, issue, BUILDING_LABEL)
    write_outputs(
        {
            "go": "true" if decision["go"] else "false",
            "reason": decision["reason"],
            "detail": decision["detail"],
            "status": decision["status"],
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
