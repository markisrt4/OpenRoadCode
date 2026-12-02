# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""Present failed-stage diagnostics and a final summary using Forge CI tools."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def concise_report(raw: str, status: int) -> str:
    """Keep failed-stage excerpts and the final outcome; omit successful chatter."""
    from forge_ci.run_report import failed_diagnostics, sanitize

    lines = sanitize(raw).splitlines()
    summary_start = None
    for index in range(len(lines) - 1, -1, -1):
        if lines[index] == "Forge CI Validation Summary":
            summary_start = index
            break
    if summary_start is None:
        summary = [f"Quality check exit code: {status}"]
    else:
        summary = lines[summary_start:]
    for index, line in enumerate(summary):
        if line.startswith("Exit code:"):
            summary = summary[:index + 1]
            break
    errors: list[str] = []
    command: str | None = None
    body: list[str] = []
    stage_end = re.compile(r"^Stage completed: exit (-?\d+)\b")
    for line in lines[:summary_start]:
        if line.startswith("+ ") and command is None:
            command, body = line[2:], []
            continue
        finished = stage_end.match(line)
        if command is not None and finished is not None:
            if int(finished[1]) != 0:
                errors.extend(
                    ["", f"Failed stage: {command[:200]}", *failed_diagnostics("\n".join(body))]
                )
            command, body = None, []
        elif command is not None:
            body.append(line)
    if status and command is not None:
        errors.extend(
            ["", f"Interrupted stage: {command[:200]}", *failed_diagnostics("\n".join(body))]
        )
    elif status and not errors:
        errors.extend(
            ["", "Error details:", *failed_diagnostics("\n".join(lines[:summary_start]))]
        )
    logs = list(dict.fromkeys(line for line in lines if line.startswith("Diagnostic log: ")))
    return "\n".join([*summary, *errors, "", *logs]).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--status", type=int, required=True)
    parser.add_argument("--copy", action="store_true")
    args = parser.parse_args(argv)
    report = concise_report(args.log.read_text(encoding="utf-8", errors="replace"), args.status)
    if args.copy:
        from forge_ci.clipboard import copy

        if copy(report.encode()):
            print("Copied validation summary and error excerpts to clipboard.")
        else:
            print("Clipboard unavailable or disabled. Concise report:", file=sys.stderr)
            print(report, end="")
    else:
        print(report, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
