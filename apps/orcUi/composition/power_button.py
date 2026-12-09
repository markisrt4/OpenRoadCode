# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""! @brief Bind an optional GPIO switch to the ORC shell's power dialog."""

from collections.abc import Callable

from hardware_io.buttons.push_button_callback_if import PushButtonCallbackIf
from hardware_io.buttons.push_button_if import PushButtonIf
from hardware_io.gpio import RpiGpioHeader


class PowerButtonCallback(PushButtonCallbackIf):
    """! @brief Translate GPIO button callbacks into UI-thread power requests."""

    def __init__(
        self, dispatch_ui: Callable[[Callable[[], None]], None], show: Callable[[], None]
    ) -> None:
        """! @brief Bind the UI dispatcher and power-dialog presentation callback.
        @param self Instance of PowerButtonCallback.
        @param dispatch_ui Dispatcher scheduling callbacks for the UI thread.
        @param show Callback displaying the power dialog.
        """
        self._dispatch_ui = dispatch_ui
        self._show = show

    def pressed(self) -> None:
        """! @brief Schedule the power dialog on the UI thread.
        @param self Instance of PowerButtonCallback.
        """
        self._dispatch_ui(self._show)

    def released(self) -> None:
        """! @brief Accept the GPIO release notification without reopening the dialog.
        @param self Instance of PowerButtonCallback.
        """
        pass


def create_power_button(
    physical_pin: str | None,
    dispatch_ui: Callable[[Callable[[], None]], None],
    show: Callable[[], None],
) -> PushButtonIf | None:
    """! @brief Create the optional GPIO power button and bind its UI callback.
    @param physical_pin Optional Raspberry Pi physical GPIO header pin number.
    @param dispatch_ui Dispatcher scheduling callbacks for the UI thread.
    @param show Callback displaying the power dialog.
    @return Configured GPIO button, or None when no pin is configured.
    @exception ValueError The configured pin is invalid or reserved for I²C or HAT identification.
    """
    if not physical_pin:
        return None

    try:
        pin = RpiGpioHeader.by_physical_pin(int(physical_pin))
        if pin.bcm is None or pin.bcm in {0, 1, 2, 3}:
            raise ValueError("choose a GPIO pin outside I²C and HAT identification")
    except ValueError as exc:
        raise ValueError(f"Invalid ORC_POWER_BUTTON_PIN: {exc}") from exc

    from hardware_io.buttons.rpi_gpio_push_button import RpiGpioPushButton

    return RpiGpioPushButton(pin, PowerButtonCallback(dispatch_ui, show))
