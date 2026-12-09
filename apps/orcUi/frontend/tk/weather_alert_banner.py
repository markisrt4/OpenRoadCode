# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Persistent shell-level presentation for asynchronous weather alerts."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import datetime

from ui.theme import ThemeBundle
from ui.ui_widget import UiWidget
from ui.weather import WeatherAlertUiEvent


def weather_alert_expiration_text(alert: WeatherAlertUiEvent, now: datetime) -> str:
    """! @brief Format the remaining time until an alert expires.
    @param alert Alert with an optional offset-aware expiration timestamp.
    @param now Current offset-aware time used as the reference.
    @return Empty text, an expired label, or a rounded-up minutes and hours countdown.
    """
    if alert.expires_at is None:
        return ""
    seconds = (alert.expires_at - now).total_seconds()
    if seconds <= 0:
        return "EXPIRED"
    minutes = max(1, int((seconds + 59) // 60))
    if minutes < 60:
        return f"Expires in {minutes} min"
    hours, remaining = divmod(minutes, 60)
    return f"Expires in {hours}h {remaining}m" if remaining else f"Expires in {hours}h"


class WeatherAlertBanner(tk.Frame, UiWidget):
    """! @brief Display a persistent weather alert with expiry, details, and dismissal controls."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        theme: ThemeBundle,
        on_details: Callable[[], None],
        on_dismiss: Callable[[], None],
    ) -> None:
        """! @brief Build the persistent alert labels and controls in their Tk parent.
        @param self Instance of WeatherAlertBanner.
        @param parent Tk container that owns the banner.
        @param theme Palette used for initial severity and control styles.
        @param on_details Opens details for the active alert.
        @param on_dismiss Dismisses the active alert.
        """
        self._online = True
        self._theme = theme
        self._alert = None
        self._on_details = on_details
        self._on_dismiss = on_dismiss
        super().__init__(parent, bd=0, highlightthickness=1)
        self.grid_columnconfigure(1, weight=1)
        self._severity = tk.Label(self, font=("Sans", 10, "bold"), padx=8, pady=6)
        self._severity.grid(row=0, column=0, rowspan=2, sticky="nsw")
        self._event = tk.Label(self, anchor="w", font=("Sans", 12, "bold"), padx=8)
        self._event.grid(row=0, column=1, sticky="ew", pady=(4, 0))
        self._headline = tk.Label(self, anchor="w", font=("Sans", 9), padx=8)
        self._headline.grid(row=1, column=1, sticky="ew", pady=(0, 4))
        self._expiration = tk.Label(self, anchor="e", font=("Sans", 9, "bold"), padx=6)
        self._expiration.grid(row=0, column=2, rowspan=2, sticky="e")
        self._details = tk.Button(
            self,
            text="DETAILS",
            command=self._on_details,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            font=("Sans", 9, "bold"),
            highlightthickness=0,
        )
        self._details.grid(row=0, column=3, rowspan=2, padx=(4, 2), pady=5)
        self._dismiss = tk.Button(
            self,
            text="✕",
            command=self._on_dismiss,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            width=3,
            font=("Sans", 11, "bold"),
            highlightthickness=0,
        )
        self._dismiss.grid(row=0, column=4, rowspan=2, padx=(2, 6), pady=5)
        self.set_theme_bundle(theme)

    def set_online(self, online: bool) -> None:
        """! @brief Update the headline's cached-data warning when connectivity policy changes.
        @param self Instance of WeatherAlertBanner.
        @param online Whether online weather operations are enabled.
        """
        self._online = online
        if self._alert is not None:
            self._headline.configure(text=self._headline_text())

    def _headline_text(self) -> str:
        prefix = "OFFLINE • Cached alert, may be outdated • " if not self._online else ""
        return prefix + self._alert.headline

    @property
    def alert(self):
        """! @brief Expose the displayed alert or None before one is assigned.
        @param self Instance of WeatherAlertBanner.
        """
        return self._alert

    def set_alert(self, alert):
        """! @brief Replace the displayed alert and repaint labels, expiry, and severity.
        @param self Instance of WeatherAlertBanner.
        @param alert Weather alert presentation event to display.
        """
        self._alert = alert
        self._severity.configure(text=alert.severity.upper())
        self._event.configure(text=alert.event.upper())
        self._headline.configure(text=self._headline_text())
        self.update_expiration(datetime.now().astimezone())
        self.set_theme_bundle(self._theme)

    def update_expiration(self, now: datetime) -> None:
        """! @brief Repaint the current alert's expiry countdown when an alert is assigned.
        @param self Instance of WeatherAlertBanner.
        @param now Offset-aware reference time for the countdown.
        """
        if self._alert is not None:
            self._expiration.configure(text=weather_alert_expiration_text(self._alert, now))

    def set_theme_bundle(self, theme):
        """! @brief Reapply the alert severity and control colors.
        @param self Instance of WeatherAlertBanner.
        @param theme Palette used for the banner and controls.
        """
        self._theme = theme
        ui = theme.ui
        accent = self._severity_color()
        self.configure(bg=ui.surface_alt, highlightcolor=accent, highlightbackground=accent)
        self._severity.configure(bg=accent, fg=ui.control_text)
        self._event.configure(bg=ui.surface_alt, fg=ui.text)
        self._headline.configure(bg=ui.surface_alt, fg=ui.text_muted)
        self._expiration.configure(bg=ui.surface_alt, fg=ui.text_muted)
        for button in (self._details, self._dismiss):
            button.configure(
                bg=ui.control_background,
                fg=ui.control_text,
                activebackground=ui.control_active,
                activeforeground=ui.text,
            )

    def _severity_color(self):
        severity = "" if self._alert is None else self._alert.severity.lower()
        ui = self._theme.ui
        if severity in {"extreme", "severe"}:
            return ui.accent_danger
        if severity == "moderate":
            return ui.accent_primary
        return ui.accent_success


def show_weather_alert_details(
    root: tk.Misc, alert: WeatherAlertUiEvent, *, theme: ThemeBundle, online: bool
) -> None:
    """! @brief Open a transient weather detail dialog with severity and instructions.
    @param root Shell window that owns the dialog.
    @param alert Alert displayed in the dialog.
    @param theme Style for alert severity, text, and controls.
    @param online Current weather policy. Offline alerts include a cached-data warning.
    """
    detail = tk.Toplevel(root)
    detail.title(alert.event)
    detail.transient(root)
    detail.configure(bg=theme.ui.background)
    detail.geometry("720x420")
    ui = theme.ui
    tk.Label(
        detail,
        text=alert.event.upper(),
        bg=ui.background,
        fg=ui.accent_danger if alert.severity.lower() in {"extreme", "severe"} else ui.text,
        font=("Sans", 18, "bold"),
        anchor="w",
    ).pack(fill=tk.X, padx=18, pady=(16, 6))
    tk.Label(
        detail,
        text=alert.headline,
        bg=ui.background,
        fg=ui.text,
        font=("Sans", 12, "bold"),
        anchor="w",
        justify=tk.LEFT,
        wraplength=680,
    ).pack(fill=tk.X, padx=18, pady=(0, 12))
    body = alert.description
    if not online:
        body = "OFFLINE: cached alert; it may have changed or been withdrawn.\n\n" + body
    if alert.instruction:
        body = f"{body}\\n\\n{alert.instruction}"
    tk.Label(
        detail,
        text=body,
        bg=ui.background,
        fg=ui.text_muted,
        font=("Sans", 11),
        anchor="nw",
        justify=tk.LEFT,
        wraplength=680,
    ).pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 12))
    tk.Button(
        detail,
        text="CLOSE",
        command=detail.destroy,
        bg=ui.control_background,
        fg=ui.control_text,
        activebackground=ui.control_active,
        activeforeground=ui.text,
        relief=tk.FLAT,
        bd=0,
        font=("Sans", 10, "bold"),
        highlightthickness=0,
    ).pack(pady=(0, 16))
