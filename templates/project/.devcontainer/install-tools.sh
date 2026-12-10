#!/usr/bin/env bash
# Installs Gitleaks at a fixed version, checking the download against its
# published SHA-256 checksum before installing it. The build workflow runs this
# too. Add the project's own tools here, checked the same way.
# Run once when the Codespace is created (see devcontainer.json).
set -euo pipefail

# Same version and checksum as the factory's secret scan.
GITLEAKS_VERSION="8.30.1"
GITLEAKS_SHA256="551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"

INSTALL_DIR="${INSTALL_DIR:-/usr/local/bin}"
SUDO=""
if [ ! -w "$INSTALL_DIR" ]; then
  SUDO="sudo"
fi

work="$(mktemp --directory)"
trap 'rm --recursive --force "$work"' EXIT
cd "$work"

gitleaks_tarball="gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"
curl --silent --show-error --fail --location --output "$gitleaks_tarball" \
  "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/${gitleaks_tarball}"
echo "${GITLEAKS_SHA256}  ${gitleaks_tarball}" | sha256sum --check
tar --extract --gzip --file "$gitleaks_tarball" gitleaks
$SUDO install --mode=0755 gitleaks "$INSTALL_DIR"
echo "install-tools: gitleaks ${GITLEAKS_VERSION} installed"
