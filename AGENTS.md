# Repository instructions

## ORC's Law: Inspect, Reuse, Extend

**Before writing new code, understand what OpenRoadCode already provides.**

1. **Inspect first.** Search existing modules, interfaces, controllers, adapters, schedulers, tests, and documentation before proposing new implementations.
2. **Reuse what works.** Prefer existing abstractions and infrastructure over parallel implementations.
3. **Extend before replacing.** When existing functionality is incomplete, extend it while preserving established contracts and behavior.
4. **Respect architectural boundaries.** Keep hardware access, protocols, business logic, and presentation properly separated.
5. **Avoid duplication.** Do not introduce competing schedulers, transports, parsers, managers, or services without demonstrating why the existing implementations are insufficient.
6. **Preserve working behavior.** New capabilities must not silently disrupt existing features or performance characteristics.
7. **Verify before declaring success.** Write appropriate tests and distinguish implementation completion from maintainer-verified acceptance under the execution and cost policy below.

**Enforcement:** Before implementing a feature, identify the existing components reviewed, explain what can be reused, and justify any genuinely new abstraction.

*ORC's Law: Inspect what exists. Reuse what works. Extend what's missing. Don't reinvent the wheel.*

## New subsystem architecture requirements

These requirements apply to every new subsystem and substantial extension of an
existing subsystem, not just features that introduce a new screen. Architecture
is an implementation prerequisite, not a merge-preparation cleanup task.

- **Before implementation**, inspect existing contracts, composition roots,
  adapters, presentation controllers, architecture checks, and test conventions.
  Identify the subsystem's responsibilities, dependency direction, public
  interfaces, lifecycle owner, and reusable components. Discuss major design
  decisions with the user under the existing approval policy.
- Define or extend typed, toolkit-independent contracts before implementing
  consumers. Separate domain/provider interfaces from UI state and semantic
  request interfaces under `ui/<subsystem>/`. Use immutable presentation models
  and explicit interfaces rather than untyped dictionaries, concrete backend
  objects, or duck-typed access to implementation details.
- Keep hardware, protocols, persistence, services, domain logic, presentation
  controllers, and rendering in their appropriate layers. Inject contracts at
  composition roots. Composition modules must not define presentation widgets
  or screen subclasses; keep those in the frontend. Frontends must not import
  concrete controllers, providers, service clients, or worker primitives.
- Define ownership of background work, cancellation, stale results, errors,
  refresh, and shutdown before connecting asynchronous behavior. Controllers
  own execution and state transitions; widgets render state and emit semantic
  requests. Keep persistence and transport operations outside widgets.
- Implement a complete vertical slice early: contracts, concrete implementation,
  composition wiring, frontend consumer (where applicable), and meaningful tests
  using injected fakes. Do not build an entire subsystem against concrete
  dependencies and retrofit interfaces later.
- In the same implementation slice, register applicable contracts and typed
  implementations with strict mypy coverage and implementation witnesses,
  verify automatic architecture discovery, and update dependency manifests,
  test discovery, and documentation inventory as needed. Report any required CI setup changes for maintainer approval. Do not
  postpone these tasks until merge preparation.
- Review the dependency direction and module-size limits before committing
  each substantial slice. Leave execution and review of GitHub Actions checks to the maintainer under the execution policy below.
- A new subsystem is not complete until its contracts are actually consumed,
  its lifecycle and failure behavior are covered by tests, and applicable
  architecture, typing, documentation, and regression checks are verified.
  Do not add boundary exceptions, weaken gates, or bypass static discovery to
  accommodate new code.

**Required handoff:** Identify the contracts and their implementations, the
composition wiring, lifecycle ownership, tests added, and CI evidence or
outstanding validation. A contract definition alone is not a completed migration.

## Primary UI display target

- **Design and validate the ORC interface for 1280×720 first.** Treat this as
  the primary target resolution for new screens, layout changes, controls,
  overlays, dialogs, and visualizations.
- Keep layouts adaptable to other resolutions, but do not compromise the
  1280×720 experience to optimize a smaller display first.
- Verify that primary navigation, controls, labels, and notification dialogs
  remain readable and usable at 1280×720 without unintended clipping,
  overlapping, or unnecessary scrolling.
- Support for other display sizes, including 800×480, is secondary unless
  the user explicitly changes the target priority.

### Touch scrolling

