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
    labels = gh_api("GET", f"repos/{repo}/issues/{issue}/labels")
    for name in (item["name"] for item in labels):
        if name.startswith(STATUS_PREFIX) and name != label:
            gh_api("DELETE", f"repos/{repo}/issues/{issue}/labels/{quote(name)}")
    gh_api("POST", f"repos/{repo}/issues/{issue}/labels", {"labels": [label]})
