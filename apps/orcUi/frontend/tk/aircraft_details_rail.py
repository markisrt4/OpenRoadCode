# SPDX-License-Identifier: MIT
"""Selected-aircraft instruments for the ORC navigation screen."""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable
from functools import partial

from ui.adsb.aircraft_details_ui_if import (
    AircraftDetailsRequestHandlerIf,
    AircraftDetailsState,
    AircraftDetailsUiIf,
)
from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.adsb.emitter_category import emitter_label
from ui.theme import UiTheme
from ui.ui_widget import UiWidget

from .aircraft_camera_controls import AircraftCameraControls
from .aircraft_instruments import (
    FEET_PER_METRE,
    INSTRUMENTS,
    KNOTS_PER_METRE_SECOND,
    AltitudeHistory,
    draw_history,
    instrument_values,
    value,
)
from .aircraft_rail_style import AircraftHeader, RailAction, draw_symbol, rail_theme, rounded


class AircraftDetailsRail(tk.Frame, AircraftDetailsUiIf, UiWidget):
    """Render immutable aircraft snapshots and send semantic actions to the controller."""

    def __init__(
        self,
        parent: tk.Misc,
        panel: tk.Widget,
        handler: AircraftDetailsRequestHandlerIf,
        *,
        theme: UiTheme,
    ) -> None:
        super().__init__(parent, width=320, bg=theme.background)
        self._panel = panel
        theme = rail_theme(self, theme)
        self._theme = theme
        self._state = AircraftDetailsState()
        self._icao: str | None = None
        self._history = AltitudeHistory()
        self._overview_visible = True
        self._compact = False
        self.grid_propagate(False)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._frame = tk.Canvas(self, bg=self.cget("bg"), highlightthickness=0, bd=0)
        self._frame.place(relwidth=1, relheight=1)

        self._header = AircraftHeader(self, theme)
        self._header.grid(row=0, column=0, sticky="ew", padx=11, pady=(10, 6))
        self._header.bind("<Configure>", lambda _event: self._draw_header())
        self._close = self._button(
            self, "×", lambda: handler.request_aircraft_details_expanded(False)
        )
        self._close.configure(font=("Helvetica", -24, "bold"), bg="#0d2637", fg="#f1f5f9")
        self._close.place(in_=self._header, relx=1, x=-5, y=5, anchor="ne", width=44, height=44)

        self._overview = tk.Frame(self, bg=theme.background)
        self._overview.grid(row=1, column=0, sticky="nsew", padx=11)
        self._overview.columnconfigure(0, weight=1)
        self._overview.rowconfigure(1, weight=1)
        cards = tk.Frame(self._overview, bg=theme.background)
        cards.grid(row=0, column=0, sticky="ew")
        self._cards: list[tuple[tk.Canvas, int, int, int]] = []
        for index, (label, unit) in enumerate(INSTRUMENTS):
            canvas = tk.Canvas(cards, height=63, bg=theme.background, highlightthickness=0)
            canvas.grid(
                row=index // 2,
                column=index % 2,
                sticky="ew",
                padx=(0, 3) if index % 2 == 0 else (3, 0),
                pady=3,
            )
            cards.columnconfigure(index % 2, weight=1, uniform="instrument")
            caption = canvas.create_text(
                32,
                14,
                anchor="w",
                text=label,
                fill=theme.text_muted,
                font=("Helvetica", -12),
            )
            number = canvas.create_text(
                10,
                39,
                anchor="w",
                text="—",
                fill=theme.text,
                font=("Helvetica", -23, "bold"),
            )
            unit_id = canvas.create_text(
                0,
                41,
                anchor="w",
                text=unit,
                fill=theme.text_muted,
                font=("Helvetica", -11),
                state="hidden",
            )
            self._cards.append((canvas, caption, number, unit_id))
            canvas.bind("<Configure>", partial(self._layout_card, index))

        self._chart = tk.Canvas(
            self._overview,
            height=1,
            bg=theme.background,
            highlightthickness=0,
            bd=0,
        )
        self._chart.grid(row=1, column=0, sticky="nsew", pady=(7, 0))
        self._chart.bind("<Configure>", lambda _event: self._draw_history())

        self._more_panel = tk.Frame(self, bg=theme.background)
        self._more_panel.grid(row=1, column=0, sticky="nsew", padx=11)
        self._more_panel.columnconfigure(0, weight=1)
        self._more_panel.rowconfigure(1, weight=1)
        tabs = tk.Frame(self._more_panel, bg=theme.background)
        tabs.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        for index, (text, cameras) in enumerate((("Cameras", True), ("Aircraft", False))):
            tabs.columnconfigure(index, weight=1)
            self._button(tabs, text, partial(self._show_more_page, cameras)).grid(
                row=0,
                column=index,
                sticky="ew",
                ipady=6,
                padx=2,
            )
        information = self._information = tk.Frame(self._more_panel, bg=theme.background)
        information.grid(row=1, column=0, sticky="nsew")
        information.rowconfigure(0, weight=1)
        self._camera_controls = AircraftCameraControls(
            self._more_panel,
            theme,
            handler.request_aircraft_camera,
        )
        self._camera_controls.grid(row=1, column=0, sticky="new")
        self._camera_controls.grid_remove()
        self._details = tk.Canvas(
            information,
            bg=theme.surface,
            highlightthickness=0,
            yscrollincrement=34,
        )
        self._details.grid(row=0, column=0, columnspan=2, sticky="nsew")
        self._details_text = self._details.create_text(
            10,
            8,
            anchor="nw",
            fill=theme.text,
            font=("Helvetica", -14),
        )
        self._details.bind("<Configure>", self._layout_more)
        self._details.bind("<MouseWheel>", self._scroll_more)
        for column, (label, direction) in enumerate((("↑ Previous", -1), ("↓ Next", 1))):
            information.columnconfigure(column, weight=1)
            self._button(
                information,
                label,
                partial(self._details.yview_scroll, direction, "pages"),
            ).grid(row=1, column=column, sticky="ew", ipady=8, padx=2, pady=(4, 0))
        self._more_panel.grid_remove()

        actions = self._actions = tk.Frame(self, bg=theme.background)
        actions.grid(row=2, column=0, sticky="ew", padx=11, pady=(8, 13))
        self._follow = RailAction(
            actions,
            theme,
            "Follow",
            lambda: handler.request_selected_aircraft_follow(not self._state.following),
        )
        self._trail = RailAction(
            actions,
            theme,
            "Trail",
            lambda: handler.request_selected_aircraft_trail(not self._state.trail_visible),
        )
        self._more = RailAction(actions, theme, "More", self._toggle_more)
        for index, button in enumerate((self._follow, self._trail, self._more)):
            actions.columnconfigure(index, weight=1, uniform="action")
            button.grid(row=0, column=index, sticky="ew", padx=2)

        self.bind("<Configure>", self._resize)

    def _button(self, parent: tk.Misc, label: str, command: Callable[[], None]) -> tk.Button:
        theme = self._theme
        return tk.Button(
            parent,
            text=label,
            command=command,
            relief=tk.FLAT,
            bd=0,
            bg=theme.control_background,
            fg=theme.control_text,
            activebackground=theme.control_active,
            activeforeground=theme.text,
            highlightthickness=1,
            highlightbackground=theme.border,
            highlightcolor=theme.accent_primary,
            disabledforeground=theme.text_muted,
            font=("Helvetica", -14, "bold"),
        )

    def _resize(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is not self or event.height < 2:
            return
        self._frame.delete("all")
        rounded(
            self._frame,
            (1, 1, event.width - 3, event.height - 3),
            19,
            self._theme.background,
            self._theme.accent_primary,
        )
        compact = event.height < 505 or self.master.winfo_width() < 950
        width = min(320 if not compact else 250, max(210, self.master.winfo_width() // 2))
        if int(self.cget("width")) != width:
            self.configure(width=width)
        if compact == self._compact:
            return
        self._compact = compact
        self._header.configure(height=96 if compact else 138)
        for canvas, _, _, _ in self._cards:
            canvas.configure(height=43 if compact else 63)
            canvas.grid_configure(pady=2 if compact else 3)
        self._actions.grid_configure(pady=(6, 9) if compact else (8, 13))
        for action in (self._follow, self._trail, self._more):
            action.configure(height=49 if compact else 66)

    def _draw_header(self) -> None:
        aircraft = self._state.aircraft
        if aircraft is not None:
            self._header.draw(
                aircraft,
                compact=self._compact,
                stale=self._state.stale or aircraft.stale,
            )

    def _layout_card(self, index: int, _event: tk.Event[tk.Misc]) -> None:
        canvas, caption, number, unit = self._cards[index]
        theme = self._theme
        width, height = canvas.winfo_width(), canvas.winfo_height()
        canvas.delete("decoration")
        outline = theme.accent_primary if index == 0 else theme.border
        fill = theme.surface_alt if index == 0 else theme.surface
        before = canvas.find_all()
        card = rounded(canvas, (1, 1, width - 2, height - 2), 11, fill, outline, tags="decoration")
        canvas.tag_lower(card)
        x = 16 if self._compact else 23
        if index != 0:
            radius = 12 if self._compact else 16
            canvas.create_oval(
                x - radius,
                height / 2 - radius,
                x + radius,
                height / 2 + radius,
                fill=theme.background,
                outline="",
            )
        draw_symbol(
            canvas,
            INSTRUMENTS[index][0],
            x,
            height / 2,
            0.68 if self._compact else 0.96,
            theme.accent_primary if index == 0 else theme.text_muted,
        )
        for item in canvas.find_all():
            if item != card and item not in before:
                canvas.addtag_withtag("decoration", item)
        canvas.coords(caption, 32 if self._compact else 45, height * 0.32)
        canvas.itemconfigure(caption, font=("Helvetica", -11 if self._compact else -13))
        self._place_value(canvas, number, unit)

    def _place_value(self, canvas: tk.Canvas, number: int, unit: int) -> None:
        y = 31 if self._compact else 43
        x = 32 if self._compact else 45
        size = 18 if self._compact else 22
        canvas.itemconfigure(number, font=("Helvetica", -size, "bold"))
        canvas.coords(number, x, y)
        bounds, unit_bounds = canvas.bbox(number), canvas.bbox(unit)
        width = canvas.winfo_width()
        if bounds and unit_bounds and width > 1:
            available = width - (unit_bounds[2] - unit_bounds[0]) - x - 9
            if bounds[2] - x > available:
                fitted_size = max(12, int(size * available / (bounds[2] - x)))
                canvas.itemconfigure(number, font=("Helvetica", -fitted_size, "bold"))
                bounds = canvas.bbox(number)
        if bounds:
            canvas.coords(unit, bounds[2] + 3, y + 1)

    def _toggle_more(self) -> None:
        self._show_overview(not self._overview_visible)

    def _show_overview(self, visible: bool) -> None:
        self._overview_visible = visible
        if visible:
            self._more_panel.grid_remove()
            self._overview.grid()
        else:
            self._overview.grid_remove()
            self._more_panel.grid()
            self._show_more_page(bool(self._state.camera.options))
            self._update_more()
            self._details.yview_moveto(0)
        self._more.set_state(not visible)

    def _show_more_page(self, cameras: bool) -> None:
        if cameras:
            self._information.grid_remove()
            self._camera_controls.grid()
        else:
            self._camera_controls.grid_remove()
            self._information.grid()

    def _layout_more(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        self._details.itemconfigure(
            self._details_text, width=max(1, self._details.winfo_width() - 20)
        )
        box = self._details.bbox(self._details_text)
        if box:
            self._details.configure(scrollregion=(0, 0, self._details.winfo_width(), box[3] + 8))

    def _scroll_more(self, event: tk.Event[tk.Misc]) -> None:
        self._details.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _update_more(self) -> None:
        aircraft = self._state.aircraft
        if aircraft is None:
            return
        current = AircraftPoint(aircraft.icao) if self._state.stale or aircraft.stale else aircraft
        position = current.position
        coordinates = (
            f"{math.degrees(position.latitude_rad):.5f}°, {math.degrees(position.longitude_rad):.5f}°"
            if position is not None
            else "—"
        )
        airspeed = (
            {True: "True airspeed", False: "Indicated airspeed"}.get(
                current.airspeed_is_true,
                "Airspeed",
            )
            if current.airspeed_is_true is not None
            else "Airspeed"
        )
        emergencies = (
            "None",
            "General",
            "Medical",
            "Minimum fuel",
            "No communications",
            "Unlawful interference",
            "Downed aircraft",
            "Reserved",
        )
        emergency = current.emergency_state
        details = (
            ("Callsign", aircraft.callsign or "—"),
            ("Emitter", emitter_label(aircraft.emitter_type_code, aircraft.emitter_category)),
            ("Position", coordinates),
            ("State", {True: "Ground", False: "Airborne", None: "—"}[current.on_ground]),
            ("Squawk", current.squawk or "—"),
            (
                "Emergency",
                emergencies[emergency] if emergency is not None and 0 <= emergency < 8 else "—",
            ),
            (airspeed, value(current.airspeed_m_s, KNOTS_PER_METRE_SECOND, "kt")),
            ("Magnetic heading", value(current.magnetic_heading_rad, 180 / math.pi, "°")),
            ("GNSS altitude", value(current.gnss_altitude_m, FEET_PER_METRE, "ft")),
            ("Selected altitude", value(current.selected_altitude_m, FEET_PER_METRE, "ft")),
            (
                "Altitude source",
                {True: "FMS", False: "MCP", None: "—"}[current.selected_altitude_is_fms],
            ),
            ("Selected heading", value(current.selected_heading_rad, 180 / math.pi, "°")),
            (
                "Vertical source",
                {True: "Barometric", False: "GNSS", None: "—"}[current.vertical_rate_is_barometric],
            ),
            ("NACp", value(current.nac_p)),
            ("Signal", value(current.signal_dbfs, unit="dBFS")),
            ("Messages", value(current.message_count)),
        )
        self._details.itemconfigure(
            self._details_text,
            text="\n\n".join(f"{label}  {reading}" for label, reading in details),
        )
        self._layout_more()

    def _draw_history(self) -> None:
        draw_history(self._chart, self._history, self._theme)

    @property
    def camera_active(self) -> bool:
        """Allow the map host to hide the separate virtual flight controls."""
        return self._state.camera.mode is not None

    def set_aircraft_details_state(self, state: AircraftDetailsState) -> None:
        """Present the latest selected aircraft without replacing rail widgets."""
        aircraft = state.aircraft
        previous = self._state
        self._state = state
        if not state.expanded or aircraft is None:
            self.pack_forget()
            self._history.clear()
            self._icao = None
            return
        switched = aircraft.icao != self._icao
        if switched:
            self._icao = aircraft.icao
            self._history.clear()
            self._show_overview(True)
        previous_aircraft = previous.aircraft
        if (
            switched
            or previous_aircraft is None
            or (
                aircraft.callsign,
                aircraft.simulated,
                aircraft.stale,
                state.stale,
            )
            != (
                previous_aircraft.callsign,
                previous_aircraft.simulated,
                previous_aircraft.stale,
                previous.stale,
            )
        ):
            self._draw_header()
        for (canvas, _, number, unit), reading, old_reading in zip(
            self._cards, instrument_values(state), instrument_values(previous), strict=True
        ):
            if switched or reading != old_reading:
                canvas.itemconfigure(number, text=reading)
                canvas.itemconfigure(unit, state="hidden" if reading == "—" else "normal")
                self._place_value(canvas, number, unit)
        self._follow.set_state(
            state.following,
            enabled=state.following
            or (aircraft.position is not None and not (state.stale or aircraft.stale)),
        )
        self._trail.set_state(state.trail_visible)
        if switched or state.camera != previous.camera:
            self._camera_controls.update_state(state.camera)
        if not self._overview_visible and (
            aircraft != previous_aircraft or state.stale != previous.stale
        ):
            self._update_more()
        recorded = self._history.record(aircraft, stale=state.stale or aircraft.stale)
        if switched or recorded:
            self._draw_history()
        if not self.winfo_manager():
            self.pack(side=tk.RIGHT, fill=tk.Y, before=self._panel)
