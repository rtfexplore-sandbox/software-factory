import json
from pathlib import Path

import pytest
from build_result import (
    AGENT_FAILED_REASONS,
    AGENT_NEEDS_ANSWER_REASONS,
    OUTCOMES,
    Decision,
    comment,
    decide,
    factory_branch,
    findings_issue,
    lock_changes,
    lock_files,
    lock_notice,
    pr_body,
    validate,
)

SCHEMA = json.loads(
    (Path(__file__).parent.parent / "agent" / "result-schema.json").read_text()
)
FINDING = {
    "document": "requirements.md",
    "scenario": "CAP-2",
    "gap": "Doesn't say whether text ending in a newline gets another",
    "choice": "Keep the text as typed and always add one newline",
}
READY = {
    "outcome": "ready_for_pr",
    "pr_title": "Print help to stdout",
    "pr_body": "Closes #24\n\n## What this changes\n\nHelp goes to stdout.",
    "findings": [],
}
META = {"exit_code": 0, "timed_out": False, "subtype": "success", "num_turns": 12}


def facts_of_run(**overrides):
    facts = {
        "refused": None,
        "meta": META,
        "result": READY,
        "agent_job": "success",
        "commit_count": 1,
        "changed_files": ["src/myb/cli.py", "tests/test_cli.py"],
        "branch_exists": False,
        "branch": "cc/pr-order-24",
    }
    facts.update(overrides)
    return facts


def test_branch_name_comes_from_the_issue_number():
    assert factory_branch(24) == "cc/pr-order-24"


def test_schema_matches_the_codes_the_script_accepts():
    props = SCHEMA["properties"]
    assert tuple(props["outcome"]["enum"]) == OUTCOMES
    assert set(props["reason"]["enum"]) == set(AGENT_NEEDS_ANSWER_REASONS) | set(
        AGENT_FAILED_REASONS
    )
    assert props["findings"]["items"]["required"] == [
        "document",
        "scenario",
        "gap",
        "choice",
    ]


@pytest.mark.parametrize(
    "result",
    [
        READY,
        {
            "outcome": "nothing_to_do",
            "detail": "Help already prints to stdout.",
            "findings": [],
        },
        {
            "outcome": "needs_answer",
            "reason": "requirement_missing",
            "detail": "CAP-9 is not in requirements.md.",
            "findings": [FINDING],
        },
        {
            "outcome": "failed",
            "reason": "checks_not_passing",
            "detail": "ruff format fails on generated code.",
        },
    ],
)
def test_valid_results(result):
    assert validate(result) == ""


@pytest.mark.parametrize(
    ("result", "problem"),
    [
        ("ready_for_pr", "not a JSON object"),
        ({"outcome": "done"}, "unknown outcome"),
        ({**READY, "pr_title": " "}, "needs a non-empty pr_title"),
        ({k: v for k, v in READY.items() if k != "findings"}, "needs a findings list"),
        (
            {
                "outcome": "needs_answer",
                "reason": "tired",
                "detail": "x",
                "findings": [],
            },
            "not a reason code for needs_answer",
        ),
        (
            {
                "outcome": "needs_answer",
                "reason": "no_commits",
                "detail": "x",
                "findings": [],
            },
            "not a reason code for needs_answer",
        ),
        (
            {"outcome": "failed", "reason": "pr_order_unclear", "detail": "x"},
            "not a reason code for failed",
        ),
        ({**READY, "findings": [{"document": "requirements.md"}]}, "finding 1 needs"),
    ],
)
def test_invalid_results(result, problem):
    assert problem in validate(result)


def test_ready_for_pr_is_pushed():
    decision = decide(**facts_of_run())
    assert (decision.outcome, decision.push) == ("ready_for_pr", True)
    assert decision.label == "sf:pr-order:status:pr-open"


def test_refused_before_the_agent_started():
    decision = decide(
        **facts_of_run(
            refused={"reason": "branch_exists", "detail": "PR #30 is still open."},
            meta=None,
            result=None,
            agent_job="skipped",
        )
    )
    assert (decision.outcome, decision.reason) == ("failed", "branch_exists")
    assert decision.detail == "PR #30 is still open."
    assert decision.label == "sf:pr-order:status:failed"


