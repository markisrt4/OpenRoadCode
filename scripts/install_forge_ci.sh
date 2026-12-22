#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
pin=$(python -I - <<'PYTHON'
import re, tomllib
with open("ci/forge.lock", "rb") as stream:
    pin = tomllib.load(stream)
for key, pattern in (("version", r"\d+\.\d+\.\d+"),
                     ("repository", r"[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*"),
                     ("manifest", "[0-9a-f]{64}")):
    if not re.fullmatch(pattern, pin[key]):
        raise SystemExit("Invalid ci/forge.lock " + key)
print(pin["version"], pin["repository"], pin["manifest"])
PYTHON
)
read -r version FORGE_CI_DIST_REPOSITORY FORGE_CI_MANIFEST_SHA256 <<< "$pin"
export FORGE_CI_DIST_REPOSITORY FORGE_CI_MANIFEST_SHA256
base="https://github.com/$FORGE_CI_DIST_REPOSITORY/releases/download/v$version"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
for file in bootstrap_quality.sh SHA256SUMS; do
    curl -q -fsSL --proto '=https' --proto-redir '=https' "$base/$file" -o "$work/$file"
done
(
    cd "$work"
    echo "$FORGE_CI_MANIFEST_SHA256  SHA256SUMS" | sha256sum -c -
    grep -E '^[0-9a-f]{64}  bootstrap_quality[.]sh$' SHA256SUMS | sha256sum -c -
)
bash "$work/bootstrap_quality.sh" "$version" "$PWD"
