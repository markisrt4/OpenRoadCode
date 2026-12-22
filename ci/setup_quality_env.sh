#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
bash scripts/install_forge_ci.sh
exec ci/forge consumer-setup "$@"
