"""Save a PR Order for the Build PR Agent.

Reads the issue as `gh issue view --json number,title,state,labels,body,comments`
prints it, and writes a smaller copy for the agent: the label names, and only
the comments by people with a triage role or above on the repo (the people who
can press the go-button). The agent takes instructions from no one else.

Trust comes from a role on the repo, not from GitHub's author_association: a
member of the organization with no role on this repo is not trusted, and an
App sees a person whose organization membership is private as CONTRIBUTOR.

It also counts the comments left out, so a person running the build skill
in a Codespace sees that a comment was ignored, not missed.

Usage: gh issue view N --json ... | python3 save_pr_order.py > pr-order.json
Uses GITHUB_REPOSITORY from the environment, and gh's sign-in (GH_TOKEN in
build-pr.yml; the Codespace's own sign-in when the build skill calls it) to
look up roles. A failed lookup stops it rather than let a comment through.
"""

import json
import os
import sys

from pause import can_label


def filter_pr_order(issue: dict, trusted: set[str]) -> dict:
    """The PR Order with only the comments by the logins in trusted."""
    return {
        "number": issue["number"],
        "title": issue["title"],
        "state": issue["state"],
        "labels": [label["name"] for label in issue["labels"]],
        "body": issue["body"],
        "comments": [
            {
                "author": c["author"]["login"],
                "created_at": c["createdAt"],
                "body": c["body"],
            }
            for c in issue["comments"]
            if c["author"]["login"] in trusted
        ],
        "comments_left_out": sum(
            1 for c in issue["comments"] if c["author"]["login"] not in trusted
        ),
    }


def main() -> None:
    issue = json.load(sys.stdin)
    repo = os.environ["GITHUB_REPOSITORY"]
    commenters = {c["author"]["login"] for c in issue["comments"]}
    trusted = {login for login in commenters if can_label(repo, login)}
    json.dump(filter_pr_order(issue, trusted), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
