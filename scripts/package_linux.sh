#!/usr/bin/env bash
# Package the same standalone executable used in the Linux ZIP.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ $(uname -sm) != 'Linux x86_64' ]]; then
  echo "Build the Linux packages on x86-64 Linux." >&2
  exit 1
fi

MYDROP_VERSION=$(uv version --short)
export MYDROP_VERSION
if [[ $(release/MyDrop --version) != "mydrop $MYDROP_VERSION" ]]; then
  echo "Rebuild release/MyDrop with npm run bundle for version $MYDROP_VERSION." >&2
  exit 1
fi
if [[ ${GITHUB_REF_TYPE:-} == tag && ${GITHUB_REF_NAME:-} != "v$MYDROP_VERSION" ]]; then
  echo "The release tag must match v$MYDROP_VERSION from pyproject.toml." >&2
  exit 1
fi

version=2.49.2
archive="nfpm_${version}_Linux_x86_64.tar.gz"
digest=494554fc9105c0bcea5c5e8e6cb9b4ac155ff5b22f27501c9e9e8d8803ca1c15
mkdir -p build/linux-tools
(
  cd build/linux-tools
  if ! echo "$digest  $archive" | sha256sum --check --status 2>/dev/null; then
    curl -fsSL --retry 3 -o "$archive" \
      "https://github.com/goreleaser/nfpm/releases/download/v$version/$archive"
    echo "$digest  $archive" | sha256sum --check
  fi
  tar -xzf "$archive" nfpm
)

for format in deb rpm; do
  build/linux-tools/nfpm package --config packaging/nfpm.yaml \
    --packager "$format" --target "release/mydrop.$format"
done

(cd release && sha256sum mydrop.deb mydrop.rpm > checksums.txt)
