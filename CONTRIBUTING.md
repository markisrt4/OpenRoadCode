# Contributing to OpenRoadCode

Thanks for helping build OpenRoadCode!

This project lives at the intersection of cars, radios, embedded Linux,
hardware hacking, and software experimentation. You do not need to be an
expert in all—or even most—of those things to contribute. Curiosity, care,
and a willingness to test your work will get you a long way.

Whether you are fixing a typo, adding support for a sensor, improving the
touchscreen UI, or arriving with an alarming collection of SDR equipment,
you are welcome here.

Visit [openroadcode.org](https://openroadcode.org) for the project page, and
use the GitHub repository for code, issues, and pull requests.

## First things first

OpenRoadCode interacts with vehicles, electrical systems, radios, Linux
services, and physical hardware. Please experiment thoughtfully.

- Never rely on OpenRoadCode for steering, braking, throttle, airbags, or
  other safety-critical vehicle functions.
- Do not test an interface while driving unless the interaction is legal,
  safe, and designed to avoid distraction.
- Avoid transmitting with radio hardware unless you understand the equipment
  and the applicable regulations.
- Do not commit credentials, OAuth tokens, API keys, device identifiers, or
  private vehicle data.
- Report sensitive vulnerabilities privately by following
  [SECURITY.md](SECURITY.md), rather than opening a public issue.
- Describe any hardware, permissions, or system services needed to reproduce
  your work.

Safety notes are not meant to drain the fun out of the project. They help
make sure everyone gets to keep having fun afterward.

## Finding something to work on

Contributions of all sizes are useful. Good places to start include:

- Documentation and examples
- Automated tests
- Hardware mocks and stubs
- Clearer error messages
- Configuration validation
- UI accessibility and usability
- Hardware adapters
- Radio and vehicle-telemetry features
- Installer and platform support

For a substantial feature or architectural change, open an issue before
investing heavily in an implementation. Explain the problem, the proposed
direction, affected hardware or services, and how the result could be tested.
That gives everyone a chance to compare maps before the convoy sets off.

## ORC's Law

Before introducing a new abstraction, subsystem, or integration, search the
repository for prior art.

> **ORC's Law:** OpenRoadCode has an unusual tendency to contain part of the
> thing you are about to build.

ORC's Law does not imply that the feature is complete, correct, documented,
connected, or even remembered by its original author. Existing work may be an
interface, an abandoned experiment, a test utility, an implementation that was
never wired into the application, or simply enough code to change the right
design direction.

Treat repository archaeology as part of design work. Search related interfaces,
controllers, services, protocols, hardware adapters, tests, configuration, and
documentation before creating a new boundary. Reuse or extend an existing
abstraction when it already expresses the responsibility cleanly; do not preserve
old code merely to satisfy the law.

In less formal terms:

> **Search first. Design second. Implement third. Discover Mark wrote half of
> it six months ago.**

## Setting up a development environment

Copy the clone URL from the GitHub repository, then enter the project
directory:

```bash
git clone https://github.com/markisrt4/OpenRoadCode.git
cd OpenRoadCode
```

The installer supports Raspberry Pi 4, Raspberry Pi 5, and Debian/Ubuntu
development hosts. Preview the development setup before changing your system:

```bash
./scripts/installers/host_setup.sh --target linux-dev --show-plan
```

Remove `--show-plan` when you are ready to install. Read the plan first:
installers may add system packages, configure services, or create a Python
environment.

Installation targets describe platforms, features describe optional
capabilities, and concrete devices are configured separately. Avoid adding a
specific sensor, adapter, radio, or service to every target merely because it
is present in one reference vehicle.

Use `--all-features` when a development or reference system needs every
capability compatible with its selected target. Optional services and concrete
device configuration remain separate by design.

When an installer has created the project environment, activate it with:

```bash
source venv/bin/activate
```

The existing runtime installer remains unchanged. For the isolated quality
tooling baseline on Linux, run:

```bash
bash ci/setup_quality_env.sh
```

This creates `.venv-quality` without inheriting system packages and installs
the pinned development tools and portable application dependencies from the
existing feature definitions. Shared libraries are installed at explicit Git
revisions, without invoking hardware or region configuration installers.
Hardware-only dependencies and full runtime parity remain outside this initial
portable environment. Termux uses the same hook with platform-specific dependencies.

The application release policy verifies the installer lock, the quality gate
and its regression fixture together. Use the reviewed distribution manifest
when updating the lock. Preserve the digest check before bootstrap and the
wheel verification performed by Forge. Keep the installer, project launcher,
setup and PR aliases aligned with Forge's locked templates.

ORC owns the extras and native constraints in `ci/provision_orc.sh`. The
developer adapter retains scoped fixes, clean-upstream checks, failure
summaries and explicit publication. The shared engine owns Ruff corrections,
static and full validation, test discovery, PR handling and standard docs checks.
ORC also requires its combined Mermaid CSS classes and fails on Doxygen warnings.
Run `bash ci/open_pr.sh` after provisioning and pushing the reviewed branch.

For the existing runtime-based verification workflow, install development tools
after creating the runtime environment:

```bash
python -m pip install -r requirements-dev.txt
```

The development manifest includes pinned mypy for the strict UI contract check.
Runtime and device installers do not consume this manifest. Run that check alone
with `python ci/check_ui_types.py`, or run it with the other required checks
using `python ci/quality_gate.py`. Missing mypy fails the gate with an install
instruction; it is not silently skipped. CI uses the same manifest and type gate.
The rollout currently includes routing, dispatch, the ORC shell, and Games
contracts, presentation, orchestration, and composition, plus the migrated
streaming-radio path; its exact scope is in
`pyproject.toml`.

Many parts of the project can be developed without vehicle hardware. Prefer
mock, stub, simulation, or unconfigured implementations when working on
application logic at a desk. Your laptop should not need to believe it is a
Jeep.

## A quick architecture tour

OpenRoadCode separates reusable domain behavior, process ownership, messaging,
and presentation.

Commands and requested behavior use controller or request-handler interfaces:

<div class="forge-diagram-legend orc-diagram-legend" aria-label="Architecture diagram legend">

**Diagram key:** App / UI · Service / runtime · Controller / domain · Messaging / contract · Protocol / hardware · External / input

</div>

```mermaid
flowchart TD
    app["Application / UI"] --> iface["Controller or request interface"]
    iface --> implementation["Concrete implementation / service command endpoint"]
    implementation --> boundary["Hardware adapter / protocol / remote service"]

    classDef orcApp fill:#dbeafe,stroke:#2563eb,color:#172554;
    classDef orcService fill:#ede9fe,stroke:#7c3aed,color:#2e1065;
    classDef orcController fill:#dcfce7,stroke:#16a34a,color:#14532d;
    classDef orcMessage fill:#ffedd5,stroke:#ea580c,color:#7c2d12;
    classDef orcAdapter fill:#fee2e2,stroke:#dc2626,color:#7f1d1d;
    classDef orcExternal fill:#f3f4f6,stroke:#6b7280,color:#1f2937;
    class app orcApp;
    class iface,implementation orcController;
    class boundary orcAdapter;
```

Continuously changing public telemetry is distributed through producer services and the message bus:

```mermaid
flowchart TD
    source["Hardware / simulator"] --> service["Domain producer service"] --> state["SI domain state"]
    state --> publisher["Contract publisher"] --> bus["ZeroMQ message bus"]
    bus --> appstate["Shared application telemetry state"] --> frontend["Frontend / UI"]

    classDef orcApp fill:#dbeafe,stroke:#2563eb,color:#172554;
    classDef orcService fill:#ede9fe,stroke:#7c3aed,color:#2e1065;
    classDef orcController fill:#dcfce7,stroke:#16a34a,color:#14532d;
    classDef orcMessage fill:#ffedd5,stroke:#ea580c,color:#7c2d12;
    classDef orcAdapter fill:#fee2e2,stroke:#dc2626,color:#7f1d1d;
    classDef orcExternal fill:#f3f4f6,stroke:#6b7280,color:#1f2937;
    class source orcExternal;
    class service orcService;
    class state orcController;
    class publisher,bus orcMessage;
    class appstate,frontend orcApp;
```

In practical terms:

- `apps/` owns user-facing applications, runtime assembly, and app-specific state.
- `services/` owns long-running domain producers, process lifecycle, runtime composition, and acknowledged command endpoints.
- `controllers/` exposes reusable domain behavior, policies, and hardware-independent processing.
- `messaging/` owns public message contracts, encoding/decoding, dispatch, and transports.
- `frontends/` owns toolkit-specific reusable presentation.
- `ui/` owns toolkit-independent presentation contracts.
- `common/` owns neutral cross-cutting helpers such as shared telemetry state and unit conversion.
- `hardware_io/` isolates device-specific access.
- `protocols/` handles communication formats, device protocols, and remote APIs.
- `config/` holds runtime and hardware configuration.

A producer service owns its physical device or simulation source, domain processing, and publication lifecycle. Applications should subscribe to public telemetry instead of creating their own competing GPS, IMU, or OBD-II hardware instances just to display state.

Do not confuse `services/` with `messaging/`. A service owns and runs a domain capability. Messaging transports and defines public messages. A ZeroMQ socket does not become a service merely because it has ambitions.

For new public telemetry, use SI units and perform imperial/metric conversion only at the presentation boundary. Shared conversions live in `common.units`; do not duplicate conversion constants in each frontend. Existing internal APIs with explicitly named non-SI units must be converted at a documented boundary rather than silently reinterpreted.

Use PUB/SUB for continuously changing state that may have multiple consumers.
Use request/reply when an operation needs acknowledgement or an error response;
navigation calibration, heading reset, and route calculation are examples. Do
not turn a command into telemetry merely because ZeroMQ happens to be nearby.

Simulation belongs at the producer-service input so simulated and physical
sources exercise the same downstream contract and consumers. Runtime service
composition belongs in runtime configuration, not in individual UI applications.

A useful rule when choosing a boundary is:

- "Do this" normally belongs behind a controller/request interface or acknowledged service command endpoint.
- "This is the current state" is a candidate for a public telemetry contract.

For navigation specifically, keep these responsibilities separate:

- route planning calculates a `RouteResult`;
- route guidance derives maneuver progress, arrival, and off-route state;
- navigation-session orchestration owns destination/travel mode, reroute policy, and route replacement;
- map presentation displays route/position state without deciding when to reroute.

Architecture references:

- [Architecture overview](docs/architecture.md)
- [Messaging overview and subscriber quick start](messaging/README.md)
- [Message Bus Interface Design Description (IDD)](docs/messaging/message_bus_idd.md)
- [Ethernet Interface Design Description and port registry](docs/ethernet_idd.md)
- [Domain IDDs](docs/idd/)
- [Navigation producer service](services/navigation/README.md)
- [Automotive producer service](services/automotive/README.md)

Avoid abstractions that do not provide a useful boundary, test seam, or
interchangeable implementation. Software already has enough ceremonial
ribbon-cutting.

## UI contracts and lifecycle

Define or extend toolkit-independent view/state and semantic request contracts
under `ui/` before wiring new UI behavior. Use immutable snapshots and normalized
SI values; frontends own display units and formatting. Widgets implement view
contracts and emit requests through handler contracts. They must not construct
or call concrete controllers, providers, service clients, or transports, or
inspect backend private state.

Controllers own workers, caching, retries, playback, and stale callback rejection.
They must not import GUI frameworks or frontends. Composition roots construct
dependencies, bind contracts, and own cleanup. Keep process and transport access
inside injected adapters. Test hide/close, canceled work, and stale completions
alongside normal behavior. UI contracts remain in this repository; do not add an
independently installable UI distribution.

Run the complete repository gate before declaring a feature complete:

```bash
python ci/quality_gate.py
```

It runs Ruff lint and format checks, module size, project-wide and weather UI boundary checks, Doxygen
contract documentation, Mermaid legends, and unit/integration tests. CI also
checks documentation, browser audio, shell syntax, runtime state, whitespace,
and logging. Record unavailable hardware/service validation separately from
automated results; a portable subset is not a full-suite pass.

`ci/ui_boundary_exceptions.json` lists exact legacy dependencies, not
permission for new violations. Do not expand or regenerate it to pass a check.
Remove entries when their dependencies are removed; stale entries fail the gate.
See [UI contracts and migration inventory](ui/README.md) and the repository's
`AGENTS.md` instructions.

Update the affected READMEs and IDDs in the same change. Review renderer restart,
theme changes, and subscription/worker cleanup on the target device when they
affect native map lifecycle. Weather provider probes require live network access;
mocked data does not establish live provider or GPU behavior.

## Where tests belong

Tests live beside the code they exercise. OpenRoadCode does not use one giant
test attic where everything gets tossed and forgotten.

Each package may contain one or more of these directories:

- `unit_test/` contains fast, isolated, automated tests. Replace hardware,
  processes, clocks, and remote services with fakes or mocks.
- `integration_test/` contains automated tests connecting real software
  components. These tests must run unattended and clean up their resources.
- `component_test/` contains manual tools for hardware, interactive input,
  external applications, credentials, services, or end-to-end environment
  checks that CI cannot reliably provide.

Use snake_case filenames:

```text
controllers/radio/
├── unit_test/test_radio_controller.py
├── integration_test/test_rigctl_backend.py
└── component_test/rigctl_radio_cli.py
```

Files discovered by the automated runner must start with `test_`. Manual
component programs should normally end with `_cli.py` so they cannot be
mistaken for unattended tests.

A component test should state its environment assumptions. If it requires
Raspberry Pi hardware, gpsd, Valhalla, MapLibre, a display server, credentials,
or another external dependency, document that rather than allowing an import
failure to serve as the setup guide.

Run the same commands used by continuous integration:

```bash
.venv-quality/bin/python ci/run_tests.py unit
.venv-quality/bin/python ci/run_tests.py integration
```

Run both categories in one pytest session with:

```bash
.venv-quality/bin/python ci/run_tests.py all
```

During development, pass the affected test paths to the runner. Include the
callers or contract tests that exercise the changed behavior. Use
`--durations=10` to identify expensive tests in that selection.

```bash
.venv-quality/bin/python ci/run_tests.py unit -- controllers/weather/unit_test apps/orcUi/composition/unit_test/test_weather_composition.py --durations=10
```

Keep pull requests in draft while iterating locally. GitHub runs the shared
verification workflows when a PR is ready for review and after subsequent
updates to a ready PR. The workflows can also be dispatched manually.

Component tests are run individually because their requirements vary. In a
pull request, document the command, connected hardware or service, expected
behavior, and result.

## Public interfaces and documentation

Public methods declared in `*_if.py` modules must document:

- Every argument with `@param`
- Every non-`None` result with `@return` or `@retval`

Run the contract check with:

```bash
bash ci/dev_check.sh --docstrings
```

Docstrings and comments should explain intent, constraints, or surprising
behavior. They do not need to narrate obvious Python one line at a time.

Use Mermaid for architecture, topology, dependency, sequence, and data-flow diagrams in Markdown. Use the OpenRoadCode layer palette established in `docs/architecture.md` when the nodes map to those layers. Keep literal terminal output, directory trees, filesystem paths, equations/transforms, and protocol payload examples as normal fenced text or code rather than forcing them into diagrams.

When adding or changing a public message contract:

1. define a stable topic or command name and schema version where applicable;
2. document units, nullability, ranges, producer semantics, and consumer semantics;
3. add or update the applicable IDD under `docs/idd/` or `docs/messaging/`;
4. add encoder/decoder and validation tests;
5. update `messaging/README.md` and the owning service README when discovery or runtime behavior changes.

New normalized public telemetry contracts use SI units unless the IDD explicitly documents a justified exception. Do not expose a presentation preference such as miles versus kilometers as two competing wire contracts.

Public request/reply commands are interfaces too. Document request fields, response fields, failure behavior, units, and ownership in an IDD when they cross a process boundary.

When adding or changing a fixed IP port, listener, or explicitly configured network endpoint, update the [Ethernet IDD](docs/ethernet_idd.md) in the same change. Record the port owner, bind/connect address, transport, application protocol, and any platform or concurrency constraints. Do not introduce an undocumented default port and leave future contributors to discover it through `ss`, optimism, and increasingly creative language.

## Code style

- Use `snake_case` for modules, functions, methods, and variables.
- Add type annotations to public APIs.
- Prefer dependency injection over global state.
- Keep functions and modules focused.
- Treat unavailable hardware as a normal runtime condition where practical.
- Preserve existing interfaces unless a deliberate migration is part of the
  change.
- Do not mix unrelated cleanup into a focused pull request.

Match the surrounding code where the project does not yet enforce a rule
automatically. Consistency beats introducing a second excellent convention.

### License headers and attribution

Repository-owned source files use SPDX headers to record their license and
copyright holders. New Python and shell files should begin with:

```text
# SPDX-FileCopyrightText: YEAR Your Name
# SPDX-License-Identifier: MIT
```

Use the comment syntax appropriate for other languages. Keep a shebang first,
and keep a Python encoding declaration on its required first or second line.

When making a copyrightable contribution to an existing file, add your own
`SPDX-FileCopyrightText` line without removing the existing notices. Trivial
changes such as typo fixes or formatting do not normally require an additional
copyright line. Preserve notices in third-party or adapted code, and identify
its license accurately rather than applying the project's header automatically.

## Hardware contributions

A useful hardware contribution usually includes:

1. An interface or an existing interface it implements.
2. A concrete adapter isolated under `hardware_io/`.
3. A mock, stub, or graceful unavailable state where practical.
4. Unit tests that do not require the device.
5. A component CLI for direct hardware verification.
6. Configuration and documentation for selecting the implementation.

Include relevant device models, addresses, pins, connection types, Linux
permissions, and service requirements. Never assume another contributor has
your exact Raspberry Pi, adapter revision, wiring harness, or especially
cooperative Bluetooth dongle.

## Legacy and deprecated code

Some areas are experimental or awaiting migration. Do not build new features
on a legacy module merely because it happens to have the most adventurous
filename.

When touching deprecated code, make the intended direction clear. A change
may port it to current interfaces, isolate it under a clearly named legacy or
deprecated area, or remove it when there is no remaining use. Call out that
decision in the pull request.

## Preparing a pull request

Before opening a pull request:

- Keep the change focused and reviewable.
- Run `.venv-quality/bin/python ci/run_tests.py unit`.
- Run `.venv-quality/bin/python ci/run_tests.py integration` when the environment permits.
- Run `bash ci/dev_check.sh --docstrings` after changing interfaces.
- Exercise relevant component CLIs when changing hardware or service integrations.
- Update configuration examples and documentation when behavior changes.
- Update the applicable IDD, messaging documentation, service README, and Ethernet IDD when adding or changing a public cross-process or fixed-port network interface.
- Remove secrets, generated files, debug output, and machine-specific paths.

In the pull request description, tell us:

- What problem the change solves
- Why this approach was chosen
- How it was tested
- What hardware or services were involved
- Any limitations or follow-up work

Screenshots are welcome for visual changes. Logs and command output are useful
for hardware and protocol changes, provided secrets and private data have been
removed.

## Be good to one another

Assume good intent, explain unfamiliar concepts, and leave room for people to
learn. Helpful reviews discuss the code and its tradeoffs rather than the
person who wrote it.

OpenRoadCode is an ambitious experiment assembled from many disciplines. No
one arrives knowing all of them. Share what you know, ask when you do not, and
help make the next contributor's first drive a little smoother.

The shared GitHub verification workflows use Ubuntu 24.04, Python 3.12.12, and
Node.js 20.20.2 for the browser audio tests. External Actions are pinned to
commit SHAs. Linux Python packages use `constraints-quality-linux.txt`, and
Forge dependencies are pinned to Git commits in `ci/setup_quality_env.sh`.
To match GitHub locally, set `QUALITY_PYTHON` to the pinned interpreter when
creating a fresh quality environment. GitHub can still update the runner
image within Ubuntu 24.04. When a failure only occurs in GitHub, compare the
runner image version in the job setup log before updating the pins.

Use the [Pi 5 simulation](development/simulation/rpi5/README.md) on an ARM64
QEMU host for installer and application smoke tests when a change affects
Pi startup, packaging, or display geometry. Validate USB camera and SDR
behavior on physical hardware.

The default `--all` and `--full` gates include the generated documentation index,
Markdown links, Mermaid legends, and interface docstring contracts. These checks
are portable to Raspberry Pi and Termux. They do not generate the API reference.

Run `bash ci/dev_check.sh --docs` for documentation validation and API
reference generation. The documentation command installs checksum-verified
Doxygen 1.15.0 into `.venv-quality` on Linux x86-64. Other platforms can use
Ubuntu CI for this gate. No system Doxygen installation is modified.

### Termux quality environment

Use OpenRoadCode's `.venv-quality` for repository checks and `venv-termux`
for the application. Start in the OpenRoadCode checkout in a fresh Termux
shell so setup uses Termux's native Python. The ORC wrapper selects its own
quality interpreter and prints its path before checks.

On the branch you intend to test, run `bash ci/setup_quality_env.sh` and
wait for provisioning to succeed. Run the checks with
`bash ci/dev_check.sh --all`.

Setup links native NumPy, SciPy, Pillow, and PyZMQ after checking the Python
ABI. Termux uses native Ruff and mypy 2.4.1 with the pure Python parser.
Setup accepts unsupported wheel-tag notices for ABI-verified native packages
that import successfully. Pinned Doxygen generation runs on Linux CI.

The **Ruff and documentation contracts** job checks only files changed
in a push. The same job checks pull requests from forks. The generated
docs index is verified when Markdown or the generator changes. Use the
manual quality workflow to validate a specific revision with the full
suite and API reference generation. Marking a draft PR ready also starts
those full jobs.

Same-repository draft PRs also receive safe Ruff lint and formatting
corrections on changed Python files. The correction job checks the current
draft head before publishing a bot commit. It requests a read-only micro
recheck when the PR leaves the quality workflow file intact.

If provisioning prints `Using native numpy==None`, check the metadata
that Forge CI uses to construct its NumPy constraint:

Compare `importlib.metadata.version("numpy")` using `$PREFIX/bin/python`
and `.venv-quality/bin/python`. Invoke each interpreter with `-I` to match
the isolated import path used by Forge CI.

Both interpreters should report a valid NumPy version. If the native
interpreter reports `None` or missing metadata, reinstall the Termux
`python-numpy` package and rerun this probe. If the native metadata is valid
and only the ORC virtual environment reports the wrong version, move ORC's
`.venv-quality` aside and rerun `ci/setup_quality_env.sh` to create a fresh
environment. Preserve other repositories' virtual environments.

### Concise local check reports

`bash ci/dev_check.sh --full` preserves full terminal output and Forge CI's
retained diagnostic log. On failure, clipboard delivery contains the final
validation summary and bounded error excerpts from failed stages, with the
retained log path when available. Passing test progress and successful stage
output are omitted. The wrapper reuses Forge CI's diagnostic sanitizer and
clipboard transport on Linux, Termux and configured VPS relays. Clipboard failure
does not change the check's exit status. Temporary capture files are removed;
Termux captures require `$TMPDIR`. Set `FORGE_CLIPBOARD_DISABLED=1` to disable copying.


The concise report combines stages across all commands in a local run, so a later
successful check cannot hide an earlier failure. Repeated stage names are grouped
with their total elapsed time, preserving any failure. If mypy reports a missing
MusicForge typing marker, repair the existing pinned installation rather than
suppressing imports: the revision in ci/setup_quality_env.sh includes py.typed.
