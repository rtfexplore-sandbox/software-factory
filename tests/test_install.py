"""Tests for install/sf-install and install/sf-check, run against a fake gh."""

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install" / "sf-install"
CHECK = ROOT / "install" / "sf-check"
PROJECT = ROOT / "templates" / "project"
REPO = "acme/notes"

TEMPLATE_FILES = sorted(
    str(p.relative_to(PROJECT)) for p in PROJECT.rglob("*") if p.is_file()
)
LABELS = [
    line.split('"')[1]
    for line in (PROJECT / ".github" / "sf-labels.yml").read_text().splitlines()
    if line.strip().startswith("- name:")
]
SECRETS = ["SF_APP_CLIENT_ID", "SF_APP_PRIVATE_KEY", "CLAUDE_CODE_OAUTH_TOKEN"]


def ok(body=None, status=200):
    return {"status": status, "body": {} if body is None else body}


def fresh_repo(owner_type="User", visibility="public", admin=True):
    """A repo with only a README: nothing of the factory's in it yet."""
    r = f"repos/{REPO}"
    return {
        "auth_status": "Logged in to github.com account someone\n"
        "  - Token scopes: 'gist', 'read:org', 'repo', 'workflow'",
        "routes": {
            f"GET {r}": ok(
                {
                    "full_name": REPO,
                    "default_branch": "main",
                    "visibility": visibility,
                    "owner": {"login": "acme", "type": owner_type},
                    "permissions": {"admin": admin},
                    "security_and_analysis": {
                        "secret_scanning": {"status": "disabled"},
                        "secret_scanning_push_protection": {"status": "disabled"},
                        "dependabot_security_updates": {"status": "disabled"},
                    },
                }
            ),
            f"GET {r}/git/ref/heads/main": ok({"object": {"sha": "base-commit"}}),
            f"GET {r}/git/commits/base-commit": ok({"tree": {"sha": "base-tree"}}),
            f"GET {r}/git/trees/base-tree?recursive=1": ok(
                {"tree": [{"path": "README.md", "type": "blob"}]}
            ),
            f"GET {r}/labels?per_page=100": ok([{"name": "bug"}]),
            f"POST {r}/labels": ok({}, 201),
            f"GET {r}/pulls?head=acme:sf-setup&state=open": ok([]),
            f"POST {r}/git/blobs": ok({"sha": "blob-{n}"}, 201),
            f"POST {r}/git/trees": ok({"sha": "new-tree"}, 201),
            f"POST {r}/git/commits": ok({"sha": "new-commit"}, 201),
            f"POST {r}/git/refs": ok({}, 201),
            f"POST {r}/pulls": ok(
                {"html_url": f"https://github.com/{REPO}/pull/1"}, 201
            ),
            f"GET {r}/rulesets?includes_parents=false": ok([]),
            f"POST {r}/rulesets": ok({"id": 1}, 201),
            f"PUT {r}/private-vulnerability-reporting": ok(status=204),
            f"PUT {r}/vulnerability-alerts": ok(status=204),
            f"PUT {r}/automated-security-fixes": ok(status=204),
            f"PATCH {r}": ok({}),
            f"PATCH {r}/code-scanning/default-setup": ok({}, 202),
            f"GET {r}/actions/secrets": ok({"secrets": []}),
            f"GET {r}/actions/organization-secrets": ok({"secrets": []}),
            f"GET {r}/private-vulnerability-reporting": ok({"enabled": False}),
            f"GET {r}/automated-security-fixes": ok({"enabled": False}),
            f"GET {r}/code-scanning/default-setup": ok({"state": "not-configured"}),
            "GET user/installations": ok({"installations": []}),
        },
    }


def installed_repo(owner_type="User"):
    """A repo where everything is already in place."""
    state = fresh_repo(owner_type)
    routes = state["routes"]
    r = f"repos/{REPO}"
    routes[f"GET {r}"]["body"]["security_and_analysis"] = {
        "secret_scanning": {"status": "enabled"},
        "secret_scanning_push_protection": {"status": "enabled"},
        "dependabot_security_updates": {"status": "enabled"},
    }
    routes[f"GET {r}/git/trees/base-tree?recursive=1"] = ok(
        {"tree": [{"path": p, "type": "blob"} for p in ["README.md", *TEMPLATE_FILES]]}
    )
    routes[f"GET {r}/labels?per_page=100"] = ok([{"name": n} for n in LABELS])
    routes[f"GET {r}/rulesets?includes_parents=false"] = ok(
        [
            {"id": 11, "name": "sf-protect-main", "enforcement": "active"},
            {"id": 12, "name": "sf-agent-branches", "enforcement": "active"},
        ]
    )
    routes[f"GET {r}/actions/secrets"] = ok({"secrets": [{"name": n} for n in SECRETS]})
    routes[f"GET {r}/vulnerability-alerts"] = ok(status=204)
    routes[f"GET {r}/private-vulnerability-reporting"] = ok({"enabled": True})
    routes[f"GET {r}/automated-security-fixes"] = ok({"enabled": True})
    routes[f"GET {r}/code-scanning/default-setup"] = ok({"state": "configured"})
    routes["GET user/installations"] = ok(
        {"installations": [{"id": 7, "app_slug": "acme-sf-builder"}]}
    )
    routes["GET user/installations/7/repositories?per_page=100"] = ok(
        {"repositories": [{"full_name": REPO}]}
    )
    return state


