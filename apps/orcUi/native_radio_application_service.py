# SPDX-License-Identifier: MIT
"""! @brief Native SDRForge radio lifecycle without an SDR++ process or X11 client."""


class NativeRadioApplicationService:
    """! @brief Compatibility boundary for features sharing the RF application service."""

    fullscreen = False
    presented = False

    def present(self) -> None:
        """! @brief The native Tk receiver is already owned by the radio panel.
        @param self Instance of NativeRadioApplicationService.
        """

    def window_process_id(self, *, timeout_seconds: float) -> int:
        """! @brief Reject external process identity requests for the in-process native receiver.
        @param self Instance of NativeRadioApplicationService.
        @param timeout_seconds Compatibility timeout argument in seconds, ignored by the
            in-process receiver.
        @return No process identifier is produced because the receiver is in-process.
        @exception RuntimeError Native SDRForge has no separate process or external window.
        """
        raise RuntimeError("Native SDRForge has no external window process")

    def relinquish_for_adsb(self) -> None:
        """! @brief ADS-B arbitration is handled by the RF session and SDRForge service.
        @param self Instance of NativeRadioApplicationService.
        """

    def close(self) -> None:
        """! @brief No external SDR++ process was started.
        @param self Instance of NativeRadioApplicationService.
        """
