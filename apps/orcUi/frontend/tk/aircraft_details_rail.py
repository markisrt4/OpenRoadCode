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

from .aircraft_illustration import draw_aircraft, draw_instrument_icon
from .aircraft_instruments import (
    FEET_PER_METRE,
    INSTRUMENTS,
    KNOTS_PER_METRE_SECOND,
    AltitudeHistory,
    blend,
    draw_history,
    instrument_values,
    rounded_box,
    value,
)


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
        self._theme = theme
        self._state = AircraftDetailsState()
        self._icao: str | None = None
        self._history = AltitudeHistory()
        self._overview_visible = True
        self._compact = False
        self.grid_propagate(False)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        self._header = tk.Canvas(self, height=116, bg=theme.surface, highlightthickness=0)
        self._header.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 4))
        self._header.bind("<Configure>", lambda _event: self._draw_header())
        self._close = self._button(
            self, "×", lambda: handler.request_aircraft_details_expanded(False)
        )
        self._close.configure(font=("Helvetica", -24, "bold"))
        self._close.place(in_=self._header, relx=1, x=-5, y=5, anchor="ne", width=44, height=44)

        self._overview = tk.Frame(self, bg=theme.background)
        self._overview.grid(row=1, column=0, sticky="nsew", padx=8)
        self._overview.columnconfigure(0, weight=1)
        self._overview.rowconfigure(2, weight=1)
        cards = tk.Frame(self._overview, bg=theme.background)
        cards.grid(row=0, column=0, sticky="ew")
        self._cards: list[tuple[tk.Canvas, int, int]] = []
        for index, (label, unit) in enumerate(INSTRUMENTS):
            canvas = tk.Canvas(cards, height=61, bg=theme.background, highlightthickness=0)
            canvas.grid(
                row=index // 2,
                column=index % 2,
                sticky="ew",
                padx=(0, 3) if index % 2 == 0 else (3, 0),
                pady=2,
            )
            cards.columnconfigure(index % 2, weight=1, uniform="instrument")
            draw_instrument_icon(canvas, index, theme.accent_primary)
            canvas.create_text(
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
            self._cards.append((canvas, number, unit_id))
            canvas.bind("<Configure>", partial(self._layout_card, index))

        tk.Label(
            self._overview,
            text="Altitude history · ft",
            bg=theme.background,
            fg=theme.text_muted,
            font=("Helvetica", -12, "bold"),
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", pady=(4, 1))
        self._chart = tk.Canvas(
            self._overview,
            height=1,
            bg=theme.surface,
            highlightthickness=0,
            bd=0,
        )
        self._chart.grid(row=2, column=0, sticky="nsew")
        self._chart.bind("<Configure>", lambda _event: self._draw_history())

        self._more_panel = tk.Frame(self, bg=theme.background)
        self._more_panel.grid(row=1, column=0, sticky="nsew", padx=8)
        self._more_panel.columnconfigure(0, weight=1)
        self._more_panel.rowconfigure(0, weight=1)
        self._details = tk.Canvas(
            self._more_panel,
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
            self._more_panel.columnconfigure(column, weight=1)
            self._button(
                self._more_panel,
                label,
                partial(self._details.yview_scroll, direction, "pages"),
            ).grid(row=1, column=column, sticky="ew", ipady=8, padx=2, pady=(4, 0))
        self._more_panel.grid_remove()

        actions = tk.Frame(self, bg=theme.background)
        actions.grid(row=2, column=0, sticky="ew", padx=8, pady=(5, 6))
        self._follow = self._button(
            actions,
            "Follow",
            lambda: handler.request_selected_aircraft_follow(not self._state.following),
        )
        self._trail = self._button(
            actions,
            "Trail",
            lambda: handler.request_selected_aircraft_trail(not self._state.trail_visible),
        )
        self._more = self._button(actions, "More", self._toggle_more)
        for index, button in enumerate((self._follow, self._trail, self._more)):
            actions.columnconfigure(index, weight=1, uniform="action")
            button.grid(row=0, column=index, sticky="ew", ipady=11, padx=2)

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
        compact = event.height < 505 or self.master.winfo_width() < 950
        width = min(320 if not compact else 250, max(210, self.master.winfo_width() // 2))
        if int(self.cget("width")) != width:
            self.configure(width=width)
        if compact == self._compact:
            return
        self._compact = compact
        self._header.configure(height=82 if compact else 116)
        for canvas, _, _ in self._cards:
            canvas.configure(height=47 if compact else 61)

    def _draw_header(self) -> None:
        canvas, theme = self._header, self._theme
        width, height = canvas.winfo_width(), canvas.winfo_height()
        aircraft = self._state.aircraft
        if aircraft is None or width < 10:
            return
        canvas.delete("all")
        end = blend(canvas, theme.surface, theme.accent_primary, 0.18)
        for top in range(0, height, 7):
            canvas.create_rectangle(
                0,
                top,
                width,
                min(top + 7, height),
                outline="",
                fill=blend(canvas, theme.surface, end, top / height),
            )
        artwork_x = width - (67 if self._compact else 86)
        draw_aircraft(canvas, theme, artwork_x, height / 2 + 6, 0.62 if self._compact else 1.1)
        title_size = 24 if self._compact else 29
        title = canvas.create_text(
            12,
            22 if self._compact else 27,
            anchor="w",
            text=(aircraft.callsign or aircraft.icao)[:10],
            fill=theme.text,
            font=("Helvetica", -title_size, "bold"),
        )
        title_bounds = canvas.bbox(title)
        if title_bounds and title_bounds[2] > artwork_x - 23:
            available = artwork_x - 35
            fitted_size = max(12, int(title_size * available / (title_bounds[2] - 12)))
            canvas.itemconfigure(title, font=("Helvetica", -fitted_size, "bold"))
        identity = f"ICAO {aircraft.icao.upper()}"
        canvas.create_text(
            12,
            36 if self._compact else 44,
            anchor="nw",
            text=identity,
            fill=theme.text_muted,
            font=("Helvetica", -13),
        )
        if not self._compact:
            canvas.create_text(
                12,
                62,
                anchor="nw",
                text=emitter_label(aircraft.emitter_type_code, aircraft.emitter_category),
                width=width - 126,
                fill=theme.text_muted,
                font=("Helvetica", -11),
            )
        stale = self._state.stale or aircraft.stale
        tracking = "Stale" if stale else "Tracking"
        if aircraft.simulated:
            tracking += " · Simulated"
        color = theme.accent_warning if stale else theme.accent_success
        y = height - 16
        badge = canvas.create_text(
            20,
            y,
            anchor="w",
            text=tracking,
            fill=color,
            font=("Helvetica", -11, "bold"),
        )
        bounds = canvas.bbox(badge)
        if bounds:
            background = canvas.create_rectangle(
                12,
                y - 9,
                bounds[2] + 7,
                y + 9,
                fill=theme.background,
                outline=color,
            )
            canvas.tag_lower(background, badge)
        canvas.tag_raise("artwork")

    def _layout_card(self, index: int, _event: tk.Event[tk.Misc]) -> None:
        canvas, number, unit = self._cards[index]
        canvas.delete("card")
        rounded_box(canvas, canvas.winfo_width(), canvas.winfo_height(), self._theme)
        self._place_value(canvas, number, unit)

    def _place_value(self, canvas: tk.Canvas, number: int, unit: int) -> None:
        y = 32 if self._compact else 40
        size = 19 if self._compact else 23
        canvas.itemconfigure(number, font=("Helvetica", -size, "bold"))
        canvas.coords(number, 10, y)
        bounds, unit_bounds = canvas.bbox(number), canvas.bbox(unit)
        width = canvas.winfo_width()
        if bounds and unit_bounds and width > 1:
            available = width - (unit_bounds[2] - unit_bounds[0]) - 20
            if bounds[2] - 10 > available:
                fitted_size = max(12, int(size * available / (bounds[2] - 10)))
                canvas.itemconfigure(number, font=("Helvetica", -fitted_size, "bold"))
                bounds = canvas.bbox(number)
        if bounds:
            canvas.coords(unit, bounds[2] + 4, y + 1)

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
            self._update_more()
            self._details.yview_moveto(0)
        self._style_action(self._more, not visible)

    def _style_action(self, button: tk.Button, active: bool) -> None:
        theme = self._theme
        button.configure(
            bg=(
                blend(self._header, theme.control_background, theme.accent_primary, 0.17)
                if active
                else theme.control_background
            ),
            fg=theme.accent_primary if active else theme.control_text,
            highlightbackground=theme.accent_primary if active else theme.border,
        )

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
                aircraft.emitter_type_code,
                aircraft.emitter_category,
                state.stale,
            )
            != (
                previous_aircraft.callsign,
                previous_aircraft.simulated,
                previous_aircraft.stale,
                previous_aircraft.emitter_type_code,
                previous_aircraft.emitter_category,
                previous.stale,
            )
        ):
            self._draw_header()
        for (canvas, number, unit), reading, old_reading in zip(
            self._cards, instrument_values(state), instrument_values(previous), strict=True
        ):
            if switched or reading != old_reading:
                canvas.itemconfigure(number, text=reading)
                canvas.itemconfigure(unit, state="hidden" if reading == "—" else "normal")
                self._place_value(canvas, number, unit)
        self._follow.configure(
            state=tk.NORMAL
            if state.following
            or (aircraft.position is not None and not (state.stale or aircraft.stale))
            else tk.DISABLED,
        )
        self._style_action(self._follow, state.following)
        self._style_action(self._trail, state.trail_visible)
        if not self._overview_visible and (
            aircraft != previous_aircraft or state.stale != previous.stale
        ):
            self._update_more()
        recorded = self._history.record(aircraft, stale=state.stale or aircraft.stale)
        if switched or recorded:
            self._draw_history()
        if not self.winfo_manager():
            self.pack(side=tk.RIGHT, fill=tk.Y, before=self._panel)
