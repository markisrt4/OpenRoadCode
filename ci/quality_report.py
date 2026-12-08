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
    import shlex

    from forge_ci.aggregate import stage_name, validation_summary
    from forge_ci.run_report import failed_diagnostics, sanitize

    lines = sanitize(raw).splitlines()
    results: dict[str, tuple[str, str, float, int | None]] = {}

    def record(name: str, outcome: str, elapsed: float, code: int | None) -> None:
        previous = results.get(name)
        if previous is not None:
            elapsed += previous[2]
            if previous[1] == "FAIL":
                outcome, code = previous[1], previous[3]
            elif outcome == "SKIP" and previous[1] == "PASS":
                outcome, code = previous[1], previous[3]
        results[name] = (name, outcome, elapsed, code)

    def label(command: str) -> str:
        try:
            return stage_name(shlex.split(command))
        except ValueError:
            return command[:200]

    errors: list[str] = []
    command: str | None = None
    body: list[str] = []
    current_log: str | None = None
    logs: dict[str, None] = {}
    stage_end = re.compile(r"^Stage completed: exit (-?\d+) \(([\d.]+)s\)")
    skipped = re.compile(r"^SKIP\s+(.+?) \(([\d.]+)s; not executed\)$")
    for line in lines:
        if command is None and line.startswith("Diagnostic log: "):
            current_log = line
            continue
        if line.startswith("+ ") and command is None:
            command, body = line[2:], []
            continue
        finished = stage_end.match(line)
        if command is not None and finished is not None:
            code = int(finished[1])
            record(label(command), "FAIL" if code else "PASS", float(finished[2]), code)
            if code:
                if current_log is not None:
                    logs[current_log] = None
                errors.extend(
                    ["", f"Failed stage: {command[:200]}", *failed_diagnostics("\n".join(body))]
                )
            command, body = None, []
        elif command is not None:
            body.append(line)
        else:
            match = skipped.match(line)
            if match is not None and match[1] not in results:
                record(match[1], "SKIP", float(match[2]), None)
    if status and command is not None:
        if current_log is not None:
            logs[current_log] = None
        record(label(command), "FAIL", 0.0, status)
        errors.extend(
            ["", f"Interrupted stage: {command[:200]}", *failed_diagnostics("\n".join(body))]
        )
    if not results or (status and not any(row[1] == "FAIL" for row in results.values())):
        record("Check runner", "FAIL" if status else "PASS", 0.0, status)
    if status and not errors:
        errors.extend(["", "Error details:", *failed_diagnostics("\n".join(lines))])
    overall_status = status or int(any(row[1] == "FAIL" for row in results.values()))
    summary = validation_summary(list(results.values()), overall_status)
    if not logs and current_log is not None:
        logs[current_log] = None
    return "\n".join([summary, *errors, "", *logs]).rstrip() + "\n"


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
