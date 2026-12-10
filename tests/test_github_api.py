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