Use large, labeled or directional buttons for scrolling in the in-vehicle UI.
Follow the left navigation rail's up and down controls. Do not show scrollbars.

## UI contracts are part of completing a feature

- Before wiring new UI behavior, define or extend toolkit-independent state and
  semantic request interfaces under `ui/`. Use immutable state and normalized SI
  values; frontends own display units and formatting.
- Widgets implement presentation contracts and emit requests through handler
  contracts. Do not call concrete controllers, providers, service clients, or
  transports from widgets. Do not inspect their private state.
- New presentation widgets inherit `ui.UiWidget`, directly or through
  `ScreenUiIf`/`TkScreen`. This toolkit-independent marker signals the same policy;
  it adds no lifecycle or dependency injection machinery. Widgets consume supplied
  contracts; composition constructs and wires concrete dependencies. Concrete
  rendering may use its frontend toolkit, while shared state and request contracts
  remain toolkit-independent.
- Controllers own business logic, workers, caching, retry, playback, and stale
  callback handling. Controllers must not import GUI frameworks or frontends.
- Composition roots construct dependencies, bind contracts, and own cleanup.
  Platform adapters may implement contracts for native rendering; keep transport
  and process access inside those adapters, outside widget code.
- Add meaningful contract and behavior tests alongside the feature, including
  hide/close and stale completion behavior when asynchronous work is involved.
  Update the affected documentation in the same change.
- During branch development, write relevant tests and statically review changed
  code and affected contracts. Execute checks only with specific maintainer authorization. The user runs `python ci/quality_gate.py` locally at the
  end of branch development, before the branch is declared ready to merge. Do not
  run the full gate or broad test suites unless the user explicitly asks. The
  gate includes automatic project-wide dependency checks and stricter weather
  checks; new frontend files are discovered automatically. Report focused checks
  separately and mark full validation pending until the user supplies results.
- `ci/ui_boundary_exceptions.json` records exact pre-existing dependencies,
  not permission for new ones. Do not regenerate, expand, or add exceptions merely
  to make CI pass. Fix new violations. When removing old dependencies, shrink the
  corresponding entries; the gate rejects stale entries. Any necessary adapter
  exception must have a specific architectural justification and be called out
  for review.
- Static checks enforce import direction, not every possible runtime interaction.
  Review contract use and lifecycle behavior as well; passing CI alone does not
  prove that all UI behavior follows contracts.

## Cloud development

Use the existing checkout in the task environment; do not create a worktree unless
requested. Preserve unrelated user changes. Use the repository-supported setup
and test commands. Whenever providing repository command-line instructions to the
user, always begin with `git switch <branch_name>`, replacing `<branch_name>` with
the actual intended branch. Include this command even if the user is already on
that branch, and place it before pulling, installing, running, or testing.
When providing instructions to launch ORC UI, use `./runOrcUi` rather than
`python -m apps.orcUi` so the repository launcher handles startup setup.

## Keep agent usage economical

- Keep responses and progress updates brief. Summarize results instead of dumping
  logs, and read only the files and output needed for the task.
- Use static review to resolve uncertainties. Run focused checks only when specifically authorized.
  Avoid repeated discovery, rereading unchanged files, unrelated refactoring,
  redundant checks and unnecessary incremental handoffs. Complete coherent implementation
  batches without compromising correctness or regression coverage.
  For documentation-only changes, review the diff; do not run test suites.
- Continue adding meaningful tests for behavior changes, but leave their broad
  execution and the full quality gate to the user. Clearly distinguish checks
  actually run from checks still pending; never claim unrun tests passed.
- Provide the exact local validation command and any necessary device steps at
  handoff. When diagnosing user-run failures, request the failing check and relevant
  error excerpt rather than the entire log.
- Resolve material UI and workflow choices before substantial implementation.
  Apply routine fixes autonomously within the agreed scope.

## Termux device commands

- Begin user-facing command blocks with `git switch <branch_name>`, using the actual intended branch.
- Use Termux's `$TMPDIR` for temporary files and diagnostic logs; never use `$HOME` or hardcoded `/tmp` for temporary output.
- When asking the user to paste diagnostic output, provide a command that copies
  the relevant output with `termux-clipboard-set`. Keep clipboard output focused
  on the requested evidence. Use `termux-clipboard-get` when reading clipboard
  content is needed.

## Discuss major changes before implementation

