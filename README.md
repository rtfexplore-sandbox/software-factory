# software-factory
A software factory built on GitHub: AI agents build from issues.

## What's here

- `.github/workflows/build-pr.yml`: the build run a project calls when a PR Order is labelled ready. Three jobs: prepare (check the build's branch, `scripts/prepare_build.py`), agent (the Build PR Agent, `scripts/run_agent.py`) and finish (push, PR, findings issue, label and comment as the App, `scripts/finish_build.py`, with the rules in `scripts/build_result.py`).
- `.github/workflows/clear-status.yml`: called by a project when a PR Order closes; takes its status label off as the App (`scripts/clear_status.py`), because a closed PR Order carries none.
- `.github/workflows/start-next.yml`: the cascade. Called by a project when an issue closes as done; starts the waiting PR Orders that depended on it (`scripts/start_next.py`).
- `.github/workflows/pause.yml`: the pause switch and the restart. Called by a project when a "Pause the build" issue opens or closes (`scripts/pause.py`). While one is open, no build starts; closing the last one starts every PR Order that is due.
- `.github/workflows/pr-checks.yml`: the PR checks every project calls: its own `scripts/test` and `scripts/lint`, a secret scan and a dependency review.
- `.github/workflows/checks.yml`: this repo's own PR checks (actionlint, tests, lint).
- `scripts/`: the logic the workflows call. A workflow's `run:` block holds only a few lines that call these; each script has tests in `tests/`.
- `agent/`: the Build PR Agent's unattended rules and the shape of its result.
- `formats/`: the factory format, the exact shape of the Planning Documents a project writes. `formats/brd.md` is the reference for the Business Requirements Document (BRD). The scripts that read a BRD and the instructions for the agents that write one follow this page. `formats/brd-example.md` is its complete small example as a file of its own, for tests to read; a test keeps the two the same. This copy is the master: the Claude Doc "SF format reference: the BRD" is changed only together with it.
- `templates/`: what a new project starts with: files copied in once (`templates/project/`) and the rulesets setup applies (`templates/rulesets/`). See `templates/README.md`.
- `install/`: how to set up a new repository for the factory (`install/README.md`), the install script `sf-install` and the read-only check `sf-check`. Both need only bash and `gh`; their tests use a stand-in `gh` (`tests/fake_gh.py`).
- `release/`: how a factory version is released (`release/README.md`) and the ruleset that guards the version tags (`release/sf-protect-tags.json`). Projects call the factory at a release's exact commit, never at `main`.
- `plugin/`: the factory as a Claude Code plugin named `sf`. Its skill `/sf:build-pr` builds one PR Order test-first. The unattended run loads it with `--plugin-dir`; a project's Codespace loads it too, so both paths use the same copy.

## Checks

```
uv run pytest
uv run ruff check
uv run ruff format --check
```