class FakeGh:
    def __init__(self, tmp_path, state):
        self.dir = tmp_path
        self.state_file = tmp_path / "state.json"
        self.log_file = tmp_path / "log.jsonl"
        self.state_file.write_text(json.dumps(state))
        self.log_file.write_text("")
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text(f'#!/bin/sh\nexec python3 {ROOT / "tests" / "fake_gh.py"} "$@"\n')
        gh.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_GH_STATE": str(self.state_file),
            "FAKE_GH_LOG": str(self.log_file),
        }

    def run(self, script, *args):
        return subprocess.run(
            ["bash", str(script), *args],
            env=self.env,
            capture_output=True,
            text=True,
        )

    def calls(self, method=None, path_end=None):
        found = [json.loads(line) for line in self.log_file.read_text().splitlines()]
        if method:
            found = [c for c in found if c["method"] == method]
        if path_end:
            found = [c for c in found if c["path"].endswith(path_end)]
        return found

    def writes(self):
        return [c for c in self.calls() if c["method"] != "GET"]


@pytest.fixture
def fake(tmp_path):
    return lambda state: FakeGh(tmp_path, state)


# sf-install on a fresh repo


def test_install_creates_every_factory_label(fake):
    gh = fake(fresh_repo())
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr
    created = [c["fields"]["name"] for c in gh.calls("POST", "/labels")]
    assert created == LABELS
    first = gh.calls("POST", "/labels")[0]["fields"]
    assert first["color"] == "1d76db"
    assert first["description"] == "A PR Order: an issue that produces exactly one PR"


def test_install_opens_a_setup_pr_with_every_template_file(fake):
    gh = fake(fresh_repo())
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr

    assert len(gh.calls("POST", "/git/blobs")) == len(TEMPLATE_FILES)
    tree = gh.calls("POST", "/git/trees")[0]["fields"]
    assert tree["base_tree"] == "base-tree"
    assert sorted(e["path"] for e in tree["tree"]) == TEMPLATE_FILES

    commit = gh.calls("POST", "/git/commits")[0]["fields"]
    assert commit["tree"] == "new-tree"
    assert commit["parents"] == ["base-commit"]
    ref = gh.calls("POST", "/git/refs")[0]["fields"]
    assert ref == {"ref": "refs/heads/sf-setup", "sha": "new-commit"}
    pr = gh.calls("POST", "/pulls")[0]["fields"]
    assert pr["head"] == "sf-setup"
    assert pr["base"] == "main"
    assert f"https://github.com/{REPO}/pull/1" in result.stdout


def test_scripts_keep_their_executable_mode(fake):
    gh = fake(fresh_repo())
    gh.run(INSTALL, "--repo", REPO)
    modes = {
        e["path"]: e["mode"]
        for e in gh.calls("POST", "/git/trees")[0]["fields"]["tree"]
    }
    assert modes["scripts/test"] == "100755"
    assert modes[".githooks/pre-commit"] == "100755"
    assert modes["CLAUDE.md"] == "100644"


def test_blob_content_is_the_template_file(fake):
    import base64

    gh = fake(fresh_repo())
    gh.run(INSTALL, "--repo", REPO)
    contents = {
        base64.b64decode(c["fields"]["content"]).decode()
        for c in gh.calls("POST", "/git/blobs")
    }
    assert (PROJECT / "CLAUDE.md").read_text() in contents
    assert all(
        c["fields"]["encoding"] == "base64" for c in gh.calls("POST", "/git/blobs")
    )


def test_install_imports_both_rulesets_with_the_admin_bypass(fake):
    gh = fake(fresh_repo())
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr
    posted = {c["input"]["name"]: c["input"] for c in gh.calls("POST", "/rulesets")}
    assert set(posted) == {"sf-protect-main", "sf-agent-branches"}
    admin = {
        "actor_id": 5,
        "actor_type": "RepositoryRole",
        "bypass_mode": "pull_request",
    }
    assert posted["sf-protect-main"]["bypass_actors"] == [admin]


