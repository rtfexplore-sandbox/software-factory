#!/usr/bin/env bash
# Fetches the Software Factory's Claude Code plugin (/sf:build-pr) at the
# version this project pins: the commit id in .github/workflows/sf-build-pr.yml.
# So the Codespace builds with the same factory as the unattended build, and
# moves to a newer one only when a factory upgrade PR is merged.
# Run once when the Codespace is created (see devcontainer.json). After merging
# a factory upgrade PR, run it again (or rebuild the Codespace):
#   bash .devcontainer/get-factory.sh
set -euo pipefail

dest="${1:-/home/vscode/software-factory}"
factory="https://github.com/rtfexplore-sandbox/software-factory.git"
call="$(grep --max-count=1 --only-matching \
  'rtfexplore-sandbox/software-factory/\.github/workflows/build-pr\.yml@[0-9a-f]\{40\}' \
  .github/workflows/sf-build-pr.yml || true)"
if [ -z "$call" ]; then
  echo "Stopped: .github/workflows/sf-build-pr.yml doesn't call the factory at a full commit id, so there is no pinned version to fetch. See install/README.md in software-factory, \"Moving to a new factory version\"." >&2
  exit 1
fi
commit="${call##*@}"

git init --quiet "$dest"
git -C "$dest" fetch --quiet --depth 1 "$factory" "$commit"
git -C "$dest" checkout --quiet --detach FETCH_HEAD
echo "Software Factory plugin: commit ${commit:0:7}, in $dest"
