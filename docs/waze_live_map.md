# Historical experiment: Waze Live Map

ORC now uses **native Android Waze only**. The browser experiment below is
retained as historical documentation; the Waze entry no longer opens this web
panel or falls back to it. See [native setup and current location](waze_android_investigation.md#current-integration-native-waze-only).

The **Waze** button at the right of Navigation’s top row opens the official
full Waze Live Map (`https://www.waze.com/live-map`) in an ORC-owned browser
panel. It uses the existing X11 browser hosting, with a separate browser
profile and a Back action to Navigation. It does not add a left-sidebar entry.
Leaving the screen, entering offline mode,
or closing ORC stops the browser and cancels pending launches.

This requires an online connection, an existing supported Chromium/Chrome setup,
X11 and `xdotool`, as used by ORC's browser media panels. Raspberry Pi 5 rendering
and touchscreen behavior still need device validation. Native Wayland embedding
is not provided; use the existing ORC X11 session.

Configure `[apps.waze]` in `config/applications.toml` (Linux/Pi) or
`config/applications.termux.toml` (Termux). The default opens the full Live Map
so its **Driving directions** controls are available. Existing custom URLs remain
respected; the old compact embed URL can still be configured explicitly.
Set `enabled = false` to remove the button. Existing custom application
configs without a Waze entry continue to work without a Waze screen.

Waze receives ORC's live GPS position while its screen is open. A local-only
Chromium control connection on port 9224 supplies the browser geolocation API
and grants location access to the Waze page. This avoids depending on Linux
Chromium's location provider to obtain Android GPS in Termux. It shares your
position with Waze; it does not send ORC routes or POIs or extract Waze data into
MapLibre. Location forwarding stops when the screen is hidden or closed.

Only future live, noncached fixes from ORC's navigation stream are used. Invalid
or unavailable fixes clear browser location, and fixes expire after ten seconds
without an update. A map center or cached startup position is never used as a GPS fix.
The bridge uses a conservative 50 m accuracy estimate because this stream carries
position without measured accuracy. Waze can still show unavailable location if
ORC has no live fix; verify the Android sensor bridge/navigation service first.

The local browser integration has been exercised in headless Chromium with a
local test page, including moving fixes, invalidation and connection teardown.
The actual Waze page and Android/Termux integration still need device validation.

This is an online traffic/map experiment, not the mobile Waze app or voice-guided turn-by-turn navigation.
Enter an origin and destination under **Driving directions** to preview routes.
Starting navigation on a phone is a separate Waze mobile-app action.

This experimental browser host preserves Waze's presentation. The full website
is distinct from the [documented iframe](https://developers.google.com/waze/iframe/):
iframe documentation does not establish permission to host the full website in
a desktop application. Waze's terms still apply; this experiment does not settle
that licensing question.

## Try on Termux or the Pi

From the repository checkout:

```bash
git switch feature/waze-live-map
./runOrcUi
```

Open **Navigation**, then select **Waze** at the top right while online. Check that the map loads, pan/zoom work by touch,
resizing stays inside ORC, and Back returns Navigation. Confirm **Driving
directions** is visible, enter a starting point and destination, and select a
route preview. If the page is cramped, check its responsive layout at the device
resolution. Reopen the screen repeatedly,
switch to Navigation, then toggle offline while Waze is open: its browser should
close, and normal ORC navigation should continue. Re-enable online and reopen
Waze, tap its location control and confirm it uses your live position. Move with
an active GPS fix and confirm updates. Then close ORC and check that the Waze
browser exits. If location still fails, distinguish an absent ORC GPS fix from
Waze refusing browser geolocation; browser consent alone does not establish that
Android GPS is reaching Linux Chromium.

Focused portable validation:

```bash
git switch feature/waze-live-map
python -m pytest apps/orcUi/composition/unit_test/test_waze.py apps/orcUi/frontend/tk/unit_test/test_waze_toolbar.py controllers/navigation/unit_test/test_waze_location_player.py protocols/chromium/unit_test/test_chromium_devtools_session.py -q
python ci/check_ui_boundaries.py
```

Full validation remains pending the user-run quality gate before merge.

## Routing controls and browser startup

The compact embed searches for an address and places a pin. Waze documents a
link in the lower-left corner leading to search/routing options. The full
[Live Map](https://www.waze.com/live-map) exposes **Driving directions** for
origin/destination route previews; starting navigation uses the mobile app.
A destination pin in the embed alone does not mean that driving navigation has
started. The default now opens the full Live Map directly in the managed ORC
panel, avoiding the compact embed's extra routing link.
See [Waze embed documentation](https://developers.google.com/waze/iframe/) and
[Waze desktop drive planning](https://support.google.com/waze/answer/6378906?co=GENIE.Platform%3DDesktop&hl=en-GB).
Device validation should confirm Driving directions is accessible at the actual
Termux/Pi screen size and that selecting a route stays usable inside the panel.

Configured browser applications now identify surviving browser processes by the
literal, bounded `--user-data-dir` argument, rather than the initial URL. Waze's
query-string punctuation must not be interpreted as process-search regex syntax,
and navigation to another URL must not make the managed browser disappear from
ORC's lifecycle tracking. Cleanup waits up to one second for the dedicated profile
processes to exit before allowing another launch. If they remain, ORC reports the
failure instead of racing the existing profile. Failed window embedding also
stops the spawned browser instead of leaving a loose window holding the profile.

A real headless Chromium check exercised surviving-profile discovery after losing
the launch handle and changing the recorded URL, then fallback shutdown. This
fixes a reproducible ownership problem; it does not prove the specific cause of
a device's exit status 3. That exit remains an error and is not silently treated
as a successful launch. If it recurs, the referenced browser log is needed to
distinguish profile contention from another browser startup failure.

Focused lifecycle validation:

```bash
git switch feature/waze-live-map
python -m pytest apps/launchers/unit_test/test_browser_launcher.py apps/launchers/unit_test/test_browser_app_factory.py apps/orcUi/composition/unit_test/test_waze.py -q
```

## Full-page location permission

The managed browser starts directly at the configured Waze URL. Its retained
local control connection installs the geolocation provider, theme and permission,
then reloads the page once so startup scripts see those settings. Later route
and theme changes do not reload the page.

A graphical Chromium test reproduced the failed blank-page approach:
`--app=about:blank` opened `chrome://newtab/` rather than the expected target.
That left the bridge waiting indefinitely and could embed an ordinary New Tab
window. The direct-URL startup removes that dependency. Launch now waits up to
eight seconds for the Waze control connection and reports failure/cleans up
instead of reporting an unrelated or uncontrolled window as ready.

The connection remains attached across route/query changes and Chromium's
transient empty URL during same-page navigation. Closing it on every URL change
revoked the session's permission and could produce Waze's location-denied toast.
A confirmed navigation to another origin or leaving the Waze screen still closes
the connection. Missing or stale ORC fixes still mean location unavailable; they
are never replaced with a guessed current location.

A real graphical Chromium/local-page test exercised two launch/embed/close
cycles on an Xorg dummy display, including GPS permission, same-origin route
changes and live theme changes without losing the embedded window. The actual
Waze website on Termux and Pi still requires device validation:
restart ORC, open Navigation → Waze, allow the page to load, then choose **Your
location** for the starting point. Change the destination and confirm location
continues working. If there is no live ORC GPS fix, obtain one before this check.

## ORC light/dark theme

Waze follows ORC's existing theme toggle. Composition supplies the current browser
color preference, and the retained browser connection updates
`prefers-color-scheme` plus Chromium's automatic dark-page rendering. Dark enables
the automatic rendering override; light explicitly disables it. Updates apply
within the browser polling interval (normally one second), including on first
load and after reopening the screen.

A toolkit-independent `BrowserThemeRequestHandlerIf` lets the Waze screen request
an in-place update instead of restarting the browser. Current search/route state
and GPS permission stay attached. Existing browser media screens retain their
restart behavior unless supplied this optional handler.

If Chromium does not implement the experimental auto-dark command, the bridge
logs that limitation and continues GPS plus supported color-preference controls.
A real Chromium/local-page check verified the media preference and screenshot
background changing from dark `(18,18,18)` to light `(255,255,255)` without page
reload or GPS disconnection. Actual Waze map tiles, route colors and text contrast
still need device verification; browser dark rendering is not Waze mobile's native
night-map theme.

On the device, open Waze, select a destination, and toggle ORC between dark and
light. Confirm both directions repaint while the chosen destination and current
location remain available. Leave Waze, change ORC's theme, and reopen it to check
the initial preference as well.


## Destroyed X11 clients

An embedded application can exit before ORC detaches or resizes its cached X11
window ID. Detach now checks that the client exists, clears ownership first,
and stops if reparenting fails; it does not cascade into an unmap of the same dead
window. Resize also drops dead IDs. Errors from these expected races are captured
instead of being printed to the terminal. An initial resize failure makes the
embedder retry another window instead of declaring the vanished client ready.

The graphical test explicitly closed Chromium before detaching its window and
verified clean recovery. On Termux, restart ORC, open Waze, leave and reopen it,
then change route and theme. Check that the full Waze page loads rather than New
Tab and that repeated close/reopen does not emit `BadWindow` errors.

Focused regression validation:

```bash
git switch feature/waze-live-map
python -m pytest controllers/navigation/unit_test/test_waze_location_player.py frontends/x11/unit_test/test_x11_window_embedder.py apps/orcUi/composition/unit_test/test_waze.py -q
```


For the native Android alternative, see the
[Termux/Pi 5 Android Waze investigation](waze_android_investigation.md).


## Android application acceptance

From Navigation, confirm Home, Work and a POI reach native Waze with their actual
coordinates. Repeat with a route active and with offline mode enabled. While
Waze is navigating, visit Home and open a POI app, then return to Waze before
explicitly closing it. The close action should leave any other Android app and
the runtime running. Recheck the route after interrupting ADB and restarting
the Waydroid user service.

The POI app catalog includes ordering apps, Shell, ChargePoint, ParkMobile and
Organic Maps. A cataloged app opens to its usual entry point. Launcher and
Play Store availability depend on the Android image, region and account. The
Open / Install App action explicitly hands off to Android. Waze destination
intents remain the coordinate-specific navigation handoff.

On the Raspberry Pi Touchscreen 2 at 1280×720, exercise pan, pinch, clipping,
fullscreen, split view, rotation and Android keyboard/text entry. Cold-start
the runtime behind ORC and watch for Weston foreground flashes, then repeat
with Termux/scrcpy on its own device. Physical compositor, GPU, touch,
navigation-announcement playback and audio recovery are acceptance checks
tracked with MAR-85.