def test_refused_because_a_pr_is_open_leaves_pr_open():
    refused = {
        "reason": "branch_exists",
        "detail": "PR #30 is still open.",
        "status": "pr-open",
    }
    decision = decide(
        **facts_of_run(refused=refused, meta=None, result=None, agent_job="skipped")
    )
    assert (decision.outcome, decision.reason) == ("failed", "branch_exists")
    assert decision.label == "sf:pr-order:status:pr-open"


def test_a_broken_prepare_job_is_named():
    decision = decide(
        **facts_of_run(
            prepare_job="failure", meta=None, result=None, agent_job="skipped"
        )
    )
    assert (decision.outcome, decision.reason) == ("failed", "prepare_failed")
    assert "prepare job" in decision.detail


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"meta": None, "result": None, "agent_job": "failure"}, "agent_crashed"),
        ({"meta": {**META, "timed_out": True}, "result": None}, "limit_reached"),
        (
            {"meta": {**META, "subtype": "error_max_turns"}, "result": None},
            "limit_reached",
        ),
        (
            {"meta": {**META, "exit_code": 1, "is_error": True}, "result": None},
            "agent_crashed",
        ),
        ({"result": None}, "no_result"),
        ({"result": {"outcome": "done"}}, "invalid_result"),
        ({"commit_count": 0}, "no_commits"),
        (
            {"changed_files": ["src/myb/cli.py", "input-docs/requirements.md"]},
            "input_docs_changed",
        ),
        ({"branch_exists": True}, "branch_exists"),
        (
            {"result": {"outcome": "nothing_to_do", "detail": "x", "findings": []}},
            "invalid_result",
        ),
    ],
)
def test_the_scripts_checks_override_the_agent(overrides, reason):
    decision = decide(**facts_of_run(**overrides))
    assert (decision.outcome, decision.reason, decision.push) == (
        "failed",
        reason,
        False,
    )
    assert decision.label == "sf:pr-order:status:failed"


def test_input_docs_detail_names_the_files():
    decision = decide(**facts_of_run(changed_files=["input-docs/testing.md"]))
    assert "input-docs/testing.md" in decision.detail


def test_needs_answer_keeps_the_agents_reason_and_discards_commits():
    result = {
        "outcome": "needs_answer",
        "reason": "documents_conflict",
        "detail": "CAP-1 and CAP-2 disagree about the trailing newline.",
        "findings": [FINDING],
    }
    decision = decide(**facts_of_run(result=result, commit_count=2))
    assert (decision.outcome, decision.reason, decision.push) == (
        "needs_answer",
        "documents_conflict",
        False,
    )
    assert decision.findings == [FINDING]
    assert decision.label == "sf:pr-order:status:needs-answer"


def test_nothing_to_do_without_commits():
    result = {"outcome": "nothing_to_do", "detail": "Already done.", "findings": []}
    decision = decide(**facts_of_run(result=result, commit_count=0))
    assert (decision.outcome, decision.push) == ("nothing_to_do", False)
    assert decision.label == "sf:pr-order:status:nothing-to-do"


def test_pr_body_adds_closes_and_the_build_record():
    facts = {"run_url": "https://example.invalid/run/1", "commits": ["abc123"]}
    body = pr_body("## What this changes\n\nHelp.", 24, facts, 31)
    assert body.startswith("Closes #24\n\n## What this changes")
    assert "Findings about the Input Documents: #31" in body
    assert "- Run: https://example.invalid/run/1" in body
    assert "- Commits: abc123" in body


def test_pr_body_keeps_an_existing_closes_line():
    body = pr_body(READY["pr_body"], 24, {}, None)
    assert body.count("Closes #24") == 1
    assert "Findings" not in body


def test_findings_issue_lists_each_finding():
    title, body = findings_issue(24, [FINDING], "https://example.invalid/run/1")
    assert title == "Input Document findings from the build of #24"
    assert "| requirements.md | CAP-2 | Doesn't say" in body
    # The builder stops on a gap that affects the build, so a finding is never
    # a choice it made in place of the documents.
    assert "made a choice" not in body
    assert "did not depend on" in body


def test_comment_for_a_failed_run_gives_reason_and_next_step():
    decision = decide(**facts_of_run(changed_files=["input-docs/testing.md"]))
    text = comment(decision, 24, {"run_url": "u"}, None, None, commits_discarded=True)
    assert "**failed** (`input_docs_changed`)" in text
    assert "The agent's commits were not pushed." in text
    assert "Next: make the document change first" in text


