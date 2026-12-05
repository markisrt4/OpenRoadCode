# SPDX-License-Identifier: MIT
"""Themed, animated aircraft instrument rail."""

import math
import tkinter as tk
from collections import deque

from ui.adsb.aircraft_details_ui_if import (
    AircraftDetailsRequestHandlerIf,
    AircraftDetailsState,
    AircraftDetailsUiIf,
)
from ui.adsb.emitter_category import emitter_label
from ui.theme import UiTheme
from ui.ui_widget import UiWidget


class AircraftDetailsRail(tk.Frame, AircraftDetailsUiIf, UiWidget):
    """Present live aircraft instruments using persistent widgets."""

    def __init__(
        self,
        parent: tk.Misc,
        panel: tk.Widget,
        handler: AircraftDetailsRequestHandlerIf,
        *,
        theme: UiTheme,
    ) -> None:
        super().__init__(parent, width=300, bg=theme.background)
        self._panel = panel
        self._theme = theme
        self._target_width = 0
        self._width = 0
        self._animation: str | None = None
        self._icao: str | None = None
        self._history: deque[tuple[float, float]] = deque(maxlen=120)
        self.pack_propagate(False)
        header = tk.Frame(self, bg=theme.surface, padx=12, pady=10)
        header.pack(fill=tk.X, padx=8, pady=8)
        tk.Button(
            header,
            text="×",
            font=("TkDefaultFont", 16),
            relief=tk.FLAT,
            bg=theme.control_background,
            fg=theme.control_text,
            command=lambda: handler.request_aircraft_details_expanded(False),
        ).pack(side=tk.RIGHT, anchor=tk.N)
        self._title = tk.StringVar(master=self)
        self._identity = tk.StringVar(master=self)
        tk.Label(
            header,
            textvariable=self._title,
            bg=theme.surface,
            fg=theme.text,
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor=tk.W)
        tk.Label(
            header,
            textvariable=self._identity,
            bg=theme.surface,
            fg=theme.text_muted,
        ).pack(anchor=tk.W)
        tk.Label(
            header,
            text="AIRCRAFT TRACKING",
            bg=theme.surface,
            fg=theme.accent_primary,
            font=("TkDefaultFont", 10, "bold"),
        ).pack(anchor=tk.W, pady=(6, 0))
        tabs = tk.Frame(self, bg=theme.background)
        tabs.pack(fill=tk.X, padx=8, pady=(0, 6))
        self._tabs: dict[str, tk.Button] = {}
        for name in ("Overview", "Advanced"):
            button = tk.Button(
                tabs,
                text=name,
                relief=tk.FLAT,
                pady=6,
                command=lambda page=name: self._show_tab(page),
                bg=theme.control_background,
                fg=theme.text,
            )
            button.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
            self._tabs[name] = button
        cameras = tk.Frame(self, bg=theme.background)
        cameras.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=6)
        tk.Label(
            cameras,
            text="FLIGHT CAMERAS · COMING SOON",
            bg=theme.background,
            fg=theme.text_muted,
        ).pack(anchor=tk.W)
        buttons = tk.Frame(cameras, bg=theme.background)
        buttons.pack(fill=tk.X)
        for name in ("Overhead", "Chase", "Cockpit"):
            tk.Button(
                buttons,
                text=name,
                state=tk.DISABLED,
                relief=tk.FLAT,
                highlightbackground=theme.border,
                highlightthickness=1,
                font=("TkDefaultFont", 10, "bold"),
                pady=10,
                bg=theme.control_background,
                disabledforeground=theme.text_muted,
            ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

        viewport = tk.Canvas(self, bg=theme.background, highlightthickness=0)
        viewport.pack(fill=tk.BOTH, expand=True)
        self._viewport = viewport
        self._drag_y = 0
        body = tk.Frame(viewport, bg=theme.background)
        advanced = tk.Frame(viewport, bg=theme.background)
        self._pages = {"Overview": body, "Advanced": advanced}
        self._window = viewport.create_window((0, 0), window=body, anchor=tk.NW)
        for page in self._pages.values():
            page.bind("<Configure>", lambda _event: self._update_scrollregion())
        viewport.bind(
            "<Configure>", lambda event: viewport.itemconfigure(self._window, width=event.width)
        )
        viewport.bind("<ButtonPress-1>", self._scroll_start)
        viewport.bind("<B1-Motion>", self._scroll_drag)
        viewport.bind("<MouseWheel>", self._scroll_wheel)
        artwork = tk.Canvas(body, height=92, bg=theme.surface, highlightthickness=0)
        artwork.pack(fill=tk.X, padx=8, pady=(0, 4))
        artwork.bind("<Configure>", lambda _event: self._draw_aircraft(artwork))
        self._coordinates = tk.StringVar(master=self, value="Position unavailable")
        tk.Label(
            body,
            textvariable=self._coordinates,
            bg=theme.background,
            fg=theme.text_muted,
            font=("TkDefaultFont", 10),
        ).pack(anchor=tk.W, padx=12)
        instruments = tk.Frame(body, bg=theme.background)
        instruments.pack(fill=tk.X, padx=5)
        self._values: list[tk.StringVar] = []
        for index, name in enumerate(
            ("Altitude", "Ground speed", "Track", "Vertical rate", "Distance", "Bearing")
        ):
            card = tk.Frame(
                instruments,
                bg=theme.surface,
                highlightbackground=theme.border,
                highlightthickness=1,
                padx=8,
                pady=8,
            )
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=3, pady=3)
            instruments.columnconfigure(index % 2, weight=1, uniform="instrument")
            tk.Label(
                card,
                text=name,
                bg=theme.surface,
                fg=theme.text_muted,
                font=("TkDefaultFont", 10),
            ).pack(anchor=tk.W)
            value = tk.StringVar(master=self, value="—")
            self._values.append(value)
            tk.Label(
                card,
                textvariable=value,
                bg=theme.surface,
                fg=theme.accent_primary if index == 0 else theme.text,
                font=("TkDefaultFont", 14, "bold"),
            ).pack(anchor=tk.W)
        tk.Label(
            body,
            text="ALTITUDE HISTORY · FT",
            bg=theme.background,
            fg=theme.text_muted,
            font=("TkDefaultFont", 10, "bold"),
        ).pack(anchor=tk.W, padx=12, pady=(12, 4))
        self._chart = tk.Canvas(
            body,
            height=100,
            bg=theme.surface,
            highlightthickness=0,
        )
        self._chart.pack(fill=tk.X, padx=8)
        self._chart.bind("<Configure>", lambda _event: self._draw_history())
        self._extra = [tk.StringVar(master=self) for _ in range(15)]
        self._signal = tk.DoubleVar(master=self, value=0)
        self._signal_text = tk.StringVar(master=self, value="Signal unavailable")
        tk.Label(
            advanced,
            text="FLIGHT & RECEIVER DATA",
            bg=theme.background,
            fg=theme.text_muted,
            font=("TkDefaultFont", 10, "bold"),
        ).pack(anchor=tk.W, padx=12, pady=(12, 4))
        details = tk.Frame(advanced, bg=theme.surface, padx=8, pady=6)
        details.pack(fill=tk.X, padx=8)
        details.columnconfigure(1, weight=1)
        for index, variable in enumerate(self._extra):
            tk.Label(
                details,
                textvariable=variable,
                anchor=tk.W,
                justify=tk.LEFT,
                wraplength=250,
                bg=theme.surface,
                fg=theme.text,
                font=("TkDefaultFont", 10),
            ).grid(row=index, column=0, sticky="w", pady=2)
        signal = tk.Canvas(advanced, height=18, bg=theme.surface, highlightthickness=0)
        signal.pack(fill=tk.X, padx=8, pady=(4, 0))
        self._signal_canvas = signal
        signal.bind("<Configure>", lambda _event: self._draw_signal())
        tk.Label(
            advanced, textvariable=self._signal_text, bg=theme.background, fg=theme.text_muted
        ).pack(anchor=tk.W, padx=12)
        self._bind_scroll(body)
        self._bind_scroll(advanced)
        self._show_tab("Overview")

    def _show_tab(self, name: str) -> None:
        """Switch instrument pages without recreating live widgets."""
        self._viewport.itemconfigure(self._window, window=self._pages[name])
        for label, button in self._tabs.items():
            button.configure(
                bg=self._theme.control_active if label == name else self._theme.control_background,
                fg=self._theme.text if label == name else self._theme.text_muted,
            )
        self._viewport.yview_moveto(0)
        self._viewport.after_idle(self._update_scrollregion)

    def _update_scrollregion(self) -> None:
        self._viewport.configure(scrollregion=self._viewport.bbox("all"))

    def _bind_scroll(self, widget: tk.Misc) -> None:
        widget.bind("<ButtonPress-1>", self._scroll_start, add="+")
        widget.bind("<B1-Motion>", self._scroll_drag, add="+")
        widget.bind("<MouseWheel>", self._scroll_wheel, add="+")
        widget.bind("<Button-4>", lambda _event: self._viewport.yview_scroll(-3, "units"), add="+")
        widget.bind("<Button-5>", lambda _event: self._viewport.yview_scroll(3, "units"), add="+")
        for child in widget.winfo_children():
            self._bind_scroll(child)

    def _scroll_start(self, event: tk.Event) -> None:
        self._drag_y = event.y_root

    def _scroll_drag(self, event: tk.Event) -> None:
        delta = self._drag_y - event.y_root
        self._drag_y = event.y_root
        bounds = self._viewport.bbox("all")
        if bounds and bounds[3] > self._viewport.winfo_height():
            self._viewport.yview_moveto(self._viewport.yview()[0] + delta / bounds[3])

    def _scroll_wheel(self, event: tk.Event) -> None:
        self._viewport.yview_scroll(-3 if event.delta > 0 else 3, "units")

    def _draw_aircraft(self, canvas: tk.Canvas) -> None:
        canvas.delete("all")
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width < 40:
            return
        scale = min(width / 280, height / 100)

        def points(*coords: float) -> list[float]:
            return [
                (width / 2 if index % 2 == 0 else height / 2) + value * scale
                for index, value in enumerate(coords)
            ]

        for offset in (-35, -15, 5, 25):
            canvas.create_line(*points(-135, offset, 135, offset), fill=self._theme.border)
        canvas.create_polygon(
            *points(
                -105,
                7,
                -70,
                -5,
                -12,
                -9,
                -48,
                -40,
                -32,
                -43,
                24,
                -11,
                83,
                -8,
                111,
                0,
                120,
                8,
                95,
                14,
                25,
                15,
                -30,
                43,
                -49,
                40,
                -14,
                15,
                -72,
                17,
                -105,
                24,
                -115,
                20,
                -92,
                9,
                -117,
                -15,
                -106,
                -17,
            ),
            fill="#a8bac8",
            outline="#e0eaf0",
            width=1,
        )
        canvas.create_line(*points(-70, 6, 99, 6), fill="#526b80", width=2)
        canvas.create_polygon(*points(83, -5, 103, 0, 93, 4, 77, 1), fill="#203a50")
        canvas.create_text(
            8,
            height - 7,
            anchor="sw",
            text="GENERIC AIRCRAFT",
            fill=self._theme.text_muted,
            font=("TkDefaultFont", 8),
        )

    def set_aircraft_details_state(self, state: AircraftDetailsState) -> None:
        """Update instruments from the immutable presentation snapshot.
        @param state Current aircraft details.
        """
        aircraft = state.aircraft
        if not state.expanded or aircraft is None:
            self._resize_to(0)
            return
        if self._icao != aircraft.icao:
            self._history.clear()
            self._icao = aircraft.icao
        self._title.set(aircraft.callsign or aircraft.icao)
        self._identity.set(emitter_label(aircraft.emitter_type_code, aircraft.emitter_category))
        if aircraft.position is not None:
            self._coordinates.set(
                f"{math.degrees(aircraft.position.latitude_rad):.5f}°, "
                f"{math.degrees(aircraft.position.longitude_rad):.5f}°"
            )
        else:
            self._coordinates.set("Position unavailable")
        altitude = aircraft.altitude_m
        if altitude is None and aircraft.position is not None:
            altitude = aircraft.position.altitude_m
        airspeed_label = (
            {True: "TAS", False: "IAS"}.get(aircraft.airspeed_is_true, "Airspeed")
            if aircraft.airspeed_is_true is not None
            else "Airspeed"
        )
        altitude_source = "FMS" if aircraft.selected_altitude_is_fms else "MCP"
        if aircraft.selected_altitude_is_fms is None:
            altitude_source = "Unknown"
        emergency = (
            "None",
            "General",
            "Medical",
            "Minimum fuel",
            "No communications",
            "Unlawful interference",
            "Downed aircraft",
            "Reserved",
        )
        vertical_source = "—"
        if aircraft.vertical_rate_is_barometric is not None:
            vertical_source = "Barometric" if aircraft.vertical_rate_is_barometric else "GNSS"
        extra_values = (
            f"ICAO: {aircraft.icao}",
            f"State: {('Ground' if aircraft.on_ground else 'Airborne') if aircraft.on_ground is not None else '—'}",
            f"Squawk: {aircraft.squawk or '—'}",
            f"Emergency: {emergency[aircraft.emergency_state] if aircraft.emergency_state is not None else '—'}",
            f"Emitter: {emitter_label(aircraft.emitter_type_code, aircraft.emitter_category)}",
            f"{airspeed_label}: {_value(aircraft.airspeed_m_s, 3600 / 1852, 'kt')}",
            f"Magnetic heading: {_value(aircraft.magnetic_heading_rad, 180 / math.pi, '°')}",
            f"GNSS altitude: {_value(aircraft.gnss_altitude_m, 1 / 0.3048, 'ft')}",
            f"Selected altitude: {_value(aircraft.selected_altitude_m, 1 / 0.3048, 'ft')}",
            f"Altitude source: {altitude_source}",
            f"Selected heading: {_value(aircraft.selected_heading_rad, 180 / math.pi, '°')}",
            f"NACp: {_value(aircraft.nac_p, 1, '')}",
            f"Signal: {_value(aircraft.signal_dbfs, 1, 'dBFS')}",
            f"Messages: {_value(aircraft.message_count, 1, '')}",
            f"Vertical source: {vertical_source}",
        )
        for variable, value in zip(self._extra, extra_values, strict=True):
            variable.set(value)
        values = (
            _value(altitude, 1 / 0.3048, "ft"),
            _value(aircraft.speed_m_s, 3600 / 1852, "kt"),
            _value(aircraft.heading_rad, 180 / math.pi, "°"),
            _value(aircraft.vertical_speed_m_s, 60 / 0.3048, "ft/min"),
            _value(state.distance_m, 1 / 1609.344, "mi"),
            _value(state.bearing_rad, 180 / math.pi, "°"),
        )
        self._signal.set(
            0 if aircraft.signal_dbfs is None else max(0, min(1, (aircraft.signal_dbfs + 60) / 60))
        )
        self._signal_text.set(
            "Signal unavailable"
            if aircraft.signal_dbfs is None
            else f"Relative power: {aircraft.signal_dbfs:.1f} dBFS"
        )
        self._draw_signal()
        for variable, value in zip(self._values, values, strict=True):
            variable.set(value)
        stamp = aircraft.last_seen
        if (
            altitude is not None
            and stamp is not None
            and math.isfinite(altitude)
            and math.isfinite(stamp)
        ):
            if not self._history or stamp > self._history[-1][0]:
                self._history.append((stamp, altitude / 0.3048))
        self._draw_history()
        self._resize_to(300)

    def _draw_signal(self) -> None:
        canvas = self._signal_canvas
        canvas.delete("all")
        width = canvas.winfo_width()
        if width < 40:
            return
        for index in range(10):
            left = index * width / 10
            canvas.create_rectangle(
                left + 2,
                3,
                left + width / 10 - 2,
                15,
                fill=self._theme.accent_primary
                if (index + 1) / 10 <= self._signal.get()
                else self._theme.border,
                outline="",
            )

    def _draw_history(self) -> None:
        chart = self._chart
        chart.delete("all")
        width, height = chart.winfo_width(), chart.winfo_height()
        if width < 80 or height < 40:
            return
        if not self._history:
            chart.create_text(
                width / 2, height / 2, text="Awaiting altitude data", fill=self._theme.text_muted
            )
            return
        low = min(0.0, min(value for _, value in self._history))
        high = max(low + 1000, max(value for _, value in self._history) * 1.1)
        left, right, top, bottom = 48, width - 8, 10, height - 12
        for fraction in (0.0, 0.5, 1.0):
            y = bottom - fraction * (bottom - top)
            chart.create_line(left, y, right, y, fill=self._theme.border)
            chart.create_text(
                left - 5,
                y,
                anchor="e",
                text=f"{low + fraction * (high - low):,.0f}",
                fill=self._theme.text_muted,
            )
        start, end = self._history[0][0], self._history[-1][0]
        points = [
            (
                left + (stamp - start) / max(1.0, end - start) * (right - left),
                bottom - (value - low) / (high - low) * (bottom - top),
            )
            for stamp, value in self._history
        ]
        if len(points) > 1:
            chart.create_line(
                *[coordinate for point in points for coordinate in point],
                fill=self._theme.accent_primary,
                width=2,
            )
        else:
            x, y = points[0]
            chart.create_oval(
                x - 2, y - 2, x + 2, y + 2, fill=self._theme.accent_primary, outline=""
            )

    def _resize_to(self, width: int) -> None:
        self._target_width = width
        if self._animation is None and self._width != width:
            self._animate()

    def _animate(self) -> None:
        self._animation = None
        delta = self._target_width - self._width
        self._width += max(-30, min(30, delta))
        if self._width == 0:
            self.pack_forget()
        else:
            self.configure(width=self._width)
            if not self.winfo_manager():
                self.pack(side=tk.RIGHT, fill=tk.Y, before=self._panel)
        if self._width != self._target_width:
            self._animation = self.after(16, self._animate)

    def destroy(self) -> None:
        if self._animation is not None:
            self.after_cancel(self._animation)
            self._animation = None
        super().destroy()


def _value(value: float | None, factor: float, unit: str) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value * factor:,.0f} {unit}"
