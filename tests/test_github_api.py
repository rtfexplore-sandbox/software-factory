import github_api


def test_set_status_leaves_exactly_one_status_label(monkeypatch):
    calls = []

    def fake_gh_api(method, path, payload=None):
        calls.append((method, path, payload))
        if method == "GET":
            return [
                {"name": "sf:type:pr-order"},
                {"name": "sf:pr-order:status:ready"},
            ]
        return {}

    monkeypatch.setattr(github_api, "gh_api", fake_gh_api)
    github_api.set_status("o/r", 24, "sf:pr-order:status:building")

    assert calls[1:] == [
        ("DELETE", "repos/o/r/issues/24/labels/sf%3Apr-order%3Astatus%3Aready", None),
        (
            "POST",
            "repos/o/r/issues/24/labels",
            {"labels": ["sf:pr-order:status:building"]},
        ),
    ]


def test_clear_status_removes_every_status_label_and_nothing_else(monkeypatch):
    calls = []

    def fake_gh_api(method, path, payload=None):
        calls.append((method, path, payload))
        if method == "GET":
            return [
                {"name": "sf:type:pr-order"},
                {"name": "sf:pr-order:status:pr-open"},
                {"name": "sf:pr-order:status:failed"},
            ]
        return {}

    monkeypatch.setattr(github_api, "gh_api", fake_gh_api)
    removed = github_api.clear_status("o/r", 31)

    assert removed == ["sf:pr-order:status:pr-open", "sf:pr-order:status:failed"]
    assert calls[1:] == [
        ("DELETE", "repos/o/r/issues/31/labels/sf%3Apr-order%3Astatus%3Apr-open", None),
        ("DELETE", "repos/o/r/issues/31/labels/sf%3Apr-order%3Astatus%3Afailed", None),
    ]


def test_clear_status_does_nothing_without_a_status_label(monkeypatch):
    calls = []

    def fake_gh_api(method, path, payload=None):
        calls.append((method, path, payload))
        return [{"name": "sf:type:pr-order"}] if method == "GET" else {}

    monkeypatch.setattr(github_api, "gh_api", fake_gh_api)

    assert github_api.clear_status("o/r", 31) == []
    assert [method for method, _, _ in calls] == ["GET"]
