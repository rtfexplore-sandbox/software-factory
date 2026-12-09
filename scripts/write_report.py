"""Write the comment the App posts on the PR Order after a build run.

Reads the files the agent job saved (sf-result.json, branch.txt,
commit-count.txt) and prints the comment as Markdown. Step C6 replaces this
with the post-agent script that also pushes the branch and opens the PR.

Usage: python3 write_report.py DIR ISSUE_NUMBER AGENT_JOB_RESULT RUN_URL
"""

import json
import sys
from pathlib import Path


def format_report(
    result: dict | None,
    branch: str,
    commit_count: int,
    issue_number: int,
    agent_job: str,
    run_url: str,
) -> str:
    if result is None:
        lines = [
            f"The Build PR Agent ended without a valid result for #{issue_number}"
            f" (agent job: {agent_job})."
        ]
    else:
        findings = result.get("findings", [])
        lines = [
            f"Build PR Agent result for #{issue_number}: **{result['outcome']}**",
            "",
            result.get("message", ""),
            "",
            f"- Branch: `{branch}`, commits: {commit_count}",
            f"- PR title: {result.get('pr_title') or '(none)'}",
            f"- Findings about the Input Documents: {len(findings)}",
        ]
        lines += [
            f"  - {f['document']}, {f['scenario']}: {f['choice']}" for f in findings
        ]
        lines += [
            "",
            "No PR yet: step C6 adds pushing the branch and opening the PR.",
        ]
    lines += ["", f"[Run log]({run_url})"]
    return "\n".join(lines) + "\n"


def read_result(directory: Path) -> dict | None:
    try:
        result = json.loads((directory / "sf-result.json").read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(result, dict) or "outcome" not in result:
        return None
    return result


def read_text(path: Path, default: str) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return default


def main() -> None:
    directory, issue_number, agent_job, run_url = sys.argv[1:5]
    directory = Path(directory)
    count = read_text(directory / "commit-count.txt", "0")
    sys.stdout.write(
        format_report(
            read_result(directory),
            read_text(directory / "branch.txt", ""),
            int(count) if count.isdigit() else 0,
            int(issue_number),
            agent_job,
            run_url,
        )
    )


if __name__ == "__main__":
    main()
