# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""Concise clipboard reports preserve failures without copying passing stages."""

from pathlib import Path
from unittest.mock import patch

import pytest

pytest.importorskip("forge_ci.run_report")

from ci.quality_report import concise_report, main

SUMMARY = """Forge CI Validation Summary
========================================
PASS  pytest
FAIL  mypy
Overall result: FAILED
Exit code: 1
"""


def test_report_omits_successful_tests_and_keeps_failed_diagnostics() -> None:
    raw = (
        """Diagnostic log: /var/tmp/quality-example.log
+ python -m pytest -vv hundreds/of/test/paths
test_example.py::test_ok PASSED [100%]
3521 passed, 77 skipped in 117.95s
Stage completed: exit 0 (119.43s)
+ python -m mypy
example.py:4: error: incompatible assignment [assignment]
Stage completed: exit 1 (1.0s)
"""
        + SUMMARY
    )

    report = concise_report(raw, 1)

    assert report.startswith("Forge CI Validation Summary\n")
    assert "example.py:4: error:" in report
    assert "Diagnostic log: /var/tmp/quality-example.log" in report
    assert "PASSED [100%]" not in report
    assert "hundreds/of/test/paths" not in report
    assert "Stage completed:" not in report


def test_formatter_context_is_retained_when_no_error_keyword_matches() -> None:
    raw = (
        """+ ruff format --check .
unformatted: File would be reformatted
 --> example.py:10:1
10 + 
1 file would be reformatted
Stage completed: exit 1 (0.1s)
"""
        + SUMMARY
    )

    report = concise_report(raw, 1)

    assert " --> example.py:10:1" in report
    assert "10 +" in report


def test_incomplete_failure_is_not_silently_discarded() -> None:
    report = concise_report("+ python -m pytest\nTraceback: interrupted\n", 130)

    assert "Exit code: 130" in report
    assert "Interrupted stage:" in report
    assert "Traceback: interrupted" in report


def test_success_report_has_summary_without_progress() -> None:
    raw = "+ tool\nLots of successful progress\nStage completed: exit 0 (1s)\n"
    summary = SUMMARY.replace("FAIL  mypy", "PASS  mypy").replace("FAILED", "PASSED")
    summary = summary.replace("Exit code: 1", "Exit code: 0")

    report = concise_report(raw + summary, 0)

    assert "Overall result: PASSED" in report
    assert "Failed: 0" in report
    assert "Lots of successful progress" not in report


def test_copy_uses_shared_forge_backend_and_respects_failure_independence(tmp_path: Path) -> None:
    log = tmp_path / "quality.log"
    log.write_text("+ tool\nerror: example failure\nStage completed: exit 1 (1s)\n" + SUMMARY)
    with patch("forge_ci.clipboard.copy", return_value=False) as copy:
        assert main([str(log), "--status", "1", "--copy"]) == 0

    payload = copy.call_args.args[0].decode()
    assert payload.startswith("Forge CI Validation Summary\n")
    assert "error: example failure" in payload


def test_failure_report_uses_shared_secret_sanitization(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_REPORT_TOKEN", "private-long-example-value")
    raw = "+ tool\nerror: private-long-example-value\nStage completed: exit 1 (1s)\n"

    report = concise_report(raw, 1)

    assert "private-long-example-value" not in report
    assert "[REDACTED]" in report


def test_all_command_aggregates_earlier_failures_before_last_success() -> None:
    raw = "\n".join(
        [
            "Diagnostic log: /var/tmp/failed.log",
            "+ ruff check .",
            "error: lint failure",
            "Stage completed: exit 1 (0.1s)",
            SUMMARY,
            "+ python -m mypy",
            "module.py:1: error: bad type",
            "Stage completed: exit 1 (2s)",
            SUMMARY,
            "Diagnostic log: /var/tmp/passed.log",
            "+ architecture",
            "Valid boundaries",
            "Stage completed: exit 0 (0.2s)",
            SUMMARY.replace("FAILED", "PASSED").replace("Exit code: 1", "Exit code: 0"),
        ]
    )

    report = concise_report(raw, 1)

    # The installed Forge CI release supplies the stage label.
    assert any(
        line in {"FAIL  Ruff lint (0.10s; exit 1)", "FAIL  Ruff advisory lint (0.10s; exit 1)"}
        for line in report.splitlines()
    )
    assert "FAIL  mypy" in report
    assert "PASS  architecture" in report
    assert "Failed: 2" in report
    assert "Overall result: FAILED" in report
    assert "Overall result: PASSED" not in report
    assert "module.py:1: error: bad type" in report
    assert "/var/tmp/failed.log" in report
    assert "/var/tmp/passed.log" not in report


def test_repeated_stage_cannot_erase_earlier_failure() -> None:
    raw = (
        "+ python -m mypy\nmodule.py:1: error: bad type\nStage completed: exit 1 (1s)\n"
        "+ python -m mypy\nNo errors\nStage completed: exit 0 (1s)\n"
    )

    report = concise_report(raw, 1)

    assert "FAIL  mypy (2.00s; exit 1)" in report
    assert "Failed: 1" in report
    assert "Overall result: FAILED" in report