The user requires discussion and explicit agreement before major changes, including
architecture redesigns, separate packages or distributions, new dependencies,
build/install changes, public API changes, and substantial workflow changes.
Explain the proposed scope and consequences first, then wait for the user's
answer. Do not treat an unanswered preference question as authorization. Routine
fixes within an agreed scope can proceed. Apply this preference in every Codex
session working on this repository.

## Confirm branch creation with the user

- Before creating or switching to a new working branch for a task, ask the user
  whether to open a new branch or continue on the current branch. Recommend a
  descriptive branch name when a new branch would be appropriate.
- Wait for explicit user approval before creating the branch. Do not treat a
  general request to implement a feature as automatic permission to branch.
- If the user chooses the existing branch, respect that choice and verify the
  active branch before making changes. Never silently modify `master`.
- This approval is separate from any required discussion of major changes.

## Track every development branch in Linear

- Every feature, fix, or other task-specific development branch must have a
  corresponding Linear issue in the appropriate project. Search for an existing
  issue first; create one if none exists and the task scope is clear.
- Before creating an approved branch or starting work on an existing branch,
  record the repository name, exact branch name, objective, and acceptance
  criteria in its Linear issue. Link the pull request when available.
- Maintain exactly one Linear task per task-specific development branch by
  default. Track additional work within that issue's checklist rather than
  creating separate tasks for the same branch. Any exception requires explicit
  user approval and a documented rationale in the affected Linear issues.
  Multiple branches may support one issue when their repository and branch
  references are explicitly recorded.
- Keep implementation progress, blockers, validation evidence, and branch
  retirement or merge status current at meaningful milestones. Mark Done only
  after verification and user approval.
- This tracking requirement does not authorize creating or switching branches.
  Obtain explicit user approval first. Long-lived default branches are not
  separate tasks; track substantive work on them in the relevant Linear issue.
- If Linear is unavailable, report the missing tracking information at handoff
  and reconcile it when access returns. Do not invent issue identifiers.

## Keep Linear feature issues current

- For meaningful progress on a feature branch, find its corresponding Linear issue
  and update the existing issue rather than creating a duplicate. Use the
  repository-and-branch reference and linked PR to identify the issue; if no
  confident match exists, report that instead of guessing.
- Update Linear at substantial milestones: completed implementation slices,
  significant design decisions, newly discovered blockers, validation results,
  or material changes in scope. Do not post an update for every minor commit.
- Maintain the issue's implementation checklist as the work evolves. Check off
  items only when completed and supported by actual work or test evidence; add
  newly discovered tasks without discarding prior context or history.
- Distinguish tests actually run from tests pending or failing. Include concise
  commit or PR references when useful, and preserve outstanding verification
  steps in the issue.
- Never mark an issue Done just because code was pushed or a PR was merged.
  Leave final completion to explicit verification and user approval.
- If Linear access is unavailable, report the pending update at handoff; do not
  claim the issue was updated or block code progress solely on tracking.

## Codex execution and CI cost policy

This section governs development-agent execution and overrides conflicting
validation instructions elsewhere in this file.

### Agent responsibilities

- Application architecture and implementation, interface contracts, unit and
  integration test development, static review of source, tests and diffs,
  documentation, focused commits and publication to the authorized branch.
- Write meaningful tests alongside changes; leave execution to the maintainer
  unless specifically authorized.
- Report limitations, outstanding validation and exact maintainer validation
  commands at handoff.

### Maintainer responsibilities

- Forge CI execution, remote workflow monitoring and review of CI results.
- Full quality-gate execution, physical hardware validation, final integration
  acceptance and merge authorization.

### Prohibited activities without specific maintainer authorization

Development agents must not:

- Run tests, builds, lint, formatting checks, type checks, benchmarks or validation
  scripts in the Codex cloud VM, including indirect execution through Make,
  Gradle, npm, shell scripts, pre-commit hooks or other wrappers.
- Install dependencies solely to execute validation. Dependencies required for
  implementation must be justified separately.
- Modify Forge CI configuration or infrastructure, GitHub Actions workflows,
  quality policies or validation requirements.
- Manually trigger remote CI workflows, poll or monitor workflow status, wait
  for remote completion, download or analyze remote CI logs, or troubleshoot
  remote CI infrastructure.
- Create commits solely to retrigger CI or block implementation delivery on
  CI completion.

