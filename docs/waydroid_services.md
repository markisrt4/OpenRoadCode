# Waydroid services on Linux desktops

These services separate the Android runtime from the ORC UI. They currently
support native Wayland and X11 desktops, including the
[VM workflow](waydroid_vm.md). They are not the Termux/scrcpy workflow. A packaged
production image can use this lifecycle, but hardware graphics/input and real GPS
delivery still need validation on the target.

## Pi 5 installer option

In `scripts/installers/host_setup_tui.sh`, select **rpi5**, then **Navigation →
Waydroid for native Waze/apps**. This is opt-in; selecting every capability on
Pi does not enable Waydroid. The same option is available for `linux-dev`.
The command-line equivalent is:

```bash
bash scripts/installers/host_setup.sh --target rpi5 --feature waydroid
```

Use a supported 64-bit Linux desktop with a running user systemd session
and a 4 KiB kernel page size. On Pi 5, verify with `getconf PAGESIZE`
(expected: 4096). The installer
checks Binder support and attempts to load `binder_linux`; it does not replace
your kernel. Configure the official Waydroid repository for your distribution
before installing if its package is unavailable. The installer preserves existing
Android data, initializes a default Android image when absent, and installs the
existing user services and scoped privileged helper. It does not install Waze
or launch ORC. Pi 5 graphics, input and GPS still require hardware acceptance.

From the Wayland or X11 desktop, start the runtime explicitly after installation:

```bash
bash development/debian/start_waydroid_services.sh
./runOrcUi
```

The service prepares the bridge, authorizes this user's ADB key, and applies
kiosk settings. Install Waze inside Android and complete its first-run prompts.
Host location forwarding is optional. Enable it from the desktop account after
Android starts, then grant the apps you use permission to access location:

```bash
git switch feature/android-integration
python3 -m scripts.setup_waydroid_location enable
```

An existing location configuration remains opted in after upgrade. Android and
ORC start independently when the configuration is absent or location setup
fails. ORC reads the selected Waydroid serial and consent while running. A
retained Waze session continues to receive fresh fixes while its view is hidden.
Browser-sourced fixes still require browser consent. After its first fix, the
permission page refreshes every two seconds and switches to approximate
location if high-accuracy acquisition times out. ORC expires a host fix after
ten seconds without a fresh sample. If **Settings → Location** reports expiry,
open the permission page and check whether the browser is still returning fixes.
Cached, stale, invalid and
simulated fixes cannot be injected. ORC checks the guest identity and its mock
GPS attribution tag before updating or removing the provider. Android's shell
API does not combine the ownership check and mutation into one transaction.
Use only one host location injector for a guest.

## Install or upgrade

Close ORC and stop the old manually managed session/display first. The installer
needs sudo once; normal service startup uses a scoped noninteractive helper.

```bash
git pull --ff-only
bash development/debian/waydroid_vm.sh stop
bash development/debian/waydroid_services.sh install
bash development/debian/start_waydroid_services.sh
```

Installation writes user units, an XDG desktop-login entry, a root-owned helper
at `/usr/local/libexec/openroadcode-waydroid-prepare`, and a per-user sudo rule.
It enables the existing `waydroid-container.service` at boot. It preserves Android
images, apps, accounts, ARM translation and data. It does not launch ORC or the
user runtime during installation. The final command above explicitly starts the
runtime from the current desktop. A legacy/unowned Weston must be stopped from
its original terminal; the service will not adopt or kill it.

The helper accepts only four fixed operations: start the container, prepare its
network/ADB/kiosk, and configure location for Android's root or shell identity.
It imports only Python's standard library in isolated mode and executes no code
from the checkout as root. Network rules are scoped to the discovered Waydroid
subnet/bridge; existing firewall rules and other ADB devices are preserved. The
public key is validated and added without replacing other authorized keys.
ADB authentication remains enabled. The grant allows this desktop account to
perform these operations on the local Waydroid container without a password;
it does not grant arbitrary shell or systemctl access.

The user units reference this checkout and its current Python interpreter.
Keep that location/venv available. Rerun install after moving the checkout,
changing interpreters, or pulling helper/unit changes, then restart the runtime
explicitly. The root-owned helper is a copy; a Git pull alone cannot upgrade it.
Existing ORC autostart preferences are preserved on upgrade.
Before upgrading an already installed service, stop its target and runtime with
`systemctl --user stop openroadcode-session.target openroadcode-waydroid.service`
instead of the manual VM stop command above. The installer refuses to replace
the helper while the user runtime is active.

## Start ORC separately or opt in to autostart

```bash
systemctl --user start openroadcode-ui.service
```

You can instead use `./runOrcUi` manually; do not run a second UI while its service
is active. To opt in to starting ORC at desktop login:

```bash
systemctl --user enable openroadcode-ui.service
```

The installer also accepts `install --autostart-orc` for image provisioning.
Disabling that unit removes ORC autostart without disabling Waydroid.

At login the XDG entry imports the available `WAYLAND_DISPLAY`, `DISPLAY` and `XAUTHORITY` into the user
manager and queues `openroadcode-session.target` without blocking the desktop login. This also supports X11 desktops
that do not automatically activate systemd's `graphical-session.target`.
No linger, graphical root process, hard-coded `:0`, or manual sudo refresh is
required. The dedicated Wayland socket defaults to `wayland-orc`, separate from the parent compositor; a conflicting compositor
causes a visible service failure rather than being replaced.

## Lifecycle and readiness

- The existing system service owns the Android container.
- `openroadcode-waydroid.service` owns the Weston kiosk, user Android session and
  readiness supervisor. It verifies Android boot, current networking, authorized
  ADB, the Waydroid device identity and retained location permissions before
  sending systemd `READY=1`, including installed Waze's fine/coarse permissions.
  It discovers the address directly inside the
  container, even when `waydroid status` omits it.
