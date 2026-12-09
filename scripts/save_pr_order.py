"""Save a PR Order for the Build PR Agent.

Reads the issue as `gh issue view --json number,title,state,labels,body,comments`
prints it, and writes a smaller copy for the agent: the label names, and only
the comments by the owner, organization members and collaborators. The agent
takes instructions from no one else.

Usage: gh issue view N --json ... | python3 save_pr_order.py > pr-order.json
"""

import json
import sys

TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}


def filter_pr_order(issue: dict) -> dict:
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
            if c["authorAssociation"] in TRUSTED
        ],
    }


def main() -> None:
    json.dump(filter_pr_order(json.load(sys.stdin)), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
