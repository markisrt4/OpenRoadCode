#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
if [[ -n "${LIBSDRFORGE_SOURCE:-}" ]]; then
  echo "[!] Install a clean editable checkout at the declared revision explicitly." >&2
  exit 1
fi
termux=false
if [[ -n "${TERMUX_VERSION:-}" || "${PREFIX:-}" == */com.termux/files/usr ]]; then
  termux=true
  python -c 'import numpy, scipy, zmq'
fi
python "$PROJECT_ROOT/scripts/dependency_revisions.py" sync libsdrforge --project-root "$PROJECT_ROOT"
if ! "$termux"; then
  requirement="$(python "$PROJECT_ROOT/scripts/dependency_revisions.py" installed-requirement libsdrforge --project-root "$PROJECT_ROOT")"
  python -m pip install "$requirement"
fi
python "$PROJECT_ROOT/scripts/dependency_revisions.py" check libsdrforge --project-root "$PROJECT_ROOT"
python -c 'import sdrforge, numpy, scipy, zmq; from sdrforge.live_transport_server import main; print("[+] SDRForge imports succeeded")'

# Both Linux and Termux installers use this entry point. Configure the
# independent SDRForge launchers before the next service startup.
if [[ -n "${ORC_RADIO_LOCALE:-}" || ! -f "${XDG_CONFIG_HOME:-$HOME/.config}/sdrforge/radio-region.conf" ]]; then
  bash "$PROJECT_ROOT/scripts/configure_sdrforge_region.sh" "${ORC_RADIO_LOCALE:-romeo}"
fi
