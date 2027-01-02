# SPDX-License-Identifier: MIT
"""Read-only OpenRoadCode runtime environment diagnostics."""

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

from dependency_revisions import check


def check_python() -> bool:
    """Validate the selected interpreter and UI dependencies."""
    if sys.prefix == sys.base_prefix:
        print("[!] Select an OpenRoadCode virtual environment.", file=sys.stderr)
        return False
    try:
        import tkinter

        import requests
        import tinycss2

        del requests, tinycss2
        version = tkinter.Tcl().eval("info patchlevel")
    except (ImportError, OSError, RuntimeError) as error:
        print(f"[!] Python UI dependency failure: {error}", file=sys.stderr)
        if is_termux():
            print(
                "Repair Tk: pkg update && pkg upgrade && pkg reinstall python python-tkinter tcl tk"
            )
        else:
            print("On Debian/Ubuntu, check python3-tk and the matching Tcl/Tk packages.")
        print("For missing Python packages, use the ORC installer with the selected venv.")
        return False
    print(f"[+] Tcl runtime: {version} Tk: {tkinter.TkVersion}")
    return True


def is_termux() -> bool:
    """Identify the Termux environment."""
    return bool(os.environ.get("TERMUX_VERSION") or "com.termux" in os.environ.get("PREFIX", ""))


def renderer_path() -> Path:
    """Resolve the platform-specific native renderer installation."""
    root = "/opt/openroadcode/navigation"
    if is_termux():
        root = os.environ.get("PREFIX", "/data/data/com.termux/files/usr") + root
    root = os.environ.get("OPENROADCODE_NAVIGATION_ROOT", os.environ.get("INSTALL_ROOT", root))
    return Path(os.environ.get("ORC_MAP_RENDERER_BINARY", root + "/bin/openroadcode-map-renderer"))


def source_hash() -> str:
    """Compute the same source fingerprint as the renderer build."""
    root = Path(__file__).resolve().parents[1] / "apps/map_renderer"
    paths = [root / "CMakeLists.txt", *(p for p in (root / "src").rglob("*") if p.is_file())]
    records = []
    for path in sorted(paths, key=lambda p: os.fsencode(p.relative_to(root))):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        records.append(f"{digest}  {path.relative_to(root).as_posix()}\n")
    return hashlib.sha256("".join(records).encode()).hexdigest()


def check_native() -> bool:
    """Report ICU and validate the optional native executable."""
    try:
        result = subprocess.run(
            ["pkg-config", "--modversion", "icu-uc"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        print(f"[+] Installed ICU: {result.stdout.strip()}")
    except (OSError, subprocess.SubprocessError):
        print("[!] ICU development metadata unavailable (optional for runtime).")
    renderer = renderer_path()
    if not renderer.is_file():
        print(f"[!] Optional native renderer not installed: {renderer}")
        return True
    try:
        result = subprocess.run(
            [str(renderer), "--source-hash"],
            env={**os.environ, "DISPLAY": ""},
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        actual = result.stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{64}", actual):
            print("[!] Renderer source hash unavailable.")
            return False
        print(f"[+] Native renderer loads; source hash: {actual}")
        if actual != source_hash():
            print("[!] Native renderer source differs from checkout; rebuild navigation stack.")
            return False
    except (OSError, subprocess.SubprocessError) as error:
        print(f"[!] Native renderer verification failed: {error}")
        if isinstance(error, subprocess.CalledProcessError):
            print(error.stderr)
        return False
    return True


def main() -> int:
    """Run startup-only or full environment diagnostics."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--startup", action="store_true")
    args = parser.parse_args()
    if not args.startup and not check(Path(__file__).resolve().parents[1]):
        return 1
    python_ok = check_python()
    native_ok = True if args.startup else check_native()
    return 0 if python_ok and native_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
