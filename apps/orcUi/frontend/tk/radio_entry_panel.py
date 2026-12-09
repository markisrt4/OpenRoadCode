# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Top-level radio chooser and native radio presentation handoff for orcUi."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial

from apps.orcUi.frontend.tk.radio_panel import RadioPanel
from frontends.tk.offline_card import OfflineCardAppearance
from frontends.tk.radio.persistent_streaming_radio_panel import PersistentStreamingRadioPanel
from ui.system.online_mode_if import OnlineModeIf
from ui.theme import ThemeBundle
from ui.ui_action import UiAction
from ui.ui_widget import UiWidget

from .radio_source_icon import draw_source_icon, draw_source_scene
from .shell_metrics import FONT_BODY, FONT_CONTROL
from .trending_radio_panel import TrendingRadioPanel


class RadioEntryPanel(tk.Frame, UiWidget):
    """! @brief Offer RF or streaming radio and host the active radio presentation."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        rf_panel_factory: Callable[[tk.Misc, ThemeBundle], RadioPanel],
        streaming_panel_factory: Callable[
            [tk.Misc, ThemeBundle, Callable[[], None]], PersistentStreamingRadioPanel
        ],
        theme: ThemeBundle,
        trending_panel_factory: Callable[
            [tk.Misc, ThemeBundle, Callable[[], None]], TrendingRadioPanel
        ]
        | None = None,
        on_location_changed: Callable[[str], None] | None = None,
        online_mode: OnlineModeIf | None = None,
    ) -> None:
        """! @brief Build radio feature entry controls and subscribe to online policy changes.
        @param self Instance of RadioEntryPanel.
        @param parent Tk widget that owns the new child.
        @param rf_panel_factory Factory creating the native RF radio panel.
        @param streaming_panel_factory Factory creating the retained streaming radio view.
        @param theme Current UI theme used for rendering.
        @param trending_panel_factory Optional factory creating the Trending radio view.
        @param on_location_changed Receive radio location changes for location-aware presentation.
        @param online_mode Application policy for enabling or disabling online operations.
        """
        self._online_mode = online_mode
        self._unsubscribe_online = (
            online_mode.subscribe(self._mode_changed) if online_mode is not None else lambda: None
        )
        self._theme = theme
        ui = theme.ui
        super().__init__(parent, bg=ui.background)
        self._rf_panel_factory = rf_panel_factory
        self._streaming_panel_factory = streaming_panel_factory
        self._trending_panel_factory = trending_panel_factory
        self._trending_page: TrendingRadioPanel | None = None
        self._radio_panel: RadioPanel | None = None
        self._streaming_page: PersistentStreamingRadioPanel | None = None
        self._on_location_changed = on_location_changed

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._chooser = tk.Frame(self, bg=ui.background)
        self._chooser.grid(row=0, column=0, sticky="nsew")
        self._chooser.grid_columnconfigure(0, weight=1, uniform="radio-source")
        self._chooser.grid_columnconfigure(1, weight=1, uniform="radio-source")
        self._chooser.grid_columnconfigure(2, weight=1, uniform="radio-source")
        self._chooser.grid_rowconfigure(0, weight=1)
        self._build_choice_buttons()

    def _online_allowed(self) -> bool:
        mode = getattr(self, "_online_mode", None)
        return mode is None or mode.online

    def _mode_changed(self, online: bool) -> None:
        self._streaming_card_appearance.set_online(online)
        if self._trending_button is not None:
            self._trending_button.configure(state=tk.NORMAL if online else tk.DISABLED)
        self._streaming_button.configure(
            state=tk.NORMAL if online else tk.DISABLED, disabledforeground=self._theme.ui.text_muted
        )
        self._status.configure(text="" if online else "Offline mode: RF radio remains available")
        if not online:
            if self._trending_page is not None and self._trending_page.winfo_exists():
                self._trending_page.destroy()
                self._trending_page = None
                self._show_chooser()
            if self._streaming_page is not None and self._streaming_page.winfo_exists():
                self._streaming_page.destroy()
                self._streaming_page = None
                self._show_chooser()
            self._status.configure(text="Offline mode: RF radio remains available")

    def handle_ui_action(self, action: UiAction) -> bool:
        """! @brief Forward supported rotary navigation actions to the current radio panel.
        @param self Instance of RadioEntryPanel.
        @param action Requested UiAction operation.
        @return True if the mounted radio panel consumed the action.
        """
        panel = self._radio_panel
        if panel is None or action not in (UiAction.NAVIGATE_UP, UiAction.NAVIGATE_DOWN):
            return False
        return panel.rotate_tuning(1 if action is UiAction.NAVIGATE_DOWN else -1)

    def deactivate(self) -> None:
        """! @brief Retire browser callbacks as the containing radio screen is hidden.
        @param self Instance of RadioEntryPanel.
        """
        if self._trending_page is not None:
            self._trending_page.destroy()
            self._trending_page = None
        if self._streaming_page is not None:
            self._streaming_page.deactivate()
        if self._radio_panel is not None:
            self._radio_panel.deactivate()

    def destroy(self) -> None:
        """! @brief Unsubscribe from online policy changes before destroying widgets.
        @param self Instance of RadioEntryPanel.
        """
        self._unsubscribe_online()
        super().destroy()

    def set_theme_bundle(self, theme: ThemeBundle) -> None:
        """! @brief Apply a live ORC theme without restarting radio playback.
        @param self Instance of RadioEntryPanel.
        @param theme Current UI theme used for rendering.
        """
        self._theme = theme
        self.configure(bg=theme.ui.background)
        self._chooser.configure(bg=theme.ui.background)
        for child in self._chooser.winfo_children():
            child.destroy()
        self._build_choice_buttons()
        if self._trending_page is not None and self._trending_page.winfo_exists():
            self._trending_page.destroy()
            self._trending_page = None
            self._show_chooser()
        if self._streaming_page is not None and self._streaming_page.winfo_exists():
            self._streaming_page.set_theme_bundle(theme)
        if self._radio_panel is not None and self._radio_panel.winfo_exists():
            self._radio_panel.set_theme_bundle(theme)

    def open_trending(self) -> None:
        """! @brief Open the Trending view when online policy and its factory permit.
        @param self Instance of RadioEntryPanel.
        """
        if not self._online_allowed() or self._trending_panel_factory is None:
            return
        if self._radio_panel is not None:
            self._radio_panel.destroy()
            self._radio_panel = None
        if self._streaming_page is not None and self._streaming_page.winfo_exists():
            self._streaming_page.deactivate()
            self._streaming_page.grid_remove()
        self._chooser.grid_remove()
        if self._trending_page is None or not self._trending_page.winfo_exists():
            self._trending_page = self._trending_panel_factory(
                self, self._theme, self._show_chooser
            )
        self._trending_page.grid(row=0, column=0, sticky="nsew")
        self._trending_page.refresh()
        self._set_location("TRENDING")

    def open_streaming_radio(self) -> None:
        """! @brief Present the streaming-radio browser directly.
        @param self Instance of RadioEntryPanel.
        """
        if not self._online_allowed():
            self._status.configure(text="Offline mode: internet radio unavailable")
            return
        self._show_streaming_radio()
        self._set_location("STREAMING")

    def open_rf_radio(self) -> None:
        """! @brief Launch and present the RF radio directly.
        @param self Instance of RadioEntryPanel.
        """
        self._launch_rf_radio()
        self._set_location("RF")

    def open_airband_radio(self) -> None:
        """! @brief Launch RF presentation and select the AM aviation profile.
        @param self Instance of RadioEntryPanel.
        """
        self._launch_rf_radio()
        if self._radio_panel is not None:
            self._radio_panel.select_group("AIR")
        self._set_location("AIRBAND")

    def open_adsb(self) -> None:
        """! @brief Present the ADS-B aircraft dashboard without starting the RF receiver first.
        @param self Instance of RadioEntryPanel.
        """
        self._chooser.grid_remove()
        if self._streaming_page is not None and self._streaming_page.winfo_exists():
            self._streaming_page.deactivate()
            self._streaming_page.grid_remove()
        if self._radio_panel is None or not self._radio_panel.winfo_exists():
            self._radio_panel = self._rf_panel_factory(self, self._theme)
        self._radio_panel.grid(row=0, column=0, sticky="nsew")
        self._radio_panel.show_adsb()
        self._set_location("AIRCRAFT")

    def _build_choice_buttons(self) -> None:
        ui = self._theme.ui
        rf_card, self._rf_button = self._build_source_card(
            parent=self._chooser,
            title="RF RADIO",
            eyebrow="LOCAL AIRWAVES · SDR REQUIRED",
            description="Tune nearby broadcasts with spectrum and waterfall controls. No internet needed.",
            features="FM  •  WEATHER  •  AIRBAND  •  HAM",
            action_text="OPEN RF RADIO  ›",
            accent=ui.accent_success,
            icon_kind="rf",
            command=self.open_rf_radio,
        )
        rf_card.grid(row=0, column=0, sticky="nsew", padx=(12, 5), pady=(18, 12))
        self._trending_button = None
        if self._trending_panel_factory is not None:
            trending_card, self._trending_button = self._build_source_card(
                parent=self._chooser,
                title="TRENDING",
                eyebrow="MUSICFORGE · AIRPLAY CHARTS",
                description="Explore songs heard on Detroit radio and search for them on YouTube.",
                features="TODAY  •  7 DAYS  •  30 DAYS",
                action_text="EXPLORE TRENDING  ›",
                accent="#C58AF9",
                icon_kind="trending",
                command=self.open_trending,
            )
            trending_card.grid(row=0, column=1, sticky="nsew", padx=5, pady=(18, 12))

        streaming_card, self._streaming_button = self._build_source_card(
            parent=self._chooser,
            title="STREAMING RADIO",
            eyebrow="ONLINE STATIONS · INTERNET REQUIRED",
            description="Explore stations near home and around the world. Save favorites and stream over the internet.",
            features="LOCAL  •  REGIONAL  •  FAVORITES",
            action_text="BROWSE STATIONS  ›",
            accent=ui.accent_primary,
            icon_kind="stream",
            command=self.open_streaming_radio,
        )
        streaming_card.grid(
            row=0,
            column=2 if self._trending_panel_factory is not None else 1,
            sticky="nsew",
            padx=(5, 12),
            pady=(18, 12),
        )
        self._status = tk.Label(
            self._chooser,
            text="" if self._online_allowed() else "Offline mode: RF radio remains available",
            bg=ui.background,
            fg=ui.text_muted,
            font=("Sans", FONT_BODY),
        )
        self._status.grid(row=1, column=0, columnspan=3, pady=(0, 10))
        self._streaming_card_appearance = OfflineCardAppearance(streaming_card)
        self._mode_changed(self._online_allowed())

    def _build_source_card(
        self,
        *,
        parent: tk.Misc,
        title: str,
        eyebrow: str,
        description: str,
        features: str,
        action_text: str,
        accent: str,
        icon_kind: str,
        command: Callable[[], None],
    ) -> tuple[tk.Frame, tk.Button]:
        ui = self._theme.ui
        card = tk.Frame(
            parent,
            bg=ui.surface,
            highlightthickness=1,
            highlightbackground=ui.border,
        )
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        scene = tk.Canvas(card, height=96, bg=ui.surface, highlightthickness=0, bd=0)
        scene.grid(row=0, column=0, sticky="ew")
        scene.bind(
            "<Configure>",
            lambda event: draw_source_scene(
                scene,
                icon_kind=icon_kind,
                accent=accent,
                theme=self._theme,
                width=event.width,
                height=event.height,
            ),
        )

        heading = tk.Frame(card, bg=ui.surface)
        heading.grid(row=1, column=0, sticky="ew", padx=12, pady=(8, 6))
        heading.grid_columnconfigure(1, weight=1)
        heading.grid_columnconfigure(0, minsize=48)
        icon = tk.Canvas(
            heading,
            width=48,
            height=48,
            bg=ui.surface,
            highlightthickness=0,
            bd=0,
        )
        icon.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 6))
        draw_source_icon(icon, icon_kind=icon_kind, accent=accent, theme=self._theme)
        eyebrow_label = tk.Label(
            heading,
            text=eyebrow,
            bg=ui.surface,
            fg=accent,
            font=("Sans", 8, "bold"),
            anchor="w",
        )
        eyebrow_label.grid(row=0, column=1, sticky="sw", pady=(8, 2))
        title_label = tk.Label(
            heading,
            text=title,
            bg=ui.surface,
            fg=ui.text,
            font=("Sans", 14, "bold"),
            anchor="w",
        )
        title_label.grid(row=1, column=1, sticky="nw")
        heading.bind(
            "<Configure>",
            lambda event: (
                eyebrow_label.configure(wraplength=max(50, event.width - 70)),
                title_label.configure(wraplength=max(50, event.width - 70)),
            ),
        )

        body = tk.Frame(card, bg=ui.surface)
        body.grid(row=2, column=0, sticky="nsew", padx=12, pady=(4, 10))
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)
        description_label = tk.Label(
            body,
            text=description,
            bg=ui.surface,
            fg=ui.text_muted,
            font=("Sans", 12),
            justify=tk.LEFT,
            anchor="nw",
            wraplength=390,
        )
        description_label.grid(row=0, column=0, sticky="new")
        feature_label = tk.Label(
            body,
            text=features,
            bg=ui.surface,
            fg=ui.text,
            font=("Sans", 10, "bold"),
            anchor="w",
        )
        feature_label.grid(row=1, column=0, sticky="ew", pady=(14, 8))
        body.bind(
            "<Configure>",
            lambda event: (
                description_label.configure(wraplength=max(1, event.width - 8)),
                feature_label.configure(wraplength=max(1, event.width - 8)),
            ),
        )
        button = tk.Button(
            body,
            text=action_text,
            command=command,
            bg=ui.control_background,
            fg=accent,
            activebackground=ui.control_active,
            activeforeground="#ffffff",
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            font=("Sans", FONT_CONTROL, "bold"),
            padx=5,
            pady=10,
            cursor="hand2",
        )
        button.grid(row=2, column=0, sticky="ew", pady=(8, 0))

        for widget in self._walk_widgets(card):
            if widget is button:
                continue
            widget.bind("<Button-1>", partial(self._source_clicked, command))
            try:
                if isinstance(widget, tk.Widget):
                    widget.configure({"cursor": "hand2"})
            except tk.TclError:
                pass
        return card, button

    @staticmethod
    def _source_clicked(command: Callable[[], None], event: tk.Event[tk.Misc]) -> None:
        command()

    @staticmethod
    def _walk_widgets(root: tk.Misc) -> tuple[tk.Misc, ...]:
        widgets: list[tk.Misc] = [root]
        for child in root.winfo_children():
            widgets.extend(RadioEntryPanel._walk_widgets(child))
        return tuple(widgets)

    def _show_streaming_radio(self) -> None:
        if self._trending_page is not None:
            self._trending_page.destroy()
            self._trending_page = None
        if not self._online_allowed():
            return
        if self._radio_panel is not None:
            self._radio_panel.destroy()
            self._radio_panel = None
        self._chooser.grid_remove()
        if self._streaming_page is None or not self._streaming_page.winfo_exists():
            self._streaming_page = self._streaming_panel_factory(
                self,
                self._theme,
                self._show_chooser,
            )
        self._streaming_page.activate()
        self._streaming_page.grid(row=0, column=0, sticky="nsew")

    def _show_chooser(self) -> None:
        if self._trending_page is not None:
            self._trending_page.destroy()
            self._trending_page = None
        if self._streaming_page is not None and self._streaming_page.winfo_exists():
            self._streaming_page.deactivate()
            self._streaming_page.grid_remove()
        self._chooser.grid(row=0, column=0, sticky="nsew")
        self._set_location("RADIO")

    def _set_location(self, leaf: str) -> None:
        handler = self._on_location_changed
        if handler is not None:
            handler(leaf)

    def _launch_rf_radio(self) -> None:
        if self._streaming_page is not None:
            self._streaming_page.deactivate()
            self._streaming_page.grid_remove()
        self._chooser.grid_remove()
        if self._radio_panel is not None:
            self._radio_panel.destroy()
        self._radio_panel = self._rf_panel_factory(self, self._theme)
        self._radio_panel.grid(row=0, column=0, sticky="nsew")
        self._radio_panel.launch()

    def detach_native_client(self, parent_window_id: int) -> None:
        """! @brief Deactivate the current radio panel if present.
        @param self Instance of RadioEntryPanel.
        @param parent_window_id Native window identifier of the embedding parent.
        """
        if self._radio_panel is not None:
            self._radio_panel.deactivate()
