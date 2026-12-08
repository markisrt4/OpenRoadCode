#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
set -euo pipefail
: "${XDG_RUNTIME_DIR:?No desktop user runtime directory}"
[[ -n ${DISPLAY:-} || -n ${WAYLAND_DISPLAY:-} ]] || { echo 'Launch from a desktop session.' >&2; exit 1; }
variables=(XDG_RUNTIME_DIR)
for variable in DISPLAY WAYLAND_DISPLAY XAUTHORITY; do
    if [[ -n ${!variable:-} ]]; then
        variables+=("$variable")
    else
        systemctl --user unset-environment "$variable"
    fi
done
systemctl --user import-environment "${variables[@]}"
exec systemctl --user --no-block start openroadcode-session.target