- `openroadcode-ui.service` starts independently of that readiness check. It can show
  ORC's own map while Android initializes or if Waydroid fails. Restarting or stopping ORC leaves Waze/Android
  running. Android location forwarding currently belongs to ORC, so it resumes
  when ORC restarts and receives a fresh host fix.

The runtime checks owned processes, compositor readiness, container/session
state, Android boot completion and the activity service every ten seconds.
It checks ADB and attempts a
reconnect to only the selected device, and fails if it cannot recover. Systemd
permits three startup attempts within five minutes. A runtime restart closes the
Android session and its apps; it does not erase data or restart the host ADB
server. UI restarts have their own bounded retry policy.

Readiness means the runtime is ready. Location transport is reported separately. Browser consent or
a real live GNSS source is still needed; this does not fabricate a position or
declare Waze has acquired GPS. The service never stores coordinates in its
readiness configuration or journal messages.

## Status, recovery and shutdown

```bash
systemctl --user status openroadcode-waydroid.service openroadcode-ui.service --no-pager
journalctl --user -u openroadcode-waydroid.service -n 60 --no-pager
```

For a diagnostic snapshot without restarting services or resetting ADB:
The snapshot includes systemd lifecycle state, restart count, readiness timestamps
(monotonic microseconds), and memory/CPU counters when available. Unavailable
counters do not imply zero usage.

```bash
python -m scripts.waydroid_diagnostics
sudo -v
python -m scripts.waydroid_diagnostics --include-logs
```

The second invocation includes optional private logs. Review output before
sharing; logs may contain identifying or sensitive information.

Weston/session stage output also remains in
`~/.local/state/openroadcode/waydroid-vm/`. After fixing a startup failure:

```bash
systemctl --user reset-failed openroadcode-waydroid.service
systemctl --user restart openroadcode-waydroid.service
```

To restart only ORC, preserving Waze:

```bash
systemctl --user restart openroadcode-ui.service
```

To stop the user runtime and UI together:

```bash
systemctl --user stop openroadcode-session.target
```

The system container remains warm. For a full Android shutdown, stop the user
target first, then `sudo systemctl stop waydroid-container.service`. Do not run
the manual VM start/stop commands concurrently with the service; both use the
same runtime lock. Stopping/restarting the service cleans only its owned session
and display. A failed manual-runtime ownership check leaves that runtime alone.

To uninstall:

```bash
bash development/debian/waydroid_services.sh uninstall
```

This stops/removes this user's units, login entry and sudo grant. It preserves
the shared root helper, system container service and Android data for other
users/workflows. Existing location configuration can be reversed separately
with `python3 -m scripts.setup_waydroid_location disable` while Android is running.

After a Waydroid runtime restart on X11, reopen Waze or the POI app to attach
the replacement Weston surface. ORC checks the managed kiosk marker, socket and
window identity during attachment. If the compositor is still starting or more
than one Weston window is present, the Android view remains unavailable and
the rest of ORC can still be used.

## System diagnostics and host audio

Open **System → Android** to see Waydroid service and location transport health.
Compositor, Android boot and ADB readiness reflect the service's latest
supervision cycle. The container service and ORC's Waydroid user service have
separate systemd accounting scopes. A distribution may report some or all
container usage outside its service unit. CPU time is cumulative per service
activation and is displayed in seconds. Disabled, uninstalled and unreadable
services are shown without invoking sudo.

Waydroid uses the desktop session's native Pulse socket at
`$XDG_RUNTIME_DIR/pulse/native` or the directory selected by
`PULSE_RUNTIME_PATH`. On the Pi this is normally `pipewire-pulse`. A Linux
desktop using PulseAudio uses the same local transport. ORC's existing default
sink selection, volume and mute controls apply to the host output. The Android
tab reports whether the host socket accepts connections and, when available,
the default host sink. Check the host mixer for the actual playback stream
when validating a particular Android image.

Keep the desktop audio server's socket activation enabled where supported so
the listener survives daemon restarts. Waydroid binds a socket inode at guest
startup. If the host audio service was missing at that point or replaces the
socket, reopen Android after restoring the host audio session. Restart the
Waydroid runtime from the desktop when a guest still has the stale socket
mount. The audio check does not trigger an Android restart or start a second
audio transport. Switching outputs while a stream is already playing remains
subject to the host's PipeWire or PulseAudio stream policy.

Waze announcements share the Android audio output with other Android audio.
The host stream provides no reliable announcement start and end events. ORC
leaves ongoing radio and music levels alone. Announcement-level ducking
requires a trusted Android-side signal with matching start and end events.

## Install apps from ORC

Open **Navigation → Places → Android apps** to see installed catalog apps in
**Food & Drink** and **Public Transportation**. Tap a tile to open the app.
To install another app, choose **Get Android apps**, select an app, and press
**Open in Google Play**. Use the Android Play Store to confirm installation, or
open the app there if it is already installed. Availability depends on the
signed-in Google account, region and Waydroid image.

## Validation

Focused checks:

```bash
python -m pytest -q scripts/unit_test/test_waydroid_service.py scripts/unit_test/test_waydroid_vm.py scripts/unit_test/test_setup_waydroid_location.py
```

On the VM, validate installation and startup without cached sudo credentials,
restart ORC while Waze is navigating, stop/start the user target, then log out/in
and reboot. Confirm no duplicate Weston, the kiosk remains unlocked, ADB reports
`device`, and Waze receives a fresh host location. Command-fake tests and unit
syntax checks do not establish those device results. Full quality-gate and
target-device validation remain pending before production rollout.
