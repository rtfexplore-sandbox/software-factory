"""The few GitHub REST calls the factory's scripts make, through the gh command.

Uses GH_TOKEN from the environment (the App's token in build-pr.yml).
"""

import json
import subprocess
from urllib.parse import quote

STATUS_PREFIX = "sf:pr-order:status:"


def gh_api(method: str, path: str, payload: dict | None = None) -> dict | list:
    completed = subprocess.run(
        ["gh", "api", "--method", method, path]
        + (["--input", "-"] if payload is not None else []),
        input=json.dumps(payload) if payload is not None else None,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout) if completed.stdout.strip() else {}


def set_status(repo: str, issue: int, label: str) -> None:
    """Give the PR Order exactly one status label: remove the others, add this."""
    remove_status_labels(repo, issue, keep=label)
    gh_api("POST", f"repos/{repo}/issues/{issue}/labels", {"labels": [label]})


def clear_status(repo: str, issue: int) -> list[str]:
    """Take every status label off a PR Order (a closed one has none).

    Returns the labels removed.
    """
    return remove_status_labels(repo, issue, keep=None)


def remove_status_labels(repo: str, issue: int, keep: str | None) -> list[str]:
    labels = gh_api("GET", f"repos/{repo}/issues/{issue}/labels")
    removed = []
    for name in (item["name"] for item in labels):
        if name.startswith(STATUS_PREFIX) and name != keep:
            gh_api("DELETE", f"repos/{repo}/issues/{issue}/labels/{quote(name)}")
            removed.append(name)
    return removed