def test_comment_for_a_pr():
    decision = decide(**facts_of_run())
    text = comment(decision, 24, {}, {"number": 30}, 31, commits_discarded=False)
    assert text.startswith("Built #24: opened PR #30 for review.")
    assert "#31" in text
    assert "Next:" not in text


def test_the_comment_says_needs_an_answer_and_failed_in_words():
    for outcome, words in (("needs_answer", "needs an answer"), ("failed", "failed")):
        decision = Decision(outcome, "other", "Something is missing.")
        text = comment(decision, 24, {}, None, None, commits_discarded=False)
        assert text.startswith(
            f"The build of #24 **{words}** (`other`): Something is missing."
        )


def test_a_crash_says_what_claude_said():
    meta = {**META, "exit_code": 1, "is_error": True, "error": "Invalid API key"}
    decision = decide(**facts_of_run(meta=meta, result=None))
    assert decision.reason == "agent_crashed"
    assert "Invalid API key" in decision.detail
    assert "success" not in decision.detail


def test_a_bad_token_says_claude_did_not_start():
    meta = {"exit_code": None, "timed_out": False, "error": "The secret is empty."}
    decision = decide(**facts_of_run(meta=meta, result=None))
    assert decision.reason == "agent_crashed"
    assert decision.detail == "Claude Code did not start: The secret is empty."


# Lock files: a build PR that changes one says so at the top of its body


OLD_LOCK = """version = 1

[[package]]
name = "click"
version = "8.1.7"

[[package]]
name = "colorama"
version = "0.4.6"

[[package]]
name = "mymem"
version = "0.1.0"
source = { editable = "." }
"""

NEW_LOCK = """version = 1

[[package]]
name = "click"
version = "8.2.0"

[[package]]
name = "mymem"
version = "0.1.0"
source = { editable = "." }

[[package]]
name = "rich"
version = "14.0.0"
"""


def test_lock_changes_lists_added_removed_and_changed_packages():
    assert lock_changes(OLD_LOCK, NEW_LOCK) == [
        "`click` 8.1.7 → 8.2.0",
        "`colorama` 0.4.6 removed",
        "`rich` 14.0.0 added",
    ]


def test_lock_changes_from_nothing_lists_every_package_as_added():
    assert lock_changes("", OLD_LOCK) == [
        "`click` 8.1.7 added",
        "`colorama` 0.4.6 added",
        "`mymem` 0.1.0 added",
    ]


def test_lock_notice_names_the_files_and_the_packages():
    notice = lock_notice(["uv.lock"], ["`click` 8.1.7 → 8.2.0"])
    assert notice.startswith(
        "> [!WARNING]\n> **This PR changes a lock file:** `uv.lock`."
    )
    assert "> - `click` 8.1.7 → 8.2.0" in notice


def test_lock_notice_without_package_details_still_names_the_file():
    notice = lock_notice(["web/package-lock.json"], [])
    assert "`web/package-lock.json`" in notice
    assert "> - " not in notice


def test_no_lock_file_changed_means_no_notice():
    assert lock_notice([], []) == ""


def test_lock_files_picks_lock_files_anywhere_in_the_repo():
    changed = ["src/cli.py", "uv.lock", "web/package-lock.json", "unlock.py"]
    assert lock_files(changed) == ["uv.lock", "web/package-lock.json"]


def test_pr_body_puts_the_lock_notice_first():
    notice = lock_notice(["uv.lock"], [])
    body = pr_body(READY["pr_body"], 24, {}, None, notice)
    assert body.startswith(notice + "\n\nCloses #24")


def test_a_refusal_that_keeps_pr_open_says_not_started_not_failed():
    refused = {
        "reason": "branch_exists",
        "detail": "PR #30 is still open.",
        "status": "pr-open",
    }
    decision = decide(
        **facts_of_run(refused=refused, meta=None, result=None, agent_job="skipped")
    )
    text = comment(decision, 24, {}, None, None, commits_discarded=False)
    assert text.startswith(
        "The build of #24 **was not started** (`branch_exists`): PR #30 is still open."
    )
    assert "failed" not in text.splitlines()[0]
