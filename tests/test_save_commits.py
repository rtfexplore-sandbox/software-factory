import subprocess

from save_commits import save_commits


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def make_repo(tmp_path):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "--quiet", "--initial-branch=main")
    git(origin, "config", "user.name", "Test")
    git(origin, "config", "user.email", "test@example.invalid")
    (origin / "a.txt").write_text("a\n")
    git(origin, "add", "a.txt")
    git(origin, "commit", "--quiet", "--message", "first")
    work = tmp_path / "work"
    subprocess.run(["git", "clone", "--quiet", str(origin), str(work)], check=True)
    git(work, "config", "user.name", "Test")
    git(work, "config", "user.email", "test@example.invalid")
    return work


def test_bundles_the_new_commits(tmp_path):
    work = make_repo(tmp_path)
    git(work, "switch", "--quiet", "--create", "pr-order-24-test")
    (work / "b.txt").write_text("b\n")
    git(work, "add", "b.txt")
    git(work, "commit", "--quiet", "--message", "second")
    out = tmp_path / "out"
    out.mkdir()

    branch, count = save_commits(work, out)

    assert (branch, count) == ("pr-order-24-test", 1)
    assert (out / "branch.txt").read_text() == "pr-order-24-test\n"
    assert (out / "commit-count.txt").read_text() == "1\n"
    git(work, "bundle", "verify", "--quiet", str(out / "commits.bundle"))


def test_no_commits_no_bundle(tmp_path):
    work = make_repo(tmp_path)
    out = tmp_path / "out"
    out.mkdir()

    branch, count = save_commits(work, out)

    assert (branch, count) == ("main", 0)
    assert not (out / "commits.bundle").exists()
