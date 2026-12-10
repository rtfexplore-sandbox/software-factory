"""Take the status label off a PR Order that has been closed.

A closed PR Order carries no status label: complete (closed by its merged PR)
and cancelled (closed as not planned) are both shown by the issue's own closed
state. The project's "SF PR Order closed" workflow calls this through
clear-status.yml when a PR Order closes.

Usage: python3 clear_status.py ISSUE_NUMBER
Needs GH_TOKEN (issues: write) and GITHUB_REPOSITORY.
"""

import os
import sys

from github_api import clear_status


def main(argv: list[str]) -> int:
    repo, issue = os.environ["GITHUB_REPOSITORY"], int(argv[0])
    removed = clear_status(repo, issue)
    if removed:
        print(f"Removed {', '.join(removed)} from #{issue}.")
    else:
        print(f"#{issue} had no status label; nothing to remove.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
