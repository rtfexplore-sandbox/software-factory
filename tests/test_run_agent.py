import json

import pytest
from run_agent import (
    build_command,
    extract_result,
    github_token_names,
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
    command = build_command(24, "PROMPT", "/tmp/sf", '{"type": "object"}')
    assert command[:3] == ["claude", "--print", "/build-pr 24"]
    assert command[command.index("--append-system-prompt") + 1] == "PROMPT"
    assert command[command.index("--add-dir") + 1] == "/tmp/sf"
    assert command[command.index("--permission-mode") + 1] == "dontAsk"
    assert command[command.index("--json-schema") + 1] == '{"type": "object"}'
    allowed = command[command.index("--allowedTools") + 1].split(",")
    assert "Bash(git commit *)" in allowed
    assert not any("push" in tool or tool.startswith("Web") for tool in allowed)
    denied = command[command.index("--disallowedTools") + 1].split(",")
    assert "Bash(git push *)" in denied
    assert "WebFetch" in denied


def test_extracts_a_valid_result():
    output = {"num_turns": 9, "structured_output": {"outcome": "ready_for_pr"}}
    assert extract_result(output) == {"outcome": "ready_for_pr"}


@pytest.mark.parametrize(
    "output",
    [
        {"num_turns": 3, "result": "Authentication error"},
        {"structured_output": {"outcome": "done"}},
        {"structured_output": "ready_for_pr"},
    ],
)
def test_no_valid_result(output):
    assert extract_result(output) is None


def test_the_schema_file_is_valid_json():
    from pathlib import Path

    schema = json.loads(Path("agent/result-schema.json").read_text())
    assert schema["properties"]["outcome"]["enum"] == [
        "ready_for_pr",
        "blocked",
        "failed",
    ]
