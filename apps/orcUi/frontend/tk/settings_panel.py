# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Render vehicle, update, and installed feature settings in the ORC settings screen."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from apps.orcUi.theme_runtime import theme_bundle as packaged_theme_bundle
from common.units import UnitSystem
from ui.automotive.vehicle_configuration import EngineInductionType, VehicleConfiguration
from ui.navigation.host_location_ui_if import HostLocationRequestHandlerIf, HostLocationState
from ui.navigation.saved_places_settings_if import SavedPlacesSettingsRequestHandlerIf
from ui.radio.radio_visualization_config import RadioVisualizationSettingsIf
from ui.radio.receiver_settings_if import ReceiverSettingsIf
from ui.radio.rf_hardware_config_if import RfHardwareConfigIf
from ui.system.audio_settings_if import AudioSettingsIf
from ui.theme import ThemeBundle, ThemeMode
from ui.ui_widget import UiWidget

from .audio_settings_panel import AudioSettingsPanel
from .receiver_settings_panel import ReceiverSettingsPanel
from .rf_settings_mixin import RfSettingsMixin
from .saved_places_settings_panel import SavedPlacesSettingsPanel
from .shell_metrics import FONT_BODY, FONT_CONTROL, FONT_SMALL


class SettingsPanel(RfSettingsMixin, tk.Frame, UiWidget):
    """! @brief Top-level OpenRoadCode settings surface."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        vehicle_configuration: VehicleConfiguration,
        on_vehicle_configuration_changed: Callable[[VehicleConfiguration], None],
        unit_system: UnitSystem,
        on_unit_system_changed: Callable[[UnitSystem], None],
        on_back: Callable[[], None],
        theme_bundle: ThemeBundle | None = None,
        host_location_handler: HostLocationRequestHandlerIf | None = None,
        rf_hardware_config: RfHardwareConfigIf | None = None,
        rf_visualization_settings: RadioVisualizationSettingsIf | None = None,
        receiver_settings: ReceiverSettingsIf | None = None,
        audio_settings: AudioSettingsIf | None = None,
        host_location_state: HostLocationState | None = None,
        saved_places: SavedPlacesSettingsRequestHandlerIf | None = None,
        performance_overlay_enabled: Callable[[], bool] | None = None,
        on_performance_overlay_changed: Callable[[bool], None] | None = None,
        configure_spotify: Callable[[], None] | None = None,
    ) -> None:
        """! @brief Build available settings pages. @param self View. @param parent Tk widget that owns the panel.
        @param vehicle_configuration Vehicle configuration used for presentation and units.
        @param on_vehicle_configuration_changed Callback invoked for the vehicle configuration
            changed action or event. @param unit_system Display unit system. Incoming normalized values remain in SI units.
        @param on_unit_system_changed Callback invoked for the unit system changed action or
            event. @param on_back Callback invoked when the user requests back navigation.
        @param theme_bundle Current palette and theme assets.
        @param host_location_handler Sink for location permission and recovery requests.
        @param rf_hardware_config Settings contract for RF hardware parameters.
        @param rf_visualization_settings Settings contract for RF visualization preferences.
        @param receiver_settings Receiver settings request contract used by the settings view.
        @param audio_settings Semantic audio settings contract when supported by the host.
        @param host_location_state Current host location permission and recovery state.
        @param performance_overlay_enabled Callback reporting whether the diagnostic overlay is
            currently shown. @param on_performance_overlay_changed Callback invoked for the performance overlay
            changed action or event. @param configure_spotify Optional callback opening Spotify account setup.
        """
        self._theme_bundle = theme_bundle or packaged_theme_bundle(ThemeMode.DARK)
        ui = self._theme_bundle.ui
        super().__init__(parent, bg=ui.background)
        self._on_changed = on_vehicle_configuration_changed
        self._on_unit_system_changed = on_unit_system_changed
        self._on_back = on_back
        self._rf_hardware_config = rf_hardware_config
        self._rf_visualization_settings = rf_visualization_settings
        self._receiver_settings = receiver_settings
        self._vehicle_configuration = vehicle_configuration
        self._induction_var = tk.StringVar(value=vehicle_configuration.induction.value)
        self._unit_system = unit_system
        self._unit_system_var = tk.StringVar(value=unit_system.value)
        self._on_performance_overlay_changed = on_performance_overlay_changed
        self._performance_overlay_var = tk.BooleanVar(
            value=performance_overlay_enabled() if performance_overlay_enabled else False
        )

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = tk.Frame(
            self,
            bg=ui.surface_alt,
            highlightthickness=1,
            highlightbackground=ui.border,
        )
        header.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 8))
        tk.Label(
            header,
            text="SETTINGS",
            bg=ui.surface_alt,
            fg=ui.text,
            font=("Sans", 18, "bold"),
        ).pack(side=tk.LEFT, padx=14, pady=10)
        tk.Button(
            header,
            text="BACK",
            command=self._on_back,
            bg=ui.control_background,
            fg=ui.control_text,
            activebackground=ui.control_active,
            activeforeground="#ffffff",
            relief=tk.FLAT,
            bd=0,
            font=("Sans", FONT_CONTROL, "bold"),
            padx=14,
            pady=6,
            highlightthickness=0,
        ).pack(side=tk.RIGHT, padx=10, pady=8)

        body = tk.Frame(self, bg=ui.background)
        body.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 6))
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        page_nav = tk.Frame(body, bg=ui.background)
        page_nav.grid(row=0, column=0, sticky="nw", padx=(0, 8))
        page_nav.grid_columnconfigure(0, weight=1)
        self._page_buttons = {}
        pages = [("display", "DISPLAY & LOCATION"), ("vehicle", "VEHICLE")]
        if saved_places is not None:
            pages.insert(1, ("saved-places", "SAVED DESTINATIONS"))
        if receiver_settings is not None:
            pages.append(("receivers", "RF RECEIVERS"))
        pages.extend((("rf", "RF DISPLAY"), ("media", "MEDIA")))
        if audio_settings is not None:
            pages.append(("audio", "AUDIO / BLUETOOTH"))
        for row, (page, title) in enumerate(pages):
            button = tk.Button(
                page_nav,
                text=title,
                height=2,
                bd=0,
                relief=tk.FLAT,
                font=("Sans", FONT_CONTROL, "bold"),
                command=lambda selected=page: self._show_settings_page(selected),
            )
            button.grid(row=row, column=0, sticky="ew", pady=(0, 4))
            self._page_buttons[page] = button

        content = tk.Frame(body, bg=ui.background)
        content.grid(row=0, column=1, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)

        display = tk.Frame(
            content,
            bg=ui.surface,
            highlightthickness=1,
            highlightbackground=ui.border,
        )
        display.grid(row=2, column=0, sticky="ew", pady=4)
        display.grid_columnconfigure(1, weight=1)

        tk.Label(
            display,
            text="DISPLAY",
            bg=ui.surface,
            fg=ui.accent_primary,
            font=("Sans", 10, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 3))
        tk.Label(
            display,
            text="Units",
            bg=ui.surface,
            fg=ui.text,
            font=("Sans", FONT_BODY + 1, "bold"),
        ).grid(row=1, column=0, sticky="nw", padx=14, pady=(8, 2))
        tk.Label(
            display,
            text="Sets the preferred units for weather and other ORC displays.",
            bg=ui.surface,
            fg=ui.text_muted,
            font=("Sans", FONT_SMALL),
            justify=tk.LEFT,
        ).grid(row=2, column=0, sticky="nw", padx=14, pady=(0, 12))

        unit_choices = tk.Frame(display, bg=ui.surface)
        unit_choices.grid(row=1, column=1, rowspan=2, sticky="e", padx=14, pady=8)
        self._unit_buttons = {}
        for row, (label, choice) in enumerate(
            (("Imperial", UnitSystem.IMPERIAL), ("Metric", UnitSystem.METRIC))
        ):
            button = tk.Button(
                unit_choices,
                text=label,
                width=12,
                height=2,
                command=lambda value=choice: self._select_unit(value),
                font=("Sans", FONT_CONTROL, "bold"),
                bd=0,
                relief=tk.FLAT,
                activeforeground=ui.text,
            )
            button.grid(row=row, column=0, sticky="ew", pady=3)
            self._unit_buttons[choice.value] = button
        self._refresh_unit_buttons()

        if on_performance_overlay_changed is not None:
            tk.Label(
                display,
                text="Performance HUD",
                bg=ui.surface,
                fg=ui.text,
                font=("Sans", FONT_BODY + 1, "bold"),
            ).grid(row=3, column=0, sticky="w", padx=14, pady=(4, 2))
            tk.Label(
                display,
                text="Show CPU, GPU and RAM over other screens.",
                bg=ui.surface,
                fg=ui.text_muted,
                font=("Sans", FONT_SMALL),
            ).grid(row=4, column=0, sticky="w", padx=14, pady=(0, 12))
            self._hud_button = tk.Button(
                display,
                width=12,
                height=2,
                bd=0,
                relief=tk.FLAT,
                font=("Sans", FONT_CONTROL, "bold"),
                command=self._toggle_hud,
            )
            self._hud_button.grid(row=3, column=1, rowspan=2, sticky="e", padx=14, pady=8)
            self._refresh_hud_button()

        vehicle = tk.Frame(
            content,
            bg=ui.surface,
            highlightthickness=1,
            highlightbackground=ui.border,
        )
        vehicle.grid(row=1, column=0, sticky="ew", pady=4)
        vehicle.grid_columnconfigure(1, weight=1)

        tk.Label(
            vehicle,
            text="VEHICLE",
            bg=ui.surface,
            fg=ui.accent_primary,
            font=("Sans", 10, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 3))
        tk.Label(
            vehicle,
            text="Engine induction",
            bg=ui.surface,
            fg=ui.text,
            font=("Sans", FONT_BODY + 1, "bold"),
        ).grid(row=1, column=0, sticky="nw", padx=14, pady=(8, 2))
        tk.Label(
            vehicle,
            text="Controls boost/vacuum presentation and forced-induction analysis.",
            bg=ui.surface,
            fg=ui.text_muted,
            font=("Sans", FONT_SMALL),
            justify=tk.LEFT,
        ).grid(row=2, column=0, sticky="nw", padx=14, pady=(0, 12))

        choices = tk.Frame(vehicle, bg=ui.surface)
        choices.grid(row=1, column=1, rowspan=2, sticky="e", padx=14, pady=8)
        self._induction_buttons = {}
        for row, induction in enumerate(EngineInductionType):
            button = tk.Button(
                choices,
                text=induction.display_name,
                width=22,
                height=2,
                command=lambda value=induction: self._select_induction(value),
                font=("Sans", FONT_CONTROL, "bold"),
                bd=0,
                relief=tk.FLAT,
                activeforeground=ui.text,
            )
            button.grid(row=row, column=0, sticky="ew", pady=3)
            self._induction_buttons[induction.value] = button
        self._refresh_induction_buttons()

        location = tk.Frame(
            content, bg=ui.surface, highlightthickness=1, highlightbackground=ui.border
        )
        location.grid(row=1, column=0, sticky="ew", pady=4)
        location.grid_columnconfigure(0, weight=1)
        tk.Label(
            location,
            text="LOCATION",
            bg=ui.surface,
            fg=ui.accent_primary,
            font=("Sans", 10, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(8, 2))
        if host_location_state is None:
            host_location_state = HostLocationState()
        self._location_status = tk.StringVar(value=host_location_state.status)
        status = tk.Label(
            location,
            textvariable=self._location_status,
            bg=ui.surface,
            fg=ui.text_muted,
            font=("Sans", FONT_SMALL),
            justify=tk.LEFT,
            anchor="w",
            wraplength=200,
        )
        status.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        status.bind("<Configure>", lambda event: self._update_location_wrap(status, event.width))
        self._location_handler = host_location_handler
        self._host_location_state = host_location_state
        self._location_button = tk.Button(
            location,
            text="SHARE HOST LOCATION",
            command=self._location_action,
            bg=ui.control_background,
            fg=ui.control_text,
            activebackground=ui.control_active,
            relief=tk.FLAT,
            font=("Sans", FONT_CONTROL, "bold"),
            padx=10,
            pady=6,
        )
        self._location_button.grid(row=0, column=1, rowspan=2, padx=14, pady=8)
        self.set_host_location_state(host_location_state)
        rf = self._build_rf_settings(content)
        self._receiver_settings_panel = None
        if self._receiver_settings is not None:
            self._receiver_settings_panel = ReceiverSettingsPanel(
                content, self._receiver_settings, self._theme_bundle
            )
            self._receiver_settings_panel.grid(row=1, column=0, sticky="ew", padx=14, pady=8)
        media = tk.Frame(
            content, bg=ui.surface, highlightthickness=1, highlightbackground=ui.border
        )
        media.grid(row=1, column=0, sticky="ew", pady=4)
        media.grid_columnconfigure(0, weight=1)
        tk.Label(
            media,
            text="SPOTIFY",
            bg=ui.surface,
            fg=ui.text,
            font=("Sans", FONT_BODY + 1, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(14, 4))
        tk.Label(
            media,
            text="Manage the Spotify application Client ID.",
            bg=ui.surface,
            fg=ui.text_muted,
            font=("Sans", FONT_SMALL),
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 14))
        tk.Button(
            media,
            text="CONFIGURE SPOTIFY",
            command=configure_spotify,
            state=tk.NORMAL if configure_spotify is not None else tk.DISABLED,
            bg=ui.control_background,
            fg=ui.control_text,
            font=("Sans", FONT_CONTROL, "bold"),
            relief=tk.FLAT,
            padx=16,
            pady=12,
        ).grid(row=0, column=1, rowspan=2, padx=14, pady=8)
        self._settings_pages = {
            "display": (location, display),
            "vehicle": (vehicle,),
            "rf": (rf,),
            "media": (media,),
        }
        if saved_places is not None:
            destinations = SavedPlacesSettingsPanel(content, saved_places, self._theme_bundle)
            destinations.grid(row=1, column=0, sticky="ew", pady=4)
            self._settings_pages["saved-places"] = (destinations,)
        if self._receiver_settings_panel is not None:
            self._settings_pages["receivers"] = (self._receiver_settings_panel,)
        self._audio_settings_panel = None
        if audio_settings is not None:
            self._audio_settings_panel = AudioSettingsPanel(
                content, audio_settings, self._theme_bundle
            )
            self._audio_settings_panel.grid(row=1, column=0, sticky="ew", pady=4)
            self._settings_pages["audio"] = (self._audio_settings_panel,)
        self._show_settings_page("display")

    def show_bluetooth(self) -> None:
        """! @brief Open the audio settings page when configured. @param self View."""
        if "audio" in self._settings_pages:
            self._show_settings_page("audio")

    def show_saved_places(self) -> None:
        """Reveal Home and Work settings, when configured."""
        if "saved-places" in self._settings_pages:
            self._show_settings_page("saved-places")

    def _show_settings_page(self, page: str) -> None:
        for frames in self._settings_pages.values():
            for frame in frames:
                frame.grid_remove()
        for frame in self._settings_pages[page]:
            frame.grid()
        for name, button in self._page_buttons.items():
            self._style_choice(button, name == page)
        if page == "rf":
            self._load_rf_hardware()
        if page == "receivers" and self._receiver_settings_panel is not None:
            self._receiver_settings_panel.refresh()
        if page == "audio" and self._audio_settings_panel is not None:
            self._audio_settings_panel.refresh()

    def _location_action(self) -> None:
        if self._location_handler is not None:
            if self._host_location_state.can_restart:
                self._location_handler.restart_location_service()
            else:
                self._location_handler.share_host_location()

    @staticmethod
    def _update_location_wrap(label: tk.Label, width: int) -> None:
        wraplength = max(80, width)
        # A wrap update can itself cause Configure events. Do not repeatedly
        # request geometry for an unchanged width, especially on narrow X11 hosts.
        if int(label.cget("wraplength")) != wraplength:
            label.configure(wraplength=wraplength)

    def set_host_location_state(self, state: HostLocationState) -> None:
        """! @brief Present permission-page availability, never infer browser consent.
        @param self Instance of SettingsPanel.
        @param state Immutable location permission/recovery presentation state.
        """
        self._host_location_state = state
        self._location_status.set(
            "\n".join(filter(None, (state.location_status, state.android_status, state.status)))
        )
        self._location_button.configure(
            text="RESTART LOCATION SERVICE" if state.can_restart else "SHARE HOST LOCATION",
            state=tk.DISABLED
            if state.busy
            or (not state.can_share and not state.can_restart)
            or self._location_handler is None
            else tk.NORMAL,
        )
        if state.sharing and not state.can_restart:
            self._location_button.grid_remove()
        else:
            self._location_button.grid()

    @property
    def vehicle_configuration(self) -> VehicleConfiguration:
        """! @brief Expose the current vehicle settings. @param self View.
        @return The current vehicle settings.
        """
        return self._vehicle_configuration

    @property
    def unit_system(self) -> UnitSystem:
        """! @brief Expose the current measurement display units. @param self View.
        @return The current measurement display units.
        """
        return self._unit_system

    def _style_choice(self, button: tk.Button, selected: bool) -> None:
        ui = self._theme_bundle.ui
        button.configure(
            bg=ui.accent_primary if selected else ui.control_background,
            fg="#ffffff" if selected else ui.control_text,
            activebackground=ui.control_active,
            activeforeground="#ffffff",
        )

    def _refresh_unit_buttons(self) -> None:
        for value, button in self._unit_buttons.items():
            self._style_choice(button, value == self._unit_system_var.get())

    def _select_unit(self, value: UnitSystem) -> None:
        self._unit_system_var.set(value.value)
        self._refresh_unit_buttons()
        self._apply_unit_system()

    def _refresh_induction_buttons(self) -> None:
        for value, button in self._induction_buttons.items():
            self._style_choice(button, value == self._induction_var.get())

    def _select_induction(self, value: EngineInductionType) -> None:
        self._induction_var.set(value.value)
        self._refresh_induction_buttons()
        self._apply_induction()

    def _refresh_hud_button(self) -> None:
        enabled = self._performance_overlay_var.get()
        self._hud_button.configure(text="ON" if enabled else "OFF")
        self._style_choice(self._hud_button, enabled)

    def _toggle_hud(self) -> None:
        enabled = not self._performance_overlay_var.get()
        self._performance_overlay_var.set(enabled)
        self._refresh_hud_button()
        if self._on_performance_overlay_changed is not None:
            self._on_performance_overlay_changed(enabled)

    def _apply_unit_system(self) -> None:
        unit_system = UnitSystem(self._unit_system_var.get())
        self._unit_system = unit_system
        self._on_unit_system_changed(unit_system)

    def _apply_induction(self) -> None:
        configuration = VehicleConfiguration(
            induction=EngineInductionType(self._induction_var.get())
        )
        self._vehicle_configuration = configuration
        self._on_changed(configuration)
