# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Queue worker presentation requests and host the selected Android surface."""

from dataclasses import replace
from threading import Lock

from apps.orcUi.adapters.waydroid_surface_player import WaydroidSurfacePlayer
from apps.orcUi.theme_runtime import theme_bundle
from frontends.tk.media.android_app_screen import AndroidAppScreen
from frontends.x11.waydroid_window_embedder import WaydroidWindowEmbedder
from ui.navigation.android_app_view_if import AndroidAppViewRequestHandlerIf, AndroidAppViewState


class AndroidAppView(AndroidAppViewRequestHandlerIf):
    """! @brief Keep Tk calls on the UI thread and reject completions after shutdown."""

    def __init__(
        self,
        app,
        *,
        map_runtime,
        map_platform,
        map_presentation=None,
        player=None,
        window_embedder=None,
        preserve_external_window=True,
        visibility_changed=None,
        screen_label="ANDROID_APP",
        navigation_label=None,
        persistent_session=False,
        close_action=None,
        saved_destination_action=None,
        on_present=lambda: None,
        experience_handler=None,
        prepare_app=None,
        full_width_apps=False,
    ):
        """! @brief Bind Android presentation and lifecycle actions to the application shell.
        @param self Instance of AndroidAppView.
        @param app Integrated ORC shell receiving the screen or runtime binding.
        @param map_runtime Runtime that owns map renderer lifecycle.
        @param map_platform Map platform state and request contract.
        @param map_presentation Map presentation binding used to manage the mounted map.
        @param player Adapter owning or borrowing the external surface.
        @param window_embedder Adapter owning external window attachment to the Tk host.
        @param preserve_external_window Whether to detach the borrowed window without closing
            its process.
        @param visibility_changed Callback reporting when the Android host becomes visible or
            hidden.
        @param screen_label Label for the Android host screen.
        @param navigation_label Label used when registering navigation for the view.
        @param persistent_session Whether the Android session survives ordinary screen changes.
        @param close_action Callback for explicitly retiring the Android surface.
        @param saved_destination_action Callback initiating navigation to a shortcut
            destination.
        @param on_present Present the requested Android surface with its configured placement.
        @param experience_handler Sink for semantic navigation experience requests.
        @param prepare_app Callback preparing the requested Android package before presentation.
        @param full_width_apps Package identifiers that must use the full-width Android surface.
        """
        self._app = app
        self._lock = Lock()
        self._closed = False
        self._generation = 0
        self._visibility_changed = visibility_changed
        self._screen_label = screen_label
        self._saved_destination_action = saved_destination_action
        self._on_present = on_present
        self._prepare_app = prepare_app
        self._full_width_apps = full_width_apps
        self._state = AndroidAppViewState()
        self._player = player if player is not None else WaydroidSurfacePlayer()
        self._screen = AndroidAppScreen(
            screen_label.lower().replace("_", "-"),
            app,
            title="Android app",
            player=self._player,
            default_target="android",
            window_class=self._player.window_class,
            back_action=lambda: app.navigate_to("NAVIGATION"),
            theme_bundle=lambda: theme_bundle(app.theme_mode),
            theme_request_handler=self._player,
            preserve_external_window=preserve_external_window,
            keep_player_on_hide=persistent_session,
            close_action=close_action,
            surface_geometry=self._player,
            window_embedder=window_embedder
            if window_embedder is not None
            else WaydroidWindowEmbedder(),
            window_name=lambda: getattr(self._player, "window_name", None),
            map_runtime=map_runtime,
            map_platform=map_platform,
            requests=self,
            experience_handler=experience_handler,
            map_presentation=map_presentation,
            breadcrumb=lambda name: app.set_breadcrumb("NAV", name),
        )
        options = {"navigation_label": navigation_label} if navigation_label is not None else {}
        app.register_screen(screen_label, self._screen, show_in_navigation=False, **options)

    def request_show_android_app(self, app_name="Android app", package=""):
        """! @brief Present the running Android app without taking ownership of its runtime.
        @param self Instance of AndroidAppView.
        @param app_name Display name of the Android application.
        @param package Android package identifier.
        """
        with self._lock:
            if not self._closed:
                navigation_app = package == "com.waze"
                state = AndroidAppViewState(
                    app_name.strip() or "Android app",
                    package,
                    expanded=navigation_app or self._full_width_apps,
                    can_split=not navigation_app and not self._full_width_apps,
                    can_navigate_saved_destinations=navigation_app
                    and self._saved_destination_action is not None,
                    navigation_mode_controls=navigation_app,
                )
                self._generation += 1
                generation = self._generation
            else:
                return
        revision = self._app.navigation_revision
        self._app.dispatch_ui(lambda: self._show(state, generation, revision))

    def _show(self, state, generation, revision):
        if (
            self._closed
            or generation != self._generation
            or revision != self._app.navigation_revision
        ):
            return
        self._state = state
        if self._prepare_app is not None:
            self._prepare_app(state.package)
        self._screen.present(state)
        self._on_present()
        self._app.navigate_to(self._screen_label)

    def request_toggle_android_app_expanded(self):
        """! @brief Toggle between equal map/app panes and the full-width app view.
        @param self Instance of AndroidAppView.
        """
        if not self._closed and self._state.can_split:
            self._state = replace(self._state, expanded=not self._state.expanded)
            self._screen.present(self._state)

    def request_navigate_saved_destination(self, key):
        """! @brief Navigate the active Waze session to ORC's saved Home or Work.
        @param self Instance of AndroidAppView.
        @param key Saved destination key, home or work.
        """
        if not self._closed and self._saved_destination_action is not None:
            self._saved_destination_action(key)

    def close(self):
        """! @brief Reject queued presentation and release the currently owned surface.
        @param self Instance of AndroidAppView.
        """
        with self._lock:
            if self._closed:
                return
            self._closed = True
        if self._visibility_changed is not None:
            self._visibility_changed(False)
        self._screen.close_session()

    def request_close_android_app(self):
        """! @brief Release this view's retained surface without shutting down the view.
        @param self Instance of AndroidAppView.
        """
        if not self._closed:
            with self._lock:
                self._generation += 1
            self._screen.close_session()

    def request_set_android_app_visible(self, visible):
        """! @brief Scope optional location forwarding to the embedded app's visibility.
        @param self Instance of AndroidAppView.
        @param visible Whether the owned surface is visible.
        """
        if not self._closed and self._visibility_changed is not None:
            self._visibility_changed(visible)
