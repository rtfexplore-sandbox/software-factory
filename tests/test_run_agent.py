import pytest
from run_agent import (
    build_command,
    claude_error,
    clean_token,
    extract_result,
    github_token_names,
    project_tools,
    refused,
    run_meta,
    token_problem,
    unattended_prompt,
)


def test_finds_github_tokens_by_name():
    env = {"PATH": "/bin", "GH_TOKEN": "x", "GITHUB_TOKEN": "y", "HOME": "/h"}
    assert github_token_names(env) == ["GH_TOKEN", "GITHUB_TOKEN"]


def test_no_github_tokens():
    env = {"PATH": "/bin", "CLAUDE_CODE_OAUTH_TOKEN": "z", "GITHUB_ACTIONS": "true"}
    assert github_token_names(env) == []


def test_prompt_names_the_pr_order_file(tmp_path):
    template = tmp_path / "unattended.md"
    template.write_text("The PR Order is in {pr_order_path}.\n")
    text = unattended_prompt(template, "/tmp/sf/pr-order.json")
    assert text == "The PR Order is in /tmp/sf/pr-order.json.\n"


def test_command_runs_the_skill_without_push_or_web():
    command = build_command(24, "PROMPT", "/tmp/sf", '{"type": "object"}', "/f/plugin")
    assert command[:5] == [
        "claude",
        "--print",
        "/sf:build-pr 24",
        "--plugin-dir",
        "/f/plugin",
    ]
    assert command[command.index("--append-system-prompt") + 1] == "PROMPT"
    assert command[command.index("--add-dir") + 1] == "/tmp/sf"
    assert command[command.index("--permission-mode") + 1] == "dontAsk"
    assert command[command.index("--json-schema") + 1] == '{"type": "object"}'
    allowed = command[command.index("--allowedTools") + 1].split(",")
    assert "Bash(git commit *)" in allowed
    assert "Bash(scripts/*)" in allowed
    # Language-specific commands come from the project, never the factory.
    language_tools = ("Bash(uv", "Bash(python", "Bash(npm")
    assert not any(tool.startswith(language_tools) for tool in allowed)
    assert not any("push" in tool or tool.startswith("Web") for tool in allowed)
    denied = command[command.index("--disallowedTools") + 1].split(",")
    assert "Bash(git push *)" in denied
    assert "WebFetch" in denied


def test_extracts_the_result_unchecked():
    # finish_build.py judges it, so even an unknown outcome is passed on.
    output = {"num_turns": 9, "structured_output": {"outcome": "done"}}
    assert extract_result(output) == {"outcome": "done"}


@pytest.mark.parametrize(
    "output",
    [
        {"num_turns": 3, "result": "Authentication error"},
        {"structured_output": "ready_for_pr"},
    ],
)
def test_no_result(output):
    assert extract_result(output) is None


def test_meta_records_the_limits_hit():
    output = {"subtype": "error_max_turns", "is_error": True, "num_turns": 150}
    meta = run_meta(output, 1, False)
    assert meta["subtype"] == "error_max_turns"
    assert (meta["exit_code"], meta["timed_out"], meta["num_turns"]) == (1, False, 150)
    assert run_meta({}, None, True)["timed_out"] is True


def test_a_clean_claude_token_is_kept():
    env = {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-abc", "PATH": "/bin"}
    assert clean_token(env) == (env, False)


@pytest.mark.parametrize(
    "pasted",
    [
        " sk-ant-oat01-abc",
        "sk-ant-oat01-abc\n",
        # A terminal wraps the long token, and the copy keeps the line break.
        "sk-ant-oat01-a\nbc",
        "\tsk-ant-oat01-ab c \r\n",
    ],
)
def test_spaces_and_line_breaks_are_taken_out_of_the_token(pasted):
    env, cleaned = clean_token({"CLAUDE_CODE_OAUTH_TOKEN": pasted, "PATH": "/bin"})
    assert env == {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-abc", "PATH": "/bin"}
    assert cleaned is True


@pytest.mark.parametrize(
    "env", [{}, {"CLAUDE_CODE_OAUTH_TOKEN": ""}, {"CLAUDE_CODE_OAUTH_TOKEN": " \n"}]
)
def test_a_missing_claude_token_is_named(env):
    assert "CLAUDE_CODE_OAUTH_TOKEN" in token_problem(env)


def test_a_token_with_stray_spaces_is_no_problem():
    assert token_problem({"CLAUDE_CODE_OAUTH_TOKEN": " abc\n"}) is None


def test_claude_error_keeps_claudes_own_message():
    output = {"is_error": True, "result": "Invalid API key · Please run /login"}
    assert claude_error(output) == "Invalid API key · Please run /login"


def test_claude_error_is_short_and_only_for_errors():
    assert len(claude_error({"is_error": True, "result": "x" * 2000})) <= 300
    assert claude_error({"is_error": False, "result": "fine"}) is None
    assert claude_error({}) is None


def test_meta_carries_the_error():
    meta = run_meta({"is_error": True, "result": "Not logged in"}, 1, False)
    assert meta["error"] == "Not logged in"


def test_the_projects_own_allowed_commands_are_passed_on(tmp_path):
    # The project lists its language's commands in .claude/settings.json.
    # They go on the command line too, so the unattended run doesn't depend
    # on Claude Code picking the file up by itself.
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(
        '{"permissions": {"allow": ["Bash(uv run *)", "Bash(uv sync *)", 7],'
        ' "deny": ["Read(./.env)"]}}'
    )
    assert project_tools(tmp_path) == ["Bash(uv run *)", "Bash(uv sync *)"]


@pytest.mark.parametrize(
    "text", [None, "not json", "[]", '{"permissions": []}', '{"permissions": {}}']
)
def test_no_usable_project_settings_add_nothing(tmp_path, text):
    if text is not None:
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "settings.json").write_text(text)
    assert project_tools(tmp_path) == []


def test_project_tools_join_the_allowed_list_and_the_deny_list_stays():
    command = build_command(
        24, "P", "/tmp/sf", "{}", "/f/plugin", ["Bash(uv run *)", "Bash(gh *)"]
    )
    allowed = command[command.index("--allowedTools") + 1].split(",")
    assert allowed[-2:] == ["Bash(uv run *)", "Bash(gh *)"]
    # Claude Code applies the deny list over the allow list.
    denied = command[command.index("--disallowedTools") + 1].split(",")
    assert "Bash(gh *)" in denied


def test_refused_commands_are_recorded_briefly():
    output = {
        "permission_denials": [
            {"tool_name": "Bash", "tool_input": {"command": "uv run x " + "y" * 200}},
            {"tool_name": "WebFetch", "tool_input": {"url": "https://a.example"}},
            "junk",
        ]
    }
    found = refused(output)
    assert found[0].startswith("Bash: uv run x ")
    assert len(found[0]) <= 130
    assert found[1] == "WebFetch"
    assert len(found) == 2
    assert run_meta(output, 0, False)["refused"] == found
    assert refused({}) == []
