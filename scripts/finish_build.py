"""The post-agent script: act on the Build PR Agent's result, as the App.

Reads what the agent job saved (agent-meta.json, sf-result.json, branch.txt,
commit-count.txt, commits.bundle), decides the outcome with
build_result.decide(), then does every GitHub step itself:
  ready_for_pr  push the commits to cc/pr-order-N, open the PR
  any outcome   open one Input Document change issue for the findings
                (not when the run failed), set the PR Order's status label,
                comment on the PR Order
The agent never holds a GitHub token; this script runs in a later job.

Usage: python3 finish_build.py WORK_DIR ISSUE_NUMBER   (in the project checkout)
Environment: GH_TOKEN (the App's token), GITHUB_REPOSITORY, RUN_URL,
AGENT_JOB and PREPARE_JOB (the jobs' results), PREPARE_REASON, PREPARE_DETAIL
and PREPARE_STATUS (set when the prepare job refused), FACTORY_SHA,
CLAUDE_CODE_VERSION.
Exits 1 when the outcome is failed, so the run shows red.
"""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import build_result
from build_result import Decision, decide, factory_branch
from github_api import gh_api, set_status
from prepare_build import branch_on_github


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def read_text(path: Path, default: str = "") -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return default


def load_commits(work: Path, branch: str) -> tuple[str, list[str], list[str]]:
    """Fetch the agent's commits from the bundle. Returns the head commit,
    the commit ids and the files changed since main."""
    bundle = work / "commits.bundle"
    if not branch or not bundle.exists():
        return "", [], []
    git("fetch", "--quiet", str(bundle), f"refs/heads/{branch}")
    head = git("rev-parse", "FETCH_HEAD")
    commits = git("rev-list", "--reverse", f"origin/main..{head}").split()
    base = git("merge-base", "origin/main", head)
    changed = git("diff", "--name-only", base, head).split("\n")
    return head, commits, [path for path in changed if path]


def show(commit: str, path: str) -> str:
    """A file's text at a commit, or "" if it isn't there."""
    try:
        return git("show", f"{commit}:{path}")
    except subprocess.CalledProcessError:
        return ""


def lock_notice_for(head: str, changed: list[str]) -> str:
    """The PR body's lock-file warning, listing uv.lock's package changes."""
    files = build_result.lock_files(changed)
    if not files:
        return ""
    base = git("merge-base", "origin/main", head)
    packages = []
    for path in files:
        if path.endswith("uv.lock"):
            packages += build_result.lock_changes(show(base, path), show(head, path))
    return build_result.lock_notice(files, packages)


def run_minutes(meta: dict | None) -> float | None:
    """The agent's minutes, or None when it never ran."""
    duration_ms = (meta or {}).get("duration_ms") or 0
    return round(duration_ms / 60000, 1) or None


def main() -> int:
    work, issue = Path(sys.argv[1]), int(sys.argv[2])
    env = os.environ
    repo, run_url = env["GITHUB_REPOSITORY"], env.get("RUN_URL", "")
    branch = factory_branch(issue)

    meta = read_json(work / "agent-meta.json")
    result = read_json(work / "sf-result.json")
    head, commits, changed = load_commits(work, read_text(work / "branch.txt"))
    refused = (
        {
            "reason": env["PREPARE_REASON"],
            "detail": env.get("PREPARE_DETAIL", ""),
            "status": env.get("PREPARE_STATUS", ""),
        }
        if env.get("PREPARE_REASON")
        else None
    )
    decision = decide(
        refused=refused,
        prepare_job=env.get("PREPARE_JOB", "success"),
        meta=meta,
        result=result,
        agent_job=env.get("AGENT_JOB", "unknown"),
        commit_count=len(commits),
        changed_files=changed,
        branch_exists=bool(head) and branch_on_github(repo, branch),
        branch=branch,
    )

    facts = {
        "run_url": run_url,
        "finished_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "minutes": run_minutes(meta),
        "turns": (meta or {}).get("num_turns"),
        "factory_sha": env.get("FACTORY_SHA", "")[:12],
        "claude_code_version": env.get("CLAUDE_CODE_VERSION", ""),
        "commits": [c[:12] for c in commits],
    }

    pr = None
    if decision.push:
        try:
            git("push", "--quiet", "origin", f"{head}:refs/heads/{branch}")
        except subprocess.CalledProcessError as error:
            decision = Decision(
                "failed",
                "push_failed",
                f"Pushing {branch} failed: {error.stderr.strip()[:300]}",
                findings=decision.findings,
            )

    findings_issue_number = None
    if decision.findings and decision.outcome != "failed":
        title, body = build_result.findings_issue(issue, decision.findings, run_url)
        created = gh_api(
            "POST",
            f"repos/{repo}/issues",
            {"title": title, "body": body, "labels": ["sf:type:input-doc-change"]},
        )
        findings_issue_number = created["number"]

    if decision.push and decision.outcome == "ready_for_pr":
        try:
            pr = gh_api(
                "POST",
                f"repos/{repo}/pulls",
                {
                    "title": result["pr_title"],
                    "head": branch,
                    "base": "main",
                    "body": build_result.pr_body(
                        result["pr_body"],
                        issue,
                        facts,
                        findings_issue_number,
                        lock_notice_for(head, changed),
                    ),
                },
            )
        except subprocess.CalledProcessError as error:
            decision = Decision(
                "failed",
                "push_failed",
                f"{branch} was pushed but the PR could not be opened: "
                f"{error.stderr.strip()[:300]}",
                findings=decision.findings,
            )

    set_status(repo, issue, decision.label)
    text = build_result.comment(
        decision,
        issue,
        facts,
        pr,
        findings_issue_number,
        commits_discarded=bool(commits) and pr is None,
    )
    gh_api("POST", f"repos/{repo}/issues/{issue}/comments", {"body": text})

    summary = env.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(text)
    print(text)
    return 1 if decision.outcome == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
