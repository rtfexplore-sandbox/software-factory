"""Save the Build PR Agent's commits, for step C6 to push.

Writes branch.txt, commit-count.txt and, when there are new commits,
commits.bundle (a git bundle: the commits since origin/main in one file).

Usage: python3 save_commits.py OUT_DIR   (run in the project's checkout)
"""

import os
import subprocess
import sys
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def save_commits(repo: Path, out: Path) -> tuple[str, int]:
    branch = git(repo, "branch", "--show-current")
    count = int(git(repo, "rev-list", "--count", "origin/main..HEAD"))
    (out / "branch.txt").write_text(branch + "\n")
    (out / "commit-count.txt").write_text(f"{count}\n")
    if count > 0:
        git(
            repo,
            "bundle",
            "create",
            str(out / "commits.bundle"),
            f"origin/main..{branch}",
        )
    return branch, count


def main() -> None:
    repo = Path.cwd()
    branch, count = save_commits(repo, Path(sys.argv[1]))
    lines = [f"Branch: {branch}, commits: {count}"]
    if git(repo, "status", "--porcelain"):
        lines.append("Uncommitted changes were left on the runner (not saved).")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    for line in lines:
        print(line)
        if summary:
            with open(summary, "a") as f:
                f.write(line + "\n")


if __name__ == "__main__":
    main()