def test_install_turns_on_the_free_security_settings_on_a_public_repo(fake):
    gh = fake(fresh_repo())
    gh.run(INSTALL, "--repo", REPO)
    assert gh.calls("PUT", "/private-vulnerability-reporting")
    assert gh.calls("PUT", "/vulnerability-alerts")
    assert gh.calls("PUT", "/automated-security-fixes")
    codeql = gh.calls("PATCH", "/code-scanning/default-setup")
    assert codeql[0]["fields"] == {"state": "configured"}
    patch = [c for c in gh.calls("PATCH") if c["path"] == f"repos/{REPO}"][0]
    sa = patch["fields"]["security_and_analysis"]
    assert sa["secret_scanning"]["status"] == "enabled"
    assert sa["secret_scanning_push_protection"]["status"] == "enabled"


def test_install_skips_security_settings_on_a_private_repo(fake):
    gh = fake(fresh_repo(visibility="private"))
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert not gh.calls("PUT")
    assert "private" in result.stdout


def test_a_failing_security_setting_is_reported_and_install_goes_on(fake):
    state = fresh_repo()
    state["routes"][f"PATCH repos/{REPO}/code-scanning/default-setup"] = {
        "status": 422,
        "body": {"message": "No supported languages"},
    }
    gh = fake(state)
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "CodeQL" in result.stdout
    assert "could not" in result.stdout


def test_install_ends_by_running_the_check_and_naming_the_next_step(fake):
    gh = fake(fresh_repo())
    result = gh.run(INSTALL, "--repo", REPO)
    assert "sf-check" in result.stdout
    assert "Merge the setup PR" in result.stdout


# sf-install run a second time


def test_a_second_run_changes_nothing(fake):
    gh = fake(installed_repo())
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr
    writes = [
        c
        for c in gh.writes()
        if not c["path"].endswith(
            (
                "private-vulnerability-reporting",
                "vulnerability-alerts",
                "automated-security-fixes",
                "default-setup",
            )
        )
        and c["path"] != f"repos/{REPO}"
    ]
    assert writes == []
    assert "already" in result.stdout


def test_an_open_setup_pr_is_not_opened_again(fake):
    state = fresh_repo()
    state["routes"][f"GET repos/{REPO}/pulls?head=acme:sf-setup&state=open"] = ok(
        [{"html_url": f"https://github.com/{REPO}/pull/4"}]
    )
    gh = fake(state)
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert not gh.calls("POST", "/git/blobs")
    assert not gh.calls("POST", "/pulls")
    assert "pull/4" in result.stdout


def test_a_leftover_setup_branch_stops_with_what_to_do(fake):
    state = fresh_repo()
    state["routes"][f"GET repos/{REPO}/git/ref/heads/sf-setup"] = ok(
        {"object": {"sha": "old"}}
    )
    gh = fake(state)
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode != 0
    assert "sf-setup" in result.stderr
    assert not gh.calls("POST", "/git/blobs")


def test_only_missing_files_are_added(fake):
    state = fresh_repo()
    state["routes"][f"GET repos/{REPO}/git/trees/base-tree?recursive=1"] = ok(
        {"tree": [{"path": "CLAUDE.md", "type": "blob"}]}
    )
    gh = fake(state)
    gh.run(INSTALL, "--repo", REPO)
    paths = [e["path"] for e in gh.calls("POST", "/git/trees")[0]["fields"]["tree"]]
    assert "CLAUDE.md" not in paths
    assert len(paths) == len(TEMPLATE_FILES) - 1


# sf-install stops before changing anything


@pytest.mark.parametrize(
    "change, expected",
    [
        ("not_admin", "admin"),
        ("empty", "README"),
        ("no_workflow_scope", "gh auth refresh --scopes workflow"),
        ("missing", "Can't find"),
    ],
)
def test_install_stops_before_any_change(fake, change, expected):
    state = fresh_repo()
    r = f"repos/{REPO}"
    if change == "not_admin":
        state["routes"][f"GET {r}"]["body"]["permissions"]["admin"] = False
    if change == "empty":
        state["routes"][f"GET {r}/git/ref/heads/main"] = {
            "status": 409,
            "body": {"message": "Git Repository is empty."},
        }
    if change == "no_workflow_scope":
        state["auth_status"] = "  - Token scopes: 'gist', 'read:org', 'repo'"
    if change == "missing":
        del state["routes"][f"GET {r}"]
    gh = fake(state)
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode != 0
    assert expected in result.stderr
    assert gh.writes() == []


def test_install_needs_a_repo(fake):
    gh = fake(fresh_repo())
    result = gh.run(INSTALL)
    assert result.returncode == 2
    assert "--repo" in result.stdout + result.stderr


# The optional bypass team


