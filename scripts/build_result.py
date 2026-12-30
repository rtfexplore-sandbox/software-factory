"""The Build PR Agent's result: its shape, the reason codes, and what it means.

Everything here is plain logic with no GitHub or git calls, so it is tested
directly. finish_build.py gathers the facts, calls decide(), and acts on the
Decision it returns.

Outcomes, and the fields the agent returns with each:
  ready_for_pr   pr_title, pr_body, findings
  nothing_to_do  detail, findings   (the code already does what is asked)
  needs_answer   reason, detail, findings   (the inputs must change)
  failed         reason, detail     (the run went wrong)

A finding is about something the build did not depend on; a gap the build does
depend on is a needs_answer. Its fields: document, scenario, gap (what is wrong
or unsaid), choice (why the build did not depend on it).
"""

import tomllib
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from github_api import STATUS_PREFIX

OUTCOMES = ("ready_for_pr", "nothing_to_do", "needs_answer", "failed")

# Reason codes the agent may pick, with a one-sentence detail.
AGENT_NEEDS_ANSWER_REASONS = (
    "documents_conflict",
    "requirement_missing",
    "pr_order_unclear",
    "package_not_approved",
    "other",
)
AGENT_FAILED_REASONS = ("checks_not_passing", "other")

# Reason codes only the scripts assign, from facts they check themselves.
SCRIPT_REASONS = (
    "prepare_failed",
    "no_result",
    "invalid_result",
    "no_commits",
    "input_docs_changed",
    "agent_crashed",
    "limit_reached",
    "push_failed",
    "branch_exists",
)

FINDING_FIELDS = ("document", "scenario", "gap", "choice")
REQUIRED_FIELDS = {
    "ready_for_pr": ("pr_title", "pr_body"),
    "nothing_to_do": ("detail",),
    "needs_answer": ("reason", "detail"),
    "failed": ("reason", "detail"),
}

INPUT_DOCS = "input-docs/"

# Set by the prepare job when the build goes ahead.
BUILDING_LABEL = STATUS_PREFIX + "building"
STATUS_LABELS = {
    "ready_for_pr": STATUS_PREFIX + "pr-open",
    "nothing_to_do": STATUS_PREFIX + "nothing-to-do",
    "needs_answer": STATUS_PREFIX + "needs-answer",
    "failed": STATUS_PREFIX + "failed",
}


def factory_branch(issue_number: int) -> str:
    """The branch the script pushes to. The agent's own branch name is not used."""
    return f"cc/pr-order-{issue_number}"


@dataclass
class Decision:
    outcome: str
    reason: str = ""
    detail: str = ""
    push: bool = False
    findings: list = field(default_factory=list)
    # Set when the PR Order's status should not follow the outcome: a refusal
    # because a PR is already open leaves the PR Order on pr-open.
    status: str = ""

    @property
    def label(self) -> str:
        if self.status:
            return STATUS_PREFIX + self.status
        return STATUS_LABELS[self.outcome]


def failed(reason: str, detail: str, findings: list | None = None) -> Decision:
    return Decision("failed", reason, detail, findings=findings or [])


def validate(result) -> str:
    """Return what is wrong with the agent's result, or "" if it is valid."""
    if not isinstance(result, dict):
        return "the result is not a JSON object"
    outcome = result.get("outcome")
    if outcome not in OUTCOMES:
        return f"unknown outcome {outcome!r}"
    for name in REQUIRED_FIELDS[outcome]:
        if not isinstance(result.get(name), str) or not result[name].strip():
            return f"{outcome} needs a non-empty {name}"
    if outcome == "needs_answer" and result["reason"] not in AGENT_NEEDS_ANSWER_REASONS:
        return f"{result['reason']!r} is not a reason code for needs_answer"
    if outcome == "failed" and result["reason"] not in AGENT_FAILED_REASONS:
        return f"{result['reason']!r} is not a reason code for failed"
    findings = result.get("findings", [])
    if outcome != "failed" and "findings" not in result:
        return f"{outcome} needs a findings list (empty if none)"
    if not isinstance(findings, list):
        return "findings is not a list"
    for number, finding in enumerate(findings, start=1):
        if not isinstance(finding, dict) or not all(
            isinstance(finding.get(name), str) and finding[name].strip()
            for name in FINDING_FIELDS
        ):
            return f"finding {number} needs {', '.join(FINDING_FIELDS)}"
    return ""


def touched_input_docs(changed_files: list[str]) -> list[str]:
    return [path for path in changed_files if path.startswith(INPUT_DOCS)]


