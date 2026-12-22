#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
unset PYTHONPATH PYTHONHOME
export PYTHONNOUSERSITE=1
if [ ! -x .venv-quality/bin/python ]; then
    echo "Run bash ci/setup_quality_env.sh first." >&2
    exit 1
fi
if [ "${ORC_QUALITY_CAPTURE:-0}" != 1 ]; then
    if [ -n "${TERMUX_VERSION:-}" ] || [[ "${PREFIX:-}" == */com.termux/files/usr ]]; then
        log="$(mktemp "${TMPDIR:?TMPDIR must be set}/orc-quality.XXXXXX")"
    else
        log="$(mktemp "${TMPDIR:-/tmp}/orc-quality.XXXXXX")"
    fi
    trap 'rm -f "$log"' EXIT
    status=0
    ORC_QUALITY_CAPTURE=1 FORGE_CLIPBOARD_DISABLED=1 bash "$0" "$@" 2>&1 | tee "$log" || status=$?
    if (( status != 0 )); then
        .venv-quality/bin/python ci/quality_report.py "$log" --status "$status" --copy || true
    fi
    exit "$status"
fi
source .venv-quality/bin/activate
revision="$(git rev-parse --short HEAD 2>/dev/null || printf unknown)"
printf '[*] Revision: %s\n[*] Python: %s\n' "$revision" "$PWD/.venv-quality/bin/python"
mode="${1:---all}"
if [ "$#" -gt 0 ]; then shift; fi
case "$mode" in
    --lint) ci/forge check -- "$@" ;;
    --format) python ci/dev_check_changes.py --format-only "$@" ;;
    --types) python ci/check_ui_types.py ;;
    --docstrings) python -I -m forge_ci.interface_docs --root . ;;
    --test) python ci/run_tests.py unit "$@" ;;
    --all) python ci/dev_check_changes.py --checks-only "$@" ;;
    --fix|--publish) python ci/dev_check_changes.py --checks-only "$mode" "$@" ;;
    --docs)
        python ci/docs_inventory.py --check
        python -I -m forge_ci_engine.check_markdown_links --root .
        python ci/check_mermaid_legends.py
        python -I -m forge_ci.interface_docs --root .
        if [ -n "${TERMUX_VERSION:-}" ] || [[ "${PREFIX:-}" == */com.termux/files/usr ]]; then
            echo "Pinned Doxygen generation requires Linux x86-64 CI."
            exit 1
        fi
        python -I - <<'PYTHON'
from importlib.resources import files
import subprocess
installer = files("forge_ci_engine").joinpath("install_quality_doxygen.sh")
subprocess.run(["bash", str(installer), "."], check=True)
PYTHON
        mkdir -p build
        rm -f build/doxygen-warnings.log
        status=0
        .venv-quality/bin/doxygen Doxyfile || status=$?
        if [[ -s build/doxygen-warnings.log ]]; then
            cat build/doxygen-warnings.log >&2
            exit 1
        fi
        exit "$status"
        ;;
    --full) python ci/dev_check_changes.py "$@" ;;
    *) echo "Usage: $0 [--all|--lint|--format|--types|--docstrings|--docs|--test|--full] [--fix] [--publish] [--message TEXT]" >&2; exit 2 ;;
esac
