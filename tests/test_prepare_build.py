from prepare_build import plan

BRANCH = "cc/pr-order-24"


def test_no_branch_builds():
    assert plan(BRANCH, False, []) == {
        "go": True,
        "delete": False,
        "reason": "",
        "detail": "",
        "status": "",
    }


def test_branch_with_an_open_pr_is_refused():
    result = plan(BRANCH, True, [{"number": 30, "state": "open", "merged_at": None}])
    assert (result["go"], result["reason"]) == (False, "branch_exists")
    assert "PR #30" in result["detail"]
    # The PR is still waiting for review, so the PR Order stays on pr-open.
    assert result["status"] == "pr-open"


def test_branch_with_a_merged_pr_is_refused():
    pr = {"number": 30, "state": "closed", "merged_at": "2026-12-09T08:00:00Z"}
    result = plan(BRANCH, True, [pr])
    assert (result["go"], result["reason"]) == (False, "branch_exists")
    assert "already merged" in result["detail"]
    assert result["status"] == ""


def test_branch_whose_pr_was_closed_unmerged_is_deleted():
    pr = {"number": 30, "state": "closed", "merged_at": None}
    assert plan(BRANCH, True, [pr]) == {
        "go": True,
        "delete": True,
        "reason": "",
        "detail": "",
        "status": "",
    }


def test_branch_with_no_pr_is_deleted():
    assert plan(BRANCH, True, [])["delete"] is True


def test_one_rejected_pr_and_one_open_pr_is_refused():
    prs = [
        {"number": 30, "state": "closed", "merged_at": None},
        {"number": 32, "state": "open", "merged_at": None},
    ]
    assert plan(BRANCH, True, prs)["go"] is False
