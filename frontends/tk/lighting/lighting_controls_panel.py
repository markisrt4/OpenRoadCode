# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Render the lighting workspace and translate touch actions into requests."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from typing import Any

from frontends.tk.lighting.lighting_level_control import LightingLevelControl
from frontends.tk.lighting.lighting_option_picker import LightingOptionPicker
from frontends.tk.widgets.color_wheel import ColorWheel, Rgb
from ui.lighting import (
    CustomPatternMode,
    LightingColor,
    LightingMode,
    LightingOperation,
    LightingOption,
    LightingRequestHandlerIf,
    LightingState,
    LightingValidity,
)
from ui.ui_widget import UiWidget

_MODE_LABELS = {
    LightingMode.UNKNOWN: "Mode unknown",
    LightingMode.STATIC_RGB: "Static color",
    LightingMode.COLOR_TEMPERATURE: "White balance",
    LightingMode.BUILTIN_PATTERN: "Built-in effect",
    LightingMode.CUSTOM_PATTERN: "Custom effect",
    LightingMode.DEVICE_MUSIC: "Device music",
    LightingMode.HOST_MUSIC: "Host music",
    LightingMode.EFFECT_OFF: "Effect off",
}


class LightingControlsPanel(tk.Frame, UiWidget):
    """Show color, power, and controller-supported modes in two touch panels."""

    def __init__(self, parent: tk.Misc, *, theme: dict[str, Any]) -> None:
        super().__init__(parent, bg=theme["background"])
        self._theme = theme
        self._state = LightingState()
        self._handler: LightingRequestHandlerIf | None = None
        self._controls: dict[LightingOperation, list[tk.Button]] = {}
        self._slider_callbacks: dict[LightingOperation, str] = {}
        self._active_page = "Effects"
        self._wheel_diameter = 0
        self._previewing = False

        self.columnconfigure(0, weight=5, uniform="lighting")
        self.columnconfigure(1, weight=5, uniform="lighting")
        self.rowconfigure(1, weight=1)
        self._build_header()
        self._build_color(self._card(0))
        self._build_output(self._card(1))
        self.bind("<Configure>", self._resize, add="+")
        self._render()

    def set_lighting_request_handler(self, handler: LightingRequestHandlerIf | None) -> None:
        self._handler = handler
        if handler is None:
            self._cancel_sliders()
            self._previewing = False
        self._render()

    def set_lighting_state(self, state: LightingState | None) -> None:
        self._state = state if state is not None else LightingState()
        self._render()

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=self._theme["background"])
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(5, 8))
        header.columnconfigure(0, weight=1)
        self._label(header, "Lighting", 24).grid(row=0, column=0, sticky="w")
        self._status = self._label(header, "", 12, muted=True)
        self._status.grid(row=0, column=1, sticky="e", padx=(8, 10))
        self._reconnect = self._button(
            header, "Reconnect", lambda: self._request(lambda handler: handler.request_reconnect())
        )
        self._reconnect.grid(row=0, column=2, sticky="e")

    def _card(self, column: int) -> tk.Frame:
        card = tk.Frame(
            self,
            bg=self._theme["surface"],
            highlightbackground=self._theme["border"],
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        card.grid(row=1, column=column, sticky="nsew", padx=(12, 5) if column == 0 else (5, 12))
        return card

    def _build_color(self, card: tk.Frame) -> None:
        card.columnconfigure(0, weight=1)
        card.rowconfigure(1, weight=1)
        self._label(card, "Color", 15).grid(row=0, column=0, sticky="w")
        self._wheel = ColorWheel(
            card,
            on_color=self._commit_color,
            on_preview=self._preview_color,
            diameter=154,
            background=self._theme["surface"],
        )
        self._wheel.grid(row=1, column=0, pady=(2, 0))
        readout = tk.Frame(card, bg=self._theme["surface"])
        readout.grid(row=2, column=0, pady=(2, 8))
        self._swatch = tk.Frame(
            readout,
            width=25,
            height=25,
            highlightthickness=1,
            highlightbackground=self._theme["border"],
        )
        self._swatch.pack(side="left", padx=(0, 8))
        self._color_value = self._label(readout, "", 15)
        self._color_value.pack(side="left")
        presets = tk.Frame(card, bg=self._theme["surface"])
        presets.grid(row=3, column=0, sticky="ew")
        for column in range(3):
            presets.columnconfigure(column, weight=1, uniform="preset")
        for index, (name, rgb) in enumerate(self._theme["presets"]):
            button = self._button(
                presets, name, partial(self._commit_color, rgb), LightingOperation.COLOR
            )
            color = "#%02x%02x%02x" % rgb
            button.configure(highlightthickness=2, highlightbackground=color, highlightcolor=color)
            button.grid(row=index // 3, column=index % 3, sticky="ew", padx=3, pady=3)

    def _build_output(self, card: tk.Frame) -> None:
        card.columnconfigure(0, weight=1)
        output = tk.Frame(card, bg=self._theme["inset"], padx=10, pady=6)
        output.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        output.columnconfigure(0, weight=1)
        self._label(output, "Output", 15).grid(row=0, column=0, sticky="w")
        self._mode = self._label(output, "", 10, muted=True)
        self._mode.grid(row=1, column=0, sticky="w")
        self._power = self._button(output, "Turn on", self._toggle_power, LightingOperation.POWER)
        self._power.grid(row=0, column=1, rowspan=2, sticky="e", padx=(5, 0))
        self._brightness_value, self._brightness = self._slider(
            output, 2, "Brightness", self._change_brightness
        )
        tabs = tk.Frame(card, bg=self._theme["inset"], padx=3, pady=3)
        tabs.grid(row=1, column=0, sticky="ew", pady=(0, 7))
        self._tabs: dict[str, tk.Button] = {}
        for column, name in enumerate(("Effects", "Custom", "Music", "White")):
            tabs.columnconfigure(column, weight=1, uniform="tabs")
            button = self._button(tabs, name, partial(self._select_page, name))
            button.configure(padx=3)
            button.grid(row=0, column=column, sticky="ew", padx=1)
            self._tabs[name] = button

        body = tk.Frame(card, bg=self._theme["surface"])
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        self._pages: dict[str, tk.Frame] = {}
        for name in self._tabs:
            page = tk.Frame(body, bg=self._theme["surface"])
            page.columnconfigure(0, weight=1)
            page.grid(row=0, column=0, sticky="nsew")
            self._pages[name] = page

        effects = self._pages["Effects"]
        self._effects = self._picker(effects, 0, self._request_effect)
        shortcuts = tk.Frame(effects, bg=self._theme["surface"])
        shortcuts.grid(row=1, column=0, sticky="ew", pady=(7, 0))
        self._effect_shortcuts: dict[str, tk.Button] = {}
        for column, (label, option) in enumerate(
            (("Rainbow", "7 Color Flow"), ("Strobe", "Strobe 7 Color"))
        ):
            shortcuts.columnconfigure(column, weight=1, uniform="shortcuts")
            button = self._button(shortcuts, label, partial(self._request_named_effect, option))
            button.grid(row=0, column=column, sticky="ew", padx=2)
            self._effect_shortcuts[option] = button
        custom = self._pages["Custom"]
        self._custom = self._picker(custom, 0, self._request_custom)
        self._direction = self._button(
            custom, "Direction · Forward", self._toggle_direction, LightingOperation.DIRECTION
        )
        self._direction.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self._music = self._picker(self._pages["Music"], 0, self._request_music)
        self._temperature_value, self._temperature = self._slider(
            self._pages["White"], 0, "Color temperature", self._change_temperature
        )

    def _label(self, parent: tk.Misc, text: str, size: int, *, muted: bool = False) -> tk.Label:
        return tk.Label(
            parent,
            text=text,
            bg=parent.cget("bg"),
            fg=self._theme["muted" if muted else "text"],
            font=(self._theme["font"], size, "bold"),
            padx=0,
            pady=0,
        )

    def _button(
        self,
        parent: tk.Misc,
        text: str,
        action: Callable[[], None],
        kind: LightingOperation | None = None,
    ) -> tk.Button:
        button = tk.Button(
            parent,
            text=text,
            command=action,
            bg=self._theme["control"],
            fg=self._theme["text"],
            activebackground=self._theme["accent"],
            activeforeground=self._theme["accent_text"],
            disabledforeground=self._theme["muted"],
            font=(self._theme["font"], 11, "bold"),
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=7,
            pady=7,
            takefocus=True,
        )
        if kind is not None:
            self._controls.setdefault(kind, []).append(button)
        return button

    def _slider(
        self,
        parent: tk.Frame,
        row: int,
        label: str,
        callback: Callable[[int], None],
    ) -> tuple[tk.Label, LightingLevelControl]:
        background = parent.cget("bg")
        heading = tk.Frame(parent, bg=background)
        heading.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self._label(heading, label, 11, muted=True).pack(side="left")
        readout = self._label(heading, "", 14)
        readout.configure(fg=self._theme["accent"])
        readout.pack(side="right")
        slider = LightingLevelControl(
            parent,
            background=background,
            track=self._theme["control"],
            accent=self._theme["accent"],
            muted=self._theme["muted"],
            change=callback,
        )
        slider.grid(row=row + 1, column=0, columnspan=2, sticky="ew")
        return readout, slider

    def _picker(
        self, parent: tk.Frame, row: int, apply: Callable[[int], None]
    ) -> LightingOptionPicker:
        picker = LightingOptionPicker(
            parent,
            background=self._theme["inset"],
            foreground=self._theme["text"],
            muted=self._theme["muted"],
            font=self._theme["font"],
            button=self._button,
            apply=apply,
        )
        picker.grid(row=row, column=0, sticky="ew", pady=(2, 2))
        return picker

    def _resize(self, event: tk.Event[tk.Misc]) -> None:
        diameter = min(300, max(128, event.height - 228), max(128, event.width // 2 - 60))
        diameter = diameter // 12 * 12
        if diameter != self._wheel_diameter:
            self._wheel_diameter = diameter
            self._wheel.resize(diameter)

    def _render(self) -> None:
        state = self._state
        caps = state.capabilities
        attached = self._handler is not None
        status = state.connection.value.replace("_", " ").capitalize()
        if state.device_name and state.connected:
            status = f"{state.device_name} · {status}"
        if state.pending_operations:
            status = f"{status} · Working…"
        elif state.error_message and state.connected:
            status = f"{status} · Request failed"
        self._status.configure(
            text=status, fg=self._theme["connected" if state.connected else "muted"]
        )
        self._reconnect.configure(state="normal" if attached and caps.reconnect else "disabled")
        power_status = {None: "", False: "Off · ", True: "On · "}[state.power_enabled]
        self._mode.configure(
            text=power_status
            + _MODE_LABELS[state.active_mode]
            + (" · Last known" if state.validity is LightingValidity.LAST_KNOWN else "")
        )
        self._power.configure(
            text="Turn off" if state.power_enabled is True else "Turn on",
            bg=self._theme["accent" if state.power_enabled is True else "control"],
            fg=self._theme["accent_text" if state.power_enabled is True else "text"],
        )
        self._direction.configure(
            text="Direction · "
            + {None: "Unknown", False: "Reverse", True: "Forward"}[state.custom_pattern_forward],
        )
        for kind, supported in (
            (LightingOperation.POWER, caps.power),
            (LightingOperation.COLOR, caps.rgb),
            (LightingOperation.DIRECTION, caps.pattern_direction),
        ):
            for widget in self._controls.get(kind, ()):
                widget.configure(state="normal" if attached and supported else "disabled")
        if not attached or not caps.rgb:
            self._previewing = False
        self._wheel.set_enabled(attached and caps.rgb)
        if not self._previewing and LightingOperation.COLOR not in state.pending_operations:
            color = state.color
            rgb = None if color is None else (color.red, color.green, color.blue)
            self._show_color(rgb)
            self._wheel.set_color(rgb)
        for kind, control, readout, value, supported in (
            (
                LightingOperation.BRIGHTNESS,
                self._brightness,
                self._brightness_value,
                state.brightness_percent,
                caps.brightness,
            ),
            (
                LightingOperation.TEMPERATURE,
                self._temperature,
                self._temperature_value,
                state.color_temperature_percent,
                caps.color_temperature,
            ),
        ):
            if kind not in self._slider_callbacks and kind not in state.pending_operations:
                control.show_level(value, enabled=attached and supported)
                readout.configure(text=f"{value}%" if value is not None else "—")
            else:
                control.set_available(attached and supported)
        self._effects.update_options(caps.patterns, state.pattern_index, enabled=attached)
        effect_labels = {option.label for option in caps.patterns}
        for label, shortcut in self._effect_shortcuts.items():
            shortcut.configure(
                state="normal" if attached and label in effect_labels else "disabled"
            )
        self._music.update_options(caps.music_modes, state.music_mode, enabled=attached)
        self._custom.update_options(
            tuple(
                LightingOption(mode.value, f"Custom · {mode.name.title()}")
                for mode in caps.custom_pattern_modes
            ),
            state.custom_pattern_mode.value if state.custom_pattern_mode is not None else None,
            enabled=attached,
        )
        if caps.custom_pattern_modes or caps.pattern_direction:
            self._tabs["Custom"].grid()
        else:
            self._tabs["Custom"].grid_remove()
            if self._active_page == "Custom":
                self._active_page = "Effects"
        if caps.pattern_direction:
            self._direction.grid()
        else:
            self._direction.grid_remove()
        self._select_page(self._active_page)

    def _select_page(self, page: str) -> None:
        self._active_page = page
        for name, tab in self._tabs.items():
            selected = name == page
            tab.configure(
                bg=self._theme["accent"] if selected else self._theme["inset"],
                fg=self._theme["accent_text"] if selected else self._theme["muted"],
            )
            if selected:
                self._pages[name].grid()
            else:
                self._pages[name].grid_remove()

    def _show_color(self, color: Rgb | None) -> None:
        value = "#%02X%02X%02X" % color if color is not None else None
        self._color_value.configure(text=value or "Color unknown")
        self._swatch.configure(bg=value or self._theme["control"])

    def _preview_color(self, color: Rgb) -> None:
        self._previewing = True
        self._show_color(color)

    def _commit_color(self, color: Rgb) -> None:
        self._previewing = False
        self._wheel.set_color(color)
        self._show_color(color)
        self._request(lambda handler: handler.request_color(LightingColor(*color)))

    def _toggle_power(self) -> None:
        enabled = self._state.power_enabled is not True
        self._request(lambda handler: handler.request_power(enabled))

    def _toggle_direction(self) -> None:
        forward = self._state.custom_pattern_forward is not True
        self._request(lambda handler: handler.request_pattern_direction(forward))

    def _request_effect(self, identifier: int) -> None:
        self._request(lambda handler: handler.request_pattern(identifier))

    def _request_named_effect(self, label: str) -> None:
        for option in self._state.capabilities.patterns:
            if option.label == label:
                self._request_effect(option.identifier)
                return

    def _request_custom(self, identifier: int) -> None:
        for mode in self._state.capabilities.custom_pattern_modes:
            if mode.value == identifier:
                self._request(partial(self._apply_custom, mode))
                return

    @staticmethod
    def _apply_custom(mode: CustomPatternMode, handler: LightingRequestHandlerIf) -> None:
        handler.request_custom_pattern(mode)

    def _request_music(self, identifier: int) -> None:
        self._request(lambda handler: handler.request_music_mode(identifier))

    def _change_brightness(self, percent: int) -> None:
        self._brightness_value.configure(text=f"{percent}%")
        self._debounce(
            LightingOperation.BRIGHTNESS, lambda handler: handler.request_brightness(percent)
        )

    def _change_temperature(self, percent: int) -> None:
        self._temperature_value.configure(text=f"{percent}%")
        self._debounce(
            LightingOperation.TEMPERATURE,
            lambda handler: handler.request_color_temperature(percent),
        )

    def _debounce(
        self,
        kind: LightingOperation,
        request: Callable[[LightingRequestHandlerIf], None],
    ) -> None:
        if self._handler is None:
            return
        previous = self._slider_callbacks.pop(kind, None)
        if previous is not None:
            self.after_cancel(previous)

        def submit() -> None:
            del self._slider_callbacks[kind]
            self._request(request)

        self._slider_callbacks[kind] = self.after(180, submit)

    def _request(self, request: Callable[[LightingRequestHandlerIf], None]) -> None:
        if self._handler is not None:
            request(self._handler)

    def _cancel_sliders(self) -> None:
        for token in self._slider_callbacks.values():
            self.after_cancel(token)
        self._slider_callbacks.clear()

    def destroy(self) -> None:
        self._cancel_sliders()
        super().destroy()
