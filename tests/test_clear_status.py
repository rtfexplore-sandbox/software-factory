import clear_status


def test_a_closed_pr_order_is_cleared(monkeypatch, capsys):
    cleared = []
    monkeypatch.setattr(
        clear_status, "clear_status", lambda repo, n: cleared.append(n) or ["x"]
    )
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")

    assert clear_status.main(["31"]) == 0
    assert cleared == [31]
    assert "Removed x from #31" in capsys.readouterr().out


def test_nothing_to_remove_is_said_plainly(monkeypatch, capsys):
    monkeypatch.setattr(clear_status, "clear_status", lambda repo, n: [])
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")

    assert clear_status.main(["31"]) == 0
    assert "#31 had no status label" in capsys.readouterr().out
