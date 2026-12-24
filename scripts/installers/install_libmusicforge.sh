#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
python_bin="${PYTHON:-python}"

if [[ -n "${LIBMUSICFORGE_SOURCE:-}" ]]; then
  echo "[!] Install a clean editable checkout at the declared revision explicitly." >&2
  exit 1
fi
if [[ -n "${TERMUX_VERSION:-}" || "${PREFIX:-}" == */com.termux/files/usr ]]; then
  "$python_bin" -c 'import numpy' || {
    echo "[!] Install Termux NumPy with pkg install python-numpy and enable system site packages." >&2
    exit 1
  }
  "$python_bin" -m pip install --disable-pip-version-check 'httpx>=0.27,<1'
fi
"$python_bin" "$PROJECT_ROOT/scripts/dependency_revisions.py" sync libmusicforge --project-root "$PROJECT_ROOT"
if [[ -z "${TERMUX_VERSION:-}" && "${PREFIX:-}" != */com.termux/files/usr ]]; then
  requirement="$("$python_bin" "$PROJECT_ROOT/scripts/dependency_revisions.py" installed-requirement libmusicforge --project-root "$PROJECT_ROOT")"
  "$python_bin" -m pip install --disable-pip-version-check "$requirement"
fi
"$python_bin" "$PROJECT_ROOT/scripts/dependency_revisions.py" check libmusicforge --project-root "$PROJECT_ROOT"
"$python_bin" -c 'from musicforge.analysis import MusicAnalyzer, MusicAnalyzerIf, MusicAnalysisState, PercussionActivity; print("[+] libMusicForge analyzer:", MusicAnalyzer.__module__)'
