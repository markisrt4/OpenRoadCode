# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Touch-sized radar controls floating above the embedded native map."""

import tkinter as tk
from datetime import datetime
from functools import partial

from frontends.tk.navigation_rail_surface import draw_rail_backdrop, navigation_rail_theme
from frontends.tk.touch_button import TouchButton as _TouchButton
from ui.ui_widget import UiWidget

from .navigation_weather_popup import _reposition_radar_popup


class RadarReplayPanel(tk.Toplevel, UiWidget):
    """! @brief Present existing radar requests in large, directly accessible buttons."""

    def __init__(
        self,
        owner,
        anchor,
        *,
        on_play,
        on_seek,
        on_live,
        on_close,
        on_palette,
        classic,
        on_speed,
        speed_value,
        ui,
        on_source=None,
        on_toggle=None,
        on_zoom=None,
        zoom_value=16.5,
    ):
        """! @brief Build the radar replay popup with its supplied playback and display callbacks. @param self View.
        @param owner Owning widget for the transient popup. @param anchor Tk widget used to position the popup.
        @param on_play Toggle radar playback without this widget issuing renderer commands.
        @param on_seek Request the radar frame selected by the timeline.
        @param on_live Return to the latest radar observation. @param on_close Close the popup.
        @param on_palette Request a different radar display palette.
        @param classic Whether classic radar imagery is selected.
        @param on_speed Request a different timeline playback multiplier.
        @param speed_value Initial radar replay speed shown by the speed control. @param ui Current Tk presentation colors.
        @param on_source Select observed radar or forecast frames.
        @param on_toggle Request a change in radar overlay visibility.
        @param on_zoom Request a change to radar display zoom. @param zoom_value Current radar playback zoom level.
        """
        super().__init__(owner, bg=ui.surface)
        self.withdraw()
        ui = navigation_rail_theme(self, ui)
        draw_rail_backdrop(self, lambda: ui)
        self.overrideredirect(True)
        self._owner_window = owner.winfo_toplevel()
        self._owner_panel = owner
        self._compact = False
        self._playing = False
        self._compact_requested = False
        self._forecast = False
        self._on_source = on_source
        self._on_play = on_play
        self.transient(self._owner_window)
        self._frame_index = None
        self._on_seek = on_seek
        self._times = ()
        self._ui = ui
        self._on_close = on_close
        self._closed = False
        self._tab = "radar"
        self._body = tk.Frame(self, bg=ui.surface, padx=12, pady=10)
        self._body.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self._body.grid_columnconfigure(0, weight=1)
        title = self._row(self._body, 0)
        self._label(title, "Radar timeline", bold=True).pack(side=tk.LEFT)
        self._button(title, "Close  ×", on_close, width=100).pack(side=tk.RIGHT)
        summary = tk.Frame(
            self._body,
            bg=ui.surface_alt,
            padx=10,
            pady=5,
            highlightthickness=1,
            highlightbackground=ui.border,
        )
        summary.grid(row=1, column=0, sticky="ew", pady=3)
        self._visibility = self._button(summary, "Radar off", on_toggle, width=126)
        self._visibility.pack(side=tk.RIGHT, padx=(8, 0))
        self._frame_mode = self._label(summary, "", small=True, bold=True)
        self._frame_mode.configure(fg=ui.accent_primary)
        self._frame_mode.pack(fill=tk.X)
        self._timestamp = self._label(summary, "Turn radar on to load history", bold=True)
        self._timestamp.configure(font=("Sans", -27, "bold"))
        self._timestamp.pack(fill=tk.X)
        tabs = self._row(self._body, 2)
        self._tab_buttons = {}
        for column, (key, text) in enumerate(
            (("radar", "Radar"), ("futurecast", "Futurecast"), ("display", "Display"))
        ):
            tabs.grid_columnconfigure(column, weight=1, uniform="radar-tabs")
            button = self._button(
                tabs,
                text,
                partial(self._select_tab, key)
                if key != "futurecast" or on_source is not None
                else None,
            )
            button.grid(row=0, column=column, sticky="ew", padx=(0, 4) if column == 0 else (4, 0))
            self._tab_buttons[key] = button
        self._pages = {
            key: tk.Frame(
                self._body,
                bg=ui.surface_alt,
                padx=8,
                pady=5,
                highlightthickness=1,
                highlightbackground=ui.border,
            )
            for key in ("playback", "display")
        }
        for page in self._pages.values():
            page.grid(row=3, column=0, sticky="nsew", pady=(6, 0))
            page.grid_columnconfigure(0, weight=1)
        playback = self._pages["playback"]
        self._value = tk.IntVar(self, value=0)
        self._timeline = tk.Scale(
            playback,
            from_=0,
            to=1,
            orient=tk.HORIZONTAL,
            showvalue=False,
            variable=self._value,
            command=self._scrub,
            resolution=1,
            bg=playback.cget("bg"),
            fg=ui.control_text,
            troughcolor=ui.background,
            highlightthickness=0,
            bd=0,
            sliderlength=48,
            width=24,
        )
        self._timeline.grid(row=0, column=0, sticky="ew", pady=(4, 0))
        labels = self._row(playback, 1)
        self._oldest = self._label(labels, "Earlier", small=True)
        self._oldest.pack(side=tk.LEFT)
        self._edge = self._label(labels, "Latest", small=True)
        self._edge.pack(side=tk.RIGHT)
        actions = self._row(playback, 2)
        self._previous = self._button(actions, "‹ Previous", partial(self._step, -1))
        self._play = self._button(actions, "▶ Play", on_play)
        self._next = self._button(actions, "Next ›", partial(self._step, 1))
        for column, button in enumerate((self._previous, self._play, self._next)):
            actions.grid_columnconfigure(column, weight=1, uniform="radar-transport")
            button.grid(row=0, column=column, sticky="ew", padx=3)
        self._live = self._button(playback, "Return to live radar", on_live)
        self._live.grid(row=3, column=0, sticky="ew", pady=4)
        self._label(playback, "Playback speed", small=True).grid(row=4, column=0, sticky="w")
        self._speed_buttons = self._choices(
            playback, 5, ((0.5, "0.5×"), (1.0, "1×"), (2.0, "2×")), on_speed
        )
        display = self._pages["display"]
        self._label(display, "Radar colors", small=True).grid(row=0, column=0, sticky="w")
        self._palette_buttons = self._choices(
            display, 1, ((False, "Universal"), (True, "Classic")), on_palette
        )
        self._label(display, "Quick map zoom", small=True).grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )
        self._zoom_buttons = self._choices(
            display, 3, ((10.0, "Local"), (7.0, "Regional"), (3.5, "Country")), on_zoom
        )
        self._label(display, "Zoom presets keep the current map center.", small=True).grid(
            row=4, column=0, sticky="ew", pady=(8, 0)
        )
        self._data_status = self._label(self._body, "", small=True)
        self._data_status.configure(wraplength=540, justify=tk.LEFT, height=2)
        self._data_status.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        self._compact_body = tk.Frame(self, bg=ui.surface, padx=12, pady=6)
        self._compact_body.grid_columnconfigure(0, weight=1)
        self._compact_timestamp = self._label(self._compact_body, "", small=True, bold=True)
        self._compact_timestamp.grid(row=0, column=0, columnspan=6, sticky="ew")
        self._compact_timeline = tk.Scale(
            self._compact_body,
            from_=0,
            to=1,
            orient=tk.HORIZONTAL,
            showvalue=False,
            variable=self._value,
            command=self._scrub,
            resolution=1,
            bg=ui.surface,
            fg=ui.control_text,
            troughcolor=ui.background,
            highlightthickness=0,
            bd=0,
            sliderlength=48,
            width=24,
        )
        self._compact_timeline.grid(row=1, column=0, sticky="ew", padx=(0, 10))
        self._compact_actions = []
        for column, (text, callback, width) in enumerate(
            (
                ("↺", self._restart_compact, 52),
                ("‹", partial(self._step_compact, -1), 52),
                ("Ⅱ", on_play, 52),
                ("›", partial(self._step_compact, 1), 52),
                ("■ Stop", self._stop_compact, 100),
            ),
            start=1,
        ):
            button = self._button(self._compact_body, text, callback, width=width)
            button.grid(row=1, column=column, padx=2)
            self._compact_actions.append(button)
        self._paint_choices(self._speed_buttons, speed_value)
        self._paint_choices(self._palette_buttons, classic)
        self._paint_choices(self._zoom_buttons, zoom_value)
        self._show_tab("radar")
        self.bind("<Escape>", lambda _event: on_close())
        self.bind("<Button-1>", self._outside_press, add="+")
        self.update_idletasks()
        self.reposition()
        self.deiconify()
        self.lift()
        # A local grab forwards taps outside the popup, including the native map,
        # so dismissal works without global application bindings.
        self.grab_set()
        self.focus_set()

    def _row(self, parent, row):
        frame = tk.Frame(parent, bg=parent.cget("bg"))
        frame.grid(row=row, column=0, sticky="ew", pady=3)
        return frame

    def _label(self, parent, text, *, small=False, bold=False):
        return tk.Label(
            parent,
            text=text,
            bg=parent.cget("bg"),
            fg=self._ui.control_text,
            anchor="w",
            wraplength=540,
            justify=tk.LEFT,
            font=("Sans", 11 if small else 14, "bold" if bold else "normal"),
        )

    def _button(self, parent, text, command, *, width=None):
        button = _TouchButton(parent, text, command, self._ui, width, outlined=True)
        if self._owner_window.winfo_height() <= 520:
            button.configure(height=42)
        return button

    def _choices(self, parent, row, choices, callback):
        frame = self._row(parent, row)
        buttons = {}
        for column, (value, text) in enumerate(choices):
            frame.grid_columnconfigure(column, weight=1, uniform=f"radar-choices-{row}")
            button = self._button(frame, text, partial(callback, value) if callback else None)
            button.grid(row=0, column=column, sticky="ew", padx=3)
            buttons[value] = (button, text)
        return buttons

    def _paint_choices(self, buttons, selected):
        for value, (button, text) in buttons.items():
            active = value == selected
            button.configure_button(
                text=f"✓ {text}" if active else text,
                selected=active,
                fg=self._ui.control_text,
                relief=tk.SUNKEN if active else tk.FLAT,
            )

    def _select_tab(self, key):
        if self._closed:
            return
        self._show_tab(key)
        if key != "display" and self._on_source is not None:
            forecast = key == "futurecast"
            if forecast != self._forecast:
                self._on_source(forecast)

    def _show_tab(self, key):
        self._tab = key
        self._pages["display" if key == "display" else "playback"].tkraise()
        for name, button in self._tab_buttons.items():
            button.configure_button(
                selected=name == key,
                fg=self._ui.control_text,
                relief=tk.SUNKEN if name == key else tk.FLAT,
            )

    def _set_compact(self, compact):
        if compact == self._compact:
            return
        self._compact = compact
        if compact:
            self._body.pack_forget()
            self._compact_body.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
            if self.grab_current() is self:
                self.grab_release()
        else:
            self._compact_body.pack_forget()
            self._body.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
            self.grab_set()
            self.focus_set()
        self.update_idletasks()
        self.reposition()

    def _stop_compact(self):
        if self._closed:
            return
        self._compact_requested = False
        if self._playing:
            self._on_play()
        else:
            self._set_compact(False)

    def _seek_compact(self, index, *, resume=False):
        if self._closed or not self._times or not 0 <= index < len(self._times):
            return
        playing = self._playing
        self._on_seek(index)
        # Seeking intentionally pauses through the existing radar contract.
        # Restart can continue running; stepping pauses for frame inspection.
        if playing and resume:
            self._on_play()

    def _restart_compact(self):
        self._seek_compact(0, resume=True)

    def _step_compact(self, direction):
        if self._frame_index is not None:
            index = self._frame_index + direction
            if index != self._frame_index:
                self._seek_compact(index)

    def reposition(self):
        """! @brief Center settings; keep the slim playback strip near the map's bottom. @param self View."""
        _reposition_radar_popup(self)

    def _outside_press(self, event):
        if not (
            self.winfo_rootx() <= event.x_root < self.winfo_rootx() + self.winfo_width()
            and self.winfo_rooty() <= event.y_root < self.winfo_rooty() + self.winfo_height()
        ):
            self._on_close()
            return "break"

    def destroy(self):
        """! @brief Release input ownership on close, navigation and parent destruction. @param self View."""
        if self._closed:
            return
        self._closed = True
        if self.grab_current() is self:
            self.grab_release()
        super().destroy()

    def _step(self, direction):
        if self._times and self._frame_index is not None:
            index = max(0, min(len(self._times) - 1, self._frame_index + direction))
            if index != self._frame_index:
                self._on_seek(index)

    def _scrub(self, value):
        index = int(float(value))
        if self._times and index != self._frame_index and 0 <= index < len(self._times):
            self._on_seek(index)

    def render(
        self,
        times,
        index,
        *,
        enabled,
        playing,
        forecast=False,
        loading=False,
        data_status="",
        refreshed_at=None,
        classic=False,
        speed=1.0,
        status="",
        zoom_value=16.5,
    ):
        """! @brief Synchronize state without emitting any requests from rendering. @param self View.
        @param times Available radar frame timestamps ordered for replay.
        @param index Index of the current radar timeline frame. @param enabled True to enable the named feature.
        @param playing Whether replay is active. @param forecast Whether the timeline shows forecasts.
        @param loading Whether radar data is currently being fetched.
        @param data_status Current status of the loaded radar data.
        @param refreshed_at Timestamp of the most recent successful radar refresh.
        @param classic Whether classic radar imagery is selected. @param speed Selected radar playback speed.
        @param status Current status rendered for this feature. @param zoom_value Current radar playback zoom level.
        """
        detail = status or data_status
        if refreshed_at is not None:
            refreshed = datetime.fromtimestamp(refreshed_at).strftime("%I:%M %p").lstrip("0")
            detail += f" · Data checked {refreshed}"
        self._data_status.configure(text=detail)
        self._times = times
        self._frame_index = index
        self._visibility.configure_button(
            text="✓ Radar on" if enabled else "Radar off",
            selected=enabled,
            fg=self._ui.control_text,
        )
        self._paint_choices(self._palette_buttons, classic)
        self._forecast = forecast
        if self._tab != "display":
            self._show_tab("futurecast" if forecast else "radar")
        self._paint_choices(self._zoom_buttons, zoom_value)
        self._paint_choices(self._speed_buttons, speed)
        available = enabled and bool(times)
        for timeline in (self._timeline, self._compact_timeline):
            timeline.configure(
                to=max(1, len(times) - 1),
                state=tk.NORMAL if available and len(times) > 1 else tk.DISABLED,
            )
        if index is not None:
            self._value.set(index)
        self._compact_actions[0].configure_button(state=tk.NORMAL if available else tk.DISABLED)
        self._compact_actions[1].configure_button(
            state=tk.NORMAL if available and index is not None and index > 0 else tk.DISABLED
        )
        self._compact_actions[2].configure_button(
            text="Ⅱ" if playing else "▶",
            state=tk.NORMAL if available and len(times) > 1 else tk.DISABLED,
        )
        self._compact_actions[3].configure_button(
            state=tk.NORMAL
            if available and index is not None and index < len(times) - 1
            else tk.DISABLED
        )
        self._play.configure_button(
            text="Ⅱ Pause" if playing else "▶ Play",
            selected=available and len(times) > 1,
            fg=self._ui.accent_primary,
            state=tk.NORMAL if available and len(times) > 1 else tk.DISABLED,
        )
        self._previous.configure_button(
            state=tk.NORMAL if available and index is not None and index > 0 else tk.DISABLED
        )
        self._next.configure_button(
            state=tk.NORMAL
            if available and index is not None and index < len(times) - 1
            else tk.DISABLED
        )
        self._live.configure_button(
            text="Return to now" if forecast else "Return to live radar",
            state=tk.NORMAL if enabled or forecast else tk.DISABLED,
        )
        mode = "Forecast" if forecast else "Radar"
        detail = ""
        frame_time = ""
        if status and forecast and not enabled:
            label = "Futurecast unavailable · choose Radar above"
        elif not enabled:
            label = "Turn radar on to load history"
        elif not times or index is None or not 0 <= index < len(times):
            label = "Loading radar history…"
        else:
            frame = datetime.fromtimestamp(times[index]).astimezone()
            delta = int((times[index] - datetime.now().timestamp()) / 60)
            if forecast:
                detail = f"+{max(0, delta)} min"
            elif index == len(times) - 1 and not playing:
                mode = "Live"
            else:
                mode = "Replay"
                detail = f"{max(0, -delta)} min ago"
            frame_time = frame.strftime("%I:%M %p").lstrip("0")
            label = frame_time
        mode_label = " · ".join(filter(None, (mode, detail, "Loading…" if loading else "")))
        self._frame_mode.configure(text=mode_label)
        self._timestamp.configure(text=label, font=("Sans", -27 if frame_time else -15, "bold"))
        self._compact_timestamp.configure(text=f"{mode_label}  ·  {label}")
        self._oldest.configure(
            text=datetime.fromtimestamp(times[0]).strftime("%I:%M %p").lstrip("0")
            if times
            else "Earlier"
        )
        self._edge.configure(
            text=datetime.fromtimestamp(times[-1]).strftime("%I:%M %p").lstrip("0")
            if forecast and times
            else "Latest"
        )
        was_playing = self._playing
        self._playing = enabled and playing
        if self._playing and not was_playing:
            self._compact_requested = True
        if not available:
            self._compact_requested = False
        self._set_compact(self._compact_requested)
