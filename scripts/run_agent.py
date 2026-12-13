"""Run the Build PR Agent: the factory's /sf:build-pr skill, headless.

Refuses to start if a GitHub token is in its environment. Runs Claude Code
with the factory's plugin (plugin/, next to AGENT_DIR), the unattended rules
(agent/unattended.md) and the result schema (agent/result-schema.json).
Writes the structured result to sf-result.json and the facts of the run
(exit code, turns, minutes, limits hit) to agent-meta.json, in the work
folder. finish_build.py judges both. Exits 1 if
there is no structured result.

Usage: python3 run_agent.py ISSUE_NUMBER WORK_DIR AGENT_DIR
  WORK_DIR   holds pr-order.json; the agent's output is written here
  AGENT_DIR  the factory's agent/ folder
Run it in the project's checkout, with CLAUDE_CODE_OAUTH_TOKEN set.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

GITHUB_TOKEN_NAMES = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN")

# dontAsk mode refuses anything not on this list instead of asking.
# Nothing here depends on the project's language: the agent runs the
# project's standard scripts (scripts/setup, scripts/test, scripts/lint).
# A project adds its own tool commands, such as "Bash(uv run *)" or
# "Bash(npm test *)", to permissions.allow in its .claude/settings.json.
# project_tools() reads them and they are passed on the command line with
# these, so the unattended run never depends on Claude Code picking the file
# up by itself. The deny list below still wins over both.
ALLOWED_TOOLS = [
    "Read",
    "Edit",
    "Write",
    "Glob",
    "Grep",
    "TodoWrite",
    "Bash(scripts/*)",
    "Bash(./scripts/*)",
    "Bash(git status *)",
    "Bash(git diff *)",
    "Bash(git log *)",
    "Bash(git show *)",
    "Bash(git add *)",
    "Bash(git commit *)",
    "Bash(git switch *)",
    "Bash(git branch *)",
    "Bash(git rev-parse *)",
    "Bash(git restore *)",
    "Bash(ls *)",
    "Bash(cat *)",
    "Bash(head *)",
    "Bash(tail *)",
    "Bash(grep *)",
    "Bash(find *)",
    "Bash(wc *)",
    "Bash(mkdir *)",
]
DISALLOWED_TOOLS = [
    "Bash(git push *)",
    "Bash(gh *)",
    "Bash(curl *)",
    "Bash(wget *)",
    "WebFetch",
    "WebSearch",
]
MAX_TURNS = 150
# Below the job's 45-minute cap, so a slow run ends with a clear limit_reached.
TIME_LIMIT_MINUTES = 40


def project_tools(project: Path) -> list[str]:
    """The project's own allowed commands, from its .claude/settings.json."""
    try:
        settings = json.loads((project / ".claude" / "settings.json").read_text())
        allow = settings["permissions"]["allow"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    if not isinstance(allow, list):
        return []
    return [tool for tool in allow if isinstance(tool, str)]


def refused(output: dict) -> list[str]:
    """What Claude Code refused during the run, one short line each."""
    found = []
    for denial in output.get("permission_denials") or []:
        if not isinstance(denial, dict):
            continue
        line = str(denial.get("tool_name") or "unknown tool")
        tool_input = denial.get("tool_input")
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        if command:
            line += ": " + str(command)
        found.append(line[:130])
    return found


def github_token_names(env: dict) -> list[str]:
    return [name for name in GITHUB_TOKEN_NAMES if name in env]


def clean_token(env: dict) -> tuple[dict, bool]:
    """The environment with spaces and line breaks taken out of the Claude
    token, and whether any were. A token never holds whitespace; a pasted one
    often does, such as a line break where a terminal wrapped it."""
    token = env.get("CLAUDE_CODE_OAUTH_TOKEN", "")
    cleaned = "".join(token.split())
    if cleaned == token:
        return env, False
    return env | {"CLAUDE_CODE_OAUTH_TOKEN": cleaned}, True


def token_problem(env: dict) -> str | None:
    """Why the Claude token can't work, or None. Never includes the token."""
    if not "".join(env.get("CLAUDE_CODE_OAUTH_TOKEN", "").split()):
        return (
            "The CLAUDE_CODE_OAUTH_TOKEN secret is missing or empty. Add it"
            " under the repository's Settings > Secrets and variables > Actions."
        )
    return None


def claude_error(output: dict) -> str | None:
    """Claude Code's own error message, shortened, when it stopped on an error."""
    if not output.get("is_error"):
        return None
    message = str(output.get("result") or "").strip()
    return message[:300] or None


def unattended_prompt(template: Path, pr_order_path: str) -> str:
    return template.read_text().replace("{pr_order_path}", pr_order_path)


def build_command(
    issue_number: int,
    prompt: str,
    work_dir: str,
    schema: str,
    plugin_dir: str,
    extra_tools: list[str] = (),
) -> list[str]:
    return [
        "claude",
        "--print",
        f"/sf:build-pr {issue_number}",
        "--plugin-dir",
        plugin_dir,
        "--append-system-prompt",
        prompt,
        "--add-dir",
        work_dir,
        "--permission-mode",
        "dontAsk",
        "--allowedTools",
        ",".join(ALLOWED_TOOLS + list(extra_tools)),
        "--disallowedTools",
        ",".join(DISALLOWED_TOOLS),
        "--max-turns",
        str(MAX_TURNS),
        "--output-format",
        "json",
        "--json-schema",
        schema,
    ]


def extract_result(output: dict) -> dict | None:
    """The agent's structured result, unchecked: finish_build.py checks it."""
    result = output.get("structured_output")
    return result if isinstance(result, dict) else None


def run_meta(output: dict, exit_code: int | None, timed_out: bool) -> dict:
    return {
        "exit_code": exit_code,
        "timed_out": timed_out,
        "time_limit_minutes": TIME_LIMIT_MINUTES,
        "max_turns": MAX_TURNS,
        "subtype": output.get("subtype"),
        "is_error": output.get("is_error"),
        "num_turns": output.get("num_turns"),
        "duration_ms": output.get("duration_ms"),
        "error": claude_error(output),
        "refused": refused(output),
    }


def summarize(lines: list[str]) -> None:
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    for line in lines:
        print(line)
        if summary:
            with open(summary, "a") as f:
                f.write(line + "\n")


def main() -> int:
    issue_number, work_dir, agent_dir = sys.argv[1:4]
    work, agent = Path(work_dir), Path(agent_dir)

    found = github_token_names(os.environ)
    if found:
        print(f"A GitHub token ({', '.join(found)}) is in the agent's environment.")
        return 1
    summarize(["No GitHub token in the agent step's environment."])

    problem = token_problem(os.environ)
    if problem:
        summarize([problem])
        meta = run_meta({}, None, False) | {"error": problem}
        (work / "agent-meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        return 1
    env, cleaned = clean_token(dict(os.environ))
    if cleaned:
        summarize(
            [
                "Took spaces or line breaks out of the CLAUDE_CODE_OAUTH_TOKEN"
                " secret before using it (they come from copying it)."
            ]
        )

    # The agent runs in the project's folder (the job's working directory).
    extra = project_tools(Path.cwd())
    summarize(
        [
            "Project's own allowed commands: "
            + (", ".join(extra) if extra else "none (.claude/settings.json)")
        ]
    )
    command = build_command(
        int(issue_number),
        unattended_prompt(agent / "unattended.md", str(work / "pr-order.json")),
        str(work),
        (agent / "result-schema.json").read_text(),
        str(agent.parent / "plugin"),
        extra,
    )
    timed_out = False
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=TIME_LIMIT_MINUTES * 60,
            env=env,
        )
        stdout, exit_code = completed.stdout, completed.returncode
    except subprocess.TimeoutExpired as expired:
        stdout, exit_code, timed_out = expired.stdout or "", None, True
        if isinstance(stdout, bytes):
            stdout = stdout.decode(errors="replace")
    # The full output stays on the runner; the log shows only a summary.
    (work / "agent-output.json").write_text(stdout)
    try:
        output = json.loads(stdout)
    except ValueError:
        output = {}
    if not isinstance(output, dict):
        output = {}

    meta = run_meta(output, exit_code, timed_out)
    (work / "agent-meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    result = extract_result(output)
    summarize(
        [
            f"Claude Code exit code: {exit_code}"
            + (f" (stopped after {TIME_LIMIT_MINUTES} minutes)" if timed_out else ""),
            f"Turns: {output.get('num_turns', 'unknown')}",
            f"Minutes: {(output.get('duration_ms') or 0) // 60000}",
            f"Outcome: {result.get('outcome') if result else 'none'}",
        ]
        + ([f"Claude Code said: {meta['error']}"] if meta["error"] else [])
        + [f"Refused: {line}" for line in meta["refused"]]
    )
    if result is None:
        print("The agent ended without a structured result.")
        return 1
    (work / "sf-result.json").write_text(json.dumps(result, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