def decide(
    *,
    refused: dict | None,
    prepare_job: str = "success",
    meta: dict | None,
    result,
    agent_job: str,
    commit_count: int,
    changed_files: list[str],
    branch_exists: bool,
    branch: str,
) -> Decision:
    """Turn the facts of a run into one outcome. The scripts' own checks come
    first and override what the agent says."""
    if refused:
        # The prepare job stopped the build before the agent started.
        decision = failed(refused.get("reason", "other"), refused.get("detail", ""))
        decision.status = refused.get("status", "")
        return decision
    if prepare_job != "success":
        return failed(
            "prepare_failed",
            f"The prepare job (the branch check) ended ({prepare_job}) before the"
            " agent started, so nothing was built. The run log says why.",
        )

    if meta is None:
        return failed(
            "agent_crashed",
            f"The agent job ended ({agent_job}) before the agent ran to the end.",
        )
    if meta.get("timed_out"):
        return failed(
            "limit_reached",
            f"The agent ran out of time ({meta.get('time_limit_minutes')} minutes).",
        )
    if meta.get("subtype") == "error_max_turns":
        return failed(
            "limit_reached",
            f"The agent ran out of turns ({meta.get('num_turns')} used).",
        )
    if result is None:
        if meta.get("exit_code") != 0 or meta.get("is_error"):
            said = meta.get("error")
            if meta.get("exit_code") is None and said:
                return failed("agent_crashed", f"Claude Code did not start: {said}")
            return failed(
                "agent_crashed",
                f"Claude Code stopped with an error (exit code {meta.get('exit_code')})"
                + (f": {said}" if said else ". The run log may say more."),
            )
        return failed("no_result", "The agent ended without returning a result.")

    problem = validate(result)
    if problem:
        return failed("invalid_result", f"The agent's result is not valid: {problem}.")

    outcome = result["outcome"]
    findings = result.get("findings", [])

    if outcome == "ready_for_pr":
        if commit_count == 0:
            return failed(
                "no_commits",
                "The agent said ready_for_pr but made no commits.",
                findings,
            )
        docs = touched_input_docs(changed_files)
        if docs:
            return failed(
                "input_docs_changed",
                "A build may not change the Input Documents, and this one changed "
                + ", ".join(docs)
                + ". Change them first through an Input Document change issue.",
                findings,
            )
        if branch_exists:
            return failed("branch_exists", branch_exists_detail(branch), findings)
        return Decision("ready_for_pr", push=True, findings=findings)

    if outcome == "nothing_to_do" and commit_count > 0:
        return failed(
            "invalid_result",
            f"The agent said nothing_to_do but made {commit_count} commit(s).",
            findings,
        )
    return Decision(
        outcome, result.get("reason", ""), result["detail"], findings=findings
    )


def branch_exists_detail(branch: str) -> str:
    return (
        f"The branch {branch} appeared on GitHub while the agent was building."
        " One PR Order makes one PR: check its PR, then set the PR Order ready again."
    )


# ---- What the script writes ---------------------------------------------------


def build_record(facts: dict) -> str:
    lines = ["**Build record**", ""]
    for label, key in (
        ("Run", "run_url"),
        ("Finished", "finished_at"),
        ("Agent minutes", "minutes"),
        ("Agent turns", "turns"),
        ("Factory commit", "factory_sha"),
        ("Claude Code", "claude_code_version"),
        ("Commits", "commits"),
    ):
        value = facts.get(key)
        if value not in (None, "", []):
            if isinstance(value, list):
                value = ", ".join(value)
            lines.append(f"- {label}: {value}")
    return "\n".join(lines)


# Lock files record the exact version of every package, indirect ones included.
# A build PR that changes one says so first, so the change always reaches the
# reviewer, even when only an indirect package moved.
LOCK_FILE_NAMES = {
    "uv.lock",
    "poetry.lock",
    "pdm.lock",
    "Pipfile.lock",
    "package-lock.json",
    "npm-shrinkwrap.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lock",
    "Cargo.lock",
    "go.sum",
    "Gemfile.lock",
    "composer.lock",
}


def lock_files(changed_files: list[str]) -> list[str]:
    """The changed files that are lock files, anywhere in the repo."""
    return [
        path for path in changed_files if PurePosixPath(path).name in LOCK_FILE_NAMES
    ]


def _uv_packages(text: str) -> dict[str, str]:
    """Package name -> version in a uv.lock. Empty for an empty or broken file."""
    try:
        data = tomllib.loads(text) if text.strip() else {}
    except tomllib.TOMLDecodeError:
        return {}
    return {
        p["name"]: str(p.get("version", "?"))
        for p in data.get("package", [])
        if "name" in p
    }


