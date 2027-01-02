"""Verify the compatibility gate delegates to the shared quality engine."""

import subprocess
import tomllib

from ci import quality_gate


def setup_gate(monkeypatch, failed_action=None, *, revision_status=0):
    commands = []
    monkeypatch.setattr(quality_gate, "version", lambda name: "0.12.14")

    def run(command, **kwargs):
        commands.append(command)
        assert kwargs["cwd"] == quality_gate.PROJECT_ROOT
        assert kwargs["check"] is False
        if command[1:] == ["-I", "scripts/dependency_revisions.py", "check"]:
            return subprocess.CompletedProcess(command, revision_status)
        assert command[1:3] == ["-I", "-c"]
        return subprocess.CompletedProcess(command, int(command[-1] == failed_action))

    monkeypatch.setattr(quality_gate.subprocess, "run", run)
    return commands


def test_checks_only_runs_ui_boundaries_once_and_omits_tests(monkeypatch):
    commands = setup_gate(monkeypatch)
    assert quality_gate.main(["--checks-only"]) == 0
    assert commands[0][1:] == ["-I", "scripts/dependency_revisions.py", "check"]
    assert [command[-1] for command in commands[1:]] == [
        "check",
        "types",
        "docs",
        "size",
        "architecture",
    ]
    with (quality_gate.PROJECT_ROOT / "forge-ci.toml").open("rb") as stream:
        config = tomllib.load(stream)
    checks = config["quality"]["architecture_checks"]
    assert checks.count(["ci/check_ui_boundaries.py"]) == 1
    assert ["ci/check_weather_ui_contracts.py"] not in checks


def test_full_gate_adds_test_suites_once(monkeypatch):
    commands = setup_gate(monkeypatch)
    assert quality_gate.main([]) == 0
    assert commands[0][1:] == ["-I", "scripts/dependency_revisions.py", "check"]
    assert [command[-1] for command in commands[1:]] == ["validate"]
    with (quality_gate.PROJECT_ROOT / "forge-ci.toml").open("rb") as stream:
        config = tomllib.load(stream)
    assert config["quality"]["stages"].count("test") == 1
    assert config["testing"]["discovery"] == "colocated"


def test_a_failed_static_check_keeps_gate_failed(monkeypatch):
    commands = setup_gate(monkeypatch, failed_action="check")
    assert quality_gate.main(["--checks-only"]) == 1
    assert commands[-1][-1] == "architecture"


def test_static_gate_includes_portable_documentation_checks(monkeypatch):
    commands = setup_gate(monkeypatch)
    assert quality_gate.main(["--checks-only"]) == 0
    assert [command[-1] for command in commands].count("docs") == 1
    with (quality_gate.PROJECT_ROOT / "forge-ci.toml").open("rb") as stream:
        config = tomllib.load(stream)
    docs = config["documentation"]
    assert docs["interface_contracts"]
    assert docs["markdown_links"]
    assert docs["mermaid_legends"]
    assert config["quality"]["architecture_checks"].count(["ci/docs_inventory.py", "--check"]) == 1


def test_failed_bootstrap_prevents_validation(monkeypatch):
    monkeypatch.setattr(quality_gate, "version", lambda name: "0.6.1")
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 7)

    monkeypatch.setattr(quality_gate.subprocess, "run", run)
    assert quality_gate.main([]) == 7
    assert commands == [["bash", "scripts/install_forge_ci.sh"]]


def test_dependency_revision_failure_blocks_all_quality_stages(monkeypatch):
    commands = setup_gate(monkeypatch, revision_status=1)
    assert quality_gate.main([]) == 1
    assert [command[1:] for command in commands] == [
        ["-I", "scripts/dependency_revisions.py", "check"]
    ]
