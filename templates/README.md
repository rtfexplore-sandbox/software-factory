# Templates

What a new project gets from the factory, beside what it calls from the factory at run time (the build workflow, its scripts and the `/sf:build-pr` skill in `plugin/`).

## `project/`: files copied in once, then owned by the project

Copy the whole folder into the root of the new repository. After that the project changes them as it needs to.

| File | What it is for |
|---|---|
| `.github/workflows/sf-build-pr.yml` | The go button: the ready label calls the factory's `build-pr.yml` |
| `.github/workflows/sf-issue-closed.yml` | When an issue closes: takes a PR Order's status label off, and starts the PR Orders that were waiting on it (the cascade) |
| `.github/workflows/sf-pause.yml` | The pause switch: an open "Pause the build" issue stops new builds; closing the last one restarts the build |
| `.github/workflows/sf-pr-checks.yml` | The PR checks: calls the factory's `pr-checks.yml`, which runs `scripts/test`, `scripts/lint`, a secret scan and a dependency review |
| `.github/sf-labels.yml` | The factory's labels, created by setup |
| `.github/ISSUE_TEMPLATE/` | The PR Order, Input Document change and "Pause the build" forms |
| `.github/pull_request_template.md` | The sections every PR fills in |
| `.github/dependabot.yml` | Weekly updates for GitHub Actions. Add the project's own package ecosystem |
| `.claude/settings.json` | Claude Code may not read `.env` files, merge PRs or push to `main`. Under `allow`, list the project's own tool commands the build agent may run, such as `"Bash(uv run *)"` or `"Bash(npm test *)"`; the factory itself allows only `scripts/*`, git and file tools |
| `CLAUDE.md` | The rules every coding agent follows, and the project's Commands |
| `.githooks/pre-commit`, `.gitleaks.toml` | Secret scan and `scripts/lint` before each commit |
| `.devcontainer/` | The Codespace: Claude Code, Gitleaks and the factory's plugin at the project's pinned version (`get-factory.sh`). Change the image for the project's language |
| `scripts/setup`, `scripts/test`, `scripts/lint` | Placeholders the project fills in. The pre-commit hook, the build skill and the PR checks call them, so their names stay the same in every project |
| `input-docs/` | Blank Input Documents to fill in before the first PR Order |
| `SECURITY.md` | How to report a security problem privately |

`install/sf-install` copies them in as a setup PR, adding only the files a repository doesn't have yet. See `install/README.md`.

The workflow files here call the factory at `@main`. That is only a placeholder: `sf-install` replaces each one with the full commit id of the release it is run from, with the version name in a comment, so a project never follows `main`. `.devcontainer/get-factory.sh` reads that same commit id, and Dependabot (the `software-factory` group in `dependabot.yml`) opens the PR that moves a project to a newer release.

## `rulesets/`: settings applied once, by setup

Each file is a GitHub ruleset, in the format that Settings → Rules → Rulesets → "Import a ruleset" and the rulesets API take.

- `sf-protect-main.json`: changes reach `main` only through a squash-merged PR with one approval and the required checks green (`sf / tests`, `sf / lint`, `sf / secret-scan` and `sf / dependency-review`, from the factory's `pr-checks.yml`). The repository's admins bypass it for pull requests only, so someone working alone can merge their own PR.
- `sf-agent-branches.json`: every branch except `cc/…`, `claude/…` and `dependabot/…` is locked, so the factory's App can write only to `cc/` branches. The repository's admins bypass it, so the human can still merge. (The admin role's id is 5. It comes from community sources, not GitHub's docs, and GitHub accepted it on mymem's install on 11 December 2026.)

Still by hand on purpose: adding the secrets, and writing the project's own Input Documents.