def lock_changes(old_text: str, new_text: str) -> list[str]:
    """One line per package added, removed or changed between two uv.lock files."""
    old, new = _uv_packages(old_text), _uv_packages(new_text)
    lines = []
    for name in sorted(old.keys() | new.keys()):
        before, after = old.get(name), new.get(name)
        if before == after:
            continue
        if before is None:
            lines.append(f"`{name}` {after} added")
        elif after is None:
            lines.append(f"`{name}` {before} removed")
        else:
            lines.append(f"`{name}` {before} → {after}")
    return lines


def lock_notice(files: list[str], package_lines: list[str]) -> str:
    """A warning block for the top of the PR body, or "" if no lock file changed."""
    if not files:
        return ""
    named = ", ".join(f"`{f}`" for f in files)
    lines = [
        "> [!WARNING]",
        f"> **This PR changes a lock file:** {named}. Check every package below is"
        " one you expect. A package that another package pulls in is not named in"
        " the Input Documents, so no other check looks at it.",
    ]
    if package_lines:
        lines.append(">")
        lines += [f"> - {line}" for line in package_lines]
    return "\n".join(lines)


def pr_body(
    agent_body: str,
    issue_number: int,
    facts: dict,
    findings_issue,
    notice: str = "",
) -> str:
    body = agent_body.rstrip()
    if f"Closes #{issue_number}" not in body:
        body = f"Closes #{issue_number}\n\n{body}"
    if notice:
        body = f"{notice}\n\n{body}"
    parts = [body, "---", "Opened by the Software Factory's build run."]
    if findings_issue:
        parts.append(f"Findings about the Input Documents: #{findings_issue}")
    parts.append(build_record(facts))
    return "\n\n".join(parts) + "\n"


def findings_table(findings: list) -> str:
    rows = [
        "| Document | Scenario | Gap | Why the build went on |",
        "| --- | --- | --- | --- |",
    ]
    for f in findings:
        cells = [
            f[name].replace("|", "\\|").replace("\n", " ") for name in FINDING_FIELDS
        ]
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows)


def findings_issue(issue_number: int, findings: list, run_url: str) -> tuple[str, str]:
    title = f"Input Document findings from the build of #{issue_number}"
    body = "\n\n".join(
        [
            f"While building PR Order #{issue_number}, the Build PR Agent found"
            f" {len(findings)} place(s) where the Input Documents are wrong or"
            " leave something unsaid, which this build did not depend on. Decide"
            " each one: write it into the Input Documents, or leave it.",
            findings_table(findings),
            f"[Run log]({run_url})",
        ]
    )
    return title, body + "\n"


def comment(
    decision: Decision,
    issue_number: int,
    facts: dict,
    pr: dict | None,
    findings_issue_number,
    commits_discarded: bool,
) -> str:
    if decision.outcome == "ready_for_pr":
        head = f"Built #{issue_number}: opened PR #{pr['number']} for review."
    elif decision.outcome == "nothing_to_do":
        head = f"Nothing to build for #{issue_number}: {decision.detail}"
    else:
        if decision.status:
            # A refusal that leaves the status as it was (a PR is still open):
            # nothing went wrong, the build just didn't start.
            what = "was not started"
        elif decision.outcome == "needs_answer":
            what = "needs an answer"
        else:
            what = "failed"
        head = (
            f"The build of #{issue_number} **{what}**"
            f" (`{decision.reason}`): {decision.detail}"
        )
    parts = [head]
    if commits_discarded:
        parts.append("The agent's commits were not pushed.")
    if findings_issue_number:
        parts.append(f"Findings about the Input Documents: #{findings_issue_number}")
    elif decision.findings:
        parts.append(
            "The agent's findings (no issue opened, because the run failed):\n\n"
            + findings_table(decision.findings)
        )
    if decision.outcome in ("needs_answer", "failed", "nothing_to_do"):
        parts.append(
            "Next: " + NEXT_STEP.get(decision.reason, NEXT_STEP[decision.outcome])
        )
    parts.append(build_record(facts))
    return "\n\n".join(parts) + "\n"


NEXT_STEP = {
    "nothing_to_do": "if you agree, close this PR Order as completed.",
    "needs_answer": "read the agent's question above, answer it by changing "
    "what is missing (the PR Order or an Input Document), then set the PR "
    "Order ready again.",
    "failed": "look at the run log, then set the PR Order ready again.",
    "branch_exists": "review the earlier PR. If you don't want it, close it "
    "(no need to delete its branch) and set the PR Order ready again.",
    "input_docs_changed": "make the document change first through an Input "
    "Document change issue, then set the PR Order ready again.",
}
