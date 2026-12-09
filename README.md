# software-factory
A software factory built on GitHub: AI agents build from issues.

## What's here

- `.github/workflows/build-pr.yml`: the build run a project calls when a PR Order is labelled ready.
- `.github/workflows/checks.yml`: this repo's own PR checks (actionlint, tests, lint).
- `scripts/`: the logic the workflows call. A workflow's `run:` block holds only a few lines that call these; each script has tests in `tests/`.
- `agent/`: the Build PR Agent's unattended rules and the shape of its result.

## Checks

```
uv run pytest
uv run ruff check
uv run ruff format --check
```
