from write_report import format_report

RUN_URL = "https://github.com/o/r/actions/runs/1"


def test_ready_for_pr_report():
    result = {
        "outcome": "ready_for_pr",
        "message": "Added one test.",
        "pr_title": "Test that help prints to stdout",
        "findings": [
            {"document": "requirements.md", "scenario": "CAP-7", "choice": "stdout"}
        ],
    }
    text = format_report(result, "pr-order-24-help", 1, 24, "success", RUN_URL)
    assert "Build PR Agent result for #24: **ready_for_pr**" in text
    assert "Added one test." in text
    assert "- Branch: `pr-order-24-help`, commits: 1" in text
    assert "- PR title: Test that help prints to stdout" in text
    assert "- Findings about the Input Documents: 1" in text
    assert "  - requirements.md, CAP-7: stdout" in text
    assert text.rstrip().endswith(f"[Run log]({RUN_URL})")


def test_blocked_report_has_no_title():
    result = {"outcome": "blocked", "message": "CAP-9 is missing.", "findings": []}
    text = format_report(result, "main", 0, 24, "success", RUN_URL)
    assert "**blocked**" in text
    assert "- PR title: (none)" in text
    assert "- Findings about the Input Documents: 0" in text


def test_no_result_says_so():
    text = format_report(None, "", 0, 24, "failure", RUN_URL)
    assert text.startswith(
        "The Build PR Agent ended without a valid result for #24 (agent job: failure)."
    )
    assert text.rstrip().endswith(f"[Run log]({RUN_URL})")
