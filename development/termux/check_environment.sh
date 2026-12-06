#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Compatibility entry point for the original Termux diagnostic.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
python_bin="${1:-python}"
case "${2:---full}" in
    --startup) exec "$python_bin" "$root/scripts/check_environment.py" --startup ;;
    --full) exec "$python_bin" "$root/scripts/check_environment.py" ;;
    *) echo "Unknown diagnostic mode: $2" >&2; exit 2 ;;
esac