def test_a_bypass_team_is_added_to_both_rulesets(fake):
    state = fresh_repo(owner_type="Organization")
    state["routes"]["GET orgs/acme/teams/reviewers"] = ok({"id": 42})
    gh = fake(state)
    result = gh.run(INSTALL, "--repo", REPO, "--bypass-team", "reviewers")
    assert result.returncode == 0, result.stderr
    posted = {c["input"]["name"]: c["input"] for c in gh.calls("POST", "/rulesets")}
    team_main = {"actor_id": 42, "actor_type": "Team", "bypass_mode": "pull_request"}
    team_branches = {"actor_id": 42, "actor_type": "Team", "bypass_mode": "always"}
    assert team_main in posted["sf-protect-main"]["bypass_actors"]
    assert team_branches in posted["sf-agent-branches"]["bypass_actors"]


def test_a_bypass_team_on_a_personal_account_stops(fake):
    gh = fake(fresh_repo(owner_type="User"))
    result = gh.run(INSTALL, "--repo", REPO, "--bypass-team", "reviewers")
    assert result.returncode != 0
    assert "organization" in result.stderr
    assert gh.writes() == []


# sf-check


def test_check_passes_when_everything_is_in_place(fake):
    gh = fake(installed_repo())
    result = gh.run(CHECK, "--repo", REPO)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "MISSING" not in result.stdout
    assert "acme-sf-builder" in result.stdout
    assert gh.writes() == []


def test_check_names_each_missing_thing(fake):
    gh = fake(fresh_repo())
    result = gh.run(CHECK, "--repo", REPO)
    assert result.returncode == 1
    out = result.stdout
    for name in SECRETS:
        assert name in out
    assert "sf-protect-main" in out
    assert "sf:type:pr-order" in out
    assert "Private vulnerability reporting" in out
    assert gh.writes() == []


def test_check_points_at_an_open_setup_pr(fake):
    state = fresh_repo()
    state["routes"][f"GET repos/{REPO}/pulls?head=acme:sf-setup&state=open"] = ok(
        [{"html_url": f"https://github.com/{REPO}/pull/4"}]
    )
    gh = fake(state)
    result = gh.run(CHECK, "--repo", REPO)
    assert "Merge the setup PR" in result.stdout
    assert "pull/4" in result.stdout


def test_org_level_secrets_count(fake):
    state = installed_repo(owner_type="Organization")
    state["routes"][f"GET repos/{REPO}/actions/secrets"] = ok({"secrets": []})
    state["routes"][f"GET repos/{REPO}/actions/organization-secrets"] = ok(
        {"secrets": [{"name": n} for n in SECRETS]}
    )
    gh = fake(state)
    result = gh.run(CHECK, "--repo", REPO)
    assert result.returncode == 0, result.stdout


def test_check_says_plainly_when_it_cannot_see_the_app(fake):
    state = installed_repo()
    state["routes"]["GET user/installations"] = {
        "status": 403,
        "body": {"message": "You must authenticate with a GitHub App token"},
    }
    gh = fake(state)
    result = gh.run(CHECK, "--repo", REPO)
    assert result.returncode == 0, result.stdout
    assert "can't see" in result.stdout


def test_check_reports_an_app_that_is_not_installed(fake):
    state = installed_repo()
    state["routes"]["GET user/installations/7/repositories?per_page=100"] = ok(
        {"repositories": [{"full_name": "acme/other"}]}
    )
    gh = fake(state)
    result = gh.run(CHECK, "--repo", REPO)
    assert result.returncode == 1
    assert "App" in result.stdout


def test_check_skips_security_settings_on_a_private_repo(fake):
    state = installed_repo()
    state["routes"][f"GET repos/{REPO}"]["body"]["visibility"] = "private"
    state["routes"][f"GET repos/{REPO}/private-vulnerability-reporting"] = ok(
        {"enabled": False}
    )
    gh = fake(state)
    result = gh.run(CHECK, "--repo", REPO)
    assert result.returncode == 0, result.stdout
    assert "private" in result.stdout


def test_check_says_plainly_when_it_cannot_read_the_secrets(fake):
    state = installed_repo()
    state["routes"][f"GET repos/{REPO}/actions/secrets"] = {
        "status": 403,
        "body": {"message": "Resource not accessible"},
    }
    gh = fake(state)
    result = gh.run(CHECK, "--repo", REPO)
    assert result.returncode == 0, result.stdout
    assert "can't read the list of secret names" in result.stdout


def test_a_complete_repo_is_told_no_setup_pr_and_what_to_do_next(fake):
    gh = fake(installed_repo())
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "no setup PR is needed" in result.stdout
    assert "set the first PR Order to ready" in result.stdout
    assert "Fix anything marked MISSING" not in result.stdout


def test_missing_things_without_a_setup_pr_are_pointed_at(fake):
    state = installed_repo()
    state["routes"][f"GET repos/{REPO}/actions/secrets"] = ok({"secrets": []})
    gh = fake(state)
    result = gh.run(INSTALL, "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "Fix anything marked MISSING" in result.stdout
