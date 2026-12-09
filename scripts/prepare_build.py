"""Check the factory branch before the agent starts (and before any Claude use).

The build's branch is cc/pr-order-N. If it is already on GitHub:
  its PR is open       refuse (branch_exists): a PR is waiting for review
  its PR was merged    refuse (branch_exists): this PR Order was already built
  its PR was closed    delete the leftover branch and build: closing the PR,
    without merging    unmerged, is the signal the earlier build was rejected
                       (the closed PR stays as the record and can restore it)
  it has no PR         delete the leftover branch and build: a run pushed but
                       never opened its PR, so there is nothing to review

Writes go=true|false, reason and detail to GITHUB_OUTPUT (or prints them).

Usage: python3 prepare_build.py ISSUE_NUMBER
Needs GH_TOKEN (contents: write, pull requests: read) and GITHUB_REPOSITORY.
"""

import json
import os
import subprocess
import sys
from urllib.parse import quote

from build_result import factory_branch


def plan(branch: str, exists: bool, prs: list[dict]) -> dict:
    """What to do about the branch, from the PRs whose head it is."""
    if not exists:
        return {"go": True, "delete": False, "reason": "", "detail": ""}
    for pr in prs:
        if pr.get("state") == "open":
            return refuse(
                f"PR #{pr['number']} from an earlier build of this PR Order is"
                f" still open on {branch}. Review it, or close it and set the"
                " PR Order ready again."
            )
    for pr in prs:
        if pr.get("merged_at"):
            return refuse(
                f"PR #{pr['number']} from {branch} was already merged, so this"
                " PR Order has been built."
            )
    return {"go": True, "delete": True, "reason": "", "detail": ""}


def refuse(detail: str) -> dict:
    return {"go": False, "delete": False, "reason": "branch_exists", "detail": detail}


def gh(*args: str) -> str:
    return subprocess.run(
        ["gh", "api", *args], check=True, capture_output=True, text=True
    ).stdout


def branch_on_github(repo: str, branch: str) -> bool:
    # matching-refs matches by prefix (cc/pr-order-2 matches cc/pr-order-24),
    # so look for the exact ref.
    refs = json.loads(gh(f"repos/{repo}/git/matching-refs/heads/{branch}"))
    return any(ref["ref"] == f"refs/heads/{branch}" for ref in refs)


def prs_from(repo: str, branch: str) -> list[dict]:
    owner = repo.split("/")[0]
    head = quote(f"{owner}:{branch}", safe="")
    return json.loads(gh(f"repos/{repo}/pulls?head={head}&state=all&per_page=100"))


def write_outputs(values: dict) -> None:
    lines = [f"{key}={value}" for key, value in values.items()]
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main() -> int:
    repo = os.environ["GITHUB_REPOSITORY"]
    branch = factory_branch(int(sys.argv[1]))
    exists = branch_on_github(repo, branch)
    decision = plan(branch, exists, prs_from(repo, branch) if exists else [])
    if decision["delete"]:
        gh("--method", "DELETE", f"repos/{repo}/git/refs/heads/{branch}")
        print(f"Deleted the leftover branch {branch}.")
    write_outputs(
        {
            "go": "true" if decision["go"] else "false",
            "reason": decision["reason"],
            "detail": decision["detail"],
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
