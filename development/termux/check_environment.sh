#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Read-only runtime checks. Never install packages or rebuild automatically.
set -euo pipefail

python_bin="${1:-python}"
mode="${2:---full}"
failed=0
if [[ -z "${PREFIX:-}" || "$PREFIX" != *com.termux* ]]; then
    echo "[!] This check requires Termux." >&2
    exit 2
fi

if output="$("$python_bin" -c 'import tkinter as tk; print("Tcl runtime:", tk.Tcl().eval("info patchlevel"), "Tk:", tk.TkVersion)' 2>&1)"; then
    echo "[+] $output"
else
    printf '[!] Python Tcl/Tk runtime failed:\n%s\n' "$output" >&2
    echo "    Repair: pkg update && pkg upgrade && pkg reinstall python python-tkinter tcl tk" >&2
    failed=1
fi

if [[ "$mode" == "--full" ]]; then
    if command -v pkg-config >/dev/null && icu="$(pkg-config --modversion icu-uc 2>/dev/null)"; then
        echo "[+] Installed ICU: $icu"
    else
        echo "[!] ICU development metadata unavailable (pkg install libicu pkg-config)." >&2
    fi
    renderer="${ORC_MAP_RENDERER_BINARY:-${OPENROADCODE_NAVIGATION_ROOT:-${INSTALL_ROOT:-$PREFIX/opt/openroadcode/navigation}}/bin/openroadcode-map-renderer}"
    if [[ -x "$renderer" ]]; then
        if hash="$(DISPLAY= timeout 5 "$renderer" --source-hash 2>&1)" && [[ "$hash" =~ ^[0-9a-f]{64}$ ]]; then
            echo "[+] Native renderer loads; source hash: $hash"
        else
            printf '[!] Native renderer failed or does not support source-hash:\n%s\n' "$hash" >&2
            echo "    Run development/termux/build_navigation_stack.sh to refresh native dependencies." >&2
            failed=1
        fi
    else
        echo "[!] Optional native renderer not installed: $renderer" >&2
    fi
fi
exit "$failed"