Use a plain Git push when publication is authorized. The normal quality
workflow runs only read-only, changed-file micro checks on a push. A push
does not authorize the agent to run a local suite, invoke `forge-ci quality
--push`, or dispatch full CI.
General requests to implement, fix or verify functionality do not authorize
additional CI or Codex VM validation work. Authorization must cover the specific
execution or CI activity. Static review of source code, tests and diffs is permitted.

Report unexecuted checks as pending maintainer validation. Distinguish
implementation completion from final integration acceptance. Never claim
unexecuted tests or unverified workflows passed.

## Asynchronous CI and draft PR policy

- Open draft PRs early when useful and authorized; continue implementation
  without waiting for routine CI runs.
- Automatic workflows retain their existing configuration. The maintainer owns
  execution, monitoring, failure investigation and review of required checks.
- Draft PRs get fast unit tests; full quality checks run when marked ready for
  review and on subsequent ready-PR updates, according to existing workflows.
- Deliver implementation without waiting for CI. Final merge readiness requires
  maintainer-confirmed required checks for the latest commit. Never merge with
  failing required checks or without explicit authorization.

## Termux diagnostic output and clipboard

- For Termux diagnostics intended for chat, display the **actual stdout and stderr** and copy the output, not the command text, using `termux-clipboard-set`.
- **Use temporary diagnostic files in Termux's `$TMPDIR` exclusively.** Create unique paths with `mktemp`; never use `$HOME`, `$PREFIX/tmp`, or hardcoded `/tmp` for temporary diagnostic output. If `$TMPDIR` is unset, report the problem rather than silently choosing another directory.
- Remove temporary diagnostic files after display and clipboard copying. Use persistent paths in `$HOME` only when the user explicitly requests saved captures, recordings, or logs.
- For SSH/VPS diagnostics initiated from Termux, capture stdout and stderr on the local Termux device in `$TMPDIR`, display the output, and copy it with the local `termux-clipboard-set`. Account for interactive sudo authentication and preserve the remote command status. Do not assume Termux commands or its temporary directory exist on the remote host.
- Ordinary non-hardware diagnostics may use `2>&1 | tee >(termux-clipboard-set)`, but pipelines can obscure exit codes. Prefer sequential temporary-file logging when command status matters.
- **Never attach live clipboard pipelines to USB-sensitive commands** such as `termux-usb` handoff or RTL-SDR capture. They have caused USB handoff to hang.
- For USB-sensitive commands, wait for the hardware command to finish before displaying the log and calling `timeout 5 termux-clipboard-set`. Preserve the hardware command's original exit status.
- Generic USB-safe example:
  ```bash
  LOG="$(mktemp "${TMPDIR:?TMPDIR must be set}/diagnostic.XXXXXX")" || exit 1
  trap 'rm -f "$LOG"' EXIT
  hardware_command > "$LOG" 2>&1
  STATUS=$?
  cat "$LOG"
  echo "Hardware exit status: $STATUS"
  timeout 5 termux-clipboard-set < "$LOG"
  echo "Clipboard exit status: $?"
  exit "$STATUS"
  ```
- For libSDRForge IQ captures, prefer `bash scripts/run_rtlsdr_termux_logged.sh examples/rds_iq_replay.py capture --frequency 94.7 --seconds 3 --acquisition-mode async --output "$HOME/probe.iq"` in the libSDRForge repository; this deliberately saved IQ capture is not a temporary log. Do not wrap the launcher in a live clipboard pipeline.
- Finish Termux:API GPS lookup before USB-authorized capture; never expose GPS coordinates in diagnostic logs by default.
- Termux RTL-SDR acquisition must use **async** mode, never sync.

### Shared clipboard diagnostics

- Prefer the installed Forge CI v0.8.0 `forge-clipboard` command for cross-platform diagnostic copying. Do not duplicate clipboard backend detection in scripts.
- Display actual stdout and stderr, use a temporary file outside the home directory, and preserve the original command exit status independently of clipboard success.
- For USB-sensitive commands, copy only after the hardware command finishes. Use `termux-clipboard-set` as the Termux fallback when Forge CI is not installed.

### In-progress merge safety

- Before running or recommending `git switch`, check for an unfinished merge using `git rev-parse -q --verify MERGE_HEAD`. If a merge is in progress, do not switch branches or pull; remain on the current branch and inspect `git status`.
- This rule overrides the normal requirement to include `git switch` and `git pull --ff-only` before testing. Resolve and complete the existing merge first, or obtain explicit approval before aborting it. Never automatically reset, stash, or discard merge work to permit a branch switch.
