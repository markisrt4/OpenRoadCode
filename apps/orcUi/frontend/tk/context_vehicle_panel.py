# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Vehicle gauge construction and updates for the Home context rail."""

from __future__ import annotations

import math
import tkinter as tk

from frontends.tk.automotive.road_speed_presentation import speed_limit_display
from frontends.tk.automotive.vehicle_gauge_theme import vehicle_gauge_theme_from_style_sheet
from frontends.tk.automotive.vehicle_gauge_widgets import LinearGauge, RoundGauge

from .shell_metrics import FONT_CONTROL, FONT_SMALL


class ContextVehiclePanel:
    """! @brief Vehicle gauge helpers shared with the context rail."""

    def _build_vehicle(self, parent: tk.Frame) -> None:
        ui = self._theme.ui
        gauge_style = vehicle_gauge_theme_from_style_sheet(self._theme.style_sheet)
        cluster = tk.Frame(parent, bg=ui.surface)
        cluster.pack(fill=tk.BOTH, expand=True)
        cluster.grid_columnconfigure(0, weight=1)
        cluster.grid_columnconfigure(1, weight=1)
        cluster.grid_rowconfigure(1, weight=1)

        hero = tk.Frame(cluster, bg=ui.surface_alt, height=120)
        hero.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        hero.grid_propagate(False)
        hero.grid_columnconfigure(0, weight=1)
        hero.grid_rowconfigure(1, weight=1)
        tk.Frame(hero, bg=ui.accent_primary, height=2).grid(
            row=0, column=0, columnspan=3, sticky="ew"
        )
        self._speed_value_label = tk.Label(
            hero, text="—", bg=ui.surface_alt, fg=ui.text, font=("Sans", 46, "bold")
        )
        self._speed_value_label.grid(row=1, column=0, sticky="nsew")
        tk.Label(
            hero,
            text="SPEED · MPH",
            bg=ui.surface_alt,
            fg=ui.text_muted,
            font=("Sans", 11, "bold"),
        ).grid(row=2, column=0, pady=(0, 8))
        badge = tk.Frame(hero, bg=ui.control_background)
        badge.grid(row=1, column=1, rowspan=2, sticky="ns", padx=3, pady=12)
        tk.Label(
            badge,
            text="MAPPED\nLIMIT",
            bg=ui.control_background,
            fg=ui.text_muted,
            font=("Sans", 8, "bold"),
        ).pack(padx=5, pady=(6, 0))
        self._speed_limit_value_label = tk.Label(
            badge,
            text="—",
            bg=ui.control_background,
            fg=ui.text,
            font=("Sans", 20, "bold"),
        )
        self._speed_limit_value_label.pack(expand=True, padx=5, pady=(0, 4))
        gear = tk.Frame(hero, bg=ui.control_background)
        gear.grid(row=1, column=2, rowspan=2, sticky="ns", padx=(3, 6), pady=10)
        tk.Label(
            gear,
            text="GEAR",
            bg=ui.control_background,
            fg=ui.text_muted,
            font=("Sans", 10, "bold"),
        ).pack(padx=12, pady=(8, 0))
        self._gear_value_label = tk.Label(
            gear,
            text="—",
            bg=ui.control_background,
            fg=ui.accent_primary,
            font=("Sans", 28, "bold"),
        )
        self._gear_value_label.pack(expand=True, padx=12, pady=(0, 6))

        rpm_cell = self._compact_gauge_cell(cluster, "RPM", "×1000", 1, 0, (0, 3), (0, 4))
        rpm = RoundGauge(
            rpm_cell,
            title="",
            unit="",
            minimum=0.0,
            maximum=8.0,
            major_step=1.0,
            caution_start=6.0,
            danger_start=6.8,
            precision=1,
            style=gauge_style,
            size=112,
        )
        rpm.pack(fill=tk.BOTH, expand=True)
        boost = tk.Frame(cluster, bg=ui.surface_alt)
        boost.grid(row=1, column=1, sticky="nsew", padx=(3, 0), pady=(0, 4))
        tk.Label(
            boost,
            text="BOOST",
            bg=ui.surface_alt,
            fg=ui.text_muted,
            font=("Sans", 11, "bold"),
        ).pack(pady=(10, 0))
        self._boost_value_label = tk.Label(
            boost,
            text="—",
            bg=ui.surface_alt,
            fg=ui.accent_success,
            font=("Sans", 26, "bold"),
        )
        self._boost_value_label.pack(expand=True)
        tk.Label(boost, text="PSI", bg=ui.surface_alt, fg=ui.text_muted, font=("Sans", 11)).pack(
            pady=(0, 10)
        )
        fuel = LinearGauge(
            cluster,
            title="Fuel",
            unit="%",
            minimum=0.0,
            maximum=100.0,
            caution_low=15.0,
            danger_low=5.0,
            icon="fuel",
            normal_segment_color=ui.accent_success,
            precision=0,
            style=gauge_style,
            width=260,
            height=70,
        )
        fuel.grid(row=2, column=0, columnspan=2, sticky="ew")
        self._vehicle_gauges.update(rpm=rpm, fuel=fuel)
        self._paint_vehicle_values()

    def _compact_gauge_cell(
        self,
        parent: tk.Frame,
        title: str,
        unit: str,
        row: int,
        column: int,
        padx: tuple[int, int] | int,
        pady: tuple[int, int] | int,
    ) -> tk.Frame:
        ui = self._theme.ui
        cell = tk.Frame(parent, bg=ui.surface)
        cell.grid(row=row, column=column, sticky="nsew", padx=padx, pady=pady)
        label = tk.Frame(cell, bg=ui.surface)
        label.pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 1))
        tk.Label(
            label, text=title, fg=ui.text, bg=ui.surface, font=("Sans", FONT_CONTROL, "bold")
        ).pack(side=tk.LEFT, expand=True, anchor="e")
        tk.Label(label, text=unit, fg=ui.text_muted, bg=ui.surface, font=("Sans", FONT_SMALL)).pack(
            side=tk.LEFT, expand=True, anchor="w", padx=(4, 0)
        )
        return cell

    def _paint_vehicle_values(self) -> None:
        state = self._vehicle_state
        values = {
            "rpm": None if state.engine_speed_rpm is None else state.engine_speed_rpm / 1000.0,
            "speed": state.speed_mph,
            "boost": state.boost_psi,
            "fuel": state.fuel_percent,
            "coolant": state.coolant_temperature_f,
        }
        for key, value in values.items():
            gauge = self._vehicle_gauges.get(key)
            if gauge is not None:
                gauge.set_value(value)
        speed_label = self._speed_value_label
        if speed_label is not None:
            speed = state.speed_mph
            text = "—" if speed is None or not math.isfinite(speed) else f"{max(0, speed):.0f}"
            speed_label.configure(text=text)
        if self._speed_limit_value_label is not None:
            limit_text, over = speed_limit_display(self._road_speed_limit, state.speed_mph)
            ui = self._theme.ui
            self._speed_limit_value_label.configure(
                text=limit_text, fg=ui.accent_warning if over else ui.text
            )
            if speed_label is not None:
                speed_label.configure(fg=ui.accent_warning if over else ui.text)
        boost_label = self._boost_value_label
        if boost_label is not None:
            boost = state.boost_psi
            ui = self._theme.ui
            color = ui.accent_success
            if boost is not None and math.isfinite(boost):
                color = (
                    ui.accent_danger if boost >= 22 else ui.accent_warning if boost >= 18 else color
                )
                text = f"{boost:.1f}"
            else:
                text = "—"
            boost_label.configure(text=text, fg=color)
        if self._gear_value_label is not None:
            self._gear_value_label.configure(text=state.gear or "—")

    def _card(self, parent: tk.Misc) -> tk.Frame:
        ui = self._theme.ui
        return tk.Frame(
            parent,
            bg=ui.surface,
            highlightthickness=1,
            highlightcolor=ui.border,
            highlightbackground=ui.border,
        )
