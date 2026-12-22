"""Verify the compatibility gate delegates to the shared quality engine."""

import subprocess
import tomllib

from ci import quality_gate


def setup_gate(monkeypatch, failed_action=None):
    commands = []
    monkeypatch.setattr(quality_gate, "version", lambda name: "0.12.2")

    def run(command, **kwargs):
        commands.append(command)
        assert kwargs["cwd"] == quality_gate.PROJECT_ROOT
        assert kwargs["check"] is False
        assert command[0] == "ci/forge"
        return subprocess.CompletedProcess(command, int(command[-1] == failed_action))

    monkeypatch.setattr(quality_gate.subprocess, "run", run)
    return commands


def test_checks_only_runs_ui_boundaries_once_and_omits_tests(monkeypatch):
    commands = setup_gate(monkeypatch)
    assert quality_gate.main(["--checks-only"]) == 0
    assert commands == [["ci/forge", "static"]]
    with (quality_gate.PROJECT_ROOT / "forge-ci.toml").open("rb") as stream:
        config = tomllib.load(stream)
    checks = config["quality"]["architecture_checks"]
    assert checks.count(["ci/check_ui_boundaries.py"]) == 1
    assert ["ci/check_weather_ui_contracts.py"] not in checks


def test_full_gate_adds_test_suites_once(monkeypatch):
    commands = setup_gate(monkeypatch)
    assert quality_gate.main([]) == 0
    assert commands == [["ci/forge", "validate"]]
    with (quality_gate.PROJECT_ROOT / "forge-ci.toml").open("rb") as stream:
        config = tomllib.load(stream)
    assert config["quality"]["stages"].count("test") == 1
    assert config["testing"]["discovery"] == "colocated"


def test_a_failed_static_check_keeps_gate_failed(monkeypatch):
    commands = setup_gate(monkeypatch, failed_action="static")
    assert quality_gate.main(["--checks-only"]) == 1
    assert commands == [["ci/forge", "static"]]


def test_static_gate_includes_portable_documentation_checks(monkeypatch):
    commands = setup_gate(monkeypatch)
    assert quality_gate.main(["--checks-only"]) == 0
    assert commands == [["ci/forge", "static"]]
    with (quality_gate.PROJECT_ROOT / "forge-ci.toml").open("rb") as stream:
        config = tomllib.load(stream)
    docs = config["documentation"]
    assert config["quality"]["stages"].count("docs") == 1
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


def test_setup_hook_keeps_application_dependencies_separate():
    root = quality_gate.PROJECT_ROOT
    config = tomllib.loads((root / "forge-ci.toml").read_text())
    assert config["profile"] == "application"
    assert config["consumer"]["setup"] == [["bash", "ci/provision_orc.sh"]]
    assert (root / "ci/provision_orc.sh").is_file()


def test_locked_entry_points_match_the_installed_forge_templates():
    from forge_ci.onboarding_templates import consumer_files

    root = quality_gate.PROJECT_ROOT
    pin = tomllib.loads((root / "ci/forge.lock").read_text())
    expected = consumer_files(
        "apps/orcUi", "interfaces", pin["repository"], pin["version"], manifest=pin["manifest"]
    )
    for name in (
        "ci/forge.lock",
        "ci/forge",
        "ci/open_pr.sh",
        "ci/setup_quality_env.sh",
        "scripts/install_forge_ci.sh",
    ):
        path = root / name
        assert path.read_bytes() == expected[name].encode()
        assert bool(path.stat().st_mode & 0o111) == (name != "ci/forge.lock")


def test_successful_bootstrap_retries_through_project_launcher(monkeypatch):
    monkeypatch.setattr(quality_gate, "version", lambda name: "0.6.1")
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(quality_gate.subprocess, "run", run)
    assert quality_gate.main([]) == 0
    assert commands == [["bash", "scripts/install_forge_ci.sh"], ["ci/forge", "validate"]]
