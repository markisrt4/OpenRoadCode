# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import ttk
from typing import Any

from frontends.tk.widgets.color_wheel import ColorWheel, Rgb
from ui.lighting import (
    LightingCapabilities,
    LightingColor,
    LightingOperation,
    LightingOption,
    LightingRequestHandlerIf,
    LightingState,
)
from ui.ui_widget import UiWidget


class LightingControlsPanel(tk.Frame, UiWidget):
    """Render lighting state and emit semantic lighting requests."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        theme: dict[str, Any],
    ) -> None:
        self._handler: LightingRequestHandlerIf | None = None
        self._colors = theme["colors"]
        self._layout = theme["layout"]
        self._style = theme["profiles"]["default"]
        self._presets = theme["color_presets"]
        self._capabilities = LightingCapabilities()
        self._controls: dict[LightingOperation, list[tk.Button | tk.Scale]] = {
            operation: [] for operation in LightingOperation
        }

        super().__init__(parent, bg=self._colors["background"])

        initial_brightness = self._layout["initial_brightness"]
        self._brightness = tk.IntVar(value=initial_brightness)
        self._brightness_text = tk.StringVar(value=f"{initial_brightness}%")
        self._status = tk.StringVar(value=self._layout["connecting_text"])
        self._pattern_name = tk.StringVar()
        self._music_name = tk.StringVar()
        self._brightness_after_id: str | None = None
        self._status_label: tk.Label | None = None

        self._build_ui()
        self._update_controls()

    def set_lighting_request_handler(
        self,
        handler: LightingRequestHandlerIf | None,
    ) -> None:
        self._handler = handler
        if handler is None:
            self._cancel_brightness()
        self._update_controls()

    def set_lighting_state(self, state: LightingState | None) -> None:
        self._capabilities = state.capabilities if state is not None else LightingCapabilities()
        self._update_controls()
        if state is None:
            self._set_status(self._layout["connecting_text"], self._colors["muted_text"])
            return

        error = state.error_message or state.connection_error
        status = (
            error
            or (self._layout["working_text"] if state.pending_operations else None)
            or state.status_message
            or state.connection.value.replace("_", " ").capitalize()
        )
        color = self._colors["ok"] if state.connected else self._colors["muted_text"]
        self._set_status(status, self._colors["error"] if error else color)
        if state.color is not None and LightingOperation.COLOR not in state.pending_operations:
            self._color_wheel.set_color((state.color.red, state.color.green, state.color.blue))
        if (
            state.brightness_percent is not None
            and self._brightness_after_id is None
            and LightingOperation.BRIGHTNESS not in state.pending_operations
        ):
            self._brightness.set(state.brightness_percent)
            self._brightness_text.set(f"{state.brightness_percent}%")
        if LightingOperation.PATTERN not in state.pending_operations:
            self._select_option(self._pattern, self._capabilities.patterns, state.pattern_index)
        if LightingOperation.MUSIC not in state.pending_operations:
            self._select_option(self._music, self._capabilities.music_modes, state.music_mode)

    def _update_controls(self) -> None:
        capabilities = self._capabilities
        for operation, supported in (
            (LightingOperation.POWER, capabilities.power),
            (LightingOperation.COLOR, capabilities.rgb),
            (LightingOperation.BRIGHTNESS, capabilities.brightness),
            (LightingOperation.PATTERN, bool(capabilities.patterns)),
        ):
            for widget in self._controls[operation]:
                widget.configure(state="normal" if self._handler and supported else "disabled")
        self._color_wheel.configure(
            state="normal" if self._handler and capabilities.rgb else "disabled"
        )
        for combo, options in (
            (self._pattern, capabilities.patterns),
            (self._music, capabilities.music_modes),
        ):
            combo.configure(
                state="readonly" if self._handler and options else "disabled",
                values=tuple(option.label for option in options),
            )

    @staticmethod
    def _select_option(
        widget: ttk.Combobox, options: tuple[LightingOption, ...], selected: int | None
    ) -> None:
        for index, option in enumerate(options):
            if option.identifier == selected:
                widget.current(index)
                return
        widget.set("")

    def _build_ui(self) -> None:
        self.columnconfigure(
            self._layout["main_column"],
            weight=self._layout["fill_weight"],
        )
        self.rowconfigure(
            self._layout["body_row"],
            weight=self._layout["fill_weight"],
        )

        header = tk.Frame(self, bg=self._colors["background"])
        header.grid(
            row=self._layout["header_row"],
            column=self._layout["main_column"],
            sticky=self._layout["horizontal_sticky"],
            padx=self._style["outer_padx"],
            pady=self._style["header_pady"],
        )
        header.columnconfigure(
            self._layout["header_title_column"],
            weight=self._layout["fill_weight"],
        )

        tk.Label(
            header,
            text=self._layout["title"],
            bg=self._colors["background"],
            fg=self._colors["text"],
            font=self._style["title_font"],
        ).grid(
            row=self._layout["row_zero"],
            column=self._layout["header_title_column"],
            sticky=self._layout["left_sticky"],
        )

        self._status_label = tk.Label(
            header,
            textvariable=self._status,
            bg=self._colors["background"],
            fg=self._colors["muted_text"],
            font=self._style["status_font"],
        )
        self._status_label.grid(
            row=self._layout["row_zero"],
            column=self._layout["header_status_column"],
            sticky=self._layout["right_sticky"],
        )

        power = self._section(self, self._layout["power_title"])
        power.grid(
            row=self._layout["power_row"],
            column=self._layout["main_column"],
            sticky=self._layout["horizontal_sticky"],
            padx=self._style["outer_padx"],
            pady=self._style["section_gap"],
        )
        for column in range(self._layout["power_columns"]):
            power.columnconfigure(column, weight=self._layout["fill_weight"])

        power_on = self._button(
            power,
            self._layout["power_on_text"],
            lambda: self._request(
                lambda handler: handler.request_power(True),
            ),
        )
        self._controls[LightingOperation.POWER].append(power_on)
        power_on.grid(
            row=self._layout["control_row"],
            column=self._layout["left_column"],
            sticky=self._layout["horizontal_sticky"],
            padx=(self._layout["zero"], self._style["split_gap"]),
            pady=self._style["button_pady"],
            ipady=self._style["power_button_ipady"],
        )

        power_off = self._button(
            power,
            self._layout["power_off_text"],
            lambda: self._request(
                lambda handler: handler.request_power(False),
            ),
        )
        self._controls[LightingOperation.POWER].append(power_off)
        power_off.grid(
            row=self._layout["control_row"],
            column=self._layout["right_column"],
            sticky=self._layout["horizontal_sticky"],
            padx=(self._style["split_gap"], self._layout["zero"]),
            pady=self._style["button_pady"],
            ipady=self._style["power_button_ipady"],
        )

        body = tk.Frame(self, bg=self._colors["background"])
        body.grid(
            row=self._layout["body_row"],
            column=self._layout["main_column"],
            sticky=self._layout["fill_sticky"],
            padx=self._style["outer_padx"],
            pady=self._style["body_pady"],
        )
        body.columnconfigure(
            self._layout["left_column"],
            weight=self._layout["fill_weight"],
        )
        body.columnconfigure(
            self._layout["right_column"],
            weight=self._layout["fill_weight"],
        )
        body.rowconfigure(
            self._layout["row_zero"],
            weight=self._layout["fill_weight"],
        )

        left = tk.Frame(body, bg=self._colors["background"])
        left.grid(
            row=self._layout["row_zero"],
            column=self._layout["left_column"],
            sticky=self._layout["fill_sticky"],
            padx=(self._layout["zero"], self._style["split_gap"]),
        )
        left.columnconfigure(
            self._layout["main_column"],
            weight=self._layout["fill_weight"],
        )

        right = tk.Frame(body, bg=self._colors["background"])
        right.grid(
            row=self._layout["row_zero"],
            column=self._layout["right_column"],
            sticky=self._layout["fill_sticky"],
            padx=(self._style["split_gap"], self._layout["zero"]),
        )
        right.columnconfigure(
            self._layout["main_column"],
            weight=self._layout["fill_weight"],
        )

        self._build_brightness(left).grid(
            row=self._layout["row_zero"],
            column=self._layout["main_column"],
            sticky=self._layout["horizontal_sticky"],
            pady=(self._layout["zero"], self._style["section_bottom_gap"]),
        )
        self._build_colors(left).grid(
            row=self._layout["colors_row"],
            column=self._layout["main_column"],
            sticky=self._layout["fill_sticky"],
        )
        self._build_modes(right).grid(
            row=self._layout["row_zero"],
            column=self._layout["main_column"],
            sticky=self._layout["fill_sticky"],
        )

    def _build_brightness(self, parent: tk.Misc) -> tk.Frame:
        frame = self._section(parent, self._layout["brightness_title"])
        frame.columnconfigure(
            self._layout["left_column"],
            weight=self._layout["fill_weight"],
        )

        tk.Label(
            frame,
            textvariable=self._brightness_text,
            bg=self._colors["card_background"],
            fg=self._colors["accent"],
            font=self._style["brightness_font"],
        ).grid(
            row=self._layout["row_zero"],
            column=self._layout["right_column"],
            sticky=self._layout["right_sticky"],
            padx=(self._style["split_gap"], self._layout["zero"]),
        )

        scale = tk.Scale(
            frame,
            from_=self._layout["brightness_min"],
            to=self._layout["brightness_max"],
            orient=self._layout["horizontal_orientation"],
            variable=self._brightness,
            command=self._on_brightness_changed,
            bg=self._colors["card_background"],
            fg=self._colors["text"],
            troughcolor=self._colors["accent_dark"],
            activebackground=self._colors["accent"],
            highlightthickness=self._layout["zero"],
            bd=self._layout["zero"],
            length=self._style["brightness_length"],
            showvalue=False,
        )
        self._controls[LightingOperation.BRIGHTNESS].append(scale)
        scale.grid(
            row=self._layout["brightness_scale_row"],
            column=self._layout["left_column"],
            columnspan=self._layout["brightness_columnspan"],
            sticky=self._layout["horizontal_sticky"],
            pady=self._style["brightness_scale_pady"],
        )
        return frame

    def _build_colors(self, parent: tk.Misc) -> tk.Frame:
        frame = self._section(parent, self._layout["colors_title"])
        columns = self._layout["color_columns"]

        for column in range(columns):
            frame.columnconfigure(column, weight=self._layout["fill_weight"])

        for index, preset in enumerate(self._presets):
            name = preset["name"]
            color_hex = preset["hex"]
            rgb = LightingColor(*preset["rgb"])
            row = (index // columns) + self._layout["color_start_row"]
            column = index % columns
            foreground = (
                self._colors["light_button_text"]
                if preset.get("use_dark_text", False)
                else self._colors["text"]
            )

            button = tk.Button(
                frame,
                text=name,
                bg=color_hex,
                fg=foreground,
                activebackground=color_hex,
                activeforeground=foreground,
                relief=self._layout["flat_relief"],
                bd=self._layout["zero"],
                font=self._style["color_button_font"],
                cursor=self._layout["cursor"],
                command=partial(self._request_color, rgb),
                highlightthickness=0,
            )
            self._controls[LightingOperation.COLOR].append(button)
            button.grid(
                row=row,
                column=column,
                sticky=self._layout["horizontal_sticky"],
                padx=self._style["color_button_padx"],
                pady=self._style["color_button_pady"],
                ipady=self._style["color_button_ipady"],
            )

        self._color_wheel = ColorWheel(
            frame,
            on_color=self._on_wheel_color,
            background=self._colors["card_background"],
        )
        self._color_wheel.grid(
            row=self._layout["color_start_row"] + (len(self._presets) + columns - 1) // columns,
            column=0,
            columnspan=columns,
        )
        return frame

    def _on_wheel_color(self, color: Rgb) -> None:
        self._request_color(LightingColor(*color))

    def _request_color(self, color: LightingColor) -> None:
        self._request(lambda handler: handler.request_color(color))

    def _build_modes(self, parent: tk.Misc) -> tk.Frame:
        frame = self._section(parent, self._layout["modes_title"])
        frame.columnconfigure(
            self._layout["main_column"],
            weight=self._layout["fill_weight"],
        )

        self._mode_label(
            frame,
            self._layout["effect_label"],
            self._layout["effect_label_row"],
            self._style["effect_label_pady"],
        )

        self._pattern = ttk.Combobox(
            frame,
            textvariable=self._pattern_name,
            state=self._layout["readonly_state"],
            font=self._style["combobox_font"],
        )
        self._pattern.grid(
            row=self._layout["effect_combo_row"],
            column=self._layout["main_column"],
            sticky=self._layout["horizontal_sticky"],
            ipady=self._style["combobox_ipady"],
        )
        self._pattern.bind(
            self._layout["combobox_event"],
            lambda _event: self._on_pattern_selected(),
        )

        self._mode_label(
            frame,
            self._layout["music_label"],
            self._layout["music_label_row"],
            self._style["music_label_pady"],
        )

        self._music = ttk.Combobox(
            frame,
            textvariable=self._music_name,
            state=self._layout["readonly_state"],
            font=self._style["combobox_font"],
        )
        self._music.grid(
            row=self._layout["music_combo_row"],
            column=self._layout["main_column"],
            sticky=self._layout["horizontal_sticky"],
            ipady=self._style["combobox_ipady"],
        )
        self._music.bind(
            self._layout["combobox_event"],
            lambda _event: self._on_music_selected(),
        )

        quick = tk.Frame(frame, bg=self._colors["card_background"])
        quick.grid(
            row=self._layout["quick_row"],
            column=self._layout["main_column"],
            sticky=self._layout["horizontal_sticky"],
            pady=self._style["quick_pady"],
        )
        for column in range(self._layout["quick_columns"]):
            quick.columnconfigure(column, weight=self._layout["fill_weight"])

        rainbow = self._button(
            quick,
            self._layout["rainbow_text"],
            lambda: self._set_pattern_by_name(self._layout["rainbow_pattern"]),
        )
        self._controls[LightingOperation.PATTERN].append(rainbow)
        rainbow.grid(
            row=self._layout["row_zero"],
            column=self._layout["left_column"],
            sticky=self._layout["horizontal_sticky"],
            padx=(self._layout["zero"], self._style["quick_gap"]),
            ipady=self._style["quick_button_ipady"],
        )

        strobe = self._button(
            quick,
            self._layout["strobe_text"],
            lambda: self._set_pattern_by_name(self._layout["strobe_pattern"]),
        )
        self._controls[LightingOperation.PATTERN].append(strobe)
        strobe.grid(
            row=self._layout["row_zero"],
            column=self._layout["right_column"],
            sticky=self._layout["horizontal_sticky"],
            padx=(self._style["quick_gap"], self._layout["zero"]),
            ipady=self._style["quick_button_ipady"],
        )

        return frame

    def _mode_label(
        self,
        parent: tk.Misc,
        text: str,
        row: int,
        pady: tuple[int, int],
    ) -> None:
        tk.Label(
            parent,
            text=text,
            bg=self._colors["card_background"],
            fg=self._colors["muted_text"],
            font=self._style["mode_label_font"],
        ).grid(
            row=row,
            column=self._layout["main_column"],
            sticky=self._layout["left_sticky"],
            pady=pady,
        )

    def _section(self, parent: tk.Misc, title: str) -> tk.Frame:
        frame = tk.Frame(
            parent,
            bg=self._colors["card_background"],
            padx=self._style["section_padx"],
            pady=self._style["section_pady"],
            highlightbackground=self._colors["card_border"],
            highlightcolor=self._colors["card_border"],
            highlightthickness=self._layout["card_border_width"],
            bd=self._layout["zero"],
        )
        tk.Label(
            frame,
            text=title,
            bg=self._colors["card_background"],
            fg=self._colors["text"],
            font=self._style["section_title_font"],
        ).grid(
            row=self._layout["row_zero"],
            column=self._layout["main_column"],
            sticky=self._layout["left_sticky"],
            columnspan=self._layout["section_columnspan"],
        )
        return frame

    def _button(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None],
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=self._colors["accent_dark"],
            fg=self._colors["text"],
            activebackground=self._colors["accent"],
            activeforeground=self._colors["text"],
            relief=self._layout["flat_relief"],
            bd=self._layout["zero"],
            font=self._style["button_font"],
            cursor=self._layout["cursor"],
            highlightthickness=0,
        )

    def _on_brightness_changed(self, value: str) -> None:
        brightness = int(float(value))
        self._brightness.set(brightness)
        self._brightness_text.set(f"{brightness}%")

        self._cancel_brightness()
        self._brightness_after_id = self.after(
            self._layout["brightness_debounce_ms"],
            lambda: self._submit_brightness(brightness),
        )

    def _submit_brightness(self, brightness: int) -> None:
        self._brightness_after_id = None
        self._request(lambda handler: handler.request_brightness(brightness))

    def _on_pattern_selected(self) -> None:
        index = self._pattern.current()
        if 0 <= index < len(self._capabilities.patterns):
            option = self._capabilities.patterns[index]
            self._request_pattern(option.identifier)

    def _request_pattern(self, identifier: int) -> None:
        self._request(lambda handler: handler.request_pattern(identifier))

    def _on_music_selected(self) -> None:
        index = self._music.current()
        if 0 <= index < len(self._capabilities.music_modes):
            option = self._capabilities.music_modes[index]
            self._request(lambda handler: handler.request_music_mode(option.identifier))

    def _set_pattern_by_name(self, name: str) -> None:
        for option in self._capabilities.patterns:
            if option.label == name:
                self._request_pattern(option.identifier)
                return

    def _request(self, request: Callable[[LightingRequestHandlerIf], None]) -> None:
        if self._handler is not None:
            request(self._handler)

    def _set_status(self, text: str, color: str) -> None:
        self._status.set(text)
        if self._status_label is not None:
            self._status_label.configure(fg=color)

    def _cancel_brightness(self) -> None:
        if self._brightness_after_id is not None:
            try:
                self.after_cancel(self._brightness_after_id)
            except tk.TclError:
                pass
            self._brightness_after_id = None

    def destroy(self) -> None:
        self._cancel_brightness()
        super().destroy()
