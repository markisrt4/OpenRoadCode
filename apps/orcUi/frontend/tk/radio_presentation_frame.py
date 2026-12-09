# SPDX-License-Identifier: MIT
"""! @brief Declared Tk presentation fields shared by the receiver menu and drawer."""

import tkinter as tk
from abc import ABC, abstractmethod

from ui.radio.rf_radio_if import RfRadioSession, RfRadioState
from ui.theme import ThemeBundle
from ui.ui_widget import UiWidget


class RadioPresentationFrame(tk.Frame, UiWidget, ABC):
    """! @brief A rendering-only base; composition still supplies the receiver session."""

    _theme: ThemeBundle
    _session: RfRadioSession
    _state: RfRadioState
    _active_group: str
    _groups: tk.Frame
    _body: tk.Frame
    _group_buttons: dict[str, tk.Button]
    _controls_button: tk.Button
    _drawer: tk.Frame | None
    _drawer_open: bool
    _display_buttons: dict[str, tk.Button]

    @abstractmethod
    def _toggle_drawer(self) -> None:
        """! @brief Toggle the frontend-only display control drawer.
        @param self Instance of RadioPresentationFrame.
        """

    @abstractmethod
    def _show_adsb(self) -> None:
        """! @brief Emit an aircraft presentation request.
        @param self Instance of RadioPresentationFrame.
        """

    @abstractmethod
    def select_group(self, name: str) -> None:
        """! @brief Select a radio category.
        @param self Instance of RadioPresentationFrame.
        @param name Identifier or label of the requested item.
        """

    @abstractmethod
    def auto_range_spectrum(self) -> None:
        """! @brief Reset frontend spectrum scaling.
        @param self Instance of RadioPresentationFrame.
        """
