import subprocess

import pytest
from finish_build import load_commits, run_minutes


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(repo, path, text, message):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text)
    git(repo, "add", path)
    git(repo, "commit", "--quiet", "--message", message)


def clone(origin, path):
    subprocess.run(["git", "clone", "--quiet", str(origin), str(path)], check=True)
    git(path, "config", "user.name", "Test")
    git(path, "config", "user.email", "test@example.invalid")
    return path


def test_reads_the_agents_commits_from_the_bundle(tmp_path, monkeypatch):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "--quiet", "--initial-branch=main")
    git(origin, "config", "user.name", "Test")
    git(origin, "config", "user.email", "test@example.invalid")
    commit(origin, "a.txt", "a\n", "first")

    # The agent job: two commits on its own branch, saved as a bundle.
    agent = clone(origin, tmp_path / "agent")
    git(agent, "switch", "--quiet", "--create", "pr-order-24-help")
    commit(agent, "src/cli.py", "print()\n", "Print help")
    commit(agent, "input-docs/requirements.md", "x\n", "Change a document")
    work = tmp_path / "sf"
    work.mkdir()
    # Made the same way as save_commits.py makes it.
    bundle = str(work / "commits.bundle")
    git(agent, "bundle", "create", bundle, "origin/main..pr-order-24-help")

    # The finish job: a fresh checkout of the project.
    finish = clone(origin, tmp_path / "finish")
    monkeypatch.chdir(finish)
    head, commits, changed = load_commits(work, "pr-order-24-help")

    assert head == git(agent, "rev-parse", "HEAD")
    assert len(commits) == 2
    assert sorted(changed) == ["input-docs/requirements.md", "src/cli.py"]


def test_no_bundle_means_no_commits(tmp_path):
    assert load_commits(tmp_path, "pr-order-24-help") == ("", [], [])


@pytest.mark.parametrize(
    ("meta", "minutes"),
    [
        (None, None),
        ({}, None),
        # The agent never started: run_agent.py writes the keys with no value.
        ({"duration_ms": None, "num_turns": None}, None),
        ({"duration_ms": 90000}, 1.5),
    ],
)
def test_minutes_of_the_run(meta, minutes):
    assert run_minutes(meta) == minutes
